from __future__ import annotations

import json
import pickle

import pytest

from ansible._internal._datatag._tags import Origin
from ansible.errors import AnsibleAuthenticationFailure, AnsibleConnectionFailure, AnsibleError
from ansible.module_utils.connection import CONNECTION_FAILURE_CODE, Connection, ConnectionError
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


@pytest.mark.parametrize(
    ("exc", "expected_error"),
    [
        (
            AnsibleConnectionFailure("same"),
            {"code": CONNECTION_FAILURE_CODE, "message": "Connection failure", "data": "same"},
        ),
        (
            AnsibleAuthenticationFailure("bad credentials"),
            {
                "code": CONNECTION_FAILURE_CODE,
                "message": "Connection failure",
                "data": "Failed to authenticate: bad credentials",
            },
        ),
        (
            AnsibleConnectionFailure("bad\udc80host"),
            {"code": CONNECTION_FAILURE_CODE, "message": "Connection failure", "data": "bad\udc80host"},
        ),
        (
            ValueError("same"),
            {"code": -32603, "message": "Internal error", "data": "same"},
        ),
        (
            AnsibleError("same"),
            {"code": -32603, "message": "Internal error", "data": "same"},
        ),
        (
            ConnectionError("not found", code=404),
            {"code": 404, "message": "not found"},
        ),
        (
            ConnectionError("no code"),
            {"code": -32603, "message": "Internal error", "data": "no code"},
        ),
    ],
)
def test_handle_request_error_mapping(exc: Exception, expected_error: dict) -> None:
    class Probe:
        def fail(self) -> None:
            raise exc

    s = JsonRpcServer()
    s._objects = set()
    s.register(Probe())
    req = {"jsonrpc": "2.0", "id": 1, "method": "fail", "params": ([], {})}
    response = json.loads(s.handle_request(json.dumps(req)))

    assert response["error"] == expected_error


def test_connection_failure_distinguished_across_rpc_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Probe:
        def connect_test(self) -> None:
            raise AnsibleConnectionFailure("same")

        def other_test(self) -> None:
            raise ValueError("same")

    s = JsonRpcServer()
    s._objects = set()
    s.register(Probe())

    client = Connection(__file__)
    monkeypatch.setattr(client, "send", s.handle_request)

    with pytest.raises(ConnectionError) as connect_excinfo:
        client.connect_test()

    with pytest.raises(ConnectionError) as other_excinfo:
        client.other_test()

    connect_exc = connect_excinfo.value
    other_exc = other_excinfo.value

    assert isinstance(connect_exc, ConnectionError)
    assert isinstance(other_exc, ConnectionError)
    assert str(connect_exc) == "same"
    assert str(other_exc) == "same"
    assert connect_exc.code == CONNECTION_FAILURE_CODE
    assert -32099 <= CONNECTION_FAILURE_CODE <= -32000
    assert other_exc.code == -32603
    assert connect_exc.code != other_exc.code
