# -*- coding: utf-8 -*-
# Copyright: Contributors to the Ansible project
# Simplified BSD License (see licenses/simplified_bsd.txt or https://opensource.org/licenses/BSD-2-Clause)

from __future__ import annotations

import pytest

from ansible.module_utils.parsing.docs_to_spec import (
    get_options_from_doc,
    get_restrictions_from_doc,
    option_to_spec,
    restriction_to_spec,
    validate_spec,
)


def test_option_to_spec_copies_known_keys() -> None:
    option = {
        'type': 'str',
        'required': True,
        'default': 'x',
        'choices': ['x', 'y'],
        'aliases': ['thing'],
        'no_log': False,
        'description': 'not part of the argspec',
    }

    spec = option_to_spec(option)

    assert spec == {
        'type': 'str',
        'required': True,
        'default': 'x',
        'choices': ['x', 'y'],
        'aliases': ['thing'],
        'no_log': False,
    }


def test_option_to_spec_choices_mapping() -> None:
    # choices are allowed to be documented as a mapping of choice to the description of that choice
    spec = option_to_spec({'type': 'str', 'choices': {'present': 'The thing exists.', 'absent': 'The thing does not exist.'}})

    assert spec['choices'] == ['present', 'absent']


def test_option_to_spec_suboptions() -> None:
    option = {
        'type': 'dict',
        'suboptions': {
            'name': {'type': 'str', 'default': 'default-name'},
            'value': {'type': 'int'},
        },
    }

    spec = option_to_spec(option)

    assert spec['options'] == {
        'name': {'type': 'str', 'default': 'default-name'},
        'value': {'type': 'int'},
    }
    assert spec['apply_defaults'] is True


def test_option_to_spec_deprecation() -> None:
    seen = []

    option_to_spec({'type': 'str', 'deprecated': {'removed_in': '1.0', 'why': 'because'}}, deprecate=lambda **kwargs: seen.append(kwargs))

    assert seen == [{'removed_in': '1.0', 'why': 'because'}]


@pytest.mark.parametrize(("restriction", "expected"), [
    ({'exclusive': ['a', 'b']}, ('mutually_exclusive', ['a', 'b'])),
    ({'exclusive': 'a, b'}, ('mutually_exclusive', ['a', 'b'])),
    ({'together': ['a', 'b']}, ('required_together', ['a', 'b'])),
    ({'one_of': 'a,b'}, ('required_one_of', ['a', 'b'])),
    (
        {'required': ['a', 'b'], 'if': 'x', 'equals': 'y'},
        ('required_if', ['x', 'y', ['a', 'b']]),
    ),
    (
        {'required': 'x', 'by': ['b', 'c']},
        ('required_by', {'x': ['b', 'c']}),
    ),
])
def test_restriction_to_spec(restriction: dict, expected: tuple[str, object]) -> None:
    assert restriction_to_spec(restriction) == expected


@pytest.mark.parametrize("restriction", [
    {},
    {'nope': ['a', 'b']},
    {'exclusive': ['a']},
    {'required': 'x'},
    {'required': 'x', 'if': 'y'},
    {'required': 'x', 'by': 42},
])
def test_restriction_to_spec_invalid(restriction: dict) -> None:
    with pytest.raises(TypeError):
        restriction_to_spec(restriction)


def test_get_options_from_doc() -> None:
    assert get_options_from_doc({
        'b': {'type': 'int'},
        'a': {'type': 'str', 'required': True},
    }) == {
        'a': {'type': 'str', 'required': True},
        'b': {'type': 'int'},
    }


def test_get_restrictions_from_doc_accumulates() -> None:
    restrictions = get_restrictions_from_doc([
        {'exclusive': ['a', 'b']},
        {'exclusive': ['c', 'd']},
        {'together': ['e', 'f']},
        {'required': 'x', 'by': ['b', 'c']},
        {'required': 'y', 'by': ['d']},
    ])

    assert restrictions == {
        'mutually_exclusive': [['a', 'b'], ['c', 'd']],
        'required_together': [['e', 'f']],
        'required_by': {'x': ['b', 'c'], 'y': ['d']},
    }


def test_get_restrictions_from_doc_none() -> None:
    assert get_restrictions_from_doc(None) == {}


def test_validate_spec_success() -> None:
    argspec = get_options_from_doc({
        'a': {'type': 'str'},
        'b': {'type': 'str'},
    })
    restrictions = get_restrictions_from_doc([
        {'exclusive': ['a', 'b']},
    ])

    result = validate_spec(argspec, restrictions, {'a': 'value'})

    assert result.error_messages == []
    assert result.validated_parameters['a'] == 'value'


def test_validate_spec_failure() -> None:
    argspec = get_options_from_doc({
        'a': {'type': 'str'},
        'b': {'type': 'str'},
    })
    restrictions = get_restrictions_from_doc([
        {'exclusive': ['a', 'b']},
    ])

    result = validate_spec(argspec, restrictions, {'a': 'value', 'b': 'other'})

    assert result.error_messages
