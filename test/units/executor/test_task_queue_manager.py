# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

from unittest.mock import MagicMock

from ansible import constants as C
from ansible.executor.task_queue_manager import TaskQueueManager
from ansible.parsing.dataloader import DataLoader


def test_load_callbacks_skips_empty_enabled_callback_name(monkeypatch) -> None:
    """Empty callbacks_enabled values should not crash callback loading."""
    monkeypatch.setattr(C, 'CALLBACKS_ENABLED', [''])

    tqm = TaskQueueManager(
        inventory=MagicMock(),
        variable_manager=MagicMock(_extra_vars={}),
        loader=DataLoader(),
        passwords={},
    )

    tqm.load_callbacks()

    assert tqm._callback_plugins
    assert tqm._callback_plugins[0]._load_name
