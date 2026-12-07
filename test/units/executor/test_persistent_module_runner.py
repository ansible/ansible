# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import json
import os
import sys
import textwrap

import pytest

from ansible.executor._persistent_module_runner import (
    PersistentModuleRunner,
    PersistentModuleRunnerError,
    env_string_to_dict,
    interpreter_matches_controller,
)


class TestEnvStringToDict:
    def test_empty(self):
        assert env_string_to_dict('') == {}
        assert env_string_to_dict(None) == {}

    def test_assignments(self):
        assert env_string_to_dict('A=1 B=2') == {'A': '1', 'B': '2'}

    def test_empty_value_is_kept(self):
        assert env_string_to_dict('A=') == {'A': ''}

    def test_value_containing_equals(self):
        assert env_string_to_dict('A=b=c') == {'A': 'b=c'}

    @pytest.mark.parametrize('bad', ['notanassignment', 'A=1 bare', '=novalue'])
    def test_anything_unparsable_returns_none(self, bad):
        """Callers must fall back rather than silently drop part of the environment."""
        assert env_string_to_dict(bad) is None


class TestInterpreterMatchesController:
    def test_own_interpreter_matches(self):
        assert interpreter_matches_controller(sys.executable) is True

    def test_missing_interpreter_does_not_match(self):
        assert interpreter_matches_controller('/nonexistent/python') is False

    def test_other_interpreter_does_not_match(self):
        assert interpreter_matches_controller('/bin/sh') is False


# A minimal stand-in for an AnsiballZ payload: reads nothing, writes a JSON
# result to stdout and exits, which is all the runner contract requires.
def _payload(body: str) -> bytes:
    return textwrap.dedent(body).encode()


ECHO_PAYLOAD = _payload('''
    import json, os, sys
    print(json.dumps({"changed": False, "pid": os.getpid(), "probe": os.environ.get("PROBE")}))
''')


@pytest.fixture
def helper_env(tmp_path, monkeypatch):
    """Isolate the helper socket and keep helpers from idling after the test."""
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('_ANSIBLE_PERSISTENT_MODULE_IDLE_TIMEOUT', '2')


@pytest.fixture
def runner(helper_env):
    r = PersistentModuleRunner(sys.executable)
    yield r
    r.close()


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='requires fork')
class TestPersistentModuleRunner:
    def test_executes_payload_and_returns_stdout(self, runner):
        rc, stdout, stderr = runner.execute(ECHO_PAYLOAD, {})

        assert rc == 0
        assert json.loads(stdout)['changed'] is False
        assert stderr == b''

    def test_each_execution_is_a_separate_process(self, runner):
        """Isolation is the reason a child is forked rather than reusing the helper."""
        first = json.loads(runner.execute(ECHO_PAYLOAD, {})[1])['pid']
        second = json.loads(runner.execute(ECHO_PAYLOAD, {})[1])['pid']

        assert first != second

    def test_environment_is_passed_through(self, runner):
        stdout = runner.execute(ECHO_PAYLOAD, {'PROBE': 'reached'})[1]

        assert json.loads(stdout)['probe'] == 'reached'

    def test_environment_does_not_leak_between_executions(self, runner):
        runner.execute(ECHO_PAYLOAD, {'PROBE': 'first'})
        stdout = runner.execute(ECHO_PAYLOAD, {})[1]

        assert json.loads(stdout)['probe'] is None

    def test_nonzero_exit_is_reported(self, runner):
        rc, _stdout, _stderr = runner.execute(_payload('import sys; sys.exit(3)'), {})

        assert rc == 3

    def test_traceback_is_captured_on_stderr(self, runner):
        rc, _out, stderr = runner.execute(_payload('raise RuntimeError("boom")'), {})

        assert rc == 1
        assert b'RuntimeError: boom' in stderr

    def test_a_crashing_payload_does_not_kill_the_helper(self, runner):
        runner.execute(_payload('import os; os.kill(os.getpid(), 9)'), {})

        rc, stdout, _stderr = runner.execute(ECHO_PAYLOAD, {})
        assert rc == 0
        assert json.loads(stdout)['changed'] is False

    def test_output_larger_than_a_pipe_buffer(self, runner):
        """Temporary files rather than pipes exist so this cannot deadlock."""
        size = 1024 * 1024
        rc, stdout, _stderr = runner.execute(
            _payload(f'print("x" * {size})'), {})

        assert rc == 0
        assert len(stdout.strip()) == size

    def test_payload_is_shipped_once_and_cached_by_digest(self, runner):
        """The second execution sends only a digest, so results must still match."""
        first = runner.execute(ECHO_PAYLOAD, {})
        second = runner.execute(ECHO_PAYLOAD, {})

        assert first[0] == second[0] == 0
        assert json.loads(first[1])['pid'] != json.loads(second[1])['pid']

    def test_distinct_payloads_are_not_confused(self, runner):
        a = runner.execute(_payload('print("AAA")'), {})[1]
        b = runner.execute(_payload('print("BBB")'), {})[1]

        assert a.strip() == b'AAA'
        assert b.strip() == b'BBB'

    def test_use_after_close_raises(self, runner):
        runner.close()

        with pytest.raises(PersistentModuleRunnerError):
            runner.execute(ECHO_PAYLOAD, {})


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='requires fork')
def test_unstartable_interpreter_raises(helper_env):
    with pytest.raises(PersistentModuleRunnerError):
        PersistentModuleRunner('/nonexistent/python')


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='requires fork')
def test_concurrent_runners_share_one_helper(helper_env):
    """Racing workers must not each leave an orphaned listener behind."""
    runners = [PersistentModuleRunner(sys.executable) for _i in range(4)]
    try:
        pids = {json.loads(r.execute(ECHO_PAYLOAD, {})[1])['pid'] for r in runners}
        # Distinct module children, but all served from the same helper.
        assert len(pids) == 4

        sockets = {r._path for r in runners}
        assert len(sockets) == 1
    finally:
        for r in runners:
            r.close()
