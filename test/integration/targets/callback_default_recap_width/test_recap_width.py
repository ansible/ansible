#!/usr/bin/env python
"""Check PLAY RECAP host column alignment on terminals of different widths.

ansible-playbook runs in a pseudo-terminal so it sees a real tty width, with
color on and off. In every recap line the ' : ok=' separator must start at the
same display column: the widest host name, capped at recap_host_max_width and
at least recap_host_min_width. A host name wider than that column is not cut
and pushes its own separator right. The log file recap must match.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile

import pexpect

from ansible.utils.color import text_width

HOSTS = [
    'short',
    'ext-korcsmaros-slk',
    'eic-guacamole-desktop-test-target',
    '零一二三四五六七八九',
]
SGR = re.compile(r'\x1b\[[0-9;]*m')
SEPARATOR = ' : ok='

TTY_COLUMNS = (40, 80, 200)
COLOR_ENVS = {
    'nocolor': {'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_FORCE_COLOR': '0'},
    'color': {'ANSIBLE_NOCOLOR': '0', 'ANSIBLE_FORCE_COLOR': '1'},
    # 256-color codes are longer than named-color codes
    'color256': {'ANSIBLE_NOCOLOR': '0', 'ANSIBLE_FORCE_COLOR': '1',
                 'ANSIBLE_COLOR_OK': 'color34', 'ANSIBLE_COLOR_CHANGED': 'color214', 'ANSIBLE_COLOR_ERROR': 'color196'},
}
# (recap_host_min_width, recap_host_max_width) pairs, run at 80 columns with color
WIDTH_OPTIONS = ((10, None), (50, None), (None, 26), (None, 30), (40, 30))


def recap_columns(lines):
    """Map each host to the display column where ' : ok=' starts."""
    columns = {}
    for line in lines:
        line = SGR.sub('', line)
        if SEPARATOR not in line:
            continue
        field = line[:line.index(SEPARATOR)]
        columns[field.rstrip()] = text_width(field)
    return columns


def check(name, columns, expected_width):
    assert sorted(columns) == sorted(HOSTS), '%s: recap hosts %r' % (name, sorted(columns))
    expected = {host: max(expected_width, text_width(host)) for host in HOSTS}
    assert columns == expected, '%s: expected %r, got %r' % (name, expected, columns)


def run(tty_columns, color_name, min_width, max_width, args):
    env = dict(os.environ, ANSIBLE_STDOUT_CALLBACK='default', ANSIBLE_NOCOWS='1', TERM='xterm-256color')
    env.update(COLOR_ENVS[color_name])
    for var, value in (('ANSIBLE_RECAP_HOST_MIN_WIDTH', min_width), ('ANSIBLE_RECAP_HOST_MAX_WIDTH', max_width)):
        env.pop(var, None)
        if value is not None:
            env[var] = str(value)

    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, 'ansible.log')
        env['ANSIBLE_LOG_PATH'] = log_path

        child = pexpect.spawn(
            'ansible-playbook',
            args=['-i', 'inventory', 'recap.yml'] + args,
            env=env,
            dimensions=(24, tty_columns),
            encoding='utf-8',
            timeout=120,
        )
        child.expect(pexpect.EOF)
        child.close()
        screen = child.before.replace('\r', '')

        with open(log_path, encoding='utf-8') as log_file:
            # log lines carry a 'date p=pid u=user n=ansible LEVEL| ' prefix
            log_lines = [line.split('| ', 1)[-1] for line in log_file.read().splitlines()]

    widest = max(text_width(h) for h in HOSTS)
    if max_width is not None:
        widest = min(widest, max_width)
    expected_width = max(26 if min_width is None else min_width, widest)
    name = 'tty=%d %s min_width=%s max_width=%s' % (tty_columns, color_name, min_width, max_width)

    recap = screen[screen.index('PLAY RECAP'):].splitlines()
    check(name + ' screen', recap_columns(recap), expected_width)
    check(name + ' log', recap_columns(log_lines), expected_width)
    print('ok: %s, column %d' % (name, expected_width))


def main():
    args = sys.argv[1:]
    for tty_columns in TTY_COLUMNS:
        for color_name in COLOR_ENVS:
            run(tty_columns, color_name, None, None, args)
    for min_width, max_width in WIDTH_OPTIONS:
        run(80, 'color', min_width, max_width, args)


if __name__ == '__main__':
    main()
