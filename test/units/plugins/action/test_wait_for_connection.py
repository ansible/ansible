# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Tests for the wait_for_connection action plugin."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from ansible.errors import AnsibleActionFail, AnsibleError
from ansible.playbook.task import Task
from ansible.plugins.action.wait_for_connection import ActionModule, TimedOutException


class FakeClock:
    """A monotonic clock that advances only when the plugin sleeps."""

    def __init__(self):
        self.now = 0.0
        self.sleep_calls = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleep_calls.append(seconds)
        self.now += seconds


class DriftingClock(FakeClock):
    """A clock that advances a little on every reading, like a real one."""

    def monotonic(self):
        self.now += 0.001
        return self.now


@pytest.fixture
def action_plugin():
    """Return the action plugin without running its constructor."""
    return ActionModule.__new__(ActionModule)


@pytest.mark.parametrize(
    'timeout, connect_timeout, expected',
    [
        (1, 1, [1]),
        (3, 1, [1, 1]),
        (7, 4, [4, 2]),
    ],
)
def test_attempts_use_whole_seconds(action_plugin, monkeypatch, timeout, connect_timeout, expected):
    """Each attempt is capped by connect_timeout and by the whole seconds left."""
    clock = DriftingClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    attempts = []

    def what(attempt_timeout):
        attempts.append(attempt_timeout)
        clock.now += attempt_timeout + 0.01  # a connection attempt overshoots slightly
        raise RuntimeError('not reachable')

    with pytest.raises(TimedOutException, match='not reachable'):
        action_plugin.do_until_success_or_timeout(
            what, timeout=timeout, connect_timeout=connect_timeout, what_desc='test', sleep=1,
        )

    assert attempts == expected
    # A failed wait reaches the deadline and never runs a whole second past it.
    assert timeout <= clock.now < timeout + 1


def test_attempt_uses_the_whole_time_left(action_plugin, monkeypatch):
    """A host that answers late in the window is not cut off a second early."""
    clock = DriftingClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    attempts = []

    def what(attempt_timeout):
        attempts.append(attempt_timeout)
        clock.now += attempt_timeout

        if attempt_timeout < 2.4:
            # Too short to reach a host that answers at 2.4 seconds.
            raise RuntimeError('not reachable yet')

    action_plugin.do_until_success_or_timeout(
        what, timeout=3, connect_timeout=5, what_desc='test', sleep=1,
    )

    assert attempts == [3]


def test_sleep_is_capped_to_remaining_time(action_plugin, monkeypatch):
    """The sleep between attempts does not run past the overall deadline."""
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    attempts = []

    def what(attempt_timeout):
        attempts.append(attempt_timeout)
        clock.now += attempt_timeout
        raise RuntimeError('not reachable')

    with pytest.raises(TimedOutException):
        action_plugin.do_until_success_or_timeout(
            what, timeout=3, connect_timeout=1, what_desc='test', sleep=10,
        )

    assert attempts == [1]
    assert clock.now == 3


@pytest.mark.parametrize(
    'connect_timeout, expected',
    [
        (5, [5, 5, 5]),
        (0, [0, 0, 0]),
    ],
)
def test_zero_timeout_waits_indefinitely(action_plugin, monkeypatch, connect_timeout, expected):
    """A timeout of 0 means unlimited, matching SSH timeout conventions."""
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    attempts = []

    def what(attempt_timeout):
        attempts.append(attempt_timeout)
        clock.now += attempt_timeout or 1
        if len(attempts) < 3:
            raise RuntimeError('not reachable yet')

    action_plugin.do_until_success_or_timeout(
        what, timeout=0, connect_timeout=connect_timeout, what_desc='test', sleep=1,
    )

    assert attempts == expected
    assert clock.sleep_calls == [1, 1]


def test_zero_connect_timeout_still_honors_overall_timeout(action_plugin, monkeypatch):
    """connect_timeout=0 removes the per-attempt cap, while timeout still bounds the wait."""
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    attempts = []

    def what(attempt_timeout):
        attempts.append(attempt_timeout)
        clock.now += attempt_timeout
        raise RuntimeError('not reachable')

    with pytest.raises(TimedOutException, match='not reachable'):
        action_plugin.do_until_success_or_timeout(
            what, timeout=3, connect_timeout=0, what_desc='test', sleep=1,
        )

    assert attempts == [3]
    assert clock.now == 3


@pytest.mark.parametrize('sleep', [0, -1])
def test_non_positive_sleep_skips_sleeping(action_plugin, monkeypatch, sleep):
    """Zero or negative sleep retries without calling time.sleep."""
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    attempts = []

    def what(attempt_timeout):
        attempts.append(attempt_timeout)
        if len(attempts) < 3:
            raise RuntimeError('not reachable yet')

    action_plugin.do_until_success_or_timeout(
        what, timeout=5, connect_timeout=1, what_desc='test', sleep=sleep,
    )

    assert attempts == [1, 1, 1]
    assert clock.sleep_calls == []


