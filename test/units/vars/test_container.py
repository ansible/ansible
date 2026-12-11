# Copyright (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import copy

from unittest import mock

import pytest

from ansible._internal._datatag._tags import TrustedAsTemplate
from ansible._internal._templating._engine import TemplateEngine
from ansible.vars.container import VarsContainer


TRUST = TrustedAsTemplate()


def test_layers_use_chainmap_precedence() -> None:
    """Layers are ordered by precedence, with the most recently added layer winning."""
    container = VarsContainer({'a': 1, 'b': 2})
    container.update({'b': 20, 'c': 30})
    container.update({'c': 300})

    assert container['a'] == 1
    assert container['b'] == 20
    assert container['c'] == 300
    assert container.maps == [{'c': 300}, {'b': 20, 'c': 30}, {'a': 1, 'b': 2}]


def test_dict_equivalence() -> None:
    """Lookups, views and dunder methods behave like a dict containing the merged layers."""
    container = VarsContainer({'a': 1}, {'b': 2}, {'a': 3})

    # maps are ordered from highest to lowest precedence, so the first map wins
    expected = {'a': 1, 'b': 2}

    assert dict(container) == expected
    assert set(container.keys()) == set(expected)
    assert set(container.values()) == set(expected.values())
    assert set(container.items()) == set(expected.items())
    assert set(container) == set(expected)
    assert len(container) == len(expected)
    assert 'a' in container and 'missing' not in container
    assert container.get('missing') is None
    assert container.get('missing', 'default') == 'default'


def test_initial_mappings_are_not_shared() -> None:
    """Mutating a source mapping after construction must not change the container."""
    data = {'a': 1}
    container = VarsContainer(data)

    data['a'] = 2
    data['b'] = 3

    assert dict(container) == {'a': 1}


def test_copy_is_isolated() -> None:
    """A copy shares layers until either container changes a value."""
    container = VarsContainer({'a': 1, 'b': 2})
    # materialize the flat view before copying, to ensure the copy reuses it safely
    assert dict(container) == {'a': 1, 'b': 2}

    duplicate = container.copy()

    duplicate['a'] = 10
    duplicate['c'] = 30

    assert dict(container) == {'a': 1, 'b': 2}
    assert dict(duplicate) == {'a': 10, 'b': 2, 'c': 30}

    container['b'] = 20

    assert dict(container) == {'a': 1, 'b': 20}
    assert dict(duplicate) == {'a': 10, 'b': 2, 'c': 30}


def test_copy_module_is_isolated() -> None:
    """`copy.copy` uses the same copy-on-write behavior as `.copy()`."""
    container = VarsContainer({'a': 1})
    duplicate = copy.copy(container)

    duplicate['a'] = 2

    assert container['a'] == 1
    assert duplicate['a'] == 2


def test_new_child_does_not_modify_parent() -> None:
    """A child layer does not leak into the parent container."""
    container = VarsContainer({'a': 1})
    child = container.new_child({'a': 2, 'b': 3})

    assert child['a'] == 2
    assert child['b'] == 3
    assert dict(container) == {'a': 1}


def test_union_operators() -> None:
    """Union operators mirror dict behavior, with the left/right precedence of dict unions."""
    container = VarsContainer({'a': 1, 'b': 2})

    assert dict(container | {'a': 10, 'c': 30}) == {'a': 10, 'b': 2, 'c': 30}
    assert dict({'a': 10, 'c': 30} | container) == {'a': 1, 'b': 2, 'c': 30}
    assert dict(container) == {'a': 1, 'b': 2}

    updated = VarsContainer({'a': 1})
    updated |= {'a': 2, 'b': 3}

    assert dict(updated) == {'a': 2, 'b': 3}


def test_delete_and_pop_remove_all_layers() -> None:
    """Deleting or popping a key removes it from every layer, matching dict semantics."""
    container = VarsContainer({'a': 1, 'b': 2}, {'a': 10})

    del container['a']

    assert 'a' not in container
    assert dict(container) == {'b': 2}

    assert container.pop('b') == 2
    assert 'b' not in container
    assert container.pop('missing', 'default') == 'default'

    with pytest.raises(KeyError):
        del container['missing']


def test_clear() -> None:
    container = VarsContainer({'a': 1})
    container.clear()

    assert dict(container) == {}
    assert len(container) == 0
    assert list(container) == []


def test_update_merge_hash_behaviour() -> None:
    """``DEFAULT_HASH_BEHAVIOUR = merge`` recursively merges nested mappings instead of replacing them."""
    container = VarsContainer({'a': {'x': 1, 'y': 2}})

    with mock.patch('ansible.constants.DEFAULT_HASH_BEHAVIOUR', 'merge'):
        container.update({'a': {'y': 20, 'z': 30}})

    assert container['a'] == {'x': 1, 'y': 20, 'z': 30}


def test_flat_view_cache_invalidation() -> None:
    """The cached flat view always reflects the current layers."""
    container = VarsContainer({'a': 1})
    assert container._get_flat() is container._get_flat()  # cached

    container.update({'b': 2})
    assert dict(container) == {'a': 1, 'b': 2}

    container['c'] = 3
    assert dict(container) == {'a': 1, 'b': 2, 'c': 3}

    del container['a']
    assert dict(container) == {'b': 2, 'c': 3}

    container |= {'d': 4}
    assert dict(container) == {'b': 2, 'c': 3, 'd': 4}

    container.clear()
    assert dict(container) == {}


def test_views_are_snapshots_of_the_flat_view() -> None:
    """Materialized views keep working if the container is modified during iteration."""
    container = VarsContainer({'a': 1})
    items = container.items()

    container['b'] = 2

    assert dict(items) == {'a': 1}
    assert dict(container.items()) == {'a': 1, 'b': 2}


@pytest.mark.parametrize('value', [1, 'value', ['a'], {'b': 'c'}])
def test_templating_uses_all_layers(value: object) -> None:
    """Templating resolves values from every layer, applying layer precedence."""
    container = VarsContainer({'a': 'shadowed', 'value': value})
    container.update({'a': 'winner'})
    templar = TemplateEngine(variables=container)

    assert templar.template(TRUST.tag('{{ a }}')) == 'winner'
    assert templar.template(TRUST.tag('{{ value }}')) == value


def test_templating_sees_mutations() -> None:
    """Caching the flat view must not hide changes made to the container."""
    container = VarsContainer({'a': 1})
    templar = TemplateEngine(variables=container)

    assert templar.template(TRUST.tag('{{ a }}')) == 1

    container['a'] = 2

    assert templar.template(TRUST.tag('{{ a }}')) == 2


def test_flattened_to_single_layer_for_templating() -> None:
    """Templating consumes the container as a single layer instead of walking every layer on each access."""
    from ansible._internal._templating._jinja_bits import _flatten_and_lazify_vars
    from ansible._internal._templating._engine import TemplateOptions
    from ansible._internal._templating._utils import TemplateContext

    container = VarsContainer({'a': 1}, {'b': 2}, {'c': 3})
    templar = TemplateEngine(variables=container)

    with TemplateContext(template_value='', templar=templar, options=TemplateOptions.DEFAULT):
        assert len(list(_flatten_and_lazify_vars(container))) == 1
