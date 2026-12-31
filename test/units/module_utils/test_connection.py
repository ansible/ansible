# -*- coding: utf-8 -*-
# Copyright: (c) 2021, Matt Martz <matt@sivel.net>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import json
from types import SimpleNamespace

from ansible.module_utils import connection

import pytest


def test_set_options_credential_exposure():
    def send(data):
        return '{'

    c = connection.Connection(connection.__file__)
    c.send = send
    with pytest.raises(connection.ConnectionError) as excinfo:
        c._exec_jsonrpc('set_options', become_pass='password')

    assert 'password' not in str(excinfo.value)


@pytest.mark.parametrize(
    ('error_payload', 'expected_code', 'expected_message'),
    [
        (
            {'code': connection.CONNECTION_FAILURE_CODE, 'message': 'Connection failure', 'data': 'same'},
            connection.CONNECTION_FAILURE_CODE,
            'same',
        ),
        (
            {'code': connection.CONNECTION_FAILURE_CODE, 'message': 'Connection failure'},
            connection.CONNECTION_FAILURE_CODE,
            'Connection failure',
        ),
        (
            {'code': -32603, 'message': 'Internal error', 'data': 'same'},
            -32603,
            'same',
        ),
    ],
)
def test_rpc_error_code_propagation(error_payload, expected_code, expected_message):
    c = connection.Connection(connection.__file__)
    c.send = lambda data: json.dumps({'jsonrpc': '2.0', 'id': json.loads(data)['id'], 'error': error_payload})

    with pytest.raises(connection.ConnectionError) as excinfo:
        c.probe()

    assert excinfo.value.code == expected_code
    assert str(excinfo.value) == expected_message


def test_exec_command_preserves_connection_failure_code(monkeypatch):
    def fake_send(self, data):
        req = json.loads(data)
        return json.dumps({
            'jsonrpc': '2.0',
            'id': req['id'],
            'error': {'code': connection.CONNECTION_FAILURE_CODE, 'message': 'Connection failure', 'data': 'unreachable'},
        })

    monkeypatch.setattr(connection.Connection, 'send', fake_send)
    module = SimpleNamespace(_socket_path=connection.__file__)

    rc, out, err = connection.exec_command(module, 'show version')

    assert rc == connection.CONNECTION_FAILURE_CODE
    assert out == ''
    assert err == 'unreachable'
