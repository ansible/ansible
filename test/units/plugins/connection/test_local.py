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

import errno
import os
import shlex
import subprocess
import sys
import unittest
from io import StringIO
from unittest import mock

from ansible.errors import AnsibleConnectionFailure, AnsibleError
from ansible.playbook.play_context import PlayContext
from ansible.plugins.become import BecomeBase
from ansible.plugins.connection import local
from ansible.plugins.loader import connection_loader


class _DummyBecome(BecomeBase):
    name = 'dummy_tty'
    require_tty = True

    def __init__(self, prompt: str, password: str) -> None:
        super().__init__()
        self.prompt = prompt
        self._password = password
        self._id = 'testbecomeid'
        self.success = f'BECOME-SUCCESS-{self._id}'

    def get_option(self, option, hostvars=None, playcontext=None):
        if option == 'become_pass':
            return self._password
        return super().get_option(option, hostvars=hostvars, playcontext=playcontext)

    def build_become_command(self, cmd, shell):
        return cmd


def _make_connection(become: BecomeBase | None = None, pipelining: bool = False, timeout: int = 5) -> local.Connection:
    play_context = PlayContext()
    conn = connection_loader.get('local', play_context, StringIO())
    conn.set_options(direct={
        'pipelining': pipelining,
        'become_success_timeout': timeout,
        'become_strip_preamble': True,
    })
    if become is not None:
        conn.set_become_plugin(become)
    return conn


