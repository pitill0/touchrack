"""Best-effort operational events; never write to the rendering terminal."""
from __future__ import annotations

import threading
from collections import OrderedDict
from time import monotonic

try:
    import syslog
except ImportError:
    syslog = None

_lock = threading.Lock()
_last: OrderedDict[str, float] = OrderedDict()
_MAX_KEYS = 256


def error_context(exc: BaseException) -> str:
    """Safe diagnostic fields: never include commands, URLs or raw exception text."""
    fields = [f"exception={type(exc).__name__}"]
    for name in ("errno", "returncode"):
        value = getattr(exc, name, None)
        if isinstance(value, int):
            fields.append(f"{name}={value}")
    return " ".join(fields)


def event(message: str, *, level: str = "info", throttle: float = 0, key: str | None = None) -> None:
    """Use native syslog (journald on systemd); no stderr fallback."""
    if syslog is None:
        return
    with _lock:
        now = monotonic()
        identity = key if key is not None else message
        if throttle and now - _last.get(identity, float("-inf")) < throttle:
            return
        try:
            syslog.openlog("touchrack", syslog.LOG_PID, syslog.LOG_DAEMON)
            priority = {"info": syslog.LOG_INFO, "warning": syslog.LOG_WARNING,
                        "error": syslog.LOG_ERR}[level]
            syslog.syslog(priority, message.replace("\n", " ").replace("\r", " ").replace("\x00", " "))
            if throttle:
                _last[identity] = now
                _last.move_to_end(identity)
                while len(_last) > _MAX_KEYS:
                    _last.popitem(last=False)
        except (OSError, RuntimeError):
            # Never recursively report logging errors to the physical TTY.
            return
