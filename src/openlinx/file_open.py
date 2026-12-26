"""Open files without following leaf links or redirects below a managed root."""

import errno
import os
import sys
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import BinaryIO

if sys.platform == "win32":
    import ctypes
    import msvcrt
    import stat
    from ctypes import wintypes

    _GENERIC_READ = 0x80000000
    _GENERIC_WRITE = 0x40000000
    _SHARE_READ_WRITE = 3
    _CREATE_NEW = 1
    _OPEN_EXISTING = 3
    _FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_ATTRIBUTE_TAG_INFO = 9
    _INVALID_HANDLE = wintypes.HANDLE(-1).value

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _create_file = _kernel.CreateFileW
    _create_file.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    _create_file.restype = wintypes.HANDLE
    _file_information = _kernel.GetFileInformationByHandleEx
    _file_information.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    _file_information.restype = wintypes.BOOL
    _close_handle = _kernel.CloseHandle
    _close_handle.argtypes = (wintypes.HANDLE,)
    _close_handle.restype = wintypes.BOOL

    def _windows_error(path: str) -> OSError:
        error = ctypes.get_last_error()
        return OSError(0, ctypes.FormatError(error), path, error)

    def _attributes(handle: int, path: str) -> int:
        info = (wintypes.DWORD * 2)()
        if not _file_information(handle, _FILE_ATTRIBUTE_TAG_INFO, info, ctypes.sizeof(info)):
            raise _windows_error(path)
        if info[0] & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError(errno.EINVAL, "Unexpected reparse point", path)
        return info[0]

    def _pin_directory(folder: Path, parent: int | None, stack: ExitStack) -> int | None:
        # Without FILE_SHARE_DELETE, an open directory cannot be renamed under us.
        path = str(folder)
        flags = _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT
        handle: int = _create_file(path, 0, _SHARE_READ_WRITE, None, _OPEN_EXISTING, flags, None)
        if handle == _INVALID_HANDLE:
            raise _windows_error(path)
        stack.callback(_close_handle, handle)
        if not _attributes(handle, path) & stat.FILE_ATTRIBUTE_DIRECTORY:
            raise NotADirectoryError(errno.ENOTDIR, "Expected a directory", path)
        return None

    def _open(path: str, flags: int, parent: int | None) -> int:
        access = _GENERIC_WRITE if flags & os.O_WRONLY else _GENERIC_READ
        if flags & os.O_RDWR:
            access |= _GENERIC_WRITE
        disposition = _CREATE_NEW if flags & os.O_EXCL else _OPEN_EXISTING
        # The CRT may follow a dangling link even on an exclusive create. Ask
        # Windows to open the final component itself, including on a reopen.
        handle: int = _create_file(
            path, access, _SHARE_READ_WRITE, None, disposition, _FILE_FLAG_OPEN_REPARSE_POINT, None
        )
        if handle == _INVALID_HANDLE:
            raise _windows_error(path)
        try:
            if disposition == _OPEN_EXISTING:
                _attributes(handle, path)
            # The descriptor owns the handle only after conversion succeeds.
            mode = os.O_BINARY | os.O_NOINHERIT | (flags & os.O_APPEND)
            return msvcrt.open_osfhandle(handle, mode)
        except BaseException:
            _close_handle(handle)
            raise

else:

    def _pin_directory(folder: Path, parent: int | None, stack: ExitStack) -> int:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(folder if parent is None else folder.name, flags, dir_fd=parent)
        stack.callback(os.close, fd)
        return fd

    def _open(path: str, flags: int, parent: int | None) -> int:
        leaf = path if parent is None else Path(path).name
        return os.open(leaf, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o666, dir_fd=parent)


@contextmanager
def _parent(path: Path, root: Path) -> Iterator[int | None]:
    """Anchor a managed path in the resolved home directory through the final operation."""
    if not path.is_relative_to(root) or ".." in path.parts:
        raise OSError(errno.EINVAL, "Path outside the managed directory", path)
    folder = root.parent
    with ExitStack() as stack:
        try:
            parent = _pin_directory(folder, None, stack)
            for name in path.parent.relative_to(folder).parts:
                folder /= name
                parent = _pin_directory(folder, parent, stack)
            yield parent
        except OSError as error:
            if error.filename and not Path(error.filename).is_absolute():
                error.filename = str(path)
            raise


def create_managed_directory(path: Path, root: Path) -> None:
    with _parent(path, root) as parent:
        os.mkdir(path if parent is None else path.name, dir_fd=parent)


def open_file_no_follow(path: str | Path, flags: int, *, managed_root: Path | None = None) -> int:
    """Open an existing file or create one exclusively. The caller owns the descriptor."""
    name = os.fspath(path)
    if sys.platform == "win32" or managed_root is not None:
        # CreateFileW and descriptor-relative opens do not report the complete path.
        sys.audit("open", name, None, flags)
    if managed_root is None:
        return _open(name, flags, None)
    with _parent(Path(path), managed_root) as parent:
        return _open(name, flags, parent)


@contextmanager
def create_file_no_follow(path: Path, *, managed_root: Path | None = None) -> Iterator[BinaryIO]:
    """Exclusively create a binary file for writing without following a leaf link."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = open_file_no_follow(path, flags, managed_root=managed_root)
    try:
        # Wrap the descriptor so only the exclusive creation opens the path. This
        # context owns the descriptor even if the buffered stream cannot be built.
        with os.fdopen(fd, "xb", closefd=False) as file:
            yield file
    finally:
        os.close(fd)
