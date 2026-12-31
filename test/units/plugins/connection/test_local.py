#
# (c) 2020 Red Hat Inc.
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

from __future__ import annotations

from io import StringIO

import os
import signal
import time
import unittest

import pytest

from ansible.plugins.connection import local
from ansible.plugins.loader import connection_loader
from ansible.playbook.play_context import PlayContext


class TtyPromptBecome:
    """A become plugin for a command which prompts for the password on /dev/tty, as doas does."""

    _id = 'test'
    require_tty = True

    def expect_prompt(self):
        return True

    def check_success(self, output):
        return b'SUCCESS\n' in output

    def check_password_prompt(self, output):
        return output.startswith(b'Password: ')

    def get_option(self, name):
        return 'sesame'

    def strip_become_success(self, data):
        return data.replace(b'SUCCESS\n', b'')

    def strip_become_prompt(self, data):
        return data


@pytest.mark.parametrize('after_success', [
    'true',
    'head -c 1000000 /dev/zero > /dev/tty',
    '{ read -r answer < /dev/tty || true; }',  # a question nobody can answer must not hang
])
def test_become_password_prompt_on_controlling_tty(after_success):
    connection = connection_loader.get('local', PlayContext(), StringIO())
    connection.set_options(direct=dict(pipelining=False))
    connection.become = TtyPromptBecome()

    command = f'printf "\\rPassword: " > /dev/tty && read -r password < /dev/tty && echo SUCCESS && {after_success} && echo "got $password" | tr a-z A-Z'

    rc, stdout, stderr = connection.exec_command(command)

    assert (rc, stdout, stderr) == (0, b'GOT SESAME\n', b'')


def test_become_without_require_tty_stays_in_the_process_group():
    class PipePromptBecome(TtyPromptBecome):
        require_tty = False

        def check_password_prompt(self, output):
            return False

    connection = connection_loader.get('local', PlayContext(), StringIO())
    connection.set_options(direct=dict(pipelining=False))
    connection.become = PipePromptBecome()

    rc, stdout, stderr = connection.exec_command('echo SUCCESS && ps -o pgid= -p $$')

    assert rc == 0
    assert int(stdout) == os.getpgrp()


@pytest.mark.parametrize('require_tty', [True, False])
def test_pipelining_is_off_when_become_requires_a_tty(require_tty):
    class Become(TtyPromptBecome):
        pipelining = True

    connection = connection_loader.get('local', PlayContext(), StringIO())
    connection.set_options(direct=dict(pipelining=True))
    connection.become = Become()
    connection.become.require_tty = require_tty

    assert connection.is_pipelining_enabled() is not require_tty


class TestLocalConnectionClass(unittest.TestCase):

    def test_local_connection_module(self):
        play_context = PlayContext()
        play_context.prompt = (
            '[sudo via ansible, key=ouzmdnewuhucvuaabtjmweasarviygqq] password: '
        )
        in_stream = StringIO()

        self.assertIsInstance(local.Connection(play_context, in_stream), local.Connection)


def test_become_background_process_outlives_the_command():
    connection = connection_loader.get('local', PlayContext(), StringIO())
    connection.set_options(direct=dict(pipelining=False))
    connection.become = TtyPromptBecome()

    command = 'printf "Password: " > /dev/tty && read -r password < /dev/tty && echo SUCCESS && { sleep 30 > /dev/null 2>&1 & echo $!; }'

    rc, stdout, stderr = connection.exec_command(command)
    pid = int(stdout)
    time.sleep(1)

    os.kill(pid, signal.SIGKILL)  # raises if the process did not survive
    assert rc == 0
