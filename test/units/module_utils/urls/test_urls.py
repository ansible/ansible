# -*- coding: utf-8 -*-
# (c) 2018 Matt Martz <matt@sivel.net>
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

from email.message import Message
from unittest.mock import MagicMock

import pytest

from ansible.module_utils import urls


def test_basic_auth_header():
    header = urls.basic_auth_header('user', 'passwd')
    assert header == b'Basic dXNlcjpwYXNzd2Q='


def test_ParseResultDottedDict():
    url = 'https://ansible.com/blog'
    parts = urls.urlparse(url)
    dotted_parts = urls.ParseResultDottedDict(parts._asdict())
    assert parts[0] == dotted_parts.scheme

    assert dotted_parts.as_list() == list(parts)


def test_unix_socket_patch_httpconnection_connect(mocker):
    unix_conn = mocker.patch.object(urls.UnixHTTPConnection, 'connect')
    conn = urls.http.client.HTTPConnection('ansible.com')
    with urls.unix_socket_patch_httpconnection_connect():
        conn.connect()
    assert unix_conn.call_count == 1


def _mock_response(url=None, content_disposition=None):
    response = MagicMock()
    # a real Message so the content-disposition header is actually parsed
    response.headers = Message()
    if content_disposition is not None:
        response.headers['content-disposition'] = content_disposition
    response.geturl.return_value = url
    return response


@pytest.mark.parametrize(
    ('url', 'expected'),
    [
        pytest.param('https://example.com/path/file.txt', 'file.txt', id='plain-path'),
        pytest.param('https://example.com/path/file%20name.txt', 'file name.txt', id='encoded-space'),
        pytest.param('https://example.com/foo/%2e%2e%2fetc%2fpasswd', 'passwd', id='encoded-traversal'),
        pytest.param('https://example.com/foo/..%2f..%2fetc%2fpasswd', 'passwd', id='partially-encoded-traversal'),
        pytest.param('http://ansible.com/a/%2e%2e%2f%2e%2e%2fetc%2fpasswd', 'passwd', id='encoded-traversal-with-prefix'),
        pytest.param('https://example.com/%2e%2e', '..', id='encoded-dotdot'),
        # only a single decode pass, so this stays a literal (separator-free) name
        pytest.param('https://example.com/%252e%252e%252fpasswd', '%2e%2e%2fpasswd', id='double-encoded-traversal'),
        pytest.param('https://example.com/', None, id='root-path'),
        pytest.param('https://example.com/path/dirname/', 'dirname', id='trailing-slash'),
    ],
)
def test_get_response_filename_from_url(url, expected):
    assert urls.get_response_filename(_mock_response(url=url)) == expected


@pytest.mark.parametrize(
    ('content_disposition', 'expected'),
    [
        pytest.param('attachment; filename="filename.json"', 'filename.json', id='plain'),
        pytest.param('attachment; filename=report.tar.gz', 'report.tar.gz', id='unquoted'),
        pytest.param('inline; filename="filename.json"', 'filename.json', id='inline'),
        pytest.param('attachment; filename="../passwd"', 'passwd', id='relative-traversal'),
        pytest.param('attachment; filename="/etc/passwd"', 'passwd', id='absolute'),
        # content-disposition filenames are not percent-decoded, so this is a literal name
        pytest.param('attachment; filename="%2e%2e%2fpasswd"', '%2e%2e%2fpasswd', id='encoded-traversal'),
    ],
)
def test_get_response_filename_from_content_disposition(content_disposition, expected):
    # the URL is ignored when content-disposition supplies a filename
    response = _mock_response(url='https://example.com/other.txt', content_disposition=content_disposition)
    assert urls.get_response_filename(response) == expected
