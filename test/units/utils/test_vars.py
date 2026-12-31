# (c) 2012-2014, Michael DeHaan <michael.dehaan@gmail.com>
# (c) 2015, Toshio Kuraotmi <tkuratomi@ansible.com>
#
# This file is part of Ansible
#
# Ansible is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Ansible is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Ansible.  If not, see <http://www.gnu.org/licenses/>.

from __future__ import annotations

import typing as t
import unittest
from collections import defaultdict
from unittest import mock

import pytest

if t.TYPE_CHECKING:
    import pytest_mock as pt_mock

from ansible import context
from ansible._internal._datatag._tags import Origin
from ansible.errors import AnsibleError, AnsibleOptionsError
from ansible.parsing.dataloader import DataLoader
from ansible.parsing.vault import EncryptedString
from ansible.utils.context_objects import CLIArgs
from ansible.utils.vars import combine_vars, display, load_extra_vars, merge_hash, transform_to_native_types
from units.mock.vault_helper import VaultTestHelper


class TestVariableUtils(unittest.TestCase):
    combine_vars_merge_data = (
        dict(
            a=dict(a=1),
            b=dict(b=2),
            result=dict(a=1, b=2),
        ),
        dict(
            a=dict(a=1, c=dict(foo='bar')),
            b=dict(b=2, c=dict(baz='bam')),
            result=dict(a=1, b=2, c=dict(foo='bar', baz='bam'))
        ),
        dict(
            a=defaultdict(a=1, c=defaultdict(foo='bar')),
            b=dict(b=2, c=dict(baz='bam')),
            result=defaultdict(a=1, b=2, c=defaultdict(foo='bar', baz='bam'))
        ),
    )
    combine_vars_replace_data = (
        dict(
            a=dict(a=1),
            b=dict(b=2),
            result=dict(a=1, b=2)
        ),
        dict(
            a=dict(a=1, c=dict(foo='bar')),
            b=dict(b=2, c=dict(baz='bam')),
            result=dict(a=1, b=2, c=dict(baz='bam'))
        ),
        dict(
            a=defaultdict(a=1, c=dict(foo='bar')),
            b=dict(b=2, c=defaultdict(baz='bam')),
            result=defaultdict(a=1, b=2, c=defaultdict(baz='bam'))
        ),
    )

    def test_combine_vars_improper_args(self):
        with mock.patch('ansible.constants.DEFAULT_HASH_BEHAVIOUR', 'replace'):
            with self.assertRaises(AnsibleError):
                combine_vars([1, 2, 3], dict(a=1))
            with self.assertRaises(AnsibleError):
                combine_vars(dict(a=1), [1, 2, 3])

        with mock.patch('ansible.constants.DEFAULT_HASH_BEHAVIOUR', 'merge'):
            with self.assertRaises(AnsibleError):
                combine_vars([1, 2, 3], dict(a=1))
            with self.assertRaises(AnsibleError):
                combine_vars(dict(a=1), [1, 2, 3])

    def test_combine_vars_replace(self):
        with mock.patch('ansible.constants.DEFAULT_HASH_BEHAVIOUR', 'replace'):
            for test in self.combine_vars_replace_data:
                self.assertEqual(combine_vars(test['a'], test['b']), test['result'])

    def test_combine_vars_merge(self):
        with mock.patch('ansible.constants.DEFAULT_HASH_BEHAVIOUR', 'merge'):
            for test in self.combine_vars_merge_data:
                self.assertEqual(combine_vars(test['a'], test['b']), test['result'])

    merge_hash_data = {
        "low_prio": {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "low_value",
                    "list": ["low_value"]
                }
            },
            "b": [1, 1, 2, 3]
        },
        "high_prio": {
            "a": {
                "a'": {
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["high_value"]
                }
            },
            "b": [3, 4, 4, {"5": "value"}]
        }
    }

    def test_merge_hash_simple(self):
        for test in self.combine_vars_merge_data:
            self.assertEqual(merge_hash(test['a'], test['b']), test['result'])

        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["high_value"]
                }
            },
            "b": high['b']
        }
        self.assertEqual(merge_hash(low, high), expected)

    def test_merge_hash_non_recursive_and_list_replace(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = high
        self.assertEqual(merge_hash(low, high, False, 'replace'), expected)

    def test_merge_hash_non_recursive_and_list_keep(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": high['a'],
            "b": low['b']
        }
        self.assertEqual(merge_hash(low, high, False, 'keep'), expected)

    def test_merge_hash_non_recursive_and_list_append(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": high['a'],
            "b": low['b'] + high['b']
        }
        self.assertEqual(merge_hash(low, high, False, 'append'), expected)

    def test_merge_hash_non_recursive_and_list_prepend(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": high['a'],
            "b": high['b'] + low['b']
        }
        self.assertEqual(merge_hash(low, high, False, 'prepend'), expected)

    def test_merge_hash_non_recursive_and_list_append_rp(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": high['a'],
            "b": [1, 1, 2] + high['b']
        }
        self.assertEqual(merge_hash(low, high, False, 'append_rp'), expected)

    def test_merge_hash_non_recursive_and_list_prepend_rp(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": high['a'],
            "b": high['b'] + [1, 1, 2]
        }
        self.assertEqual(merge_hash(low, high, False, 'prepend_rp'), expected)

    def test_merge_hash_recursive_and_list_replace(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["high_value"]
                }
            },
            "b": high['b']
        }
        self.assertEqual(merge_hash(low, high, True, 'replace'), expected)

    def test_merge_hash_recursive_and_list_keep(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["low_value"]
                }
            },
            "b": low['b']
        }
        self.assertEqual(merge_hash(low, high, True, 'keep'), expected)

    def test_merge_hash_recursive_and_list_append(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["low_value", "high_value"]
                }
            },
            "b": low['b'] + high['b']
        }
        self.assertEqual(merge_hash(low, high, True, 'append'), expected)

    def test_merge_hash_recursive_and_list_prepend(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["high_value", "low_value"]
                }
            },
            "b": high['b'] + low['b']
        }
        self.assertEqual(merge_hash(low, high, True, 'prepend'), expected)

    def test_merge_hash_recursive_and_list_append_rp(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["low_value", "high_value"]
                }
            },
            "b": [1, 1, 2] + high['b']
        }
        self.assertEqual(merge_hash(low, high, True, 'append_rp'), expected)

    def test_merge_hash_recursive_and_list_prepend_rp(self):
        low = self.merge_hash_data['low_prio']
        high = self.merge_hash_data['high_prio']
        expected = {
            "a": {
                "a'": {
                    "x": "low_value",
                    "y": "high_value",
                    "z": "high_value",
                    "list": ["high_value", "low_value"]
                }
            },
            "b": high['b'] + [1, 1, 2]
        }
        self.assertEqual(merge_hash(low, high, True, 'prepend_rp'), expected)


