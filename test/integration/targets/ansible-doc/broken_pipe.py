"""Test ansible-doc behavior on broken pipes."""

from __future__ import annotations

import os
import subprocess
import sys

# distinct exit code for uncaught exceptions when stderr is also broken
UNCAUGHT_EXCEPTION = 99

ANSIBLE_DOC = f"""
import os
import sys

sys.excepthook = lambda *args: os._exit({UNCAUGHT_EXCEPTION})

from ansible.cli.doc import main

main(['ansible-doc', *sys.argv[1:]])
"""


def run_without_reader(args: list[str], merge_stderr: bool, unbuffered: bool) -> subprocess.CompletedProcess[str]:
    read_fd, write_fd = os.pipe()
    os.close(read_fd)

    try:
        return subprocess.run(
            [sys.executable, '-c', ANSIBLE_DOC, *args],
            stdout=write_fd,
            stderr=write_fd if merge_stderr else subprocess.PIPE,
            env=os.environ | {
                'ANSIBLE_DEVEL_WARNING': '1',  # disabled by ansible-test
                'PYTHONUNBUFFERED': '1' if unbuffered else '',
            },
            text=True,
            check=False,
        )
    finally:
        os.close(write_fd)


def main() -> None:
    cases = (
        (['--list'], False, True),
        (['--type', 'keyword', 'become'], False, False),
        (['--help'], False, False),
        (['-v'], False, False),  # flush fails after error on stderr
        ([], True, True),  # error write to stderr fails
    )

    for args, merge_stderr, unbuffered in cases:
        result = run_without_reader(args, merge_stderr, unbuffered)
        stderr = result.stderr or ''

        assert result.returncode == 1, f'{args=} {merge_stderr=} {unbuffered=} {result=}'
        assert 'Broken pipe' not in stderr and 'Traceback' not in stderr, f'{args=} {merge_stderr=} {unbuffered=} {result=}'


if __name__ == '__main__':
    main()
