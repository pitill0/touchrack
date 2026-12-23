"""One owner for potentially blocking virtual-console operations.

The mailbox lock protects only queued requests. Neither Textual nor the evdev
reader waits for console I/O. Periodic/configuration requests are coalesced;
input stays ordered and bounded. A rejected input gesture must not hit-test.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable
from threading import Condition, Thread

from homelab_console.operational_log import error_context, event


def _report(message: str, **kwargs) -> None:
    # Diagnostics must not terminate the sole hardware owner.
    try:
        event(message, **kwargs)
    except Exception:
        pass


class DisplayWorker:
    def __init__(self, *, input_limit: int = 32) -> None:
        if input_limit < 1:
            raise ValueError("input_limit must be positive")
        self._condition = Condition()
        self._input_limit = input_limit
        self._input: deque[Callable[[], None]] = deque()
        self._configuration: Callable[[], None] | None = None
        self._tick: Callable[[], None] | None = None
        self._stopping = False
        self._dropped = 0
        self._thread = Thread(target=self._run, name="touchrack-display", daemon=True)
        self._thread.start()

    def request_tick(self, callback: Callable[[], None]) -> bool:
        with self._condition:
            if self._stopping:
                return False
            self._tick = callback
            self._condition.notify()
            return True

    def request_configuration(self, callback: Callable[[], None]) -> bool:
        with self._condition:
            if self._stopping:
                return False
            self._configuration = callback
            self._condition.notify()
            return True

    def submit_input(self, callback: Callable[[], None]) -> bool:
        with self._condition:
            if self._stopping:
                return False
            if len(self._input) >= self._input_limit:
                self._dropped += 1
                return False
            self._input.append(callback)
            self._condition.notify()
            return True

    def request_stop(self) -> None:
        """Reject new work and discard queued operations; finish in-flight I/O."""
        with self._condition:
            self._stopping = True
            self._configuration = None
            self._tick = None
            self._input.clear()
            self._condition.notify_all()

    def join(self, timeout: float = 7.0) -> bool:
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: self._stopping or self._configuration is not None
                    or bool(self._input) or self._tick is not None
                )
                if self._stopping:
                    return
                dropped, self._dropped = self._dropped, 0
                if self._configuration is not None:
                    callback, self._configuration = self._configuration, None
                elif self._input:
                    callback = self._input.popleft()
                else:
                    callback, self._tick = self._tick, None
            # Never call application code, logging or hardware under the mailbox lock.
            if dropped:
                _report(f"display.input_overflow dropped={dropped}", level="warning",
                      key="display.input_overflow", throttle=60)
            try:
                if callback is not None:
                    callback()
            except Exception as exc:
                _report(f"display.worker_failed {error_context(exc)}", level="error",
                      key="display.worker_failed", throttle=60)