def test_transform_to_native_types() -> None:
    """Verify that transform_to_native_types results in native types for both keys and values, with default redaction."""
    value = {
        Origin(description="blah").tag("tagged_key"): Origin(description="blah").tag("value with tagged key"),
        # use a bogus EncryptedString instance with no VaultSecretsContext active; ensures that transform with redaction does not attempt decryption
        "redact_this": EncryptedString(ciphertext="bogus")
    }

    result = transform_to_native_types(value)

    assert result == dict(tagged_key="value with tagged key", redact_this='<redacted>')

    assert all(type(key) is str for key in result.keys())  # pylint: disable=unidiomatic-typecheck
    assert all(type(value) is str for value in result.values())  # pylint: disable=unidiomatic-typecheck


def test_transform_to_native_types_unredacted(_vault_secrets_context: None) -> None:
    """Verify that transform with redaction disabled returns a plain string decrypted value."""
    plaintext = "hello"
    value = dict(enc=VaultTestHelper.make_encrypted_string(plaintext))
    result = transform_to_native_types(value, redact=False)

    assert result == dict(enc=plaintext)
    assert all(type(key) is str for key in result.keys())  # pylint: disable=unidiomatic-typecheck
    assert all(type(value) is str for value in result.values())  # pylint: disable=unidiomatic-typecheck


@pytest.fixture
def _extra_vars_cache() -> t.Generator[None, None, None]:
    """Isolate the memoization cache used by load_extra_vars, restoring any previously cached value afterwards."""
    cached = load_extra_vars.__dict__.pop('extra_vars', None)

    yield

    load_extra_vars.__dict__.pop('extra_vars', None)

    if cached is not None:
        load_extra_vars.__dict__['extra_vars'] = cached


