from __future__ import annotations

import collections.abc as c
import signal
import threading
import time

import pytest

from ansible._internal import _rpc_host


@pytest.fixture(autouse=True)
def isolated_server_state(monkeypatch: pytest.MonkeyPatch) -> c.Iterator[threading.Event]:
    """Give each test a private ready event and a generous start timeout; yield an event used to release fake server threads at test exit."""
    monkeypatch.setattr(_rpc_host, '_server_ready', threading.Event())
    monkeypatch.setattr(_rpc_host, '_SERVER_START_TIMEOUT', 30.0)

    release = threading.Event()

    yield release

    release.set()


def _start(target: c.Callable[[], None]) -> None:
    _rpc_host.LocalNotAProcess(target=target, args=()).start()


def test_start_surfaces_server_thread_exception_immediately() -> None:
    """An exception from the server thread is raised right away (chained) instead of stalling until the start timeout."""

    def target() -> None:
        raise PermissionError(13, "simulated socket permission failure")

    start = time.monotonic()

    with pytest.raises(RuntimeError, match="failed to start") as exc_info:
        _start(target)

    assert time.monotonic() - start < 10  # the (patched) start timeout is 30 seconds
    assert isinstance(exc_info.value.__cause__, PermissionError)
    assert not _rpc_host._server_ready.is_set()  # a failed start must not leave the shared ready event signaled


def test_start_server_exit_before_ready() -> None:
    """A server thread that returns without ever reporting ready is a failed start."""
    with pytest.raises(RuntimeError, match="exited before it started") as exc_info:
        _start(lambda: None)

    assert exc_info.value.__cause__ is None
    assert not _rpc_host._server_ready.is_set()


def test_start_slow_but_healthy_server(isolated_server_state: threading.Event) -> None:
    """A server which takes a while to report ready still starts successfully."""

    def target() -> None:
        time.sleep(0.3)
        _rpc_host._server_ready.set()
        isolated_server_state.wait(30)  # like serve_forever, keep running after reporting ready

    _start(target)

    assert _rpc_host._server_ready.is_set()


def test_start_hung_server_times_out(monkeypatch: pytest.MonkeyPatch, isolated_server_state: threading.Event) -> None:
    """A server thread that neither reports ready nor exits is bounded by the start timeout."""
    monkeypatch.setattr(_rpc_host, '_SERVER_START_TIMEOUT', 0.2)

    def target() -> None:
        isolated_server_state.wait(30)

    with pytest.raises(TimeoutError, match="did not start"):
        _start(target)


def test_server_exit_after_start_attempt_does_not_signal_ready(monkeypatch: pytest.MonkeyPatch, isolated_server_state: threading.Event) -> None:
    """A server thread finishing after `start` is over must not signal the shared ready event for a later start."""
    monkeypatch.setattr(_rpc_host, '_SERVER_START_TIMEOUT', 0.2)

    process = _rpc_host.LocalNotAProcess(target=lambda: isolated_server_state.wait(30), args=())

    with pytest.raises(TimeoutError):
        process.start()

    isolated_server_state.set()  # let the abandoned server thread finish
    process._tpe.shutdown(wait=True)

    assert not _rpc_host._server_ready.is_set()


def test_start_restores_signal_after_failure() -> None:
    """The temporary `signal.signal` override is always removed, including when the server fails to start."""
    original_signal = signal.signal

    def target() -> None:
        raise OSError("simulated failure")

    with pytest.raises(RuntimeError):
        _start(target)

    assert signal.signal is original_signal
