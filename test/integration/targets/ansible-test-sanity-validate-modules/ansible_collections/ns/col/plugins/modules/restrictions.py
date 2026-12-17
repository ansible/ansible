#!/usr/bin/python
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

DOCUMENTATION = """
module: restrictions
short_description: Valid restrictions schema test module
description: Valid restrictions schema test module, the restrictions are documented without a description
author:
  - Ansible Core Team
options:
  foo:
    description: foo
    type: str
  bar:
    description: bar
    type: str
  baz:
    description: baz
    type: str
restrictions:
  - exclusive: foo, bar
  - together: [foo, baz]
  - one_of: [foo, bar]
  - required: [foo, bar]
    if: baz
    equals: required
  - required: foo
    by: [bar, baz]
"""

EXAMPLES = """#"""
RETURN = """"""

from ansible.module_utils.basic import AnsibleModule


def main():
    AnsibleModule(
        argument_spec=dict(
            foo=dict(type='str'),
            bar=dict(type='str'),
            baz=dict(type='str'),
        ),
    )


if __name__ == '__main__':
    main()
