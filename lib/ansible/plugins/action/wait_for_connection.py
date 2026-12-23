# (c) 2017, Dag Wieers <dag@wieers.com>
#
# This file is part of Ansible
#
# Ansible is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Ansible is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Ansible.  If not, see <http://www.gnu.org/licenses/>.

# CI-required python3 boilerplate
from __future__ import annotations

import math
import time

from ansible.errors import AnsibleActionFail, AnsibleError
from ansible.module_utils.common.text.converters import to_text
from ansible.plugins.action import ActionBase
from ansible.utils.display import Display

display = Display()


class TimedOutException(Exception):
    pass


class ActionModule(ActionBase):
    TRANSFERS_FILES = False
    _VALID_ARGS = frozenset(('connect_timeout', 'delay', 'sleep', 'timeout'))

    DEFAULT_CONNECT_TIMEOUT = 5
    DEFAULT_DELAY = 0
    DEFAULT_SLEEP = 1
    DEFAULT_TIMEOUT = 600

    def do_until_success_or_timeout(self, what, timeout, connect_timeout, what_desc, sleep=1):
        max_end_time = None if timeout == 0 else time.monotonic() + timeout
        error = None
        while True:
            if max_end_time is None:
                time_left = None
            else:
                time_left = max_end_time - time.monotonic()
                if time_left <= 0:
                    break

            # Connection plugin timeouts are whole seconds, so give the attempt
            # the time left rounded up. It can then finish up to one second
            # past the deadline. A value of 0 means unlimited, matching SSH.
            if time_left is None:
                attempt_timeout = connect_timeout
            elif connect_timeout == 0:
                attempt_timeout = math.ceil(time_left)
            else:
                attempt_timeout = min(connect_timeout, math.ceil(time_left))

            try:
                what(attempt_timeout)
                if what_desc:
                    display.debug("wait_for_connection: %s success" % what_desc)
                return
            except Exception as e:
                error = e  # PY3 compatibility to store exception for use outside of this block
                if max_end_time is None:
                    sleep_time = sleep
                else:
                    time_left = max_end_time - time.monotonic()
                    if time_left <= 0:
                        break
                    sleep_time = min(sleep, time_left)

                if sleep_time > 0:
                    if what_desc:
                        display.debug("wait_for_connection: %s fail (expected), retrying in %.1f seconds..." % (what_desc, sleep_time))
                    time.sleep(sleep_time)
                elif what_desc:
                    display.debug("wait_for_connection: %s fail (expected), retrying immediately..." % what_desc)

        if error is None:
            raise TimedOutException("timed out waiting for %s" % what_desc)
        raise TimedOutException("timed out waiting for %s: %s" % (what_desc, error))

    def run(self, tmp=None, task_vars=None):
        if task_vars is None:
            task_vars = dict()

        connect_timeout = int(self._task.args.get('connect_timeout', self.DEFAULT_CONNECT_TIMEOUT))
        delay = int(self._task.args.get('delay', self.DEFAULT_DELAY))
        sleep = int(self._task.args.get('sleep', self.DEFAULT_SLEEP))
        timeout = int(self._task.args.get('timeout', self.DEFAULT_TIMEOUT))

        for name, val in (('connect_timeout', connect_timeout), ('timeout', timeout)):
            if val < 0:
                raise AnsibleActionFail(f"'{name}' must be a non-negative integer, got {val}")

        if self._task.check_mode:
            display.vvv("wait_for_connection: not executing in check_mode")
            return dict(skipped=True,  # deprecated: description='returning skipped from actions/modules' core_version='2.25'
                        changed=False,
                        msg='`wait_for_connection` did not execute due to check mode')

        result = super(ActionModule, self).run(tmp, task_vars)
        del tmp  # tmp no longer has any effect

        timeout_option = next(
            (opt for opt in ('connection_timeout', 'timeout') if self._connection.has_option(opt)),
            None,
        )
        saved_options = {}

        def set_connection_option(option, value):
            try:
                original = self._connection.get_option(option) if option not in saved_options else None
                self._connection.set_option(option, value)
            except AnsibleError as e:
                display.debug("wait_for_connection: failed to set connection option '%s': %s" % (option, to_text(e)))
            else:
                saved_options.setdefault(option, original)

        def ping_module_test(attempt_timeout):
            """ Test ping module, if available """
            display.vvv("wait_for_connection: attempting ping module test")
            # re-run interpreter discovery if we ran it in the first iteration
            if self._discovered_interpreter_key:
                task_vars['ansible_facts'].pop(self._discovered_interpreter_key, None)

            if timeout_option:
                set_connection_option(timeout_option, attempt_timeout)

            # call connection reset between runs if it's there
            try:
                self._connection.reset()
            except AttributeError:
                pass

            ping_result = self._execute_module(module_name='ansible.legacy.ping', module_args=dict(), task_vars=task_vars)

            # Test module output
            if ping_result['ping'] != 'pong':
                raise Exception('ping test failed')

        start = time.monotonic()

        if delay:
            time.sleep(delay)

        try:
            # If the connection has a transport_test method, use it first
            if hasattr(self._connection, 'transport_test'):
                self.do_until_success_or_timeout(self._connection.transport_test, timeout, connect_timeout, what_desc="connection port up", sleep=sleep)

            # The outer loop owns retries, so do not let the connection plugin retry inside one attempt.
            if self._connection.has_option('reconnection_retries'):
                set_connection_option('reconnection_retries', 0)

            # Use the ping module test to determine end-to-end connectivity
            self.do_until_success_or_timeout(ping_module_test, timeout, connect_timeout, what_desc="ping module test", sleep=sleep)

        except TimedOutException as e:
            result['failed'] = True
            result['msg'] = to_text(e)
        finally:
            for option, value in reversed(saved_options.items()):
                set_connection_option(option, value)

        elapsed = time.monotonic() - start
        result['elapsed'] = int(elapsed)

        # remove a temporary path we created
        self._remove_tmp_path(self._connection._shell.tmpdir)

        return result
