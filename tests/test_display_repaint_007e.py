"""Wake repaint regression; physical terminal output is validated separately."""
from unittest.mock import patch
from homelab_console.app import HomelabConsole


def test_wake_requests_layout_and_repaint():
    app = HomelabConsole(touch_enabled=False)
    app._display_loop = object()
    with patch.object(app, "refresh") as repaint, patch.object(app, "_refresh_active_capabilities") as data:
        app._resume_refresh_after_wake()
        repaint.assert_called_once_with(repaint=True, layout=True)
        data.assert_called_once_with()


def test_unmounted_wake_does_not_request_repaint():
    app = HomelabConsole(touch_enabled=False)
    with patch.object(app, "refresh") as repaint, patch.object(app, "_refresh_active_capabilities") as data:
        app._resume_refresh_after_wake()
        repaint.assert_not_called()
        data.assert_called_once_with()
