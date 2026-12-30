"""Apply explicit album-level tag changes without replacing per-track metadata."""

import os
from pathlib import Path
import shutil
import stat

from mutagen import File
from mutagen.id3 import ID3, ID3NoHeaderError, Frames, COMM, WXXX
from mutagen.mp3 import MP3

from audio import FFMpegProcessor


SHARED_FIELDS = {
    "artist": "inspect_lbl_artist", "album": "inspect_lbl_album",
    "album_artist": "inspect_lbl_albumartist", "composer": "inspect_lbl_composer",
    "work": "inspect_lbl_work", "genre": "inspect_lbl_genre", "year": "inspect_lbl_year",
    "encoded_by": "inspect_lbl_encoded_by", "url": "inspect_lbl_url",
    "comment": "inspect_lbl_comment", "compilation": "inspect_lbl_compilation_copy",
}
SUPPORTED_FORMATS = {".mp3", ".flac", ".m4a", ".ogg", ".wav"}


def supported_fields(file_path):
    extension = Path(file_path).suffix.lower()
    if extension not in SUPPORTED_FORMATS:
        return set()
    if extension == ".wav":
        return {"artist", "album", "genre", "year", "comment"}
    fields = set(SHARED_FIELDS)
    return fields if extension == ".mp3" else fields - {"encoded_by", "url"}


def _patch_id3(path, changes):
    try:
        tags = ID3(path)
        version = tags.version[1] if tags.version[1] in (3, 4) else 3
    except ID3NoHeaderError:
        tags, version = ID3(), 3
    frames = {"artist": "TPE1", "album": "TALB", "album_artist": "TPE2",
              "composer": "TCOM", "work": "TIT1", "genre": "TCON", "year": "TDRC",
              "compilation": "TCMP", "encoded_by": "TENC", "url": "WXXX", "comment": "COMM"}
    for key, value in changes.items():
        frame_id = frames[key]
        tags.delall(frame_id)
        value = ("1" if value else "0") if key == "compilation" else value
        if not value:
            continue
        if key == "url":
            tags.add(WXXX(encoding=0, desc="", url=value))
        elif key == "comment":
            tags.add(COMM(encoding=3, lang="eng", desc="", text=[value]))
        else:
            tags.add(Frames[frame_id](encoding=3, text=[value]))
    if version == 3:
        tags.update_to_v23()
    tags.save(path, v2_version=version)


def _patch_native(path, extension, changes):
    audio = File(path)
    if audio is None:
        raise ValueError("The file's tag format could not be read.")
    if audio.tags is None:
        audio.add_tags()
    if extension == ".m4a":
        atoms = {"artist": "\xa9ART", "album": "\xa9alb", "album_artist": "aART",
                 "composer": "\xa9wrt", "work": "\xa9grp", "genre": "\xa9gen",
                 "year": "\xa9day", "comment": "\xa9cmt", "compilation": "cpil"}
        for key, value in changes.items():
            atom = atoms[key]
            if key == "compilation":
                audio.tags[atom] = value
            elif value:
                audio.tags[atom] = [value]
            elif atom in audio.tags:
                del audio.tags[atom]
    else:
        names = {"artist": ("artist",), "album": ("album",),
                 "album_artist": ("albumartist", "album_artist"), "composer": ("composer",),
                 "work": ("grouping", "work"), "genre": ("genre",),
                 "year": ("date", "year"), "comment": ("comment", "description"),
                 "compilation": ("compilation",)}
        for key, value in changes.items():
            aliases = names[key]
            for name in aliases:
                if name in audio.tags:
                    del audio.tags[name]
            value = ("1" if value else "0") if key == "compilation" else value
            if value:
                audio.tags[aliases[0]] = [value]
    audio.save()


def save_shared_metadata(ffmpeg_dir, file_path, changes):
    """Commit one file atomically; only explicitly supplied shared fields may change."""
    if not changes or not set(changes) <= supported_fields(file_path):
        return False, "No supported shared fields were selected."
    for key, value in changes.items():
        if key == "compilation":
            valid = type(value) is bool
        else:
            valid = isinstance(value, str) and "\0" not in value
        if not valid:
            return False, "Invalid shared metadata value."
    processor = FFMpegProcessor(ffmpeg_dir, lambda message: None)
    if Path(file_path).suffix.lower() == ".wav":
        return processor.save_track_metadata(file_path, changes)
    temporary = None
    try:
        before = os.stat(file_path)
        if not before.st_mode & stat.S_IWRITE:
            return False, "ERR_ACCESS_DENIED"
        if Path(file_path).suffix.lower() == ".mp3":
            MP3(file_path)
        temporary = processor._create_edit_temp(file_path, "album")
        shutil.copy2(file_path, temporary)
        extension = Path(file_path).suffix.lower()
        if extension == ".mp3":
            _patch_id3(temporary, changes)
        else:
            _patch_native(temporary, extension, changes)
        current = os.stat(file_path)
        if (before.st_size, before.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
            return False, "The file changed while its tags were being edited."
        return processor._commit_edit(temporary, file_path)
    except PermissionError:
        return False, "ERR_ACCESS_DENIED"
    except Exception as error:
        return False, str(error)
    finally:
        if temporary is not None:
            try:
                if os.path.exists(temporary):
                    os.chmod(temporary, stat.S_IWRITE)
                    Path(temporary).unlink()
            except OSError:
                pass
