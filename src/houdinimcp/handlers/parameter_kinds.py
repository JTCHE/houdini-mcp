"""What a parameter is: its menu, its bit field, its expression and its reference."""

import hou


def menu_of(template):
    """(tokens, labels) of a menu parameter, or (None, None)."""
    if not hasattr(template, "menuItems"):
        return None, None
    items = list(template.menuItems() or ())
    return (items, list(template.menuLabels() or ())) if items else (None, None)


def bit_field(template):
    """{token: bit} of a menu whose value is a sum of bits, or None.

    Such a menu takes several items at once, and a write of one token stores
    the index of the item, not its bit: "rotate" becomes 1, which means
    "translate".
    """
    if template.type() != hou.parmTemplateType.Menu or             template.menuType() != hou.menuType.StringToggle:
        return None
    return {token: 1 << index for index, token in enumerate(template.menuItems())}


def expression(parm):
    try:
        return parm.expression()
    except hou.OperationFailed:
        return None


def referenced(parm):
    """The parameter that a channel reference points at, or None.

    `hou.Parm.set()` on a parameter that holds `ch("../other/parm")` does not
    change this parameter. It changes the one at the other end.
    """
    try:
        target = parm.getReferencedParm()
    except hou.OperationFailed:
        return None
    return target if target and target.path() != parm.path() else None
