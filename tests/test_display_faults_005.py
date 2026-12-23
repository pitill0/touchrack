"""005: deterministic fault injection; no hardware or real syslog calls."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident
from unittest.mock import patch

from homelab_console.app import HomelabConsole
from homelab_console.screen_blank import ConsoleState


def test_touch_serialized_after_inflight_blank():
    app = HomelabConsole(touch_enabled=False)
    app._last_touch_activity = 0
    entered, release, touch_started = Event(), Event(), Event()
    calls = []

    def blank(**kwargs):
        calls.append('blank-start')
        entered.set()
        assert release.wait(5)
        calls.append('blank-end')

    def touch():
        touch_started.set()
        app._wake_display_from_thread()

    with patch('homelab_console.app.query_console_state', return_value=ConsoleState.ACTIVE), patch('homelab_console.app.force_screen_blank', side_effect=blank), patch('homelab_console.app.wake_screen', side_effect=lambda **kw: calls.append('wake')), patch('homelab_console.app.operational_event'), patch.object(app, 'call_from_thread') as resume:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(app._update_display_blank_state, 75)
            try:
                assert entered.wait(5)
                second = pool.submit(touch)
                assert touch_started.wait(5)
            finally:
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        assert calls == ['blank-start', 'blank-end', 'wake']
        assert not app._display_blanked
        assert app._discard_next_tap
        resume.assert_called_once()
        app._receive_touch_from_thread(None)
        assert not app._discard_next_tap
        resume.assert_called_once()


def test_query_loss_and_recovery():
    app = HomelabConsole(touch_enabled=False)
    app._display_blanked = True
    app._last_touch_activity = 0
    with patch('homelab_console.app.query_console_state', side_effect=[ConsoleState.UNKNOWN, ConsoleState.UNKNOWN, ConsoleState.ACTIVE]), patch('homelab_console.app.force_screen_blank') as blank, patch('homelab_console.app.operational_event') as log:
        app._update_display_blank_state(75)
        app._update_display_blank_state(76)
        blank.assert_not_called()
        app._update_display_blank_state(77)
        blank.assert_called_once()
        assert app._display_blanked
        messages = [c.args[0] for c in log.call_args_list]
        assert messages.count('display.query_unavailable') == 1
        assert messages.count('display.query_recovered') == 1


def test_failed_wake_consumes_tap_and_allows_retry():
    app = HomelabConsole(touch_enabled=False)
    app._display_blanked = True
    with patch('homelab_console.app.query_console_state', return_value=ConsoleState.BLANKED), patch('homelab_console.app.wake_screen', side_effect=[OSError(5, 'private'), None]) as wake, patch('homelab_console.app.operational_event') as log, patch.object(app, 'call_from_thread') as resume:
        app._wake_display_from_thread()
        assert app._display_blanked and app._discard_next_tap
        app._receive_touch_from_thread(None)
        resume.assert_not_called()
        app._wake_display_from_thread()
        assert not app._display_blanked and app._discard_next_tap
        app._receive_touch_from_thread(None)
        assert wake.call_count == 2
        resume.assert_called_once()
        assert any('display.wake_failed' in c.args[0] for c in log.call_args_list)


def test_inactive_vt_never_wakes_on_touch():
    app = HomelabConsole(touch_enabled=False)
    app._display_blanked = True
    with patch('homelab_console.app.query_console_state', return_value=ConsoleState.INACTIVE), patch('homelab_console.app.wake_screen') as wake, patch.object(app, 'call_from_thread') as resume:
        app._wake_display_from_thread()
        app._receive_touch_from_thread(None)
        wake.assert_not_called()
        resume.assert_not_called()


def test_polling_pause_and_resume():
    app = HomelabConsole(touch_enabled=False)
    app._display_blanked = True
    app._last_scheduled_refresh = 0
    with patch('homelab_console.app.monotonic', return_value=100), patch.object(app, '_refresh_active_capabilities') as refresh:
        app._refresh_scheduler_tick()
        refresh.assert_not_called()
        app._display_blanked = False
        app._resume_refresh_after_wake()
        app._refresh_scheduler_tick()
        refresh.assert_called_once()


def test_r04_nonblocking_dispatch():
    """The actual app dispatchers remain responsive while blank I/O is stalled."""
    from homelab_console.display_worker import DisplayWorker
    from time import monotonic as clock

    app = HomelabConsole(touch_enabled=False)
    app._last_touch_activity = clock() - 90
    app._last_scheduled_refresh = clock()
    entered, release, drained = Event(), Event(), Event()
    calls, posts = [], []
    caller = get_ident()

    class Loop:
        def call_soon_threadsafe(self, callback, **kwargs):
            posts.append(callback)

    def blank(**kwargs):
        assert get_ident() != caller
        calls.append("blank-start")
        entered.set()
        assert release.wait(5)
        calls.append("blank-end")

    def input_and_ui():
        app._refresh_scheduler_tick()
        app._wake_display_from_thread()
        app._receive_touch_from_thread(None)
        # A second gesture begun before wake completes must also be discarded.
        app._wake_display_from_thread()
        app._receive_touch_from_thread(None)
        assert worker.submit_input(drained.set)

    worker = DisplayWorker()
    app._display_worker = worker
    app._display_loop = Loop()
    try:
        with patch('homelab_console.app.query_console_state', return_value=ConsoleState.ACTIVE), patch('homelab_console.app.force_screen_blank', side_effect=blank), patch('homelab_console.app.wake_screen', side_effect=lambda **kw: calls.append('wake')), patch('homelab_console.app.operational_event'), patch.object(app, '_refresh_active_capabilities') as refresh, patch.object(app, '_show_touch_diagnostic') as hit, patch.object(app, '_resume_refresh_after_wake') as resume:
            app._screen_blank_tick()
            assert entered.wait(5)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(input_and_ui)
                try:
                    future.result(timeout=2)
                    assert calls == ['blank-start']
                finally:
                    release.set()
            assert drained.wait(5)
            assert calls == ['blank-start', 'blank-end', 'wake']
            assert not app._display_blanked
            assert not app._discard_next_tap
            assert len(posts) == 1
            posts.pop(0)()
            resume.assert_called_once()
            hit.assert_not_called()
            refresh.assert_not_called()
            # A new gesture after completion is allowed to reach hit-testing.
            drained.clear()
            app._wake_display_from_thread()
            app._receive_touch_from_thread(None)
            assert worker.submit_input(drained.set)
            assert drained.wait(5)
            assert len(posts) == 1
            posts.pop(0)()
            hit.assert_called_once_with(None)
    finally:
        release.set()
        app._display_closing = True
        worker.request_stop()
        assert worker.join(5)
