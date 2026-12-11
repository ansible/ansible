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
    A dict-compatible chain of variable layers.
    """

    _flat: dict[str, _t.Any] | None
    _owns_top_layer: bool

    def __init__(self, *maps: Mapping[str, _t.Any]) -> None:
        # take ownership of the provided mappings, so they are never modified by this container
        super().__init__(*[dict(m) for m in maps])
        self._flat = None
        self._owns_top_layer = True

    @classmethod
    def _from_layers(
        cls,
        layers: _t.Iterable[MutableMapping[str, _t.Any]],
        *,
        flat: dict[str, _t.Any] | None = None,
        owns_top_layer: bool = True,
    ) -> VarsContainer:
        result = cls.__new__(cls)
        result.maps = list(layers) or [{}]
        result._flat = flat
        result._owns_top_layer = owns_top_layer

        return result

    def copy(self) -> VarsContainer:
        return self._from_layers(self.maps, flat=self._flat, owns_top_layer=False)

    __copy__ = copy

    def new_child(self, m: Mapping[str, _t.Any] | None = None, **kwargs: _t.Any) -> VarsContainer:
        layer = {} if m is None else dict(m)

        if kwargs:
            layer.update(kwargs)

        return self._from_layers([layer, *self.maps])

    def __getitem__(self, key: str) -> _t.Any:
        if (flat := self._flat) is not None:
            return flat[key]

        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        if (flat := self._flat) is not None:
            return key in flat

        return super().__contains__(key)

    def __len__(self) -> int:
        return len(self._flattened_vars())

    def __setitem__(self, key: str, value: _t.Any) -> None:
        if not self._owns_top_layer:
            # the top layer is shared by a copy/new_child/|; copy it before writing
            self.maps[0] = self.maps[0].copy()
            self._owns_top_layer = True

        self.maps[0][key] = value
        self._flat = None

    def __delitem__(self, key: str) -> None:
        found = False

        for index, layer in enumerate(self.maps):
            if key not in layer:
                continue

            found = True

            if index == 0 and self._owns_top_layer:
                del self.maps[0][key]
            else:
                # layers can be shared with other containers (copy/new_child/|), so copy before writing
                layer = layer.copy()
                del layer[key]
                self.maps[index] = layer

                if index == 0:
                    self._owns_top_layer = True

        if not found:
            raise KeyError(key)

        self._flat = None

    def pop(self, key: str, *default: _t.Any) -> _t.Any:
        try:
            value = self[key]
        except KeyError:
            if default:
                return default[0]
            raise KeyError(key) from None

        del self[key]

        return value

    def _flattened_vars(self) -> Mapping[str, _t.Any]:
        """Return the cached flat view of the container, building it on first use."""
        if self._flat is None:
            self._flat = {}

            for layer in reversed(self.maps):
                self._flat.update(layer)

        return self._flat

    # the inherited ChainMap views resolve each key through `__getitem__`, which walks the layers
    # for every key; these build a single flat view instead, which is what iterating the whole
    # container (e.g. building the `vars` magic variable) needs.
    def __iter__(self) -> _t.Iterator[str]:
        return iter(self._flattened_vars())

    def keys(self) -> _t.KeysView[str]:
        return self._flattened_vars().keys()

    def values(self) -> _t.ValuesView[_t.Any]:
        return self._flattened_vars().values()

    def items(self) -> _t.ItemsView[str, _t.Any]:
        return self._flattened_vars().items()

    def clear(self) -> None:
        self.maps = [{}]
        self._flat = {}
        self._owns_top_layer = True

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
        self._flat = None
        self._owns_top_layer = True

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
        result._flat = None

        return result
