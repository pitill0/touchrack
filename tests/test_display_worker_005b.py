"""005B regression: mailbox liveness, coalescing, shutdown and touch safety."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from homelab_console.display_worker import DisplayWorker


def _stop(worker, release):
    release.set()
    worker.request_stop()
    assert worker.join(5)


def test_pending_tick_and_configuration_are_coalesced():
    worker = DisplayWorker()
    entered, release, finished = Event(), Event(), Event()
    calls = []

    def blocked():
        entered.set()
        assert release.wait(5)

    try:
        assert worker.submit_input(blocked)
        assert entered.wait(5)
        for _ in range(100):
            assert worker.request_tick(lambda: (calls.append("tick"), finished.set()))
            assert worker.request_configuration(lambda: calls.append("configuration"))
        assert worker.submit_input(lambda: calls.append("down"))
        assert worker.submit_input(lambda: calls.append("tap"))
        release.set()
        assert finished.wait(5)
        assert calls == ["configuration", "down", "tap", "tick"]
    finally:
        _stop(worker, release)


def test_mailbox_accepts_input_while_hardware_is_blocked():
    worker = DisplayWorker()
    entered, release, finished = Event(), Event(), Event()

    def blocked():
        entered.set()
        assert release.wait(5)

    try:
        assert worker.request_tick(blocked)
        assert entered.wait(5)
        with ThreadPoolExecutor(max_workers=1) as pool:
            request = pool.submit(worker.submit_input, finished.set)
            try:
                assert request.result(timeout=2)
                assert not finished.is_set()
            finally:
                release.set()
        assert finished.wait(5)
    finally:
        _stop(worker, release)


def test_bounded_input_queue_rejects_excess():
    worker = DisplayWorker(input_limit=2)
    entered, release, finished = Event(), Event(), Event()
    calls = []

    def blocked():
        entered.set()
        assert release.wait(5)

    try:
        assert worker.request_tick(blocked)
        assert entered.wait(5)
        assert worker.submit_input(lambda: calls.append(1))
        assert worker.submit_input(lambda: (calls.append(2), finished.set()))
        assert not worker.submit_input(lambda: calls.append(3))
        release.set()
        assert finished.wait(5)
        assert calls == [1, 2]
    finally:
        _stop(worker, release)


def test_shutdown_rejects_and_discards_queued_commands():
    worker = DisplayWorker()
    entered, release = Event(), Event()
    calls = []

    def blocked():
        entered.set()
        assert release.wait(5)

    try:
        assert worker.request_tick(blocked)
        assert entered.wait(5)
        assert worker.request_tick(lambda: calls.append("tick"))
        assert worker.request_configuration(lambda: calls.append("configure"))
        assert worker.submit_input(lambda: calls.append("tap"))
        worker.request_stop()
        assert not worker.request_tick(lambda: None)
        assert not worker.request_configuration(lambda: None)
        assert not worker.submit_input(lambda: None)
        assert not worker.join(0)
        release.set()
        assert worker.join(5)
        assert calls == []
    finally:
        _stop(worker, release)


def test_worker_recovers_after_callback_and_logging_failure():
    worker = DisplayWorker()
    release, finished = Event(), Event()

    def fail():
        raise OSError(5, "private")

    try:
        with patch("homelab_console.display_worker.event", side_effect=OSError()) as log:
            assert worker.submit_input(fail)
            assert worker.submit_input(finished.set)
            assert finished.wait(5)
            assert "display.worker_failed exception=OSError errno=5" == log.call_args.args[0]
    finally:
        _stop(worker, release)
