# -*- coding: utf-8 -*-
# (c) 2016, Matt Davis <mdavis@ansible.com>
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

import unittest

import pytest

from ansible.module_utils.json_utils import _filter_non_json_lines


class TestAnsibleModuleExitJson(unittest.TestCase):
    single_line_json_dict = u"""{"key": "value", "olá": "mundo"}"""
    single_line_json_array = u"""["a","b","c"]"""
    multi_line_json_dict = u"""{
"key":"value"
}"""
    multi_line_json_array = u"""[
"a",
"b",
"c"]"""

    all_inputs = [
        single_line_json_dict,
        single_line_json_array,
        multi_line_json_dict,
        multi_line_json_array
    ]

    junk = [u"single line of junk", u"line 1/2 of junk\nline 2/2 of junk"]

    unparsable_cases = (
        u'No json here',
        u'"olá": "mundo"',
        u'{"No json": "ending"',
        u'{"wrong": "ending"]',
        u'["wrong": "ending"}',
    )

    def test_just_json(self):
        for i in self.all_inputs:
            filtered, warnings = _filter_non_json_lines(i)
            self.assertEqual(filtered, i)
            self.assertEqual(warnings, [])

    def test_leading_junk(self):
        for i in self.all_inputs:
            for j in self.junk:
                filtered, warnings = _filter_non_json_lines(j + "\n" + i)
                self.assertEqual(filtered, i)
                self.assertEqual(warnings, [])

    def test_trailing_junk(self):
        for i in self.all_inputs:
            for j in self.junk:
                filtered, warnings = _filter_non_json_lines(i + "\n" + j)
                self.assertEqual(filtered, i)
                self.assertEqual(warnings, [u"Module invocation had junk after the JSON data: %s" % j.strip()])

    def test_leading_and_trailing_junk(self):
        for i in self.all_inputs:
            for j in self.junk:
                filtered, warnings = _filter_non_json_lines("\n".join([j, i, j]))
                self.assertEqual(filtered, i)
                self.assertEqual(warnings, [u"Module invocation had junk after the JSON data: %s" % j.strip()])

    def test_unparsable_filter_non_json_lines(self):
        for i in self.unparsable_cases:
            self.assertRaises(
                ValueError,
                _filter_non_json_lines,
                data=i
            )


# pam_systemd (systemd >= v257) writes these directly to the TTY around module output when
# become over ssh allocates one, so they can show up as trailing junk in module results.
# https://github.com/ansible/ansible/issues/86122
OSC_3008_END = u'\x1b]3008;end=ff18d619742f49ffb162357d5b4f42e1\x1b\\'
OSC_3008_START = (
    u'\x1b]3008;start=bed86fab93af4328bbed0a1224af6d40;type=session;user=root;hostname=zeta;'
    u'machineid=3deb5353d3ba43d08201c136a47ead7b;bootid=d4a3d0fdf2e24fdea6d971ce73f4fbf2;'
    u'pid=1062862;comm=pam_systemd\x1b\\'
)


@pytest.mark.parametrize('osc_sequence', (OSC_3008_END, OSC_3008_START, u'\x1b]0;window title\x07'))
def test_trailing_osc_sequences_produce_no_warning(osc_sequence):
    data = u'{"key": "value"}\n' + osc_sequence

    filtered, warnings = _filter_non_json_lines(data)

    assert filtered == u'{"key": "value"}'
    assert warnings == []


def test_trailing_osc_sequence_among_blank_lines_produces_no_warning():
    data = u'{"key": "value"}\n\n' + OSC_3008_END + u'\n\n'

    filtered, warnings = _filter_non_json_lines(data)

    assert filtered == u'{"key": "value"}'
    assert warnings == []


def test_trailing_osc_sequence_with_other_junk_still_warns():
    trailing = OSC_3008_END + u'\nsome junk'
    data = u'{"key": "value"}\n' + trailing

    filtered, warnings = _filter_non_json_lines(data)

    assert filtered == u'{"key": "value"}'
    assert warnings == [u'Module invocation had junk after the JSON data: %s' % trailing]