class FakeConnection:
    """A connection plugin that records option changes."""

    def __init__(self, options=None, fail_on_set=False):
        self.options = {'timeout': 10, 'reconnection_retries': 3} if options is None else dict(options)
        self.fail_on_set = fail_on_set
        self.set_calls = []
        self._shell = SimpleNamespace(tmpdir='/tmp')

    def has_option(self, option):
        return option in self.options

    def get_option(self, option):
        return self.options[option]

    def set_option(self, option, value):
        self.set_calls.append((option, value))
        if self.fail_on_set:
            raise AnsibleError(f"cannot set {option}")
        self.options[option] = value

    def reset(self):
        pass


def _make_action(mocker, connection, args=None):
    task = mocker.MagicMock(Task)
    task.action = 'wait_for_connection'
    task.args = {} if args is None else args
    task.async_val = False
    task.check_mode = False
    action = ActionModule(task, connection, mocker.MagicMock(), None, None)
    mocker.patch.object(action, '_execute_module', return_value={'ping': 'pong'})
    mocker.patch.object(action, '_remove_tmp_path', return_value=None)
    return action


@pytest.mark.parametrize('args, match', [({'timeout': -1}, 'timeout'), ({'connect_timeout': -5}, 'connect_timeout')])
def test_run_rejects_negative_timeouts(mocker, args, match):
    """Negative timeout or connect_timeout raises AnsibleActionFail."""
    connection = FakeConnection()
    action_plugin = _make_action(mocker, connection, args=args)

    with pytest.raises(AnsibleActionFail, match=match):
        action_plugin.run(task_vars={})

    assert connection.set_calls == []


def test_run_sets_and_restores_connection_options(mocker, monkeypatch):
    """Set per-attempt options once, restore originals, and compute elapsed monotonically."""
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    task = mocker.MagicMock(Task)
    task.action = 'wait_for_connection'
    task.args = {'sleep': 0}
    task.async_val = False
    task.check_mode = False

    connection = FakeConnection()
    action_plugin = ActionModule(task, connection, mocker.MagicMock(), None, None)

    calls = 0

    def fake_execute_module(*args, **kwargs):
        nonlocal calls
        calls += 1
        clock.now += 1.4
        if calls == 1:
            raise RuntimeError('not yet')
        return {'ping': 'pong'}

    mocker.patch.object(action_plugin, '_execute_module', side_effect=fake_execute_module)
    mocker.patch.object(action_plugin, '_remove_tmp_path', return_value=None)

    result = action_plugin.run(task_vars={})

    assert 'failed' not in result
    assert result['elapsed'] == 2
    assert clock.sleep_calls == []
    assert connection.set_calls == [
        ('reconnection_retries', 0),
        ('timeout', 5),
        ('timeout', 5),
        ('timeout', 10),
        ('reconnection_retries', 3),
    ]


@pytest.mark.parametrize(
    'initial_options, expected_calls',
    [
        ({'connection_timeout': None}, [('connection_timeout', 5), ('connection_timeout', None)]),
        ({'connection_timeout': 30}, [('connection_timeout', 5), ('connection_timeout', 30)]),
    ],
)
def test_run_supports_connection_timeout_option(mocker, initial_options, expected_calls):
    """Plugins exposing connection_timeout (e.g. WinRM, PSRP) are set and restored."""
    connection = FakeConnection(options=initial_options)
    result = _make_action(mocker, connection).run(task_vars={})

    assert 'failed' not in result
    assert connection.set_calls == expected_calls
    assert connection.options == initial_options


def test_run_handles_ansible_error_from_set_option(mocker):
    """An AnsibleError from set_option is caught without breaking the wait."""
    connection = FakeConnection(fail_on_set=True)
    result = _make_action(mocker, connection).run(task_vars={})

    assert 'failed' not in result
    assert connection.set_calls == [('reconnection_retries', 0), ('timeout', 5)]


def test_run_restores_connection_options_after_timeout(mocker, monkeypatch):
    """The finally block restores the options even when the wait fails."""
    clock = FakeClock()
    monkeypatch.setattr(time, 'monotonic', clock.monotonic)
    monkeypatch.setattr(time, 'sleep', clock.sleep)

    task = mocker.MagicMock(Task)
    task.action = 'wait_for_connection'
    task.args = {'timeout': 1, 'connect_timeout': 1, 'sleep': 1}
    task.async_val = False
    task.check_mode = False

    connection = FakeConnection()
    action_plugin = ActionModule(task, connection, mocker.MagicMock(), None, None)
    mocker.patch.object(action_plugin, '_execute_module', side_effect=RuntimeError('not yet'))
    mocker.patch.object(action_plugin, '_remove_tmp_path', return_value=None)

    result = action_plugin.run(task_vars={})

    assert result['failed'] is True
    assert result['elapsed'] == 1
    assert connection.options == {'timeout': 10, 'reconnection_retries': 3}


def test_run_leaves_connections_without_timeout_options_alone(mocker):
    """Connection plugins without timeout options (e.g. local) are left untouched."""
    connection = FakeConnection(options={})
    result = _make_action(mocker, connection).run(task_vars={})

    assert 'failed' not in result
    assert connection.set_calls == []
