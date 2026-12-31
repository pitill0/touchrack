from unittest.mock import patch

import pytest
from homelab_console.app import HomelabConsole
from homelab_console.screen_blank import ConsoleState, query_drm_console_active


def state(active):
    return f"""plane[31]: plane 1A
\tcrtc=pipe A
\tfb=128
\t\tallocated by = [fbcon]
crtc[51]: pipe A
\tenable=1
\tactive={active}
\tself_refresh_active=0
crtc[72]: pipe B
\tactive=0
connector[122]: HDMI-A-3
\tcrtc=pipe A
"""


@pytest.mark.parametrize('active', [0, 1])
def test_read_state(tmp_path, active):
    cards = tmp_path / 'sysfs'
    cards.mkdir()
    (cards / 'card7').mkdir()
    (tmp_path / '128').mkdir()
    card = tmp_path / '7'
    card.mkdir()
    (card / 'state').write_text(state(active))
    assert query_drm_console_active(root=tmp_path, card_root=cards) is bool(active)


def test_unknown(tmp_path):
    cards = tmp_path / 'sysfs'
    cards.mkdir()
    assert query_drm_console_active(root=tmp_path, card_root=cards) is None
    card = tmp_path / '7'
    card.mkdir()
    (cards / 'card7').mkdir()
    assert query_drm_console_active(root=tmp_path, card_root=cards) is None
    (card / 'state').write_text(state(1).replace('[fbcon]', '[other]'))
    assert query_drm_console_active(root=tmp_path, card_root=cards) is None
    (card / 'state').write_text(state(1).replace('active=0\nconnector', 'active=1\nconnector'))
    assert query_drm_console_active(root=tmp_path, card_root=cards) is None
    (card / 'state').write_text(state(1))
    (cards / 'card8').mkdir()
    assert query_drm_console_active(root=tmp_path, card_root=cards) is None


@pytest.mark.parametrize('drm', [False, None])
def test_no_recovery(drm):
    app = HomelabConsole(touch_enabled=False, screen_blank_minutes=1)
    app._last_touch_activity = 0
    with patch('homelab_console.app.query_console_state', return_value=ConsoleState.BLANKED), patch('homelab_console.app.query_drm_console_active', return_value=drm), patch('homelab_console.app.wake_screen') as wake, patch('homelab_console.app.force_screen_blank') as force:
        app._update_display_blank_state(75)
        wake.assert_not_called()
        force.assert_not_called()
        assert app._display_blanked


def test_recovery_order_and_verification():
    app = HomelabConsole(touch_enabled=False, screen_blank_minutes=1)
    app._last_touch_activity = 0
    calls = []
    with patch('homelab_console.app.query_console_state', return_value=ConsoleState.BLANKED), patch('homelab_console.app.query_drm_console_active', side_effect=[True, False]) as drm, patch('homelab_console.app.wake_screen', side_effect=lambda **kw: calls.append('poke')), patch('homelab_console.app.force_screen_blank', side_effect=lambda **kw: calls.append('force')), patch('homelab_console.app.operational_event') as log:
        app._update_display_blank_state(75)
        app._update_display_blank_state(76)
        assert calls == ['poke', 'force']
        assert drm.call_count == 2
        assert app._display_blanked
        assert app._last_touch_activity == 0
        assert any('reason=drm_recovery' in c.args[0] for c in log.call_args_list)


def test_failure_throttle():
    app = HomelabConsole(touch_enabled=False, screen_blank_minutes=1)
    app._last_touch_activity = 0
    with patch('homelab_console.app.query_console_state', return_value=ConsoleState.BLANKED), patch('homelab_console.app.query_drm_console_active', return_value=True), patch('homelab_console.app.wake_screen', side_effect=OSError('failure')) as wake, patch('homelab_console.app.force_screen_blank') as force, patch('homelab_console.app.operational_event'):
        app._update_display_blank_state(75)
        app._update_display_blank_state(76)
        assert wake.call_count == 1
        force.assert_not_called()
        app._update_display_blank_state(105)
        assert wake.call_count == 2


@pytest.mark.parametrize('minutes,now,vt', [(0, 75, ConsoleState.BLANKED), (1, 20, ConsoleState.BLANKED), (1, 75, ConsoleState.INACTIVE)])
def test_no_probe_outside_idle_policy(minutes, now, vt):
    app = HomelabConsole(touch_enabled=False, screen_blank_minutes=minutes)
    app._last_touch_activity = 0
    with patch('homelab_console.app.query_console_state', return_value=vt), patch('homelab_console.app.query_drm_console_active') as drm:
        app._update_display_blank_state(now)
        drm.assert_not_called()
