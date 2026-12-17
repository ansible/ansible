# Copyright (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

__doc__ = """
    name: hostref
    short_description: object identity helpers for run_once isolation tests
    version_added: historical
"""


def hostref_ids(value):
    """Recursively collect ``id()`` of every dict/list in ``value``."""
    ids = []

    def walk(v):
        if isinstance(v, dict):
            ids.append(id(v))
            children = v.values()
        elif isinstance(v, list):
            ids.append(id(v))
            children = iter(v)
        else:
            return

        for child in children:
            walk(child)

    walk(value)

    return ids


class FilterModule:
    def filters(self):
        return {'hostref_ids': hostref_ids}
