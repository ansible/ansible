# Copyright (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

DOCUMENTATION = """
    cache: xros_host
    short_description: memory fact cache that detects variable data shared between hosts
    description: read short
    version_added: historical
"""

from ansible.errors import AnsibleError
from ansible.plugins.cache.memory import CacheModule as MemoryCacheModule


def _collect_mutable_ids(
    value: dict[object, object] | list[object] | set[object] | tuple[object] | frozenset[object],
    collected: set[int],
) -> None:
    if isinstance(value, (dict, list)):
        if id(value) in collected:
            return

        collected.add(id(value))
        items = value.values() if isinstance(value, dict) else value

        for item in items:
            _collect_mutable_ids(item, collected)

    elif isinstance(value, (tuple, set, frozenset)):
        for item in value:
            _collect_mutable_ids(item, collected)


class CacheModule(MemoryCacheModule):
    _probed_prefix = 'hostref_'

    def set(self, key: str, value: object) -> None:
        self._assert_isolated(key, value)

        super().set(key, value)

    def _assert_isolated(self, key: str, value: object) -> None:
        if not isinstance(value, dict):
            return

        probed: dict[str, set[int]] = {}

        for var_name, var_value in value.items():
            if isinstance(var_name, str) and var_name.startswith(self._probed_prefix):
                probed[var_name] = set()
                _collect_mutable_ids(var_value, probed[var_name])

        if not probed:
            return

        for other_host in list(self._cache.keys()):
            if other_host == key:
                continue

            other_value = self._cache[other_host]

            if not isinstance(other_value, dict):
                continue

            for var_name, object_ids in probed.items():
                if var_name not in other_value:
                    continue

                other_object_ids: set[int] = set()
                _collect_mutable_ids(other_value[var_name], other_object_ids)

                if object_ids & other_object_ids:
                    raise AnsibleError(f"run_once variable {var_name!r} shares mutable data between hosts {other_host!r} and {key!r}")