class TestLocalConnectionClass(unittest.TestCase):

    def test_local_connection_module(self):
        play_context = PlayContext()
        play_context.prompt = (
            '[sudo via ansible, key=ouzmdnewuhucvuaabtjmweasarviygqq] password: '
        )
        in_stream = StringIO()

        self.assertIsInstance(local.Connection(play_context, in_stream), local.Connection)

    def test_exec_command_become_dev_tty_prompt(self):
        """Become tools like doas read and prompt exclusively via /dev/tty."""
        become = _DummyBecome(prompt='doas (user@host) password:', password='s3cr3t-password')
        conn = _make_connection(become=become, pipelining=False, timeout=5)

        script = (
            "import sys, termios\n"
            "with open('/dev/tty', 'r+b', buffering=0) as tty:\n"
            "    attrs = termios.tcgetattr(tty)\n"
            "    noecho = list(attrs)\n"
            "    noecho[3] &= ~termios.ECHO\n"
            "    termios.tcsetattr(tty, termios.TCSANOW, noecho)\n"
            "    try:\n"
            "        tty.write(b'doas (user@host) password: ')\n"
            "        pw = tty.readline().strip()\n"
            "        tty.write(b'\\n')\n"
            "    finally:\n"
            "        termios.tcsetattr(tty, termios.TCSANOW, attrs)\n"
            "if pw != b's3cr3t-password':\n"
            "    sys.stderr.write('doas: Authentication failed\\n')\n"
            "    sys.exit(1)\n"
            f"sys.stdout.write('{become.success}\\nhello-from-doas\\n')\n"
            "sys.stdout.flush()\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        rc, stdout, stderr = conn.exec_command(cmd, sudoable=True)

        self.assertEqual(rc, 0)
        self.assertEqual(stdout, b'hello-from-doas\n')
        self.assertEqual(stderr, b'')

    def test_exec_command_become_dev_tty_duplicate_prompt_does_not_leak_password(self):
        """Duplicate prompt on /dev/tty raises AnsibleError without leaking password."""
        secret = 'super-secret-pass'
        become = _DummyBecome(prompt='doas (user@host) password:', password=secret)
        conn = _make_connection(become=become, pipelining=False, timeout=5)

        script = (
            "import sys\n"
            "with open('/dev/tty', 'r+b', buffering=0) as tty:\n"
            "    tty.write(b'doas (user@host) password: ')\n"
            "    tty.readline()\n"
            "    tty.write(b'doas (user@host) password: ')\n"
            "    sys.stderr.write('doas: Authentication failed\\n')\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        with self.assertRaises(AnsibleError) as ctx:
            conn.exec_command(cmd, sudoable=True)

        self.assertIn('Duplicate become password prompt encountered', str(ctx.exception))
        self.assertNotIn(secret, str(ctx.exception))

    def test_exec_command_become_dev_tty_timeout_includes_terminal_prompt(self):
        """Unrecognized prompt on /dev/tty times out and surfaces terminal output."""
        become = _DummyBecome(prompt='expected password:', password='secret')
        conn = _make_connection(become=become, pipelining=False, timeout=1)

        script = (
            "import time\n"
            "with open('/dev/tty', 'r+b', buffering=0) as tty:\n"
            "    tty.write(b'BOGUS_TTY_PROMPT: ')\n"
            "    time.sleep(5)\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        with self.assertRaises(AnsibleConnectionFailure) as ctx:
            conn.exec_command(cmd, sudoable=True)

        self.assertIn('Timed out waiting for become success or become password prompt', str(ctx.exception))
        self.assertIn('BOGUS_TTY_PROMPT', str(ctx.exception))

    def test_exec_command_become_stderr_prompt_with_pty(self):
        """Existing sudo-style stderr prompt + stdin read still works with PTY ctty."""
        become = _DummyBecome(prompt='[sudo via ansible] password:', password='sudo-pass')
        conn = _make_connection(become=become, pipelining=False, timeout=5)

        script = (
            "import sys\n"
            "sys.stderr.write('[sudo via ansible] password: ')\n"
            "sys.stderr.flush()\n"
            "pw = sys.stdin.readline().strip()\n"
            "if pw != 'sudo-pass':\n"
            "    sys.exit(1)\n"
            f"sys.stdout.write('{become.success}\\nsudo-ok\\n')\n"
            "sys.stdout.flush()\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        rc, stdout, stderr = conn.exec_command(cmd, sudoable=True)

        self.assertEqual(rc, 0)
        self.assertEqual(stdout, b'sudo-ok\n')
        self.assertEqual(stderr, b'')

    def test_ensure_become_success_handles_pty_eio_as_eof(self):
        """Linux raises EIO when reading from a PTY primary after the secondary closes."""
        become = _DummyBecome(prompt='doas password:', password='secret')
        conn = _make_connection(become=become, pipelining=False, timeout=2)

        script = (
            "import sys\n"
            "sys.stderr.write('doas: Authentication failed\\n')\n"
            "sys.exit(1)\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        real_openpty = local.pty.openpty
        real_os_read = os.read
        pty_primary_fds = set()

        def tracking_openpty():
            primary, secondary = real_openpty()
            pty_primary_fds.add(primary)
            return primary, secondary

        def eio_on_pty_read(fd, size):
            data = real_os_read(fd, size)
            if fd in pty_primary_fds and data == b'':
                raise OSError(errno.EIO, os.strerror(errno.EIO))
            return data

        with (
            mock.patch('ansible.plugins.connection.local.pty.openpty', side_effect=tracking_openpty),
            mock.patch('ansible.plugins.connection.local.os.read', side_effect=eio_on_pty_read),
            self.assertRaises(AnsibleError) as ctx,
        ):
            conn.exec_command(cmd, sudoable=True)

        self.assertIn('Premature end of stream', str(ctx.exception))
        self.assertIn('doas: Authentication failed', str(ctx.exception))

    def test_exec_command_closes_pty_fds_if_popen_fails(self):
        """PTY and controlling-tty error pipe descriptors must not leak if subprocess.Popen raises."""
        become = _DummyBecome(prompt='doas password:', password='secret')
        conn = _make_connection(become=become, pipelining=False, timeout=2)

        closed = []
        with (
            mock.patch('ansible.plugins.connection.local.pty.openpty', return_value=(101, 102)),
            mock.patch('ansible.plugins.connection.local.os.pipe', return_value=(103, 104)),
            mock.patch('ansible.plugins.connection.local.os.close', side_effect=closed.append),
            mock.patch('ansible.plugins.connection.local.subprocess.Popen', side_effect=OSError('spawn failed')),
            self.assertRaises(OSError),
        ):
            conn.exec_command('true', sudoable=True)

        self.assertEqual(set(closed), {101, 102, 103, 104})

    def _popen_kwargs(self, become, can_set_ctty=True):
        conn = _make_connection(become=become, pipelining=False, timeout=2)

        with (
            mock.patch('ansible.plugins.connection.local.pty.openpty', return_value=(101, 102)),
            mock.patch('ansible.plugins.connection.local.os.pipe', return_value=(103, 104)),
            mock.patch('ansible.plugins.connection.local.os.close'),
            mock.patch('ansible.plugins.connection.local._CAN_SET_CONTROLLING_TTY', can_set_ctty),
            mock.patch('ansible.plugins.connection.local.subprocess.Popen', side_effect=OSError('stop')) as popen_mock,
            self.assertRaises(OSError),
        ):
            conn.exec_command('true', sudoable=True)

        return popen_mock.call_args.kwargs

    def test_exec_command_controlling_tty_only_when_become_requires_tty(self):
        """The controlling terminal is attached based on the become plugin's `require_tty` property."""
        for require_tty in (True, False):
            become = _DummyBecome(prompt='[sudo] password:', password='secret')
            become.require_tty = require_tty

            kwargs = self._popen_kwargs(become)

            self.assertEqual('preexec_fn' in kwargs, require_tty)
            self.assertEqual(bool(kwargs.get('start_new_session')), require_tty)
            self.assertEqual('pass_fds' in kwargs, require_tty)

    def test_exec_command_without_tiocsctty_support_uses_pty_as_stdin_only(self):
        """Platforms without TIOCSCTTY keep the previous behavior."""
        become = _DummyBecome(prompt='doas password:', password='secret')

        kwargs = self._popen_kwargs(become, can_set_ctty=False)

        self.assertNotIn('preexec_fn', kwargs)
        self.assertNotIn('start_new_session', kwargs)
        self.assertNotIn('pass_fds', kwargs)

    def test_set_controlling_tty_reports_ioctl_failure_and_closes_fd(self):
        r_fd, w_fd = os.pipe()
        try:
            with mock.patch('ansible.plugins.connection.local.fcntl.ioctl', side_effect=OSError(errno.EPERM, 'denied')):
                local._set_controlling_tty(w_fd)
            with self.assertRaises(OSError):
                os.fstat(w_fd)
            self.assertIn(b'denied', os.read(r_fd, 4096))
        finally:
            os.close(r_fd)

    def test_exec_command_warns_when_controlling_tty_fails(self):
        """A TIOCSCTTY failure in the child is surfaced as a warning in the parent without aborting execution."""
        become = _DummyBecome(prompt='[sudo] password:', password='secret')
        conn = _make_connection(become=become, pipelining=False, timeout=5)

        script = (
            "import sys\n"
            "sys.stderr.write('[sudo] password: ')\n"
            "sys.stderr.flush()\n"
            "pw = sys.stdin.readline().strip()\n"
            "assert pw == 'secret', repr(pw)\n"
            f"sys.stdout.write('{become.success}\\nfallback-ok\\n')\n"
            "sys.stdout.flush()\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        with (
            mock.patch('ansible.plugins.connection.local.fcntl.ioctl', side_effect=OSError(errno.EPERM, 'denied')),
            mock.patch.object(local.display, 'warning') as warning_mock,
        ):
            rc, stdout, stderr = conn.exec_command(cmd, sudoable=True)

        self.assertEqual(rc, 0)
        self.assertEqual(stdout, b'fallback-ok\n')
        self.assertEqual(stderr, b'')
        warning_mock.assert_called_once()
        self.assertIn('Unable to set controlling terminal for become pty', warning_mock.call_args.args[0])
        self.assertIn('denied', warning_mock.call_args.args[0])

    def test_exec_command_does_not_leak_ctty_error_fd_to_child(self):
        """The controlling-tty error pipe write fd is closed in preexec_fn before exec."""
        become = _DummyBecome(prompt='doas password:', password='secret')
        conn = _make_connection(become=become, pipelining=False, timeout=5)
        real_popen = subprocess.Popen
        passed_fds = []

        def tracking_popen(*args, **kwargs):
            passed_fds.extend(kwargs.get('pass_fds', ()))
            return real_popen(*args, **kwargs)

        script = (
            "import errno, os, sys\n"
            "open_fds = []\n"
            "for fd in range(3, 256):\n"
            "    try:\n"
            "        os.fstat(fd)\n"
            "    except OSError as ex:\n"
            "        if ex.errno == errno.EBADF:\n"
            "            continue\n"
            "    open_fds.append(fd)\n"
            "with open('/dev/tty', 'r+b', buffering=0) as tty:\n"
            "    tty.write(b'doas password: ')\n"
            "    pw = tty.readline().strip()\n"
            "assert pw == b'secret', repr(pw)\n"
            f"sys.stdout.write('{become.success}\\n' + ','.join(str(x) for x in open_fds) + '\\n')\n"
            "sys.stdout.flush()\n"
        )
        cmd = f"{shlex.quote(sys.executable)} -c {shlex.quote(script)}"

        with mock.patch('ansible.plugins.connection.local.subprocess.Popen', side_effect=tracking_popen):
            rc, stdout, stderr = conn.exec_command(cmd, sudoable=True)

        self.assertEqual(rc, 0)
        self.assertEqual(stderr, b'')
        self.assertEqual(len(passed_fds), 1)
        child_fds = {int(x) for x in stdout.decode().strip().split(',') if x}
        self.assertNotIn(passed_fds[0], child_fds)

    def test_exec_command_warns_when_ctty_pipe_fails(self):
        """If creating the controlling-tty error pipe fails, warn and continue with PTY as stdin only."""
        become = _DummyBecome(prompt='doas password:', password='secret')
        conn = _make_connection(become=become, pipelining=False, timeout=2)

        with (
            mock.patch('ansible.plugins.connection.local.pty.openpty', return_value=(101, 102)),
            mock.patch('ansible.plugins.connection.local.os.pipe', side_effect=OSError(errno.EMFILE, 'too many files')),
            mock.patch('ansible.plugins.connection.local.os.close'),
            mock.patch.object(local.display, 'warning') as warning_mock,
            mock.patch('ansible.plugins.connection.local.subprocess.Popen', side_effect=OSError('stop')) as popen_mock,
            self.assertRaises(OSError),
        ):
            conn.exec_command('true', sudoable=True)

        warning_mock.assert_called_once()
        self.assertIn('too many files', warning_mock.call_args.args[0])
        self.assertNotIn('preexec_fn', popen_mock.call_args.kwargs)
        self.assertNotIn('start_new_session', popen_mock.call_args.kwargs)

    def test_exec_command_become_dev_tty_without_parent_ctty(self):
        """Works when the worker process itself has no controlling terminal (setsid)."""
        worker_script = (
            "import shlex, sys\n"
            "from io import StringIO\n"
            "from ansible.playbook.play_context import PlayContext\n"
            "from ansible.plugins.become import BecomeBase\n"
            "from ansible.plugins.loader import connection_loader\n"
            "class DummyBecome(BecomeBase):\n"
            "    name = 'dummy_tty'\n"
            "    require_tty = True\n"
            "    def __init__(self):\n"
            "        super().__init__()\n"
            "        self.prompt = 'doas (user@host) password:'\n"
            "        self._id = 'detachedid'\n"
            "        self.success = f'BECOME-SUCCESS-{self._id}'\n"
            "    def get_option(self, option, hostvars=None, playcontext=None):\n"
            "        if option == 'become_pass':\n"
            "            return 'pw123'\n"
            "        return super().get_option(option, hostvars=hostvars, playcontext=playcontext)\n"
            "    def build_become_command(self, cmd, shell):\n"
            "        return cmd\n"
            "become = DummyBecome()\n"
            "conn = connection_loader.get('local', PlayContext(), StringIO())\n"
            "conn.set_options(direct={'pipelining': False, 'become_success_timeout': 5, 'become_strip_preamble': True})\n"
            "conn.set_become_plugin(become)\n"
            "child = (\n"
            "    \"import sys\\n\"\n"
            "    \"with open('/dev/tty', 'r+b', buffering=0) as tty:\\n\"\n"
            "    \"    tty.write(b'doas (user@host) password: ')\\n\"\n"
            "    \"    pw = tty.readline().strip()\\n\"\n"
            "    \"assert pw == b'pw123', repr(pw)\\n\"\n"
            "    f\"sys.stdout.write('{become.success}\\\\nctty-ok\\\\n')\\n\"\n"
            ")\n"
            "rc, out, err = conn.exec_command(f'{shlex.quote(sys.executable)} -c {shlex.quote(child)}', sudoable=True)\n"
            "assert rc == 0 and out == b'ctty-ok\\n' and err == b'', (rc, out, err)\n"
        )
        env = os.environ.copy()
        res = subprocess.run(
            [sys.executable, '-c', worker_script],
            start_new_session=True,
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
            check=False,
        )
        self.assertEqual(res.returncode, 0, msg=f"stdout={res.stdout!r} stderr={res.stderr!r}")
