from __future__ import annotations

import os
import socket

from unittest import mock

import pytest

from ansible.cli.scripts import ansible_connection_cli_stub as stub


def _start_process(tmp_path):
    """ Create a ConnectionProcess with a listening socket and a connection that is already done
    """
    socket_path = os.path.join(str(tmp_path), 'pc.sock')

    connection = mock.Mock()
    connection.get_option.return_value = False
    connection._conn_closed = True

    process = stub.ConnectionProcess(mock.Mock(), mock.Mock(), socket_path, str(tmp_path))
    process.connection = connection
    process.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    process.sock.bind(socket_path)
    process.sock.listen(1)

    return process, socket_path


def test_client_connecting_during_drain_is_refused(tmp_path, monkeypatch):
    """ A client that connects while the process waits before shutting down is refused, not reset
    """
    process, socket_path = _start_process(tmp_path)
    listener = process.sock
    observed = {}

    def sleep(seconds):
        observed['socket_path_exists'] = os.path.exists(socket_path)
        observed['listener_closed'] = listener.fileno() == -1
        observed['connection_closed'] = process.connection.close.called

        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(socket_path)
        except OSError as ex:
            observed['connect_error'] = ex
        else:
            observed['connect_error'] = None
        finally:
            client.close()

    monkeypatch.setattr(stub, 'time', mock.Mock(sleep=sleep))

    process.run()

    assert observed['socket_path_exists'] is False
    assert observed['listener_closed'] is True
    # the exception message of an already accepted connection still gets time to be received
    assert observed['connection_closed'] is False
    assert isinstance(observed['connect_error'], (FileNotFoundError, ConnectionRefusedError))
    assert not os.path.exists(socket_path)
    process.connection.close.assert_called_once()


def test_shutdown_removes_socket_path_before_closing_connection(tmp_path):
    """ The socket path is removed before the connection is closed, which can block
    """
    process, socket_path = _start_process(tmp_path)
    observed = {}

    def close_connection():
        observed['socket_path_exists'] = os.path.exists(socket_path)

    process.connection.close.side_effect = close_connection

    process.shutdown()

    assert observed['socket_path_exists'] is False
    assert not os.path.exists(socket_path)
    process.connection.close.assert_called_once()
