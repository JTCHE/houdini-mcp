"""The house rules: how one user wants agents to work. Without a file there are none.

The user writes them in one Markdown file, in plain words. A list item that
starts with a name from CHECKS also turns on the check of that name. The bridge
gives the file to the agent, and the plugin runs the checks. Both sides import
this module, so it must not import `hou`.
"""
import functools
import os
import re

from .. import protocol

# The name of a check -> what it holds, for the agent.
CHECKS = {
    "cache-simulations":
        "A simulation goes into a File Cache. A live cook, a viewer, a render and a PDG cook "
        "of it are refused past its first 24 frames. Load from Disk stays on: bypass a File "
        "Cache to pass its input through.",
    "clean-networks":
        "A save is refused while a network that you changed has layout faults. Each SOP "
        "network ends in exactly one Output SOP named OUT_<NAME>: merge the results into it. "
        "A result that another network reads is a Null named OUT_<NAME>. Keep the default "
        "names of the other nodes. Write no node comment: a note goes in a sticky note "
        "(node_edit mode 'note'). A box title is one to three words, and no box sits inside "
        "a box. Build with the nodes that Houdini has. Write VEX only when it is simpler, in "
        "about ten lines, in an Attribute Wrangle and not in an Expression SOP. Name its "
        "variables and attributes with plain words in camelCase, never with one letter. Keep "
        "the values between steps as attributes. One comment above each block says what it "
        "is for.",
    "playblast-caches":
        "Each cache of more than one frame gets a playblast. The result of the write asks "
        "for it, and so does each save.",
    "no-bypass":
        "A script starts no Houdini, hython or husk of its own without a written reason, and "
        "HScript does not save, render or cook: the other checks hold nothing there.",
}

ITEM = re.compile(r"^\s*[-*+]\s+[`*_]*([a-z]+(?:-[a-z]+)+)[`*_]*\s*(?::|$)", re.IGNORECASE)
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def file():
    return os.path.join(protocol.data_dir(), "rules.md")


def text():
    """What the user wrote, without the comments."""
    try:
        return _read(file(), os.stat(file()).st_mtime_ns)
    except OSError:
        return ""


@functools.lru_cache(maxsize=1)
def _read(path, changed):
    # Notepad can put a byte order mark first.
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        return COMMENT.sub("", handle.read()).strip()


@functools.lru_cache(maxsize=1)
def _named(written):
    return [found.group(1).lower() for found in map(ITEM.match, written.splitlines()) if found]


def on(name):
    """True when the user turned on the check `name`."""
    return name in _named(text())


def status():
    """The file, the checks that are on, and the names that are no check."""
    named = _named(text())
    report = {"file": file(), "checks_on": [name for name in CHECKS if name in named]}
    unknown = [name for name in named if name not in CHECKS]
    if unknown:
        report["not_a_check"] = f"{', '.join(unknown)}. The checks: {', '.join(CHECKS)}."
    return report


def for_the_agent():
    """The house rules as a part of the instructions of the server."""
    head = (f"House rules\n\nThe user keeps their own rules in {file()}, a Markdown list in "
            f"plain words. An item that starts with one of these names turns on a check in "
            f"Houdini: {', '.join(CHECKS)}. Change that file only when the user asks.")
    written = text()
    if not written:
        return f"{head} It holds no rules now."
    lines = [f"- {name}: {CHECKS[name]}" for name in status()["checks_on"]]
    checks = "\n\nThe checks that are on:\n" + "\n".join(lines) if lines else ""
    return f"{head}{checks}\n\nThe user wrote:\n\n{written}"
