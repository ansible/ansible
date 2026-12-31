# (c) 2017, Peter Sprygada <psprygad@redhat.com>
# (c) 2017 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import annotations

import json
import pickle
import traceback

from ansible.module_utils._internal import _no_six
from ansible.module_utils.common.text.converters import to_text
from ansible.module_utils.connection import ConnectionError
from ansible.utils.display import Display
from ansible.utils.vars import transform_to_native_types

display = Display()


class JsonRpcServer(object):

    _objects = set()  # type: set[object]

    # requests are answered from the server, so the id must never be the reason an answer cannot be built
    _identifier = None

    def handle_request(self, request):
        try:
            request = json.loads(to_text(request, errors='surrogate_then_replace'))
        except ValueError as exc:
            return json.dumps(self.parse_error(to_text(exc)))

        if not isinstance(request, dict):
            return json.dumps(self.invalid_request('request is not a JSON object'))

        self._identifier = request.get('id')

        try:
            method = request.get('method')

            if not isinstance(method, str) or method.startswith(('rpc.', '_')):
                return json.dumps(self.invalid_request())

            params = request.get('params')
            if not isinstance(params, (list, tuple)) or len(params) != 2:
                return json.dumps(self.invalid_params('params must be a 2 element sequence of [args, kwargs]'))

            args, kwargs = params

            rpc_method = None
            for obj in self._objects:
                rpc_method = getattr(obj, method, None)
                if rpc_method:
                    break

            if not rpc_method:
                error = self.method_not_found()
                response = json.dumps(error)
            else:
                try:
                    result = rpc_method(*args, **kwargs)
                except ConnectionError as exc:
                    display.vvv(traceback.format_exc())
                    try:
                        error = self.error(code=exc.code, message=to_text(exc))
                    except AttributeError:
                        error = self.internal_error(data=to_text(exc))
                    response = json.dumps(error)
                except Exception as exc:
                    display.vvv(traceback.format_exc())
                    error = self.internal_error(data=to_text(exc, errors='surrogate_then_replace'))
                    response = json.dumps(error)
                else:
                    try:
                        if isinstance(result, dict) and 'jsonrpc' in result:
                            response = result
                        else:
                            # response() pickles the result, which can fail for unpicklable returns
                            response = self.response(result)
                        response = json.dumps(response)
                    except Exception as exc:
                        display.vvv(traceback.format_exc())
                        error = self.internal_error(data=to_text(exc, errors='surrogate_then_replace'))
                        response = json.dumps(error)
        finally:
            self._identifier = None

        return response

    def register(self, obj):
        self._objects.add(obj)

    def header(self):
        return {'jsonrpc': '2.0', 'id': self._identifier}

    def response(self, result=None):
        response = self.header()
        if isinstance(result, bytes):
            result = to_text(result)
        if not isinstance(result, str):
            response["result_type"] = "pickle"
            # typically consumed in a module context; transform custom types (e.g. tagged/vaulted values) to native to prevent unpickling failures
            result = to_text(pickle.dumps(transform_to_native_types(result, redact=False)))
        response['result'] = result
        return response

    def error(self, code, message, data=None):
        response = self.header()
        error = {'code': code, 'message': message}
        if data:
            error['data'] = data
        response['error'] = error
        return response

    # json-rpc standard errors (-32768 .. -32000)
    def parse_error(self, data=None):
        return self.error(-32700, 'Parse error', data)

    def method_not_found(self, data=None):
        return self.error(-32601, 'Method not found', data)

    def invalid_request(self, data=None):
        return self.error(-32600, 'Invalid request', data)

    def invalid_params(self, data=None):
        return self.error(-32602, 'Invalid params', data)

    def internal_error(self, data=None):
        return self.error(-32603, 'Internal error', data)


def __getattr__(importable_name):
    return _no_six.deprecate(importable_name, __name__, "binary_type", "text_type")
