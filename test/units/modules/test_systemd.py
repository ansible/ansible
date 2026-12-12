from __future__ import annotations

import unittest
from unittest import mock

from ansible.modules import systemd_service
from ansible.modules.systemd import parse_systemctl_show


class ParseSystemctlShowTestCase(unittest.TestCase):

    def test_simple(self):
        lines = [
            'Type=simple',
            'Restart=no',
            'Requires=system.slice sysinit.target',
            'Description=Blah blah blah',
        ]
        parsed = parse_systemctl_show(lines)
        self.assertEqual(parsed, {
            'Type': 'simple',
            'Restart': 'no',
            'Requires': 'system.slice sysinit.target',
            'Description': 'Blah blah blah',
        })

    def test_multiline_exec(self):
        # This was taken from a real service that specified "ExecStart=/bin/echo foo\nbar"
        lines = [
            'Type=simple',
            'ExecStart={ path=/bin/echo ; argv[]=/bin/echo foo',
            'bar ; ignore_errors=no ; start_time=[n/a] ; stop_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 }',
            'Description=blah',
        ]
        parsed = parse_systemctl_show(lines)
        self.assertEqual(parsed, {
            'Type': 'simple',
            'ExecStart': '{ path=/bin/echo ; argv[]=/bin/echo foo\n'
                         'bar ; ignore_errors=no ; start_time=[n/a] ; stop_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 }',
            'Description': 'blah',
        })

    def test_single_line_with_brace(self):
        lines = [
            'Type=simple',
            'Description={ this is confusing',
            'Restart=no',
        ]
        parsed = parse_systemctl_show(lines)
        self.assertEqual(parsed, {
            'Type': 'simple',
            'Description': '{ this is confusing',
            'Restart': 'no',
        })


class _ExitJson(Exception):
    def __init__(self, kwargs):
        self.kwargs = kwargs


class _FailJson(Exception):
    def __init__(self, kwargs):
        self.kwargs = kwargs


class SystemdServiceMaskTestCase(unittest.TestCase):
    """Masking a non-existent service at global scope (issue #88063)."""

    def _run_main(self, mask_rc=0):
        module = mock.MagicMock()
        module.params = {
            'name': 'i-do-not-exist.service',
            'state': None,
            'enabled': None,
            'force': None,
            'masked': True,
            'daemon_reload': False,
            'daemon_reexec': False,
            'scope': 'global',
            'no_block': False,
        }
        module.check_mode = False
        module.get_bin_path.return_value = '/usr/bin/systemctl'

        def run_command(cmd, check_rc=False):
            if cmd == '/usr/bin/systemctl --global':
                # systemd rejects a bare --global with no verb
                rc, out, err = 1, '', '--global is not supported for this operation.'
            elif ' mask ' in cmd:
                rc, out, err = mask_rc, '', 'Failed to mask unit' if mask_rc else ''
            elif cmd == '/usr/bin/systemctl':
                rc, out, err = 0, '', ''
            else:
                # show / is-enabled / list-unit-files: unit does not exist
                rc, out, err = 1, '', ''
            if check_rc and rc != 0:
                raise _FailJson({'msg': err})
            return rc, out, err

        module.run_command.side_effect = run_command
        module.exit_json.side_effect = lambda **kw: (_ for _ in ()).throw(_ExitJson(kw))
        module.fail_json.side_effect = lambda **kw: (_ for _ in ()).throw(_FailJson(kw))

        with mock.patch.object(systemd_service, 'AnsibleModule', return_value=module), \
                mock.patch.object(systemd_service, 'sysv_exists', return_value=False):
            systemd_service.main()

    def test_mask_nonexistent_service_global_scope(self):
        with self.assertRaises(_ExitJson) as ctx:
            self._run_main(mask_rc=0)
        self.assertTrue(ctx.exception.kwargs['changed'])

    def test_mask_nonexistent_service_global_scope_failure(self):
        with self.assertRaises(_FailJson) as ctx:
            self._run_main(mask_rc=1)
        self.assertIn('Could not find the requested service', ctx.exception.kwargs['msg'])
