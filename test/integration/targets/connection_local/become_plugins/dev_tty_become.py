from __future__ import annotations

DOCUMENTATION = """
    name: dev_tty_become
    short_description: test become plugin that prompts via /dev/tty
    description:
        - Runs the command after reading a password from C(/dev/tty), as tools such as C(doas) do.
    author: ansible (@core)
    options:
        become_pass:
            description: Password to answer the prompt with.
            required: false
            vars:
                - name: ansible_become_password
                - name: ansible_become_pass
"""

import shlex
import sys

from ansible.plugins.become import BecomeBase

PROMPT_SCRIPT = """
import sys
with open('/dev/tty', 'r+b', buffering=0) as tty:
    tty.write(b'dev_tty password: ')
    password = tty.readline().strip()
    tty.write(b'\\n')
sys.exit(0 if password == b'tty-secret' else 1)
"""


class BecomeModule(BecomeBase):
    name = 'dev_tty_become'
    prompt = 'dev_tty password:'
    require_tty = True

    def build_become_command(self, cmd, shell):
        super().build_become_command(cmd, shell)

        if not cmd:
            return cmd

        prompter = f'{shlex.quote(sys.executable)} -c {shlex.quote(PROMPT_SCRIPT)}'
        return f'{prompter} && {self._build_success_command(cmd, shell)}'
