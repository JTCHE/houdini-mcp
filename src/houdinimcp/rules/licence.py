"""A commercial scene never becomes non-commercial.

A non-commercial file that opens in a session, or merges into it, makes every
later save non-commercial. The first bytes of a .hip name its licence.
"""
import os

import hou

NON_COMMERCIAL = b"HouNC"
MARKED = (b"HouNC", b"HouLC")
FULL = b"070707"


def _header(path):
    try:
        with open(path, "rb") as handle:
            return handle.read(6)
    except OSError:
        return b""


def _is_production(path):
    header = _header(path)
    return header.startswith(FULL) or header.startswith(b"HouLC")


def _session_is_production():
    return hou.licenseCategory() in (hou.licenseCategoryType.Commercial,
                                     hou.licenseCategoryType.Indie)


def save_problem(path):
    if _session_is_production():
        return None
    folder = os.path.dirname(path)
    beside = [path] + [os.path.join(folder, name) for name in
                       (os.listdir(folder) if os.path.isdir(folder) else ())
                       if ".hip" in name]
    production = next((one for one in beside if _is_production(one)), None)
    if production is None:
        return None
    return (f"This session is {hou.licenseCategory().name()}, and {production} is commercial. A "
            f"save here is non-commercial for good, and Karma puts a watermark on it. Restart "
            f"Houdini with a commercial or Indie licence, and open the commercial scene.")


def merge_problem(path):
    if not _session_is_production() or not _header(path).startswith(NON_COMMERCIAL):
        return None
    return (f"{path} is non-commercial. A merge makes this session, and every save from it, "
            f"non-commercial. Build the nodes again here, or export the geometry to a file.")
