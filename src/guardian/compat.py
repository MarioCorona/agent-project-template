# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Portable process-tree, pipe, lock, and interruption primitives for POSIX and Windows.

Every provider host (Codex, Claude, or a future adapter) goes through these helpers so
platform differences stay in one place. Behavior on POSIX is unchanged from the original
process-group implementation; Windows uses job-free equivalents with the documented limits.
"""

import os
import errno
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time

WINDOWS = os.name == 'nt'
STOP_REQUEST = 'interrupt.request'
LAUNCH_STOP_REQUEST = 'launcher-interrupt.request'
STILL_ACTIVE = 259
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ERROR_ACCESS_DENIED = 5

if WINDOWS:
    import msvcrt
else:
    import fcntl
    import selectors


def boot_identifier():
    """A value stable for the current OS boot, or None when the platform offers none.

    Monotonic clocks are boot-relative, so ledger timestamps are comparable across
    processes only within one boot. Linux exposes `boot_id`; Windows increments the
    prefetcher `BootId` on every start (combined with the machine GUID).
    """
    try:
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except OSError:
        pass
    if WINDOWS:
        try:
            import winreg
            prefetch = r'SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management\PrefetchParameters'
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, prefetch) as key:
                boot, _ = winreg.QueryValueEx(key, 'BootId')
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Cryptography') as key:
                machine, _ = winreg.QueryValueEx(key, 'MachineGuid')
            return str(machine) + ':' + str(boot)
        except OSError:
            pass
    return None


def group_kwargs(own_group=True):
    """Popen arguments that isolate the child from the parent's console interrupts."""
    if not own_group:
        return {}
    if WINDOWS:
        return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session': True}


def resolve_command(command):
    """Resolve the executable portably.

    POSIX relies on the kernel: PATH lookup plus shebang execution. Windows ignores
    shebangs and `CreateProcess` only appends `.exe`, so a Python script found on PATH
    runs under this interpreter and `PATHEXT` entries (e.g. `.cmd` shims) are honored.
    """
    if not WINDOWS or not command:
        return list(command)
    name = command[0]
    located = _locate_windows(name)
    if located is None:
        return list(command)
    if located.suffix.lower() == '.py':
        return [sys.executable, str(located), *command[1:]]
    return [str(located), *command[1:]]


def _locate_windows(name):
    path = Path(name)
    extensions = ['.py'] + [e for e in os.environ.get('PATHEXT', '.COM;.EXE;.BAT;.CMD').split(os.pathsep) if e]
    if path.parent != Path('.') or path.is_absolute():
        for suffix in [''] + extensions:
            candidate = Path(str(path) + suffix)
            if candidate.is_file():
                return candidate
        return None
    for directory in os.environ.get('PATH', '').split(os.pathsep):
        if not directory:
            continue
        for suffix in extensions:
            candidate = Path(directory) / (name + suffix)
            if candidate.is_file():
                return candidate
    located = shutil.which(name)
    return Path(located) if located else None


def popen(command, own_group=True, **kwargs):
    return subprocess.Popen(resolve_command(command), **group_kwargs(own_group), **kwargs)


def _taskkill(pid):
    executable = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe'
    subprocess.run([str(executable) if executable.is_file() else 'taskkill', '/T', '/F', '/PID', str(pid)],
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=15)


def stop_tree(process, own_group=True, grace=1.0):
    """Stop an owned child and its descendants, then wait for the leader.

    POSIX: TERM the session, escalate to KILL after `grace`, then KILL survivors.
    Windows: `taskkill /T /F` on the tree (no graceful phase exists for console apps);
    descendants that already re-parented are outside the tree and cannot be found.
    """
    if WINDOWS:
        if process.poll() is None:
            _taskkill(process.pid)
        try:
            process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=grace)
        return
    if own_group:
        _signal_group(process.pid, signal.SIGTERM)
    else:
        _ignore_lookup(process.terminate)
    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        if own_group:
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=grace)
    if own_group:
        # Descendants can outlive their leader after TERM.
        _signal_group(process.pid, signal.SIGKILL)


def kill_tree(pid):
    """Forcefully stop a process tree known only by its leader PID (cleanup paths)."""
    if WINDOWS:
        _taskkill(pid)
    else:
        _signal_group(pid, signal.SIGKILL)


def _signal_group(pid, sig):
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        pass


def _ignore_lookup(action):
    try:
        action()
    except ProcessLookupError:
        pass


def process_exists(pid):
    """True while the PID names a live process. Handles held by Popen do not count as alive."""
    if WINDOWS:
        import ctypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
        kernel32.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED
        code = ctypes.c_uint32()
        try:
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def lock_is_held(path):
    """Probe an existing owner lock without creating or writing a file.

    PIDs can be invisible or reused across execution namespaces. A conflicting
    kernel lock on shared host storage provides independent owner evidence.
    None means the lock cannot be inspected, never affirmative liveness.
    """
    try:
        stream = Path(path).open('rb')
    except FileNotFoundError:
        return False
    except OSError:
        return None
    with stream:
        try:
            if WINDOWS:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBRLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            return True if error.errno in {errno.EACCES, errno.EAGAIN} else None
        if WINDOWS:
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        return False


def interrupt_process(process):
    """Deliver an operator-style interrupt to a child started with `group_kwargs()`.

    POSIX sends SIGINT. Windows sends CTRL_BREAK_EVENT, which `install_console_interrupt()`
    turns into KeyboardInterrupt; it needs an attached console.
    """
    if WINDOWS:
        process.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        process.send_signal(signal.SIGINT)


