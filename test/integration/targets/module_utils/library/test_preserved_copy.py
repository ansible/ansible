#!/usr/bin/python
from __future__ import annotations

import os

from ansible.module_utils.basic import AnsibleModule


def main() -> None:
    # This module verifies that a file from the module temporary directory can be copied to a file system which does not support the same attributes.

    module = AnsibleModule(argument_spec=dict(dest=dict(type='path', required=True)))

    src = os.path.join(module.tmpdir, 'src')

    with open(src, 'w') as src_file:
        src_file.write('content')

    module.preserved_copy(src, module.params['dest'])

    module.exit_json(changed=True, src_attributes=module.get_file_attributes(src))


if __name__ == '__main__':
    main()
