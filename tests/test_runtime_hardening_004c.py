from unittest.mock import patch

from homelab_console.app import HomelabConsole
from homelab_console.screen_blank import ConsoleState
from homelab_console import operational_log as log


def test_failed_external_reblank_does_not_suspend_polling():
    app = HomelabConsole(touch_enabled=False)
    app._display_blanked = True
    app._last_touch_activity = 0
    with patch("homelab_console.app.query_console_state", return_value=ConsoleState.ACTIVE), patch("homelab_console.app.force_screen_blank", side_effect=[OSError(5, "private"), None]) as force, patch.object(app, "_update_screen_blank_controls"), patch("homelab_console.app.operational_event") as event:
        app._update_display_blank_state(75)
        assert not app._display_blanked
        assert any("errno=5" in c.args[0] for c in event.call_args_list)
        app._update_display_blank_state(76)
        assert force.call_count == 1
        app._update_display_blank_state(85)
        assert app._display_blanked


def test_deferred_configuration_retries_even_in_on_mode():
    app = HomelabConsole(touch_enabled=False, screen_blank_minutes=0)
    with patch("homelab_console.app.query_console_state", side_effect=[ConsoleState.INACTIVE, ConsoleState.ACTIVE]), patch("homelab_console.app.apply_screen_blank") as apply, patch("homelab_console.app.wake_screen"), patch.object(app, "_update_screen_blank_controls"), patch("homelab_console.app.operational_event"):
        app._apply_screen_blank_setting()
        assert app._display_config_pending
        apply.assert_not_called()
        app._display_config_retry_at = 0
        app._screen_blank_tick()
        assert not app._display_config_pending
        apply.assert_called_once_with(0, tty_path=app.screen_tty)


def test_error_context_omits_raw_text():
    assert log.error_context(OSError(5, "secret")) == "exception=OSError errno=5"


def test_log_cache_bounded_and_stable_key():
    from collections import OrderedDict
    with patch.object(log, "_last", OrderedDict()), patch.object(log, "_MAX_KEYS", 2), patch.object(log, "syslog") as backend:
        log.event("first", key="same", throttle=60)
        log.event("changed detail", key="same", throttle=60)
        log.event("second", throttle=60)
        log.event("third", throttle=60)
        assert backend.syslog.call_count == 3
        assert len(log._last) == 2


def test_log_backend_error_does_not_poison_throttle(capsys):
    from collections import OrderedDict
    with patch.object(log, "_last", OrderedDict()), patch.object(log, "syslog") as backend:
        backend.syslog.side_effect = [OSError(), None]
        log.event("retry", throttle=60)
        log.event("retry", throttle=60)
        assert backend.syslog.call_count == 2
    assert capsys.readouterr() == ("", "")
