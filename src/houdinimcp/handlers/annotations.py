"""Sticky notes and network boxes."""

import hou

from . import find


def create_note(parent_path, text, name=None, position=None, color=None):
    """A sticky note: the text that tells a person what a part of a network does."""
    parent = find.node(parent_path)
    note = parent.createStickyNote(name)
    note.setText(text)
    # A note sized to its text, about 0.1 network units for each character.
    lines = text.splitlines() or [""]
    width = max(2.0, 0.1 * max(map(len, lines)))
    note.setSize(hou.Vector2(width, max(1.0, 0.25 * len(lines) + 0.5)))
    if position:
        note.setPosition(hou.Vector2(position[0], position[1]))
    else:
        children = parent.children()
        if children:
            right = max(child.position()[0] + child.size()[0] for child in children)
            top = max(child.position()[1] for child in children)
            note.setPosition(hou.Vector2(right + 1, top))
    if color:
        note.setColor(hou.Color(*color))
    return {"path": note.path(), "type": "sticky note"}


def create_box(parent_path, paths, text=None, name=None, color=None):
    """A network box around `paths`, with `text` as its comment."""
    if text and (len(text) > 24 or len(text.split()) > 3):
        raise ValueError(f"A network box comment is a title of one to three words, such as "
                         f"'SIM MESH'. {text!r} is longer. Give the box a short title, and "
                         f"put the explanation in a sticky note with mode 'note'.")
    parent = find.node(parent_path)
    items = [find.item(path) for path in paths]
    for path, item in zip(paths, items):
        # A box in a box draws behind its parent, and their nodes overlap.
        if item.parentNetworkBox() is not None or isinstance(item, hou.NetworkBox):
            raise ValueError(f"{path} is already in the network box "
                             f"{(item.parentNetworkBox() or item).name()}. Never put a box "
                             f"inside a box: put these nodes in one box, or take them out "
                             f"of the other box first.")
    box = parent.createNetworkBox(name)
    for item in items:
        box.addItem(item)
    if text:
        box.setComment(text)
    box.fitAroundContents()
    if color:
        box.setColor(hou.Color(*color))
    return {"path": box.path(), "type": "network box", "holds": len(paths)}
