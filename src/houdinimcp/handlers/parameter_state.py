"""Whether the cook reads a parameter now, and if not, why."""
import fnmatch
import operator
import re

import hou

from . import karma, parameter_kinds


# One term of a Disable When or Hide When rule: `name op value`.
_TERM = re.compile(r"""(\w+(?:\(\d+\))?)\s*(==|!=|<=|>=|=~|!~|<|>)\s*("[^"]*"|'[^']*'|[^\s"']+)""")

_COMPARE = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, ">": operator.gt,
            "<=": operator.le, ">=": operator.ge}


def _term_holds(node, name, op, value, values=None):
    """True or False for one term, None for a form this reader does not know.
    `values` {name: value} replaces the value of those parameters."""
    value = value.strip("\"'")
    function = re.fullmatch(r"hasinput\((\d+)\)", name)
    if values and name in values:
        text = number = values[name]
    elif function:
        index = int(function.group(1))
        inputs = node.inputs()
        text = number = int(index < len(inputs) and inputs[index] is not None)
    else:
        other = node.parm(name)
        if other is None:
            return None
        try:
            text, number = other.evalAsString(), other.eval()
        except hou.OperationFailed:
            return None
    if op in ("=~", "!~"):
        return fnmatch.fnmatch(str(text), value) == (op == "=~")
    try:
        return _COMPARE[op](float(number), float(value))
    except (TypeError, ValueError):
        # A menu compares its token, and a string its text.
        return _COMPARE[op](str(text), value)


def _rule_holds(node, rule, values=None):
    """Whether a Disable When or Hide When rule holds now: (True, the group
    that makes it hold), (False, None), or (None, None) when the rule has a form
    this reader does not know.

    Houdini writes the rule as groups in braces. A group holds when every term
    in it holds, and the rule holds when any group does.
    """
    unknown = False
    for group in re.findall(r"\{([^}]*)\}", rule) or [None]:
        terms = _TERM.findall(group or "")
        if not terms or _TERM.sub("", group).strip():
            unknown = True
            continue
        results = [_term_holds(node, *term, values) for term in terms]
        if None in results:
            unknown = True
        elif all(results):
            return True, "{ " + group.strip() + " }"
    return (None, None) if unknown else (False, None)


def state(parm, values=None):
    """Whether the cook reads this parameter now, and if not, why.

    A disabled or a hidden parameter keeps a value that the cook does not read,
    so a value that looks like live data is not. `hou.Parm.isDisabled` and
    `isHidden` answer only in a graphical session, so the rules are also read
    here, from the values of the parameters that they name. Returns a
    dictionary with "disabled" and "hidden" (the group of the rule that holds),
    or "disabled_when" and "hidden_when" (a rule this reader cannot decide),
    and "ignored" when the Karma engine does not read it. `values` {name: value}
    replaces parameters in the rules, for example the engine that really renders.
    """
    found = {}
    template = parm.parmTemplate()
    try:
        conditionals = template.conditionals()
    except hou.OperationFailed:
        conditionals = {}
    for kind, key, asked in ((hou.parmCondType.DisableWhen, "disabled", "isDisabled"),
                             (hou.parmCondType.HideWhen, "hidden", "isHidden")):
        rule = conditionals.get(kind)
        try:
            shown = getattr(parm, asked)()
        except hou.OperationFailed:
            shown = False
        holds, group = _rule_holds(parm.node(), rule, values) if rule else (False, None)
        # A GUI updates isDisabled and isHidden when its event loop runs, so
        # after a write in the same call they can be stale. A rule this
        # reader decides is read from the values that are there now.
        if holds if rule and holds is not None else shown:
            found[key] = group or rule or "the node state"
        elif holds is None:
            found[f"{key}_when"] = rule
    toggle = parm.node().parm(f"enable_{parm.tuple().name()}")
    if "disabled" not in found and toggle is not None and toggle != parm and not toggle.eval():
        found["disabled"] = f"{{ {toggle.name()} == 0 }}"
    if template.isHidden():
        found["hidden"] = TEMPLATE_HIDDEN
    if "hidden" not in found:
        reason = karma.ignored(parm, (values or {}).get("engine"))
        if reason:
            found["ignored"] = reason
    if parm.node().type().category() == hou.objNodeTypeCategory():
        found["object"] = True
    controls = [control for key in ("disabled", "hidden") if key in found
                for control in _controls(parm.node(), found[key])]
    if controls:
        found["controlled_by"] = controls
    return found

TEMPLATE_HIDDEN = "the parameter template, always"

# The comparison that makes a term of a rule false.
_OPPOSITE = {"==": "!=", "!=": "==", "<": ">=", ">": "<=", "<=": ">", ">=": "<",
             "=~": "!~", "!~": "=~"}


def _controls(node, group):
    """The parameters that a Disable When or Hide When group reads: for each,
    its label, its value now, the value that makes its term false, and for a
    menu the labels the panel shows (an icon button is a menu of one item)."""
    controls = []
    for name, op, value in _TERM.findall(group):
        other = node.parm(name)
        if other is None:
            continue
        template = other.parmTemplate()
        control = {"parm": name, "label": template.label(), "now": other.eval(),
                   "needs": f"{name} {_OPPOSITE[op]} {value.strip(chr(34) + chr(39))}"}
        tokens, labels = parameter_kinds.menu_of(template)
        if tokens:
            control["menu_labels"] = labels
        controls.append(control)
    return controls


def _control_sentence(controls):
    """How to make the cook read the parameter, from the controls that `state` found."""
    parts = []
    for control in controls:
        shown = f"label {control['label']!r}"
        if control.get("menu_labels"):
            shown += f", the panel button or menu {' / '.join(map(repr, control['menu_labels']))}"
        parts.append(f"{control['needs']} ({shown}; it is {control['now']!r} now)")
    return "To make the node read it, set " + ", or ".join(parts) + "."


def inert(parm):
    """True when the cook of the node does not read this parameter now."""
    found = state(parm)
    return "disabled" in found or "hidden" in found


def state_warnings(found):
    """The sentences that say what `state` found."""
    lines = []
    # The rule is a rule of this node. Scene Import reads some parameters without it.
    solaris = (" For a Solaris render, read the prim of the Scene Import with stage_inspect: "
               "it takes some camera, light and geometry values whatever this rule says."
               if "object" in found else "")
    if "disabled" in found:
        lines.append(f"the parameter is disabled while {found['disabled']} holds, so the "
                     f"cook does not read the value. Change that condition first.{solaris}")
    if found.get("hidden") == TEMPLATE_HIDDEN:
        lines.append("the parameter is hidden in its template, so the user cannot see it. "
                     "A node can still read such a parameter (lookatpath of an object "
                     "does): check the result.")
    elif "hidden" in found:
        lines.append(f"the parameter is hidden while {found['hidden']} holds: the user "
                     f"cannot see it, and in this mode the node most likely does not "
                     f"read it.")
    for key, word in (("disabled_when", "disabled"), ("hidden_when", "hidden")):
        if key in found:
            lines.append(f"this parameter is {word} when {found[key]}, and this tool "
                         f"cannot decide that rule. Read the parameters that it names."
                         f"{solaris}")
    if "ignored" in found:
        lines.append(f"{found['ignored']}. The value does not change the render.")
    if "controlled_by" in found:
        lines.append(_control_sentence(found["controlled_by"]))
    return lines
