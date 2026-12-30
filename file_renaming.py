"""Validate Windows file names and rename one file without replacing another."""

import errno
import ntpath
import os
import re


class InvalidFileName(ValueError):
    """Distinguish an invalid name from a filesystem failure."""


def validate_file_name(name):
    """Accept a single Windows path component, including its optional extension."""
    if (not isinstance(name, str) or not name or name in (".", "..")
            or name.endswith((".", " ")) or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)):
        raise InvalidFileName(name)
    try:
        if len(name.encode("utf-16-le")) // 2 > 255:
            raise InvalidFileName(name)
    except UnicodeError as error:
        raise InvalidFileName(name) from error
    reserved = getattr(ntpath, "isreserved", None)
    if ((reserved is not None and reserved(name))
            or re.match(r"^(CON|PRN|AUX|NUL|COM[1-9\u00b9\u00b2\u00b3]|LPT[1-9\u00b9\u00b2\u00b3])(?:\.|$)", name, re.IGNORECASE)):
        raise InvalidFileName(name)
    return name


def rename_target(source, name):
    """Check the destination before interrupting any file-related UI activity."""
    validate_file_name(name)
    source = os.path.abspath(os.fspath(source))
    if not os.path.isfile(source):
        raise FileNotFoundError(errno.ENOENT, "Source file not found", source)
    target = os.path.join(os.path.dirname(source), name)
    if os.path.lexists(target):
        if (os.path.normcase(source) != os.path.normcase(target)
                or not os.path.samefile(source, target)):
            raise FileExistsError(errno.EEXIST, "Destination already exists", target)
    return target


def rename_file(source, name):
    """Use Windows rename semantics so a competing destination cannot be overwritten."""
    target = rename_target(source, name)
    source = os.path.abspath(os.fspath(source))
    if source != target:
        os.rename(source, target)
    return target
