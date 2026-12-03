# -*- coding: utf-8 -*-

# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import annotations

import pytest

from ansible.modules.get_url import extract_filename_from_headers, parse_digest_lines

FILENAME = "sample.txt"


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        pytest.param(
            [
                "2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25 sample.txt",
            ],
            [("2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25", FILENAME)],
            id="single-line-digest-single-space",
        ),
        pytest.param(
            [
                "2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25         sample.txt",
            ],
            [("2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25", FILENAME)],
            id="single-line-digest-multiple-spaces",
        ),
        pytest.param(
            [
                "2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25         .sample.txt",
            ],
            [("2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25", FILENAME)],
            id="single-line-digest-multiple-spaces-with-dot",
        ),
        pytest.param(
            [
                "2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25         *sample.txt",
            ],
            [("2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25", FILENAME)],
            id="single-line-digest-multiple-spaces-with-asterisk",
        ),
        pytest.param(
            [
                "2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25         ./sample.txt",
            ],
            [("2a32d433bf82355a3f78318a5affa21866c9a98b151785494b386e6b08f40b25", FILENAME)],
            id="single-line-digest-multiple-spaces-with-dot-and-slash",
        ),
        pytest.param(
            [
                "a97e6837f60cec6da4491bab387296bbcd72bdba",
            ],
            [("a97e6837f60cec6da4491bab387296bbcd72bdba", FILENAME)],
            id="single-line-digest",
        ),
        pytest.param(
            [
                "a97e6837f60cec6da4491bab387296bbcd72bdba  sample.txt",
            ],
            [("a97e6837f60cec6da4491bab387296bbcd72bdba", FILENAME)],
            id="GNU-style-digest",
        ),
        pytest.param(
            [
                "SHA256 (sample.txt) = b1b6ce5073c8fac263a8fc5edfffdbd5dec1980c784e09c5bc69f8fb6056f006.",
            ],
            [
                (
                    "b1b6ce5073c8fac263a8fc5edfffdbd5dec1980c784e09c5bc69f8fb6056f006.",
                    FILENAME,
                )
            ],
            id="BSD-style-digest",
        ),
    ],
)
def test_parse_digest_lines(lines, expected):
    assert parse_digest_lines(filename=FILENAME, lines=lines) == expected


@pytest.mark.parametrize(
    ("content_disposition", "expected"),
    [
        pytest.param('attachment; filename="filename.json"', "filename.json", id="plain"),
        pytest.param("attachment; filename=report.tar.gz", "report.tar.gz", id="unquoted"),
        pytest.param('inline; filename="filename.json"', "filename.json", id="inline"),
        pytest.param('attachment; filename="file name.txt"', "file name.txt", id="space-in-name"),
        pytest.param('attachment; filename="../passwd"', "passwd", id="relative-traversal"),
        pytest.param('attachment; filename="../../etc/passwd"', "passwd", id="nested-relative-traversal"),
        pytest.param('attachment; filename="/etc/passwd"', "passwd", id="absolute"),
        # content-disposition filenames are not percent-decoded, so this is a literal name
        pytest.param('attachment; filename="%2e%2e%2fpasswd"', "%2e%2e%2fpasswd", id="encoded-traversal"),
        # an empty filename param is returned as-is; callers treat any falsy result as "no filename"
        pytest.param('attachment; filename=""', "", id="empty-filename"),
        pytest.param("attachment", None, id="no-filename-param"),
        pytest.param("", None, id="empty-header"),
    ],
)
def test_extract_filename_from_headers(content_disposition, expected):
    assert extract_filename_from_headers({"content-disposition": content_disposition}) == expected


def test_extract_filename_from_headers_missing_header():
    assert extract_filename_from_headers({"content-type": "application/json"}) is None
