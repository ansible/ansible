# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

"""Run AnsiballZ payloads through a persistent, pre-warmed interpreter.

Executing a module normally costs a fresh interpreter start plus a re-import of
``ansible.module_utils`` out of the payload zip. That setup is identical for
every task and dominates the cost of cheap modules such as ``file`` or ``stat``.

A helper interpreter imports ``ansible.module_utils`` once and then forks a
child per module execution. The child executes the unmodified AnsiballZ
payload, so module semantics are unchanged: it is still a separate process with
its own global state, and a module that crashes or calls ``os._exit`` cannot
affect any other task.

The helper listens on a unix socket rather than being a child of the caller,
because Ansible forks a new worker process for every task; a helper owned by
the worker would die with it and be started again for the next task. This
mirrors how ``ansible-connection`` keeps network connections alive across
workers. The helper exits on its own once it has been idle, so nothing is left
running after a play finishes.

Processes in the tree:

  helper listener            module_utils imported once
    connection handler       forked per worker, inherits the warm imports
      module child           forked per task, executes the payload and exits
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile

from ansible.module_utils.common.text.converters import to_bytes
from ansible.utils.display import Display

display = Display()

_HEADER = struct.Struct('!I')

#: Give up waiting for a helper we just spawned to create its socket.
_STARTUP_TIMEOUT = 20.0

#: A helper with no connections for this long exits, so a finished play leaves
#: nothing behind.
_IDLE_TIMEOUT = 300.0


def _idle_timeout() -> float:
    """Idle timeout for a helper, overridable so tests need not idle for minutes."""
    return float(os.environ.get('_ANSIBLE_PERSISTENT_MODULE_IDLE_TIMEOUT') or _IDLE_TIMEOUT)


# Source for the helper interpreter. Dependency-free beyond module_utils so it
# runs under any interpreter that can already execute an AnsiballZ payload.
_BOOTSTRAP = r'''
import json, os, socket, struct, sys, tempfile, traceback

# Pre-warm the expensive, identical-for-every-task imports. Deliberately does
# not import any module: this process is the ancestor of every module child, so
# anything imported here would be visible to unrelated tasks forever after.
import ansible.module_utils.basic
import ansible.module_utils._internal._ansiballz._loader

_H = struct.Struct('!I')
SOCKET_PATH, IDLE_TIMEOUT = sys.argv[1], float(sys.argv[2])


def _read(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def _serve(conn):
    """Serve one worker until it disconnects. Runs in a fork of the listener."""
    # A module's payload is identical for every task using it, so keep the
    # compiled code and let the controller address it by digest afterwards.
    cache = {}
    # Reused across tasks: creating and unlinking two temporary files per
    # execution is measurable once the interpreter is already warm.
    so, se = tempfile.TemporaryFile(), tempfile.TemporaryFile()

    def send(rc, out, err):
        head = json.dumps({'rc': rc, 'out': len(out), 'err': len(err)}).encode()
        conn.sendall(_H.pack(len(head)) + head + out + err)

    while True:
        raw = _read(conn, _H.size)
        if raw is None:
            return
        head = json.loads(_read(conn, _H.unpack(raw)[0]))
        try:
            if head['size']:
                payload = _read(conn, head['size'])
                if payload is None:
                    return
                cache[head['key']] = compile(payload, 'AnsiballZ_payload.py', 'exec')
            send(*_run(cache[head['key']], head['env'], so, se))
        except BaseException:
            send(1, b'', traceback.format_exc().encode())


def _exit(code):
    """Leave a module child without running interpreter shutdown.

    os._exit() skips the flush a normal exit performs, and a module writes its
    result to buffered stdout, so flush explicitly or the reply is empty.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except BaseException:
            pass
    os._exit(code)


def _run(code, env, so, se):
    """Fork and execute the payload; return (rc, stdout, stderr).

    Temporary files rather than pipes: a module writing more than a pipe buffer
    would otherwise deadlock against our own waitpid().
    """
    for f in (so, se):
        f.seek(0)
        f.truncate()

    pid = os.fork()
    if pid == 0:
        try:
            os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
            os.dup2(so.fileno(), 1)
            os.dup2(se.fileno(), 2)
            os.environ.update(env)
            exec(code, {'__name__': '__main__', '__file__': 'AnsiballZ_payload.py'})
        except SystemExit as ex:
            _exit(ex.code if isinstance(ex.code, int) else 0)
        except BaseException:
            try:
                traceback.print_exc()
            except BaseException:
                pass
            _exit(1)
        _exit(0)

    _, status = os.waitpid(pid, 0)
    rc = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
    so.seek(0)
    se.seek(0)
    return rc, so.read(), se.read()


def main():
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    # Bind to a private name and rename into place, so a connecting worker
    # never sees a socket that is not yet accepting.
    tmp_path = SOCKET_PATH + '.%d' % os.getpid()
    listener.bind(tmp_path)
    os.chmod(tmp_path, 0o600)
    listener.listen(64)
    try:
        os.rename(tmp_path, SOCKET_PATH)
    except OSError:
        os.unlink(tmp_path)
        return
    listener.settimeout(IDLE_TIMEOUT)

    children = set()
    try:
        while True:
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                return
            # Fork a handler so several workers can be served at once; it
            # inherits the warm imports at no cost.
            pid = os.fork()
            if pid == 0:
                listener.close()
                try:
                    _serve(conn)
                except BaseException:
                    pass
                os._exit(0)
            conn.close()
            children.add(pid)
            for done in [p for p in children if os.waitpid(p, os.WNOHANG)[0]]:
                children.discard(done)
    finally:
        try:
            os.unlink(SOCKET_PATH)
        except OSError:
            pass


