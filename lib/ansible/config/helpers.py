# Copyright: (c) 2026, Ansible Project # GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations
from string import Formatter

from ansible import constants as C
from ansible.utils.display import Display

display = Display()

NOPES = frozenset(['$', '@', ':', '\\', '/', ';', '%', '(', ')', '"', "'", '`', '{{', '}}'])
REQUIRED_UNIQUE = frozenset(['pid', 'timestamp'])
REQUIRED_NAMES = frozenset(['basename', 'stripname'])
AVAILABLE_FIELDS = frozenset(['extension']).union(REQUIRED_UNIQUE).union(REQUIRED_NAMES)


def get_validated_backup_file_name_template(tmplt: str) -> str:

    bad = set()

    # extract variable fields from template
    f = Formatter()
    fields = set()
    try:
        for _literal, varname, spec, conversion in f.parse(tmplt):
            if spec or conversion:
                bad.add("Specs and conversions are not allowed")
                continue

            if varname is not None:
                fields.add(varname)
    except ValueError as e:
        bad.add(f'Invalid formatted string: {e}')

    # ensure rules are followed
    if not fields.intersection(REQUIRED_NAMES):
        bad.add(f"A required name variable ({REQUIRED_NAMES}) is missing")

    if not fields.intersection(REQUIRED_UNIQUE):
        bad.add(f"A required uniqueness variable ({REQUIRED_UNIQUE}) is missing")

    if not fields.issubset(AVAILABLE_FIELDS):
        bad.add(f"A unknown variable(s) ({fields.difference(AVAILABLE_FIELDS)}) found")

    failed = set()
    for nope in NOPES:
        if nope in tmplt:
            failed.add(nope)

    if failed:
        bad.add(f"Invalid character(s) {','.join(failed)} found")

    # if you broke the rules, warn and back to default (known good)
    if bad:
        display.warning(f"An invalid custom backup file name template, reverting to default: {'\n\t'.join(bad)}")
        tmplt = C.config.get_configuration_definition('BACKUP_FILE_NAME_TEMPLATE')['default']

    return tmplt
