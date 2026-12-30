"""Clipboard exchange and reversible edits for the metadata form."""

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
import time


_METADATA_FORMAT = "melcom.FFmpegAudioNormalizer.Metadata.v1"
_MAX_CLIPBOARD_BYTES = 4 * 1024 * 1024


class _WindowsClipboard:
    """Exchange immediate Unicode data without Tk's cached clipboard selection."""

    def __init__(self):
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, arguments, result in (
            ("OpenClipboard", [wintypes.HWND], wintypes.BOOL),
            ("CloseClipboard", [], wintypes.BOOL),
            ("EmptyClipboard", [], wintypes.BOOL),
            ("IsClipboardFormatAvailable", [wintypes.UINT], wintypes.BOOL),
            ("GetClipboardData", [wintypes.UINT], wintypes.HANDLE),
            ("SetClipboardData", [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE),
            ("RegisterClipboardFormatW", [wintypes.LPCWSTR], wintypes.UINT),
            ("CreateWindowExW", [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                 wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID], wintypes.HWND),
        ):
            function = getattr(self.user32, name)
            function.argtypes, function.restype = arguments, result
        for name, arguments, result in (
            ("GlobalAlloc", [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL),
            ("GlobalFree", [wintypes.HGLOBAL], wintypes.HGLOBAL),
            ("GlobalLock", [wintypes.HGLOBAL], wintypes.LPVOID),
            ("GlobalUnlock", [wintypes.HGLOBAL], wintypes.BOOL),
            ("GlobalSize", [wintypes.HGLOBAL], ctypes.c_size_t),
        ):
            function = getattr(self.kernel32, name)
            function.argtypes, function.restype = arguments, result
        self.metadata_format = self.user32.RegisterClipboardFormatW(_METADATA_FORMAT)
        if not self.metadata_format:
            raise ctypes.WinError(ctypes.get_last_error())
        # A message-only native window avoids Tk's delayed clipboard renderer.
        self.owner = self.user32.CreateWindowExW(0, "STATIC", "", 0, 0, 0, 0, 0, -3, None, None, None)
        if not self.owner:
            raise ctypes.WinError(ctypes.get_last_error())

    @contextmanager
    def opened(self, widget, owner=None):
        # Clipboard managers can briefly hold the lock while another app copies.
        for attempt in range(6):
            if self.user32.OpenClipboard(owner if owner is not None else widget.winfo_toplevel().winfo_id()):
                break
            if attempt == 5:
                raise ctypes.WinError(ctypes.get_last_error())
            time.sleep(0.01)
        try:
            yield
        finally:
            self.user32.CloseClipboard()

    def _read(self, format_id):
        if not self.user32.IsClipboardFormatAvailable(format_id):
            return None
        handle = self.user32.GetClipboardData(format_id)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        size = self.kernel32.GlobalSize(handle)
        if not 0 < size <= _MAX_CLIPBOARD_BYTES:
            raise ValueError("Clipboard data exceeds the supported size.")
        address = self.kernel32.GlobalLock(handle)
        if not address:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.string_at(address, size)
        finally:
            self.kernel32.GlobalUnlock(handle)

    def read(self, widget):
        with self.opened(widget):
            text = self._read(13)
            payload = self._read(self.metadata_format)
        if text is not None:
            text = text[:len(text) // 2 * 2].decode("utf-16-le").split("\0", 1)[0].replace("\r\n", "\n")
        metadata = None
        if payload is not None:
            try:
                metadata = json.loads(payload.rstrip(b"\0").decode("utf-8"))
            except (ValueError, UnicodeError):
                pass
        return text, metadata

    def _allocate(self, data):
        if len(data) > _MAX_CLIPBOARD_BYTES:
            raise ValueError("Clipboard data exceeds the supported size.")
        handle = self.kernel32.GlobalAlloc(2, len(data))
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        address = self.kernel32.GlobalLock(handle)
        if not address:
            self.kernel32.GlobalFree(handle)
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(address, data, len(data))
        finally:
            self.kernel32.GlobalUnlock(handle)
        return handle

    def write(self, widget, text, metadata):
        formats = []
        if metadata is not None:
            formats.append((self.metadata_format, json.dumps(metadata, ensure_ascii=False).encode("utf-8") + b"\0"))
        formats.append((13, (text.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le")))
        handles = []
        try:
            for format_id, data in formats:
                handles.append([format_id, self._allocate(data)])
            with self.opened(widget, self.owner):
                if not self.user32.EmptyClipboard():
                    raise ctypes.WinError(ctypes.get_last_error())
                for item in handles:
                    if not self.user32.SetClipboardData(*item):
                        raise ctypes.WinError(ctypes.get_last_error())
                    # Windows owns each accepted handle, including on partial failure.
                    item[1] = None
        finally:
            for _, handle in handles:
                if handle:
                    self.kernel32.GlobalFree(handle)


_native_clipboard = _WindowsClipboard() if os.name == "nt" else None


def read_clipboard(widget):
    """Read one clipboard snapshot so text and metadata belong to the same copy."""
    if _native_clipboard is not None:
        return _native_clipboard.read(widget)
    text = widget.clipboard_get()
    saved = getattr(widget._root(), "_metadata_clipboard", None)
    return text, saved[1] if saved and saved[0] == text else None


def write_clipboard(widget, text, metadata=None):
    """Keep readable text available to other apps alongside optional field data."""
    if _native_clipboard is not None:
        _native_clipboard.write(widget, text, metadata)
    else:
        widget.clipboard_clear()
        widget.clipboard_append(text)
        widget._root()._metadata_clipboard = (text, metadata)


class EditHistory:
    """Keep grouped field edits and whole-form pastes reversible as single actions."""

    def __init__(self, variables):
        self.variables = variables
        self._paused = 0
        self._states = [self.snapshot()]
        self._position = 0
        self._group = None
        self._traces = [(variable, variable.trace_add("write", lambda *args, key=key: self._changed(key)))
                        for key, variable in variables.items()]

    def snapshot(self):
        return tuple(variable.get() for variable in self.variables.values())

    def break_group(self, event=None):
        self._group = None

    def _changed(self, key):
        if self._paused:
            return
        before, after = self._states[self._position], self.snapshot()
        index = tuple(self.variables).index(key)
        old, new = before[index], after[index]
        kind = None
        if isinstance(old, str) and isinstance(new, str):
            if len(new) == len(old) + 1:
                kind = "insert"
            elif len(new) < len(old):
                kind = "delete"
        now = time.monotonic()
        merge = (kind is not None and self._group is not None and self._group[:2] == (key, kind)
                 and now - self._group[2] < 0.8 and self._position == len(self._states) - 1)
        self._record(after, merge)
        self._group = (key, kind, now) if kind else None

    def _record(self, state, merge=False):
        if state == self._states[self._position]:
            return
        del self._states[self._position + 1:]
        if merge and self._position:
            self._states[self._position] = state
        else:
            self._states.append(state)
            if len(self._states) > 101:
                self._states.pop(0)
            self._position = len(self._states) - 1

    @contextmanager
    def transaction(self):
        self._paused += 1
        try:
            yield
        finally:
            self._paused -= 1
            if not self._paused:
                self._record(self.snapshot())
                self.break_group()

    def move(self, offset):
        position = self._position + offset
        if not 0 <= position < len(self._states):
            return
        self._paused += 1
        try:
            for variable, value in zip(self.variables.values(), self._states[position]):
                variable.set(value)
            self._position = position
        finally:
            self._paused -= 1
            self.break_group()

    def reset(self):
        self._states, self._position = [self.snapshot()], 0
        self.break_group()

    def close(self):
        for variable, token in self._traces:
            variable.trace_remove("write", token)
        self._traces.clear()
