# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import json

import pytest

from ansible.modules import package_facts

APK3_QUERY = json.dumps([
    {"name": "musl", "version": "1.2.5-r21"},
    {"name": "busybox", "version": "1.37.0-r30"},
])


def run_apk(mocker, query, info=None):
    """Run APK.list_installed with ``apk query`` answering ``query`` and ``apk info -v`` answering ``info``."""
    results = {'query': query, 'info': info}

    def run_command(cmd, **kwargs):
        return results[cmd[1]]

    module = mocker.patch.object(package_facts, 'module', create=True)
    module.run_command.side_effect = run_command

    apk = package_facts.APK()
    apk._cli = '/sbin/apk'
    return apk, apk.list_installed(), module


def test_apk_query_is_used_when_available(mocker):
    apk, installed, module = run_apk(mocker, (0, APK3_QUERY, ''))

    assert [c.args[0][1] for c in module.run_command.call_args_list] == ['query']
    assert [apk.get_package_details(p) for p in installed] == [
        {'name': 'musl', 'version': '1.2.5', 'release': 'r21'},
        {'name': 'busybox', 'version': '1.37.0', 'release': 'r30'},
    ]


def test_apk_info_is_used_when_query_is_not_supported(mocker):
    unsupported = (1, '', '/sbin/apk: unrecognized option: installed\n')
    apk, installed, module = run_apk(mocker, unsupported, (0, 'alpine-baselayout-3.7.0-r0\nmusl-1.2.5-r13\n', ''))

    assert [c.args[0][1] for c in module.run_command.call_args_list] == ['query', 'info']
    assert [apk.get_package_details(p) for p in installed] == [
        {'name': 'alpine-baselayout', 'version': '3.7.0', 'release': 'r0'},
        {'name': 'musl', 'version': '1.2.5', 'release': 'r13'},
    ]


def test_apk_fails_when_neither_command_works(mocker):
    with pytest.raises(Exception, match='Unable to list packages rc=1'):
        run_apk(mocker, (1, '', 'unrecognized option'), (1, '', 'broken database'))


@pytest.mark.parametrize('line, expected', [
    ('musl-1.2.5-r13', {'name': 'musl', 'version': '1.2.5', 'release': 'r13'}),
    ('py3-setuptools-pyc-80.9.0-r0', {'name': 'py3-setuptools-pyc', 'version': '80.9.0', 'release': 'r0'}),
    ('base-files-1683~e94d4f2022', {'name': 'base-files', 'version': '1683~e94d4f2022', 'release': ''}),
])
def test_apk_info_line_details(line, expected):
    assert package_facts.APK().get_package_details(line) == expected
