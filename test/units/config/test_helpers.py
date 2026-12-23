# Copyright: (c) 2026, Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import pytest

from ansible import constants as C
from ansible.config.helpers import get_validated_backup_file_name_template
from ansible.errors import AnsibleOptionsError

DEFAULT = C.config.get_configuration_definition('BACKUP_FILE_NAME_TEMPLATE')['default']

# templates that must validate and pass through unchanged
VALID_TEMPLATES = [
    DEFAULT,                                            # shipped default must always validate
    '{basename}.{pid}~',                                # minimal: one name var + one uniqueness var
    '{basename}.{timestamp}~',
    '{stripname}.{pid}.{timestamp}~',
    '{stripname}{extension}.{pid}~',                    # every available field
    '{basename}{extension}{stripname}{pid}{timestamp}',  # all fields, no separators
    'backup of {basename} #{pid}~',                     # literal text around fields is allowed
    '{timestamp}.{pid}.{basename}~',                    # reordered fields
]

# templates that must be rejected and reverted to the default
INVALID_TEMPLATES = [
    # missing a required variable class
    '{basename}~',                                      # no uniqueness variable
    '{stripname}~',
    '{pid}.{timestamp}~',                               # no name variable
    '{extension}.{pid}~',
    '',                                                 # empty template
    'static',                                           # literal text only, no fields
    # unknown or malformed field names
    '{basename}.{evil}~',
    '{basename.__class__}~',                            # attribute traversal
    '{basename[0]}.{pid}~',                             # indexing
    # format specs and conversions are not allowed
    '{basename:>10}.{pid}~',                            # format spec (padding/width)
    '{basename:>999999999}.{pid}~',                     # format spec (DoS class)
    '{basename!r}.{pid}~',                              # conversion
    '{basename:{pid}}~',                                # nested replacement field
    # malformed format strings (Formatter().parse raises ValueError)
    'foo{',
    '}foo',
    '{basename',
    # forbidden characters
    '{basename}/{pid}~',
    '{basename}\\{pid}~',
    '{basename}:{pid}~',
    '{basename}${pid}~',
    '{basename}@{pid}~',
    '{basename};{pid}~',
    '{basename}%{pid}~',
    '{basename}({pid})~',
    '{basename}"{pid}~',
    "{basename}'{pid}~",
    '{basename}`{pid}~',
    '{{basename}}.{pid}~',                              # literal braces are not fields
]


@pytest.mark.parametrize('tmplt', VALID_TEMPLATES)
def test_valid_templates_pass_through(tmplt):
    assert get_validated_backup_file_name_template(tmplt) == tmplt


@pytest.mark.parametrize('tmplt', INVALID_TEMPLATES)
def test_invalid_templates_revert_to_default(tmplt):
    assert get_validated_backup_file_name_template(tmplt) == DEFAULT


def test_invalid_template_warns(mocker):
    warning = mocker.patch('ansible.config.helpers.display.warning')
    assert get_validated_backup_file_name_template('{basename}~') == DEFAULT
    assert warning.call_count >= 1
    assert any('uniqueness' in str(c) for c in warning.call_args_list)


def test_default_template_is_valid():
    # regression guard: the shipped default must satisfy its own validation rules
    assert get_validated_backup_file_name_template(DEFAULT) == DEFAULT


def test_config_type_enforcement():
    # the config definition declares type: string; the config layer must
    # coerce simple non-string vars and reject structured ones before the
    # helper is ever invoked
    coerced = C.config.get_config_value(
        'BACKUP_FILE_NAME_TEMPLATE',
        variables={'ansible_backup_file_name_template': True},
    )
    assert coerced == 'True'

    with pytest.raises(AnsibleOptionsError):
        C.config.get_config_value(
            'BACKUP_FILE_NAME_TEMPLATE',
            variables={'ansible_backup_file_name_template': ['{basename}']},
        )
