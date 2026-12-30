"""Shared album metadata editor for an immutable selection of queued tracks."""

import os
from pathlib import Path
from queue import Empty, Queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from audio import FFMpegProcessor
from inspector import AudioInspectorDialog
from layout import ScrollableSettings
from metadata_editing import EditHistory, read_clipboard, write_clipboard
from shared_metadata import SHARED_FIELDS, supported_fields, save_shared_metadata
import i18n
import utils


class AlbumMetadataDialog:
    """Write only opted-in fields while retaining each track's individual tags."""

    def __init__(self, parent, app, file_paths, colors, ffmpeg_dir):
        self.app, self.colors, self.ffmpeg_dir = app, colors, ffmpeg_dir
        self.paths = tuple(dict.fromkeys(os.path.abspath(path) for path in file_paths))
        self.records, self.allowed, self.mixed = {}, set(), set()
        self._events, self._cancel = Queue(), threading.Event()
        self._closed = self._saving = self._ready = self._loading_form = False
        self._close_after = False
        self._poll_job = None
        self._status = ("album_loading", {"done": 0, "total": len(self.paths)})
        self.win = tk.Toplevel(parent)
        utils.prepare_window(self.win)
        AudioInspectorDialog._set_window_icon(self.win)
        self.win.transient(parent)
        width, height = min(880, parent.winfo_screenwidth()-60), min(790, parent.winfo_screenheight()-120)
        self.win.minsize(min(680, width), min(520, height))
        self.win.protocol("WM_DELETE_WINDOW", self.on_close)
        self.win.bind("<Destroy>", self._destroyed, add="+")
        self.values = {key: (tk.BooleanVar(self.win) if key == "compilation" else tk.StringVar(self.win))
                       for key in SHARED_FIELDS}
        self.apply = {key: tk.BooleanVar(self.win) for key in SHARED_FIELDS}
        self.history = EditHistory({**self.values, **{"apply_" + key: value for key, value in self.apply.items()}})
        self._traces = []
        for key, variable in self.values.items():
            token = variable.trace_add("write", lambda *args, key=key: self._mark_changed(key))
            self._traces.append((variable, token))
        for variable in self.apply.values():
            token = variable.trace_add("write", lambda *args: self._update_save_state())
            self._traces.append((variable, token))
        self._body = ttk.Frame(self.win)
        self._body.pack(fill="both", expand=True)
        self._render()
        self.win.bind("<<Paste>>", self._paste)
        self.win.bind("<<Undo>>", lambda event: self._move_history(-1))
        self.win.bind("<<Redo>>", lambda event: self._move_history(1))
        self.win.bind("<Control-Shift-Z>", lambda event: self._move_history(1))
        # Native geometry is applied after mapping, while the window is transparent.
        self.win.deiconify()
        self.win.update_idletasks()
        self.win.geometry(f"{width}x{height}")
        utils.center_window(self.win)
        utils.show_prepared_window(self.win)
        self.win.grab_set()
        self.win.focus_set()
        self._poll_job = self.win.after(40, self._poll)
        threading.Thread(target=self._load, daemon=True, name="AlbumMetadata-Read").start()

    def _text(self, key, **values):
        return i18n.get_text(key, **values)

    def _render(self):
        for child in self._body.winfo_children():
            child.destroy()
        self.win.title(self._text("album_title"))
        self.win.configure(bg=self.colors["bg"])
        header = ttk.Frame(self._body, padding=(15, 12))
        header.pack(fill="x")
        ttk.Label(header, text=self._text("album_heading", count=len(self.paths)),
                  font=("Segoe UI", 12, "bold")).pack(anchor="w")
        instructions = ttk.Label(header, text=self._text("album_instructions"), wraplength=810,
                                 justify="left")
        instructions.pack(anchor="w", pady=(6, 8))
        header.bind("<Configure>", lambda event: instructions.configure(wraplength=max(200, event.width-30)))
        self.files = ttk.Treeview(header, columns=("file", "status"), show="headings", height=3)
        self.files.heading("file", text=self._text("inspect_lbl_filename"))
        self.files.heading("status", text=self._text("album_file_status"))
        self.files.column("file", width=490, stretch=True)
        self.files.column("status", width=220, stretch=True)
        scrollbar = ttk.Scrollbar(header, orient="vertical", command=self.files.yview)
        self.files.configure(yscrollcommand=scrollbar.set)
        self.files.pack(side="left", fill="x", expand=True)
        scrollbar.pack(side="right", fill="y")
        for index, path in enumerate(self.paths):
            record = self.records.get(path, {})
            self.files.insert("", "end", iid=str(index), values=(Path(path).name,
                self._text(record.get("status", "album_waiting"))))
        self.form = ScrollableSettings(self._body, self.colors)
        self.form.pack(fill="both", expand=True, padx=15)
        content = self.form.content
        content.columnconfigure(2, weight=1)
        ttk.Label(content, text=self._text("album_apply")).grid(row=0, column=0, padx=5)
        self.entries, self.checks, self.mixed_labels = {}, {}, {}
        for row, (key, label_key) in enumerate(SHARED_FIELDS.items(), 1):
            check = ttk.Checkbutton(content, variable=self.apply[key])
            check.grid(row=row, column=0, padx=5, pady=4)
            ttk.Label(content, text=self._text(label_key)).grid(row=row, column=1, sticky="e", padx=8)
            if key == "compilation":
                entry = ttk.Checkbutton(content, variable=self.values[key], text=self._text("inspect_yes"))
            else:
                entry = ttk.Entry(content, textvariable=self.values[key])
                entry.bind("<<Copy>>", self._copy)
                entry.bind("<<Cut>>", self._cut)
                entry.bind("<KeyPress>", self._typed_selection, add="+")
            entry.grid(row=row, column=2, sticky="ew", padx=5, pady=4)
            label = ttk.Label(content, foreground=self.colors["disabled_fg"],
                              text=self._text("album_mixed") if key in self.mixed else "")
            label.grid(row=row, column=3, sticky="w", padx=5)
            entry.bind("<<Paste>>", self._paste)
            entry.bind("<<Undo>>", lambda event: self._move_history(-1))
            entry.bind("<<Redo>>", lambda event: self._move_history(1))
            entry.bind("<Control-Shift-Z>", lambda event: self._move_history(1))
            entry.bind("<FocusOut>", self.history.break_group, add="+")
            self.entries[key], self.checks[key], self.mixed_labels[key] = entry, check, label
        self.form.enable_mousewheel()
        footer = ttk.Frame(self._body, padding=15)
        footer.pack(side="bottom", fill="x", before=self.form)
        self.status_label = ttk.Label(footer, wraplength=810, justify="left")
        self.status_label.pack(fill="x", pady=(0, 8))
        footer.bind("<Configure>", lambda event: self.status_label.configure(wraplength=max(200, event.width-30)))
        ttk.Label(footer, text=self._text("album_shortcuts"), foreground=self.colors["disabled_fg"]).pack(anchor="w")
        self.close_button = ttk.Button(footer, command=self._close_or_cancel)
        self.close_button.pack(side="right", padx=(8, 0))
        self.save_button = ttk.Button(footer, text=self._text("album_save"), style="Accent.TButton", command=self.save)
        self.save_button.pack(side="right")
        self._set_status(*self._status)
        self._set_enabled()

    def _set_status(self, key, values=None):
        self._status = key, values or {}
        self.status_label.configure(text=self._text(key, **self._status[1]))

    def _set_enabled(self):
        for key in SHARED_FIELDS:
            state = "normal" if self._ready and not self._saving and key in self.allowed else "disabled"
            self.entries[key].configure(state=state)
            self.checks[key].configure(state=state)
        self.close_button.configure(text=self._text("cancel_button" if self._saving else "inspect_btn_close"))
        self._update_save_state()

    def _update_save_state(self):
        if hasattr(self, "save_button") and not self._closed:
            enabled = self._ready and not self._saving and any(self.apply[key].get() for key in self.allowed)
            self.save_button.configure(state="normal" if enabled else "disabled")

    def _mark_changed(self, key):
        if self._loading_form or not self._ready or self._saving or key not in self.allowed:
            return
        with self.history.transaction():
            self.apply[key].set(True)

    def _fill_form(self):
        records = [record["metadata"] for record in self.records.values() if record.get("metadata") is not None]
        self.allowed = set.intersection(*(supported_fields(path) for path, record in self.records.items()
                                         if record.get("metadata") is not None)) if records else set()
        self.mixed.clear()
        self._loading_form = True
        try:
            for key, variable in self.values.items():
                values = [self._value(metadata, key) for metadata in records]
                same = bool(values) and all(value == values[0] for value in values)
                variable.set(values[0] if same else (False if key == "compilation" else ""))
                self.apply[key].set(False)
                if values and not same:
                    self.mixed.add(key)
                self.mixed_labels[key].configure(text=self._text("album_mixed") if key in self.mixed else "")
        finally:
            self._loading_form = False
        self.history.reset()
        self._set_enabled()

    @staticmethod
    def _value(metadata, key):
        value = metadata.get(key, "")
        return str(value).lower() in ("1", "true", "yes") if key == "compilation" else str(value)

    def _load(self):
        processor = FFMpegProcessor(self.ffmpeg_dir, lambda message: None)
        for path in self.paths:
            if self._cancel.is_set():
                return
            try:
                metadata = processor.get_track_metadata(path) if supported_fields(path) else None
                if not metadata or not metadata.get("codec"):
                    metadata = None
            except Exception:
                metadata = None
            status = "album_ready_file" if metadata is not None else "album_unavailable"
            self._events.put(("loaded", path, metadata, status))
        self._events.put(("loaded_all",))

    def _poll(self):
        self._poll_job = None
        if self._closed:
            return
        try:
            while True:
                event = self._events.get_nowait()
                kind = event[0]
                if kind == "loaded":
                    _, path, metadata, status = event
                    self.records[path] = {"metadata": metadata, "status": status}
                    self.files.set(str(self.paths.index(path)), "status", self._text(status))
                    self._set_status("album_loading", {"done": len(self.records), "total": len(self.paths)})
                elif kind == "loaded_all":
                    self._ready = True
                    self._fill_form()
                    count = sum(record["metadata"] is not None for record in self.records.values())
                    self._set_status("album_ready", {"count": count, "skipped": len(self.paths)-count})
                elif kind == "saved":
                    _, path, success, error, metadata = event
                    record = self.records[path]
                    record["status"] = "album_saved" if success else "album_failed"
                    record["error"] = error
                    if metadata is not None:
                        record["metadata"] = metadata
                    self.files.set(str(self.paths.index(path)), "status", self._text(record["status"]))
                    self._set_status("album_saving", {"done": self._completed_count(), "total": self._save_total})
                elif kind == "finished":
                    self._finish(*event[1:])
        except Empty:
            pass
        if not self._closed:
            self._poll_job = self.win.after(40, self._poll)

    def _completed_count(self):
        return sum(record["status"] in ("album_saved", "album_failed") for record in self.records.values())

    def save(self):
        if not self._ready or self._saving:
            return
        changes = {key: (self.values[key].get() if key == "compilation" else self.values[key].get().strip())
                   for key in self.allowed if self.apply[key].get()}
        if not changes:
            return
        self._saving = True
        self._cancel.clear()
        targets = tuple(path for path in self.paths if self.records[path].get("metadata") is not None)
        self._save_total = len(targets)
        for path in targets:
            self.records[path]["status"] = "album_waiting"
            self.files.set(str(self.paths.index(path)), "status", self._text("album_waiting"))
        self._set_enabled()
        self._set_status("album_saving", {"done": 0, "total": len(targets)})
        threading.Thread(target=self._save, args=(targets, changes), daemon=True, name="AlbumMetadata-Write").start()

    def _save(self, targets, changes):
        successes, failures = 0, []
        processor = FFMpegProcessor(self.ffmpeg_dir, lambda message: None)
        for path in targets:
            if self._cancel.is_set():
                break
            try:
                success, error = save_shared_metadata(self.ffmpeg_dir, path, changes)
                metadata = processor.get_track_metadata(path) if success else None
            except Exception as exception:
                success, error, metadata = False, str(exception), None
            successes += bool(success)
            if not success:
                failures.append((path, error))
            self._events.put(("saved", path, success, error, metadata))
        self._events.put(("finished", successes, failures, len(targets)-successes-len(failures)))

    def _finish(self, successes, failures, remaining):
        self._saving = False
        for path, record in self.records.items():
            if record["status"] == "album_waiting":
                record["status"] = "album_not_saved"
                self.files.set(str(self.paths.index(path)), "status", self._text(record["status"]))
        if not failures and not remaining:
            self._fill_form()
        self._set_enabled()
        self._set_status("album_finished", {"saved": successes, "failed": len(failures), "remaining": remaining})
        current = getattr(self.app, "inspector_window", None)
        if (current is not None and not current._closed and current.file_path in self.records
                and current._save_context is None and current._edit_state() == getattr(current, "_loaded_edit_state", None)):
            current.reload_data()
        if failures:
            details = "\n".join(Path(path).name + ": " + error for path, error in failures[:12])
            messagebox.showwarning(self._text("album_title"), self.status_label.cget("text") + "\n\n" + details, parent=self.win)
        if self._close_after:
            self.on_close()

    def _field_key(self, widget):
        return next((key for key, entry in self.entries.items() if entry is widget), None)

    def _clipboard_error(self):
        messagebox.showerror(self._text("inspect_clipboard_error_title"),
                             self._text("inspect_clipboard_error_msg"), parent=self.win)

    def _copy(self, event):
        widget = event.widget
        if widget.selection_present():
            try:
                write_clipboard(self.win, widget.get()[widget.index("sel.first"):widget.index("sel.last")])
            except (OSError, ValueError, tk.TclError):
                self._clipboard_error()
        return "break"

    def _cut(self, event):
        widget = event.widget
        if not widget.instate(("disabled",)) and widget.selection_present():
            try:
                write_clipboard(self.win, widget.get()[widget.index("sel.first"):widget.index("sel.last")])
            except (OSError, ValueError, tk.TclError):
                self._clipboard_error()
            else:
                with self.history.transaction():
                    widget.delete("sel.first", "sel.last")
        return "break"

    def _typed_selection(self, event):
        widget = event.widget
        if event.char and event.char.isprintable() and widget.selection_present() and not widget.instate(("disabled",)):
            with self.history.transaction():
                widget.delete("sel.first", "sel.last")
                widget.insert("insert", event.char)
            return "break"

    def _paste(self, event):
        if not self._ready or self._saving:
            return "break"
        try:
            text, payload = read_clipboard(self.win)
        except (OSError, ValueError, tk.TclError):
            self._clipboard_error()
            return "break"
        fields = payload.get("fields") if isinstance(payload, dict) and type(payload.get("version")) is int and payload["version"] == 1 else None
        valid = (isinstance(fields, dict) and set(SHARED_FIELDS) <= set(fields)
                 and all(type(fields[key]) is (bool if key == "compilation" else str)
                         and (key == "compilation" or "\0" not in fields[key]) for key in SHARED_FIELDS))
        with self.history.transaction():
            if valid:
                for key in self.allowed:
                    self.values[key].set(fields[key])
            else:
                key = self._field_key(event.widget)
                if text is not None and key in self.allowed and key != "compilation":
                    widget = event.widget
                    if widget.selection_present():
                        widget.delete("sel.first", "sel.last")
                    widget.insert("insert", text)
        return "break"

    def _move_history(self, offset):
        if not self._ready or self._saving:
            return "break"
        self._loading_form = True
        try:
            self.history.move(offset)
        finally:
            self._loading_form = False
        self._update_save_state()
        return "break"

    def refresh_language(self):
        self._render()

    def update_theme_colors(self, colors):
        self.colors = colors
        self._render()

    def _close_or_cancel(self):
        if self._saving:
            self._cancel.set()
            self._set_status("album_stopping")
        else:
            self.on_close()

    def on_close(self):
        if self._closed:
            return
        if self._saving:
            self._close_after = True
            self._close_or_cancel()
            return
        self.win.destroy()

    def _destroyed(self, event):
        if event.widget is not self.win or self._closed:
            return
        self._closed = True
        self._cancel.set()
        if self._poll_job is not None:
            self.win.after_cancel(self._poll_job)
        for variable, token in self._traces:
            variable.trace_remove("write", token)
        self.history.close()
        if getattr(self.app, "album_metadata_window", None) is self:
            self.app.album_metadata_window = None
