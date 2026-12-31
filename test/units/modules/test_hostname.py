from __future__ import annotations

import os
import shutil
import tempfile
import unittest

from unittest.mock import patch, MagicMock, mock_open

from ansible.module_utils.common._utils import get_all_subclasses
from ansible.modules import hostname


class TestHostname:
    @patch('os.path.isfile')
    def test_stategy_get_never_writes_in_check_mode(self, isfile, set_module_args):
        isfile.return_value = True

        set_module_args({'name': 'fooname', '_ansible_check_mode': True})
        subclasses = get_all_subclasses(hostname.BaseStrategy)
        module = MagicMock()
        for cls in subclasses:
            instance = cls(module)

            instance.module.run_command = MagicMock()
            instance.module.run_command.return_value = (0, '', '')

            m = mock_open()
            builtins = 'builtins'
            with patch('%s.open' % builtins, m):
                instance.get_permanent_hostname()
                instance.get_current_hostname()
                assert not m.return_value.write.called

    def test_all_named_strategies_exist(self):
        """Loop through the STRATS and see if anything is missing."""
        for _name, prefix in hostname.STRATS.items():
            classname = "%sStrategy" % prefix
            cls = getattr(hostname, classname, None)

            assert cls is not None

            assert issubclass(cls, hostname.BaseStrategy)


class TestRedhatStrategy(unittest.TestCase):
    def setUp(self):
        super(TestRedhatStrategy, self).setUp()
        self.testdir = tempfile.mkdtemp(prefix='ansible-test-hostname-')
        self.network_file = os.path.join(self.testdir, "network")

    def tearDown(self):
        super(TestRedhatStrategy, self).tearDown()
        shutil.rmtree(self.testdir, ignore_errors=True)

    @property
    def instance(self):
        self.module = MagicMock()
        instance = hostname.RedHatStrategy(self.module)
        instance.NETWORK_FILE = self.network_file
        return instance

    def test_get_permanent_hostname_missing(self):
        self.assertIsNone(self.instance.get_permanent_hostname())
        self.assertTrue(self.module.fail_json.called)
        self.module.fail_json.assert_called_with(
            "Unable to locate HOSTNAME entry in %s" % self.network_file
        )

    def test_get_permanent_hostname_line_missing(self):
        with open(self.network_file, "w") as f:
            f.write("# some other content\n")
        self.assertIsNone(self.instance.get_permanent_hostname())
        self.module.fail_json.assert_called_with(
            "Unable to locate HOSTNAME entry in %s" % self.network_file
        )

    def test_get_permanent_hostname_existing(self):
        with open(self.network_file, "w") as f:
            f.write(
                "some other content\n"
                "HOSTNAME=foobar\n"
                "more content\n"
            )
        self.assertEqual(self.instance.get_permanent_hostname(), "foobar")

    def test_get_permanent_hostname_existing_whitespace(self):
        with open(self.network_file, "w") as f:
            f.write(
                "some other content\n"
                "     HOSTNAME=foobar   \n"
                "more content\n"
            )
        self.assertEqual(self.instance.get_permanent_hostname(), "foobar")

    def test_set_permanent_hostname_missing(self):
        self.instance.set_permanent_hostname("foobar")
        with open(self.network_file) as f:
            self.assertEqual(f.read(), "HOSTNAME=foobar\n")

    def test_set_permanent_hostname_line_missing(self):
        with open(self.network_file, "w") as f:
            f.write("# some other content\n")
        self.instance.set_permanent_hostname("foobar")
        with open(self.network_file) as f:
            self.assertEqual(f.read(), "# some other content\nHOSTNAME=foobar\n")

    def test_set_permanent_hostname_existing(self):
        with open(self.network_file, "w") as f:
            f.write(
                "some other content\n"
                "HOSTNAME=spam\n"
                "more content\n"
            )
        self.instance.set_permanent_hostname("foobar")
        with open(self.network_file) as f:
            self.assertEqual(
                f.read(),
                "some other content\n"
                "HOSTNAME=foobar\n"
                "more content\n"
            )

    def test_set_permanent_hostname_existing_whitespace(self):
        with open(self.network_file, "w") as f:
            f.write(
                "some other content\n"
                "     HOSTNAME=spam   \n"
                "more content\n"
            )
        self.instance.set_permanent_hostname("foobar")
        with open(self.network_file) as f:
            self.assertEqual(
                f.read(),
                "some other content\n"
                "HOSTNAME=foobar\n"
                "more content\n"
            )


