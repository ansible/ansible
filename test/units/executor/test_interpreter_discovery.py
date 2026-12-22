from __future__ import annotations

from types import SimpleNamespace

import pytest

from ansible.executor import interpreter_discovery

INVENTORY_HOST = 'inventory-host'
DELEGATED_HOST = 'delegated-host'
INTERPRETER = '/usr/bin/python3.42'


class FakeAction:
    def __init__(self, stdout: str, delegate_to: str | None = None) -> None:
        self._task = SimpleNamespace(delegate_to=delegate_to)
        self._stdout = stdout

    def _low_level_execute_command(self, cmd: str, sudoable: bool = False) -> dict[str, str]:
        return {'stdout': self._stdout, 'stderr': ''}


@pytest.fixture
def display(mocker):
    return mocker.patch.object(interpreter_discovery, 'display')


@pytest.fixture
def execute(mocker):
    mocker.patch.object(interpreter_discovery.C.config, 'get_config_value', return_value=[INTERPRETER])


def discover(action: FakeAction, mode: str = 'auto') -> str:
    return interpreter_discovery.discover_interpreter(action, 'python', mode, {'inventory_hostname': INVENTORY_HOST})


def test_delegated_discovery_names_delegated_host(display, execute) -> None:
    action = FakeAction(f'FOUND\n{INTERPRETER}\nENDFOUND\n', delegate_to=DELEGATED_HOST)

    assert discover(action) == INTERPRETER

    display.vvv.assert_called_once_with(msg='Attempting python interpreter discovery.', host=DELEGATED_HOST)
    warning = display.warning.call_args.kwargs['msg']
    assert warning.startswith(f"Host '{DELEGATED_HOST}' is using the discovered Python interpreter at '{INTERPRETER}'")
    assert INVENTORY_HOST not in warning


def test_discovery_names_inventory_host_without_delegation(display, execute) -> None:
    action = FakeAction(f'FOUND\n{INTERPRETER}\nENDFOUND\n')

    assert discover(action) == INTERPRETER

    display.vvv.assert_called_once_with(msg='Attempting python interpreter discovery.', host=INVENTORY_HOST)
    warning = display.warning.call_args.kwargs['msg']
    assert warning.startswith(f"Host '{INVENTORY_HOST}' is using the discovered Python interpreter at '{INTERPRETER}'")
    assert DELEGATED_HOST not in warning


def test_delegated_missing_interpreter_warning_names_delegated_host(display, execute) -> None:
    action = FakeAction('FOUND\nENDFOUND\n', delegate_to=DELEGATED_HOST)

    assert discover(action) == interpreter_discovery._FALLBACK_INTERPRETER

    warning = display.warning.call_args.kwargs['msg']
    assert warning.startswith(f'No python interpreters found for host {DELEGATED_HOST!r}')
    assert INVENTORY_HOST not in warning
