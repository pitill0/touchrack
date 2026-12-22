from unittest.mock import patch

from homelab_console.screen_blank import ConsoleState, query_console_state
from homelab_console.operational_log import event


def test_kernel_state_active():
    with patch("os.open", return_value=42), patch("os.close"), patch("fcntl.ioctl", side_effect=[0, 0, 0]):
        assert query_console_state() is ConsoleState.ACTIVE


def test_kernel_state_blanked():
    with patch("os.open", return_value=42), patch("os.close"), patch("fcntl.ioctl", side_effect=[0, 1, 0]):
        assert query_console_state() is ConsoleState.BLANKED


def test_other_vt():
    with patch("os.open", return_value=42), patch("os.close"), patch("fcntl.ioctl", side_effect=[1, 0, 1]):
        assert query_console_state() is ConsoleState.INACTIVE


def test_query_failure():
    with patch("os.open", side_effect=OSError):
        assert query_console_state() is ConsoleState.UNKNOWN


def test_operational_log_never_prints(capsys):
    with patch("homelab_console.operational_log.syslog") as backend:
        event("test.004ab", throttle=60)
        event("test.004ab", throttle=60)
        assert backend.syslog.call_count == 1
    assert capsys.readouterr() == ("", "")


def test_external_wake_is_reblanked():
    from homelab_console.app import HomelabConsole
    app = HomelabConsole(touch_enabled=False)
    app._display_blanked = True
    app._last_touch_activity = 0
    with patch("homelab_console.app.query_console_state", return_value=ConsoleState.ACTIVE), patch("homelab_console.app.force_screen_blank") as force, patch("homelab_console.app.operational_event") as log:
        app._update_display_blank_state(75)
        force.assert_called_once_with(tty_path=app.screen_tty)
        assert app._display_blanked
        assert any("external_wake" in call.args[0] for call in log.call_args_list)


def test_no_reblank_while_already_blanked_or_other_vt():
    from homelab_console.app import HomelabConsole
    app = HomelabConsole(touch_enabled=False)
    app._last_touch_activity = 0
    with patch("homelab_console.app.query_console_state", side_effect=[ConsoleState.BLANKED, ConsoleState.INACTIVE]), patch("homelab_console.app.force_screen_blank") as force:
        app._update_display_blank_state(75)
        assert app._display_blanked
        app._update_display_blank_state(76)
        force.assert_not_called()


def test_blank_failure_is_throttled_and_retried():
    from homelab_console.app import HomelabConsole
    app = HomelabConsole(touch_enabled=False)
    app._last_touch_activity = 0
    with patch("homelab_console.app.query_console_state", return_value=ConsoleState.ACTIVE), patch("homelab_console.app.force_screen_blank", side_effect=[OSError("test"), None]) as force, patch.object(app, "_update_screen_blank_controls"), patch("homelab_console.app.operational_event"):
        app._update_display_blank_state(60)
        assert not app._display_blanked
        app._update_display_blank_state(61)
        assert force.call_count == 1
        app._update_display_blank_state(70)
        assert force.call_count == 2
        assert app._display_blanked
        assert app.screen_blank_error is None


def test_on_does_not_blank():
    from homelab_console.app import HomelabConsole
    app = HomelabConsole(touch_enabled=False, screen_blank_minutes=0)
    with patch("homelab_console.app.query_console_state") as query, patch("homelab_console.app.force_screen_blank") as force:
        app._update_display_blank_state(1000)
        query.assert_not_called()
        force.assert_not_called()