class TestRuntimeHostnameShortName:
    """FQDN name: runtime hostname is the short name, permanent keeps FQDN.

    See https://github.com/ansible/ansible/issues/85866
    """

    FQDN = 'vsa12345.fqdn.asd.com'
    SHORT = 'vsa12345'

    def _module(self, name=None):
        module = MagicMock()
        module.params = {'name': name or self.FQDN}
        module.check_mode = False
        module.get_bin_path.return_value = 'hostnamectl'
        return module

    def _systemd(self, transient, static, name=None):
        module = self._module(name)
        commands = []

        def run_command(cmd):
            commands.append(cmd)
            if cmd[1:] == ['--transient', 'status']:
                return (0, transient + '\n', '')
            if cmd[1:] == ['--static', 'status']:
                return (0, static + '\n', '')
            return (0, '', '')

        module.run_command.side_effect = run_command
        return hostname.SystemdStrategy(module), commands

    def test_systemd_sets_transient_to_short_name(self):
        # Runtime still holds the FQDN (pre-fix state), permanent is correct.
        strategy, commands = self._systemd(transient=self.FQDN, static=self.FQDN)
        assert strategy.update_current_and_permanent_hostname() is True
        assert ['hostnamectl', '--transient', 'set-hostname', self.SHORT] in commands
        assert not any('--static' in cmd and 'set-hostname' in cmd for cmd in commands)

    def test_systemd_idempotent_with_fqdn(self):
        strategy, commands = self._systemd(transient=self.SHORT, static=self.FQDN)
        assert strategy.update_current_and_permanent_hostname() is False
        assert not any('set-hostname' in cmd for cmd in commands)

    def test_systemd_short_name_unchanged(self):
        strategy, commands = self._systemd(transient='web01', static='web01', name='web01')
        assert strategy.update_current_and_permanent_hostname() is False
        assert not any('set-hostname' in cmd for cmd in commands)

    def test_file_strategy_idempotent_with_fqdn(self, tmp_path):
        # Current hostname is derived from the permanent file here, so the
        # full FQDN must still compare equal (no change on every run).
        hostname_file = tmp_path / 'hostname'
        hostname_file.write_text(self.FQDN + '\n')
        strategy = hostname.FileStrategy(self._module())
        strategy.FILE = str(hostname_file)
        assert strategy.update_current_and_permanent_hostname() is False
        assert hostname_file.read_text() == self.FQDN + '\n'

    def test_openbsd_sets_runtime_to_short_name(self, tmp_path):
        myname = tmp_path / 'myname'
        myname.write_text(self.FQDN + '\n')
        module = self._module()
        module.get_bin_path.return_value = 'hostname'
        commands = []

        def run_command(cmd):
            commands.append(cmd)
            return (0, self.FQDN + '\n', '') if cmd == ['hostname'] else (0, '', '')

        module.run_command.side_effect = run_command
        strategy = hostname.OpenBSDStrategy(module)
        strategy.FILE = str(myname)
        assert strategy.update_current_and_permanent_hostname() is True
        assert ['hostname', self.SHORT] in commands
        assert myname.read_text() == self.FQDN + '\n'

    def test_alpine_sets_runtime_to_short_name(self, tmp_path):
        hostname_file = tmp_path / 'hostname'
        hostname_file.write_text(self.FQDN + '\n')
        module = self._module()
        module.get_bin_path.return_value = 'hostname'
        commands = []

        def run_command(cmd):
            commands.append(cmd)
            return (0, self.FQDN + '\n', '') if cmd == ['hostname'] else (0, '', '')

        module.run_command.side_effect = run_command
        strategy = hostname.AlpineStrategy(module)
        strategy.FILE = str(hostname_file)
        assert strategy.update_current_and_permanent_hostname() is True
        assert ['hostname', self.SHORT] in commands
        assert hostname_file.read_text() == self.FQDN + '\n'