@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_caches_empty_result(mocker: pt_mock.MockerFixture) -> None:
    """Verify an empty result is cached, so parsing and any warnings happen once per process, not once per caller."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': [' ']}))
    mock_warning = mocker.patch.object(display, 'warning')

    # whitespace-only extra vars parse to an empty mapping with a warning
    assert load_extra_vars(DataLoader()) == {}
    assert load_extra_vars(DataLoader()) == {}

    # the warning must fire exactly once, not once per call
    assert mock_warning.call_count == 1


@pytest.mark.parametrize('extra_vars', (
    'bad var as string',  # free-form data only, no k=v at all
    r'a\=b',  # only escaped equals, so nothing can be split into k=v
), ids=(
    'free-form',
    'escaped-equals',
))
@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_invalid_data(extra_vars: str, mocker: pt_mock.MockerFixture) -> None:
    """Verify extra vars with no usable k=v data are rejected instead of creating a _raw_params variable."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': [extra_vars]}))

    with pytest.raises(AnsibleOptionsError, match=r'^Invalid extra vars data supplied: ') as error:
        load_extra_vars(DataLoader())

    # the error must tell the user which formats are actually usable
    help_text = error.value._help_text
    assert help_text is not None
    assert 'key=value' in help_text
    assert 'YAML/JSON mapping' in help_text


@pytest.mark.parametrize('extra_vars, expected', (
    ('_raw_params=explicit', dict(_raw_params='explicit')),
    ('valid=var _raw_params=explicit', dict(valid='var', _raw_params='explicit')),
    ('_raw_params="quoted value"', dict(_raw_params='quoted value')),
), ids=(
    'only-reserved-name',
    'along-other-data',
    'quoted-value',
))
@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_explicit_reserved_name(
    extra_vars: str, expected: dict[str, t.Any], mocker: pt_mock.MockerFixture
) -> None:
    """Verify '_raw_params' is usable as a variable name when it is assigned explicitly, it is only reserved for free-form data."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': [extra_vars]}))
    mock_warning = mocker.patch.object(display, 'warning')

    assert load_extra_vars(DataLoader()) == expected

    assert mock_warning.call_count == 0


@pytest.mark.parametrize('extra_vars', (
    '_raw_params=explicit junk',  # free-form data with no other usable data
    'valid=var _raw_params=explicit junk',  # free-form data alongside usable data
), ids=(
    'no-other-data',
    'with-other-data',
))
@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_ambiguous_reserved_name(extra_vars: str, mocker: pt_mock.MockerFixture) -> None:
    """Verify extra vars where free-form data replaces an explicitly assigned '_raw_params' value are rejected as ambiguous."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': [extra_vars]}))

    with pytest.raises(AnsibleOptionsError, match=r'^Invalid extra vars data supplied: '):
        load_extra_vars(DataLoader())


@pytest.mark.parametrize('extra_vars, expected', (
    ('valid=var', dict(valid='var')),
    ('{"valid": "var"}', dict(valid='var')),
    ('  {"valid": "var"}  ', dict(valid='var')),  # surrounding whitespace must not hide the option type
    ('', dict()),  # an empty option is not data, so it is not even warned about
), ids=(
    'key-value',
    'yaml',
    'padded-yaml',
    'empty',
))
@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_valid_data(extra_vars: str, expected: dict[str, t.Any], mocker: pt_mock.MockerFixture) -> None:
    """Verify valid extra vars are used without any warning, which would only be noise."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': [extra_vars]}))
    mock_warning = mocker.patch.object(display, 'warning')

    assert load_extra_vars(DataLoader()) == expected

    assert mock_warning.call_count == 0


@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_partially_invalid_data(mocker: pt_mock.MockerFixture) -> None:
    """Verify unparsable extra vars data is warned about and dropped, while the parseable data is still used."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': ['valid=var inkvalidstring']}))
    mock_warning = mocker.patch.object(display, 'warning')

    assert load_extra_vars(DataLoader()) == dict(valid='var')

    mock_warning.assert_called_once_with("Ignoring unparsable data: 'inkvalidstring'")


@pytest.mark.usefixtures('_extra_vars_cache')
def test_load_extra_vars_whitespace_only(mocker: pt_mock.MockerFixture) -> None:
    """Verify whitespace-only extra vars are warned about instead of being treated as an error."""
    mocker.patch.object(context, 'CLIARGS', CLIArgs({'extra_vars': [' ']}))
    mock_warning = mocker.patch.object(display, 'warning')

    assert load_extra_vars(DataLoader()) == {}

    mock_warning.assert_called_once_with("Ignoring empty extra vars: ' '")
