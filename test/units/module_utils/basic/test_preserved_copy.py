# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import os
import pathlib
import typing as t

import pytest
import pytest_mock

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common import warnings

pytestmark = pytest.mark.usefixtures("as_target", "module_env_mocker")


class FakeAttributes:
    """A stand-in for lsattr and chattr, for two files on file systems which support different attributes."""

    def __init__(self, src: pathlib.Path, src_flags: str | None, dest: pathlib.Path, dest_flags: str | None, dest_supports: str) -> None:
        self.flags = {str(src): src_flags, str(dest): dest_flags}
        self.dest_supports = dest_supports

    def run_command(self, args: list[t.Any], **kwargs: t.Any) -> tuple[int, str, str]:
        command, *options, path = map(os.fsdecode, args)
        flags = self.flags[path]

        if flags is None:
            return 1, '', f'{command}: Operation not supported while reading flags on {path}'

        if command == 'lsattr':
            return 0, f'----{flags}---- {path}', ''

        new_flags = set(flags)

        for option in options:
            operator, option_flags = option[0], option[1:]

            if unknown_flags := set(option_flags).intersection('EINV'):
                return 1, '', f'Unrecognized argument: {unknown_flags}'

            if operator == '=':
                new_flags = set(option_flags)
            elif operator == '+':
                new_flags.update(option_flags)
            else:
                new_flags.difference_update(option_flags)

        if 'e' in flags and 'e' not in new_flags:
            return 1, '', f'chattr: Clearing extent flag not supported on {path}'

        if new_flags.difference(flags, self.dest_supports):
            return 1, '', f'chattr: Operation not supported while setting flags on {path}'

        self.flags[path] = ''.join(sorted(new_flags))

        return 0, '', ''


@pytest.mark.parametrize('src_flags, dest_flags, dest_supports, expected_flags, expected_warning', (
    pytest.param('e', 'e', 'Aei', 'e', None, id='same flags'),
    pytest.param('', 'e', 'Aei', 'e', None, id='no flags'),
    pytest.param(None, 'e', 'Aei', 'e', None, id='source does not support attributes'),
    pytest.param('e', '', 'Ai', '', None, id='destination does not support extents'),
    pytest.param('e', None, '', None, None, id='destination does not support attributes'),
    pytest.param('e', 'Ee', 'Aei', 'Ee', None, id='destination is encrypted'),
    pytest.param('Ve', 'e', 'Aei', 'e', None, id='source has verity enabled'),
    pytest.param('Ae', 'e', 'Aei', 'Ae', None, id='settable flag'),
    pytest.param('Ae', '', 'Ai', 'A', None, id='settable flag, destination does not support extents'),
    pytest.param('A', 'e', 'Aei', 'Ae', None, id='settable flag, source does not have extents'),
    pytest.param('e', 'Ae', 'Aei', 'e', None, id='flag inherited from the destination directory'),
    pytest.param('c', '', 'Ai', '', "'chattr +c': chattr: Operation not supported while setting flags", id='unsupported flag'),
    pytest.param('Ae', None, '', None, "'chattr +A': chattr: Operation not supported while reading flags", id='flag, destination does not support attributes'),
))
def test_preserved_copy_attributes(
    am: AnsibleModule,
    mocker: pytest_mock.MockerFixture,
    tmp_path: pathlib.Path,
    src_flags: str | None,
    dest_flags: str | None,
    dest_supports: str,
    expected_flags: str | None,
    expected_warning: str | None,
) -> None:
    """Verify that settable attributes are copied when possible, and that the module never fails because of attributes."""
    src = tmp_path / 'src'
    src.write_text('content')
    dest = tmp_path / 'dest'

    attributes = FakeAttributes(src, src_flags, dest, dest_flags, dest_supports)

    mocker.patch.object(am, 'get_bin_path', side_effect=lambda arg, *args, **kwargs: arg)
    mocker.patch.object(am, 'run_command', side_effect=attributes.run_command)
    mocker.patch.object(am, 'selinux_enabled', return_value=False)

    am.preserved_copy(str(src), str(dest))

    assert dest.read_text() == 'content'
    assert attributes.flags[str(dest)] == expected_flags

    if expected_warning:
        warning, = warnings.get_warning_messages()
        assert expected_warning in warning
    else:
        assert not warnings.get_warning_messages()
