"""Best-effort operational events; never write to the rendering terminal."""
from __future__ import annotations

import threading
from time import monotonic

try:
    import syslog
except ImportError:
    syslog = None

_lock = threading.Lock()
_last: dict[str, float] = {}


def event(message: str, *, level: str = "info", throttle: float = 0) -> None:
    """Use native syslog (journald on systemd); no stderr fallback."""
    if syslog is None:
        return
    with _lock:
        now = monotonic()
        if throttle and now - _last.get(message, float("-inf")) < throttle:
            return
        if throttle:
            _last[message] = now
        try:
            syslog.openlog("touchrack", syslog.LOG_PID, syslog.LOG_DAEMON)
            priority = {"info": syslog.LOG_INFO, "warning": syslog.LOG_WARNING,
                        "error": syslog.LOG_ERR}[level]
            syslog.syslog(priority, message)
        except (OSError, RuntimeError):
            # Never recursively report logging errors to the physical TTY.
            return