main()
'''


class PersistentModuleRunnerError(Exception):
    """The helper interpreter could not be started or spoke an unexpected dialect."""


def _socket_dir() -> str:
    path = os.path.join(os.path.expanduser('~'), '.ansible', 'pmr')
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def _socket_path(interpreter: str) -> str:
    # Keyed by interpreter and uid so distinct interpreters, and distinct users
    # on a shared machine, never share a helper.
    key = hashlib.sha256(f'{os.getuid()}:{os.path.realpath(interpreter)}'.encode()).hexdigest()[:16]
    return os.path.join(_socket_dir(), f'{key}.sock')


class PersistentModuleRunner:
    """A connection to a pre-warmed interpreter that forks one child per execution."""

    def __init__(self, interpreter: str) -> None:
        self.interpreter = interpreter
        self._cached: set[str] = set()
        self._path = _socket_path(interpreter)
        self._sock = self._connect_or_spawn()

    def _try_connect(self) -> socket.socket | None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(self._path)
            return sock
        except OSError:
            sock.close()
            return None

    def _connect_or_spawn(self) -> socket.socket:
        if (sock := self._try_connect()) is not None:
            return sock

        # Workers start concurrently and would otherwise each spawn a listener,
        # with all but the last orphaned until their idle timeout. Serialize
        # spawning, and re-check once the lock is held: the winner may already
        # have published a usable socket while this process was waiting.
        with open(self._path + '.lock', 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)

            if (sock := self._try_connect()) is not None:
                return sock

            return self._spawn()

    def _spawn(self) -> socket.socket:
        display.vvv(f'starting persistent module interpreter: {self.interpreter}')

        stderr = tempfile.TemporaryFile()
        try:
            # start_new_session detaches the helper, so it survives the worker
            # process that happened to start it.
            proc = subprocess.Popen(
                [self.interpreter, '-c', _BOOTSTRAP, self._path, str(_idle_timeout())],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr,
                start_new_session=True,
                close_fds=True,
            )
        except OSError as ex:
            stderr.close()
            raise PersistentModuleRunnerError(f'cannot start {self.interpreter!r}: {ex}') from ex

        deadline = _monotonic() + _STARTUP_TIMEOUT
        while _monotonic() < deadline:
            if (sock := self._try_connect()) is not None:
                stderr.close()
                return sock
            if (rc := proc.poll()) is not None:
                stderr.seek(0)
                detail = stderr.read().decode(errors='replace').strip()
                stderr.close()
                raise PersistentModuleRunnerError(
                    f'helper interpreter exited with {rc} before accepting connections: {detail}')
            _sleep(0.01)

        stderr.close()
        raise PersistentModuleRunnerError('timed out waiting for the helper interpreter')

    def execute(self, payload: bytes, env: dict[str, str]) -> tuple[int, bytes, bytes]:
        """Execute an AnsiballZ payload in a forked child, returning (rc, stdout, stderr)."""
        # The payload is identical for every task using this module, so ship it
        # once and address it by digest thereafter.
        key = hashlib.sha256(payload).hexdigest()
        resend = key not in self._cached
        head = json.dumps({'key': key, 'size': len(payload) if resend else 0, 'env': env}).encode()

        try:
            self._sock.sendall(_HEADER.pack(len(head)) + head + (payload if resend else b''))
            self._cached.add(key)

            reply = json.loads(self._read_exact(_HEADER.unpack(self._read_exact(_HEADER.size))[0]))
            return reply['rc'], self._read_exact(reply['out']), self._read_exact(reply['err'])
        except (OSError, ValueError) as ex:
            raise PersistentModuleRunnerError(f'persistent module execution failed: {ex}') from ex

    def _read_exact(self, size: int) -> bytes:
        buf = b''
        while len(buf) < size:
            chunk = self._sock.recv(size - len(buf))
            if not chunk:
                raise PersistentModuleRunnerError('helper interpreter closed the connection')
            buf += chunk
        return buf

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


class PersistentModuleRunnerPool:
    """Keeps one runner per interpreter for the lifetime of a connection."""

    def __init__(self) -> None:
        self._runners: dict[str, PersistentModuleRunner] = {}

    def get(self, interpreter: str) -> PersistentModuleRunner:
        if (runner := self._runners.get(interpreter)) is None:
            runner = self._runners[interpreter] = PersistentModuleRunner(interpreter)
        return runner

    def discard(self, interpreter: str) -> None:
        if (runner := self._runners.pop(interpreter, None)) is not None:
            runner.close()

    def close(self) -> None:
        for runner in self._runners.values():
            runner.close()
        self._runners.clear()


def interpreter_matches_controller(interpreter: str) -> bool:
    """Is this the very interpreter the controller is running under?

    The payload's bundled ``module_utils`` is only interchangeable with the
    pre-imported one when both come from the same Ansible installation.
    Anything less certain must fall back to a fresh process.
    """
    try:
        return os.path.samefile(interpreter, sys.executable)
    except OSError:
        return False


def env_string_to_dict(environment_string: str) -> dict[str, str] | None:
    """Parse the ``K=V K=V`` prefix Ansible builds for a module command.

    Returns ``None`` if anything is not a plain assignment, so callers fall back
    rather than silently dropping part of the environment.
    """
    env: dict[str, str] = {}

    for token in (environment_string or '').split():
        key, sep, value = token.partition('=')
        if not sep or not key:
            return None
        env[key] = to_bytes(value, errors='surrogate_or_strict').decode(errors='surrogateescape')

    return env


def _monotonic() -> float:
    import time
    return time.monotonic()


def _sleep(seconds: float) -> None:
    import time
    time.sleep(seconds)


__all__ = (
    'PersistentModuleRunner',
    'PersistentModuleRunnerError',
    'PersistentModuleRunnerPool',
    'env_string_to_dict',
    'interpreter_matches_controller',
)
