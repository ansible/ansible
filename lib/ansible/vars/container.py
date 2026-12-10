# Copyright (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import typing as _t

from collections import ChainMap
from collections.abc import Mapping, MutableMapping

from ansible import constants as C

__all__ = ['VarsContainer']


class VarsContainer(ChainMap):
    """
    dict compatible chainmap
    """

    def __init__(self, *maps: Mapping[str, _t.Any]) -> None:
        # take ownership of the provided mappings, so they are never modified by this container
        super().__init__(*[dict(m) for m in maps])

    @classmethod
    def _from_layers(cls, layers: _t.Iterable[MutableMapping[str, _t.Any]]) -> VarsContainer:
        result = cls.__new__(cls)
        result.maps = list(layers) or [{}]

        return result

    def copy(self) -> VarsContainer:
        """
        Shallow copy of the container.
        """
        return self._from_layers([self.maps[0].copy(), *self.maps[1:]])

    def new_child(self, m: Mapping[str, _t.Any] | None = None, **kwargs: _t.Any) -> VarsContainer:
        layer = {} if m is None else dict(m)

        if kwargs:
            layer.update(kwargs)

        return self._from_layers([layer, *self.maps])

    def __setitem__(self, key: str, value: _t.Any) -> None:
        # layers can be shared with other containers (copy/new_child/|), so copy before writing
        layer = self.maps[0].copy()
        layer[key] = value
        self.maps[0] = layer

    def __delitem__(self, key: str) -> None:
        found = False

        for index, layer in enumerate(self.maps):
            if key not in layer:
                continue

            found = True
            # same as above: never modify a layer in place, it may be shared
            layer = layer.copy()
            del layer[key]
            self.maps[index] = layer

        if not found:
            raise KeyError(key)

    def pop(self, key: str, *default: _t.Any) -> _t.Any:
        try:
            value = self[key]
        except KeyError:
            if default:
                return default[0]
            raise KeyError(key) from None

        del self[key]

        return value

    def _merged(self) -> dict[str, _t.Any]:
        """Return a flat snapshot of the container, ordered from lowest to highest precedence."""
        merged: dict[str, _t.Any] = {}

        for layer in reversed(self.maps):
            merged.update(layer)

        return merged

    # the inherited ChainMap views resolve each key through `__getitem__`, which walks the layers
    # for every key; these build a single flat view instead, which is what iterating the whole
    # container (e.g. building the `vars` magic variable) needs.
    def __iter__(self) -> _t.Iterator[str]:
        return iter(self._merged())

    def keys(self) -> _t.KeysView[str]:
        return self._merged().keys()

    def values(self) -> _t.ValuesView[_t.Any]:
        return self._merged().values()

    def items(self) -> _t.ItemsView[str, _t.Any]:
        return self._merged().items()

    def clear(self) -> None:
        self.maps = [{}]

    def update(self, *args: _t.Any, **kwargs: _t.Any) -> None:
        """Add the given data as a new highest precedence layer, honoring ``DEFAULT_HASH_BEHAVIOUR``."""
        if len(args) > 1:
            raise TypeError(f'update expected at most 1 argument, got {len(args)}')

        if args:
            self._combine(args[0])

        if kwargs:
            self._combine(kwargs)

    def _combine(self, new_data: _t.Any) -> None:
        try:
            layer = dict(new_data)
        except TypeError:
            raise TypeError(
                f'{self.__class__.__name__}.update() argument must be a mapping or an iterable of key/value pairs, '
                f'not {type(new_data).__name__}'
            ) from None

        if not layer:
            return

        if C.DEFAULT_HASH_BEHAVIOUR == 'merge':
            layer = self._merged_layer(layer)

        self.maps.insert(0, layer)

    def _merged_layer(self, layer: dict[str, _t.Any]) -> dict[str, _t.Any]:
        """Return a copy of `layer` with mapping values merged into the values already present in this container."""
        from ansible.utils.vars import merge_hash  # avoid a circular import at module load time

        merged = {}

        for key, value in layer.items():
            if isinstance(value, MutableMapping):
                try:
                    existing = self[key]
                except KeyError:
                    pass
                else:
                    if isinstance(existing, MutableMapping):
                        value = merge_hash(existing, value)

            merged[key] = value

        return merged

    def __ior__(self, other: _t.Any) -> VarsContainer:
        self.update(other)

        return self

    def __or__(self, other: _t.Any) -> VarsContainer:
        if not isinstance(other, Mapping):
            return NotImplemented

        result = self.copy()
        result.update(other)

        return result

    def __ror__(self, other: _t.Any) -> VarsContainer:
        if not isinstance(other, Mapping):
            return NotImplemented

        result = self.copy()
        result.maps.append(dict(other))

        return result
