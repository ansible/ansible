#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

DOCUMENTATION = r"""
module: argspec_normal
version_added: historical
short_description: Exercise controller-side argument validation in the normal action plugin
description:
  - This module exists only to test that the normal action plugin validates arguments using the module documentation.
options:
  alpha:
    description: First mutually exclusive option.
    type: str
  beta:
    description: Second mutually exclusive option.
    type: str
  note:
    description: Option without restrictions.
    type: str
restrictions:
  - description: O(alpha) and O(beta) are mutually exclusive.
    exclusive: alpha, beta
"""

EXAMPLES = r"""
- name: Validate arguments
  argspec_normal:
    alpha: value
"""

RETURN = r"""
params:
  description: The validated module parameters.
  type: dict
  returned: always
"""

from ansible.module_utils.basic import AnsibleModule


def main():
    # the argument spec deliberately declares no restriction, so a failing task proves controller-side validation
    module = AnsibleModule(
        argument_spec=dict(
            alpha=dict(type='str'),
            beta=dict(type='str'),
            note=dict(type='str'),
        ),
    )

    module.exit_json(changed=False, params=module.params)


if __name__ == '__main__':
    main()
