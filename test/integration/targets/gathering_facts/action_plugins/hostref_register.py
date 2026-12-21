# Copyright (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import typing as t

from ansible.plugins.action import ActionBase, VariableLayer


class ActionModule(ActionBase):
    """
    Register the supplied variables at the ``REGISTER_VARS`` layer.
    """

    TRANSFERS_FILES = False
    _requires_connection = False
    _VALID_ARGS = frozenset(('vars',))

    def run(self, tmp: str | None = None, task_vars: dict[str, t.Any] | None = None) -> dict[str, t.Any]:
        result = super().run(tmp, task_vars)

        self.register_host_variables(self._task.args['vars'], VariableLayer.REGISTER_VARS)

        result['changed'] = False
        return result