def install_console_interrupt():
    """Make Ctrl+Break behave like Ctrl+C in guardian CLIs on Windows."""
    if WINDOWS and hasattr(signal, 'SIGBREAK'):
        def raise_interrupt(_signal, _frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGBREAK, raise_interrupt)


def replace_owned_file(source, target, timeout=0.5, stop=None):
    """Publish owned protocol state despite brief Windows sharing collisions.

    This is deliberately separate from user-file replacement: these paths have
    one trusted writer and may be overwritten. Permanent errors and expired
    deadlines still propagate; cancellation never becomes an unbounded retry.
    """
    deadline = time.monotonic() + timeout
    while True:
        if stop is not None and stop():
            raise ValueError('Owned file publication interrupted')
        try:
            Path(source).replace(target)
            return
        except PermissionError as error:
            if not WINDOWS or getattr(error, 'winerror', None) not in {5, 32, 33} or time.monotonic() >= deadline:
                raise
            time.sleep(min(0.01, max(0, deadline - time.monotonic())))


def request_stop(directory, reason, launcher=False):
    """Write the cooperative stop request a host bridge polls (replaces SIGUSR1)."""
    path = Path(directory) / (LAUNCH_STOP_REQUEST if launcher else STOP_REQUEST)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(str(reason)[:256], encoding='utf-8')
    replace_owned_file(temporary, path)
    return path


def stop_requested(path):
    return Path(path).is_file()


def try_lock(file):
    """Non-blocking exclusive lock held until `file` is closed. False when already held."""
    if WINDOWS:
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def fsync_directory(path):
    """Durably record a rename. Windows cannot open directories; NTFS journals renames."""
    if WINDOWS:
        return
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_with_deadline(stream, payload, deadline):
    """Write all bytes before `deadline` (monotonic) without blocking past it."""
    if WINDOWS:
        finished = threading.Event()
        errors = []
        def run():
            try:
                stream.write(payload)
                stream.flush()
            except OSError as error:
                errors.append(error)
            finally:
                finished.set()
        threading.Thread(target=run, daemon=True).start()
        if not finished.wait(max(0, deadline - time.monotonic())):
            raise ValueError('Write deadline exceeded')
        if errors:
            raise errors[0]
        return
    descriptor = stream.fileno()
    os.set_blocking(descriptor, False)
    sent = 0
    with selectors.DefaultSelector() as writable:
        writable.register(descriptor, selectors.EVENT_WRITE)
        while sent < len(payload):
            if time.monotonic() >= deadline:
                raise ValueError('Write deadline exceeded')
            if writable.select(timeout=min(0.1, max(0, deadline - time.monotonic()))):
                try:
                    sent += os.write(descriptor, payload[sent:])
                except BlockingIOError:
                    pass


class PipeReader:
    """Deadline-bounded reads from child pipes.

    `read(timeout)` returns `(stream, data, chunk)` tuples; an empty chunk marks EOF, after
    which the stream is closed and dropped. POSIX multiplexes with selectors; Windows uses
    one blocking reader thread per pipe because selectors cannot wait on pipe handles.

    Ordering rule for owners: stop the child before closing a registered stream. On Windows
    the C runtime serializes `_read` and `_close` on one descriptor, so closing a pipe whose
    reader thread is blocked waits until the child writes or exits.
    """

    CHUNK = 8192

    def __init__(self):
        self._data = {}
        if WINDOWS:
            self._queue = queue.SimpleQueue()
        else:
            self._selector = selectors.DefaultSelector()

    @property
    def open(self):
        return bool(self._data)

    def register(self, stream, data=None):
        self._data[stream] = data
        if WINDOWS:
            threading.Thread(target=self._pump, args=(stream,), daemon=True).start()
        else:
            os.set_blocking(stream.fileno(), False)
            self._selector.register(stream, selectors.EVENT_READ)

    def _pump(self, stream):
        descriptor = stream.fileno()
        while True:
            try:
                chunk = os.read(descriptor, self.CHUNK)
            except (OSError, ValueError):
                chunk = b''
            self._queue.put((stream, chunk))
            if not chunk:
                return

    def _finish(self, stream):
        self._data.pop(stream, None)
        if not WINDOWS:
            try:
                self._selector.unregister(stream)
            except (KeyError, ValueError):
                pass
        try:
            stream.close()
        except OSError:
            pass

    def read(self, timeout):
        results = []
        if WINDOWS:
            try:
                item = self._queue.get(timeout=max(0, timeout))
            except queue.Empty:
                return results
            items = [item]
            while True:
                try:
                    items.append(self._queue.get_nowait())
                except queue.Empty:
                    break
            for stream, chunk in items:
                if stream not in self._data:
                    continue
                results.append((stream, self._data[stream], chunk))
                if not chunk:
                    self._finish(stream)
            return results
        if not self._data:
            time.sleep(max(0, min(timeout, 0.1)))
            return results
        for key, _ in self._selector.select(timeout=max(0, timeout)):
            stream = key.fileobj
            chunk = os.read(stream.fileno(), self.CHUNK)
            results.append((stream, self._data[stream], chunk))
            if not chunk:
                self._finish(stream)
        return results

    def close(self):
        for stream in list(self._data):
            self._finish(stream)
        if not WINDOWS:
            self._selector.close()
