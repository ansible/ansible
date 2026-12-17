# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import json

import pytest

from ansible.module_utils.basic import AnsibleModule
from ansible.modules import package_facts

APK3_QUERY = json.dumps([
    {"name": "musl", "version": "1.2.5-r21"},
    {"name": "busybox", "version": "1.37.0-r30"},
])


def run_apk(mocker, query, info=None):
    """Set up APK with ``apk query`` answering ``query`` and ``apk info -v`` answering ``info``."""
    results = {'query': query, 'info': info}

    def run_command(cmd, **kwargs):
        return results[cmd[1]]

    module = mocker.MagicMock(spec=AnsibleModule)
    module.run_command.side_effect = run_command
    mocker.patch.object(package_facts, 'module', module, create=True)

    apk = package_facts.APK()
    apk._cli = '/sbin/apk'
    return apk, module


def test_apk_query_is_used_when_available(mocker):
    apk, module = run_apk(mocker, (0, APK3_QUERY, ''))

    installed = apk.list_installed()

    assert [c.args[0][1] for c in module.run_command.call_args_list] == ['query']
    assert installed == [
        {'name': 'musl', 'version': '1.2.5', 'release': 'r21'},
        {'name': 'busybox', 'version': '1.37.0', 'release': 'r30'},
    ]


def test_apk_query_preserves_release_less_versions(mocker):
    query = json.dumps([{'name': 'base-files', 'version': '1683~e94d4f2022'}, {'name': 'unversioned'}])
    apk, module = run_apk(mocker, (0, query, ''))

    assert apk.get_packages() == {
        'base-files': [{'name': 'base-files', 'version': '1683~e94d4f2022', 'release': '', 'source': 'apk'}],
        'unversioned': [{'name': 'unversioned', 'version': '', 'release': '', 'source': 'apk'}],
    }
    assert [c.args[0][1] for c in module.run_command.call_args_list] == ['query']


def test_apk_info_is_used_when_query_is_not_supported(mocker):
    unsupported = (1, '', '/sbin/apk: unrecognized option: installed\n')
    apk, module = run_apk(mocker, unsupported, (0, 'alpine-baselayout-3.7.0-r0\nmusl-1.2.5-r13\n', ''))

    installed = apk.list_installed()

    assert [c.args[0][1] for c in module.run_command.call_args_list] == ['query', 'info']
    assert installed == [
        {'name': 'alpine-baselayout', 'version': '3.7.0', 'release': 'r0'},
        {'name': 'musl', 'version': '1.2.5', 'release': 'r13'},
    ]


def test_apk_fails_when_neither_command_works(mocker):
    apk, module = run_apk(mocker, (2, '', 'unrecognized option'), (3, '', 'broken database'))

    with pytest.raises(Exception) as exc:
        apk.list_installed()

    assert [c.args[0][1] for c in module.run_command.call_args_list] == ['query', 'info']
    assert str(exc.value) == (
        "Unable to list packages, 'apk query' failed rc=2 : unrecognized option, "
        "'apk info -v' failed rc=3 : broken database"
    )


@pytest.mark.parametrize('line, expected', [
    ('musl-1.2.5-r13', {'name': 'musl', 'version': '1.2.5', 'release': 'r13'}),
    ('py3-setuptools-pyc-80.9.0-r0', {'name': 'py3-setuptools-pyc', 'version': '80.9.0', 'release': 'r0'}),
    ('base-files-1683~e94d4f2022', {'name': 'base-files', 'version': '1683~e94d4f2022', 'release': ''}),
])
def test_apk_info_line_details(mocker, line, expected):
    apk, _module = run_apk(mocker, (1, '', 'unrecognized option'), (0, line + '\n', ''))

    assert apk.list_installed() == [expected]


@pytest.mark.parametrize('query, info', [
    ((0, APK3_QUERY, ''), None),
    ((1, '', 'unrecognized option'), (0, 'musl-1.2.5-r21\nbusybox-1.37.0-r30\n', '')),
])
def test_apk_get_packages(mocker, query, info):
    apk, _module = run_apk(mocker, query, info)

    assert apk.get_packages() == {
        'musl': [{'name': 'musl', 'version': '1.2.5', 'release': 'r21', 'source': 'apk'}],
        'busybox': [{'name': 'busybox', 'version': '1.37.0', 'release': 'r30', 'source': 'apk'}],
    }
