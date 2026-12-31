from __future__ import annotations

import os
import re
from enum import Enum
from pathlib import Path
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScreenBlankOption:
    minutes: int
    label: str


SCREEN_BLANK_OPTIONS = (
    ScreenBlankOption(1, "1m"),
    ScreenBlankOption(5, "5m"),
    ScreenBlankOption(15, "15m"),
    ScreenBlankOption(0, "ON"),
)


def normalize_screen_blank_minutes(value: int) -> int:
    values = tuple(option.minutes for option in SCREEN_BLANK_OPTIONS)
    return min(values, key=lambda option: abs(option - value))


def screen_blank_label(minutes: int, *, compact: bool = True) -> str:
    option = next(
        (item for item in SCREEN_BLANK_OPTIONS if item.minutes == minutes),
        SCREEN_BLANK_OPTIONS[0],
    )
    return f"SCREEN {option.label}" if not compact else option.label


def _run_setterm_blank(value: str, *, tty_path: str = "/dev/tty1") -> None:
    """Run a setterm blanking command against a real virtual console."""

    setterm = shutil.which("setterm")
    if setterm is None:
        raise RuntimeError("setterm is not installed")
    if not os.path.exists(tty_path):
        raise RuntimeError(f"console {tty_path} does not exist")

    with open(tty_path, "r+b", buffering=0) as tty:
        subprocess.run(
            [setterm, "--blank", value],
            stdin=tty,
            stdout=tty,
            stderr=subprocess.PIPE,
            check=True,
            timeout=3,
        )


def apply_screen_blank(minutes: int, *, tty_path: str = "/dev/tty1") -> None:
    """Set the Linux virtual-console blanking timeout."""
    _run_setterm_blank(str(minutes), tty_path=tty_path)


def force_screen_blank(*, tty_path: str = "/dev/tty1") -> None:
    """Blank a Linux virtual console immediately."""
    _run_setterm_blank("force", tty_path=tty_path)


def wake_screen(*, tty_path: str = "/dev/tty1") -> None:
    """Wake a blanked Linux virtual console without changing its timeout."""
    _run_setterm_blank("poke", tty_path=tty_path)


class ConsoleState(Enum):
    ACTIVE = "active"
    BLANKED = "blanked"
    INACTIVE = "inactive_vt"
    UNKNOWN = "unknown"


def query_console_state(*, tty_path: str = "/dev/tty1") -> ConsoleState:
    """Read Linux VC state, not the panel's physical backlight state."""
    match = re.fullmatch(r"/dev/tty([1-9][0-9]*)", tty_path)
    if match is None:
        return ConsoleState.UNKNOWN
    number = int(match.group(1))
    try:
        import fcntl
        fd = os.open(tty_path, os.O_RDONLY | os.O_NOCTTY | os.O_CLOEXEC)
        try:
            foreground = fcntl.ioctl(fd, 0x541C, bytearray([12]), True)
            blanked = fcntl.ioctl(fd, 0x541C, bytearray([15]), True)
            foreground_after = fcntl.ioctl(fd, 0x541C, bytearray([12]), True)
        finally:
            os.close(fd)
    except (ImportError, OSError):
        return ConsoleState.UNKNOWN
    if foreground != number - 1 or foreground_after != foreground:
        return ConsoleState.INACTIVE
    if blanked == 0:
        return ConsoleState.ACTIVE
    if blanked == number:
        return ConsoleState.BLANKED
    return ConsoleState.UNKNOWN


def _drm_console_active(text: str) -> bool | None:
    """Recognize a single fbcon scanout; ambiguous ownership is unknown."""
    sections = re.split(r"(?m)^(?=(?:plane|crtc|connector)\[\d+\]:)", text)
    fbcon = set()
    crtcs = {}
    for section in sections:
        lines = section.splitlines()
        if not lines:
            continue
        header = lines[0]
        if header.startswith("plane["):
            if not re.search(r"(?m)^\s*allocated by = \[fbcon\]\s*$", section):
                continue
            match = re.search(r"(?m)^\s*crtc=([^\n]+)$", section)
            if match and match[1].strip() != "(null)":
                fbcon.add(match[1].strip())
        elif header.startswith("crtc["):
            name = header.split(":", 1)[1].strip()
            active = re.findall(r"(?m)^\s*active=([01])\s*$", section)
            if len(active) != 1 or name in crtcs:
                return None
            crtcs[name] = active[0] == "1"
    if len(fbcon) != 1 or not fbcon <= crtcs.keys():
        return None
    if any(active for name, active in crtcs.items() if name not in fbcon):
        return None
    return crtcs[next(iter(fbcon))]


def query_drm_console_active(*, root: Path = Path("/sys/kernel/debug/dri"),
                             card_root: Path = Path("/sys/class/drm")) -> bool | None:
    """Read atomic state without opening DRM devices or changing privileges.

    Only handle unambiguous single-card fbcon scanout. Debugfs is optional.
    """
    try:
        # Match primary DRM cards via sysfs, not arbitrary debugfs minors.
        cards = [p for p in card_root.iterdir() if re.fullmatch(r"card[0-9]+", p.name)]
        if len(cards) != 1:
            return None
        path = root / cards[0].name[4:] / "state"
        with path.open(encoding="utf-8", errors="replace") as stream:
            text = stream.read(1024 * 1024 + 1)
        if len(text) > 1024 * 1024:
            return None
        return _drm_console_active(text)
    except OSError:
        return None
