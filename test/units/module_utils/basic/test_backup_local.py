# Copyright: (c) 2026, Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import os
import re

import pytest

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.warnings import get_warning_messages

pytestmark = pytest.mark.usefixtures("module_env_mocker")

# matches the legacy default backup naming: <basename>.<pid>.<timestamp>~
DEFAULT_NAME_RE = r'^orig\.conf\.\d+\.\d{4}-\d{2}-\d{2}@\d{2}:\d{2}:\d{2}~$'


@pytest.mark.parametrize('stdin', [{}], indirect=['stdin'])
def test_default_template(am, tmp_path):
    """without a template argument the module uses the documented default naming"""
    src = tmp_path / 'orig.conf'
    src.write_text('original content')

    dest = am.backup_local(str(src))

    assert re.search(DEFAULT_NAME_RE, os.path.basename(dest))
    assert os.path.exists(dest)
    assert open(dest).read() == 'original content'


@pytest.mark.parametrize('stdin', [{'_ansible_backup_file_name_template': '{stripname}-snap.{pid}~'}], indirect=['stdin'])
def test_custom_template_stripname(am, tmp_path):
    """a custom template reaches the module through the _ansible_ argument"""
    src = tmp_path / 'orig.conf'
    src.write_text('original content')

    dest = am.backup_local(str(src))

    assert dest == str(tmp_path / f'orig-snap.{os.getpid()}~')
    assert os.path.exists(dest)


@pytest.mark.parametrize('stdin', [{'_ansible_backup_file_name_template': '{basename}.{extension}.{pid}~'}], indirect=['stdin'])
def test_custom_template_extension(am, tmp_path):
    """the extension variable includes the leading dot of the original name"""
    src = tmp_path / 'orig.conf'
    src.write_text('original content')

    dest = am.backup_local(str(src))

    assert dest == str(tmp_path / f'orig.conf..conf.{os.getpid()}~')


@pytest.mark.parametrize('stdin', [{'_ansible_backup_file_name_template': '{basename}.{pid}.{evil}'}], indirect=['stdin'])
def test_unknown_field_falls_back_to_default(am, tmp_path):
    """an unvalidated template with an unknown field must not crash the module,
    it falls back to the default naming with a warning"""
    src = tmp_path / 'orig.conf'
    src.write_text('original content')

    dest = am.backup_local(str(src))

    assert re.search(DEFAULT_NAME_RE, os.path.basename(dest))
    assert os.path.exists(dest)
    assert 'bad configured backup name' in ' '.join(get_warning_messages())


@pytest.mark.parametrize('stdin', [{'_ansible_backup_file_name_template': '{basename}.{pid}~'}], indirect=['stdin'])
def test_symlink_destination_is_skipped(am, tmp_path):
    """a pre-existing symlink at the backup destination must not be followed;
    the backup is skipped with a warning and the symlink target is untouched"""
    src = tmp_path / 'orig.conf'
    src.write_text('original content')
    canary = tmp_path / 'canary.txt'
    canary.write_text('CANARY')

    # first call creates <basename>.<pid>~ (pid is stable within this process)
    dest = am.backup_local(str(src))
    assert dest == str(tmp_path / f'orig.conf.{os.getpid()}~')
    assert os.path.exists(dest)
    os.remove(dest)

    # replace the just used backup name with a symlink to the canary
    os.symlink(canary, dest)

    result = am.backup_local(str(src))

    assert result == ''
    assert os.path.islink(dest)                       # symlink left in place
    assert canary.read_text() == 'CANARY'             # target never written through
    assert 'Skipping backup' in ' '.join(get_warning_messages())


@pytest.mark.parametrize('stdin', [{}], indirect=['stdin'])
def test_missing_source_no_backup(am, tmp_path):
    """backing up a file that does not exist is a no-op returning an empty name"""
    result = am.backup_local(str(tmp_path / 'does-not-exist'))
    assert result == ''


@pytest.mark.parametrize('stdin', [{'_ansible_check_mode': True}], indirect=['stdin'])
def test_check_mode_no_file_created(stdin, tmp_path):
    """in check mode the backup name is computed but no file is written"""
    # the shared am fixture does not accept constructor kwargs, so build the
    # module here while stdin has the module args patched
    am = AnsibleModule(argument_spec={}, supports_check_mode=True)

    src = tmp_path / 'orig.conf'
    src.write_text('original content')

    dest = am.backup_local(str(src))

    assert re.search(DEFAULT_NAME_RE, os.path.basename(dest))
    assert not os.path.exists(dest)
