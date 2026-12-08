from __future__ import annotations

import json
import pickle

import pytest

from ansible._internal._datatag._tags import Origin
from ansible.utils.jsonrpc import JsonRpcServer


def test_response_type_cleansing() -> None:
    """Avoid unpickling errors in module contexts by ensuring that non-scalar JsonRpc responses are not pickled with tags."""

    class RPCTest:
        def returns_list_with_tagged_str(self) -> list:
            return [Origin(description="blar").tag("taggedstr")]

    s = JsonRpcServer()
    s.register(RPCTest())
    req = dict(method="returns_list_with_tagged_str", id=1, params=(tuple(), {}))
    jsonrpc_res = s.handle_request(json.dumps(req))

    deserialized_res = json.loads(jsonrpc_res)

    pickled_res = deserialized_res.get("result")

    assert pickled_res is not None

    res = pickle.loads(pickled_res.encode(errors="surrogateescape"))

    assert res == ["taggedstr"]
    assert not Origin.is_tagged_on(res[0])


class RPCTarget:
    """Stands in for the connection object that the ansible-connection cli stub registers."""

    def echo(self, *args, **kwargs):
        return list(args) + list(kwargs.values())

    def unpicklable(self):
        return lambda: None


MALFORMED_REQUESTS = (
    pytest.param('{"jsonrpc": "2.0", "id": 1}', -32600, 1, id="method_missing"),
    pytest.param('{"jsonrpc": "2.0", "id": 2, "method": 5}', -32600, 2, id="method_not_a_string"),
    pytest.param('{"jsonrpc": "2.0", "id": 3, "method": "_private", "params": [[], {}]}', -32600, 3, id="private_method"),
    pytest.param('{"jsonrpc": "2.0", "id": 4, "method": "rpc.ping", "params": [[], {}]}', -32600, 4, id="rpc_namespaced_method"),
    pytest.param('{"jsonrpc": "2.0", "id": 5, "method": "echo"}', -32602, 5, id="params_missing"),
    pytest.param('{"jsonrpc": "2.0", "id": 6, "method": "echo", "params": {"a": 1}}', -32602, 6, id="params_is_a_dict"),
    pytest.param('{"jsonrpc": "2.0", "id": 7, "method": "echo", "params": ["only_args"]}', -32602, 7, id="params_not_a_pair"),
    pytest.param('[{"jsonrpc": "2.0", "id": 8, "method": "echo", "params": [[], {}]}]', -32600, None, id="json_array"),
    pytest.param('"exec_command"', -32600, None, id="json_string"),
    pytest.param('5', -32600, None, id="json_number"),
    pytest.param('null', -32600, None, id="json_null"),
    pytest.param('not even json', -32700, None, id="unparsable"),
)


@pytest.mark.parametrize(("payload", "code", "reqid"), MALFORMED_REQUESTS)
def test_malformed_request_is_answered(payload: str, code: int, reqid: object) -> None:
    """Every frame gets a JSON-RPC error back instead of raising out of the connection worker."""
    server = JsonRpcServer()
    server.register(RPCTarget())

    response = json.loads(server.handle_request(payload))

    assert response["error"]["code"] == code
    assert response["id"] == reqid


def test_invalid_request_is_answered_by_a_fresh_server() -> None:
    """invalid_request() builds its reply from self._identifier, which was set only after this branch."""
    server = JsonRpcServer()
    server.register(RPCTarget())

    response = json.loads(server.handle_request('{"jsonrpc": "2.0", "id": 42, "method": "_private", "params": [[], {}]}'))

    assert response["id"] == 42
    assert response["error"]["code"] == -32600


def test_identifier_does_not_leak_between_requests() -> None:
    """A reply that fails while being built used to leave its id on the server for the next request."""
    server = JsonRpcServer()
    server.register(RPCTarget())

    first = json.loads(server.handle_request('{"jsonrpc": "2.0", "id": "aaa", "method": "unpicklable", "params": [[], {}]}'))
    second = json.loads(server.handle_request('{"jsonrpc": "2.0", "id": "bbb", "method": "rpc.ping", "params": [[], {}]}'))

    assert first["id"] == "aaa"
    assert first["error"]["code"] == -32603
    assert second["id"] == "bbb"
    assert second["error"]["code"] == -32600


def test_a_frame_without_an_id_does_not_inherit_the_previous_one() -> None:
    """The answer must be built from the frame being answered, whichever error branch returns early."""
    server = JsonRpcServer()
    server.register(RPCTarget())

    server.handle_request('{"jsonrpc": "2.0", "id": "aaa", "method": "echo"}')
    response = json.loads(server.handle_request('not even json'))

    assert response["error"]["code"] == -32700
    assert response["id"] is None

    server.handle_request('{"jsonrpc": "2.0", "id": "bbb", "method": "echo"}')
    response = json.loads(server.handle_request('[1, 2]'))

    assert response["error"]["code"] == -32600
    assert response["id"] is None


def test_valid_request_follows_a_malformed_one() -> None:
    server = JsonRpcServer()
    server.register(RPCTarget())

    server.handle_request('{"jsonrpc": "2.0", "id": 1, "method": "_private", "params": [[], {}]}')
    response = json.loads(server.handle_request('{"jsonrpc": "2.0", "id": 2, "method": "echo", "params": [["ok"], {}]}'))

    assert response["id"] == 2
    assert response["result_type"] == "pickle"
    assert pickle.loads(response["result"].encode(errors="surrogateescape")) == ["ok"]
