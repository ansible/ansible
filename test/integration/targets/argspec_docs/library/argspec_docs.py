#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

DOCUMENTATION = r"""
module: argspec_docs
version_added: historical
short_description: Exercise controller-side argument specs built from documentation
description:
  - This module exists only to test building an argument spec from module documentation.
options:
  alpha:
    description: First mutually exclusive option.
    type: str
  beta:
    description: Second mutually exclusive option.
    type: str
  gamma:
    description: First option required together with O(delta).
    type: str
  delta:
    description: Second option required together with O(gamma).
    type: str
  trigger:
    description: Option that requires O(needs).
    type: str
  needs:
    description: Option required when O(trigger) is set.
    type: str
  password:
    description: A no_log option.
    type: str
    no_log: true
  state:
    description: State of the thing.
    type: str
    choices: [present, absent]
    default: present
  settings:
    description: Nested settings.
    type: dict
    suboptions:
      flag:
        description: A flag without a default.
        type: bool
      label:
        description: A label with a default.
        type: str
        default: default-label
restrictions:
  - description: O(alpha) and O(beta) are mutually exclusive.
    exclusive: alpha, beta
  - description: O(gamma) and O(delta) are required together.
    together: gamma, delta
  - description: At least one of O(alpha) or O(gamma) is required.
    one_of: alpha, gamma
  - description: O(password) is required when O(state=present).
    required: password
    if: state
    equals: present
  - description: O(needs) is required when O(trigger) is set.
    required: trigger
    by: needs
"""

EXAMPLES = r"""
- name: Validate arguments
  argspec_docs:
    alpha: value
    state: absent
"""

RETURN = r"""
params:
  description: The validated module parameters.
  type: dict
  returned: always
"""

from ansible.module_utils.basic import AnsibleModule


def main():
    module = AnsibleModule(
        argument_spec=dict(
            alpha=dict(type='str'),
            beta=dict(type='str'),
            gamma=dict(type='str'),
            delta=dict(type='str'),
            trigger=dict(type='str'),
            needs=dict(type='str'),
            password=dict(type='str', no_log=True),
            state=dict(type='str', choices=['present', 'absent'], default='present'),
            settings=dict(
                type='dict',
                options=dict(
                    flag=dict(type='bool'),
                    label=dict(type='str', default='default-label'),
                ),
                apply_defaults=True,
            ),
        ),
        supports_check_mode=True,
    )

    module.exit_json(changed=False, params=module.params)


if __name__ == '__main__':
    main()
