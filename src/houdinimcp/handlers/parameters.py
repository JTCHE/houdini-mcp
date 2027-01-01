"""Parameter read/write handlers.

Houdini accepts a write that changes nothing, and it says nothing. These cases
do it: an expression, a keyframe, a lock, a parameter that another parameter
disables or hides, a strict range that clamps the value, a bit field written
by its token, and a channel reference, which sends the value to another node.
One function, `_write`, looks for all of them, so every path that writes a
parameter reports the same truth. `execute` reports the same through
`script_write_notes`.
"""
import difflib
import fnmatch
import operator
import re

import hou

from . import cache, karma, match


def _menu(template):
    """(tokens, labels) of a menu parameter, or (None, None)."""
    if not hasattr(template, "menuItems"):
        return None, None
    items = list(template.menuItems() or ())
    return (items, list(template.menuLabels() or ())) if items else (None, None)


def _bits(template):
    """{token: bit} of a menu whose value is a sum of bits, or None.

    Such a menu takes several items at once, and a write of one token stores
    the index of the item, not its bit: "rotate" becomes 1, which means
    "translate".
    """
    if template.type() != hou.parmTemplateType.Menu or             template.menuType() != hou.menuType.StringToggle:
        return None
    return {token: 1 << index for index, token in enumerate(template.menuItems())}


def _expression(parm):
    try:
        return parm.expression()
    except hou.OperationFailed:
        return None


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
        tokens, labels = _menu(template)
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


def _state_warnings(found):
    """The sentences that say what `state` found."""
    lines = []
    solaris = (" A Scene Import in Solaris still takes the value from the object (the "
               "shutter of a camera, for example): for a Solaris render the write counts."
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


def _referenced(parm):
    """The parameter that a channel reference points at, or None.

    `hou.Parm.set()` on a parameter that holds `ch("../other/parm")` does not
    change this parameter. It changes the one at the other end.
    """
    try:
        target = parm.getReferencedParm()
    except hou.OperationFailed:
        return None
    return target if target and target.path() != parm.path() else None


def describe(parm, with_menu=True):
    """Everything a caller must know about one parameter before it writes."""
    template = parm.parmTemplate()
    tokens, labels = _menu(template) if with_menu else (None, None)
    value = parm.eval()
    report = {
        "name": parm.name(),
        "label": template.label(),
        "type": template.type().name(),
        "value": value,
        "raw_value": parm.rawValue(),
        "is_at_default": parm.isAtDefault(),
    }
    if parm.isLocked():
        report["is_locked"] = True
    found = state(parm)
    for key in ("disabled", "hidden"):
        if key in found:
            report[f"{key}_by"] = found[key]
    # An undecided rule matters where a value was written: a written value that
    # the cook ignores reads as live data. At the default it is only noise.
    if not report["is_at_default"]:
        report.update({key: found[key] for key in ("disabled_when", "hidden_when")
                       if key in found})
    expression = _expression(parm)
    if expression:
        report["expression"] = expression
        report["expression_language"] = str(parm.expressionLanguage())
    # An expression counts as one keyframe in Houdini. Only real keys matter
    # here, so an expression does not become a false "this is animated".
    if parm.keyframes() and not expression:
        report["keyframe_count"] = len(parm.keyframes())
    target = _referenced(parm)
    if target:
        report["reads_from"] = target.path()
    if tokens:
        report["menu_tokens"] = tokens
        report["menu_labels"] = labels
        # eval() on a menu that stores an index never returns the token, so a
        # caller that compares them is always wrong. Give both.
        bits = _bits(template)
        if bits:
            report["bit_field"] = bits
            report["bits_set"] = [token for token, bit in bits.items() if value & bit]
        elif isinstance(value, int) and 0 <= value < len(tokens):
            report["menu_token"] = tokens[value]
    return report


def get_parameter(node_path, parm_name):
    """One parameter, with the reasons a write to it could do nothing."""
    return describe(get_parm(node_path, parm_name))


def get_parm(node_path, parm_name):
    """The parameter, or an error that names the close names."""
    node = _node(node_path)
    parm = node.parm(parm_name)
    if not parm:
        raise ValueError(_no_such(node, parm_name))
    return parm


def _node(node_path):
    node = hou.node(node_path)
    if not node:
        raise ValueError(f"Node not found: {node_path}")
    return node


def _no_such(node, parm_name):
    """The 'no such parameter' message, with the names that are close to it."""
    names = [parm.name() for parm in node.parms()]
    close = difflib.get_close_matches(parm_name, names, n=5, cutoff=0.5)
    hint = f" Close names on this node: {', '.join(close)}." if close else ""
    return f"Parameter not found: {parm_name} on {node.path()}.{hint}"


def _took(parm, value, tokens):
    """True when the parameter now holds what the caller asked for.

    A menu that stores an index gives the index back from eval(), never the
    token that was written, so the raw value decides for a token.
    """
    now = parm.eval()
    if now == value:
        return True
    if isinstance(value, str) and parm.rawValue() == value:
        return True
    if tokens and isinstance(value, str) and value in tokens:
        return now == tokens.index(value) or parm.rawValue() == value
    if isinstance(value, (int, float)) and isinstance(now, (int, float)):
        return abs(float(now) - float(value)) <= 1e-6 * max(1.0, abs(float(value)))
    return False


def _write(node, parm_name, value, follow_reference=False, check_state=True,
           allow_live_cache=False):
    """Write one parameter and report what really happened."""
    parm = node.parm(parm_name)
    if not parm:
        tuple_parm = node.parmTuple(parm_name)
        if tuple_parm and isinstance(value, (list, tuple)):
            return _write_tuple(tuple_parm, value, follow_reference, check_state)
        return {"parm": parm_name, "applied": False, "reason": _no_such(node, parm_name)}

    template = parm.parmTemplate()
    tokens, _labels = _menu(template)
    report = {"parm": parm_name, "old": parm.eval()}
    if cache.unticks_load_from_disk(parm, value) and not allow_live_cache:
        return {**report, "applied": False, "reason": refused_live_cache()}
    before = _text(parm)
    bits = _bits(template)
    if bits and isinstance(value, (str, list, tuple)):
        try:
            value = _bit_sum(bits, value)
        except ValueError as error:
            return {**report, "applied": False, "bit_field": bits, "reason": str(error)}
        report["bits"] = value

    target = _referenced(parm)
    if target and not follow_reference:
        return {**report, "applied": False, "reads_from": target.path(),
                "reason": f"this parameter reads {target.path()} through a channel "
                          f"reference, so a write would change that node, not this one. "
                          f"Call again with follow_reference=true to write "
                          f"{target.path()}, or write that parameter by its own path."}

    expression = _expression(parm)
    if parm.isLocked():
        # Houdini refuses every change to a locked parameter, the removal of
        # its keys as well, with a PermissionError that names no parameter.
        return {**report, "applied": False, "locked": True, "reason": locked_reason(parm)}
    keys = parm.keyframes()
    # Houdini counts an expression as one keyframe. A lone expression, such as
    # the $F default of a Time Shift, gives way to the value: left in place it
    # can eval to the value at this frame and to another value at every other
    # frame. Real animation (several keys) keeps its keys.
    replaced = None
    if expression and len(keys) <= 1:
        replaced = expression
        parm.deleteAllKeyframes()
        expression, keys = None, ()
    keyframes = keys if not expression else ()
    try:
        parm.set(value)
    except hou.PermissionError as error:
        return {**report, "applied": False, "reason": f"the parameter is locked: {error}"}
    except (hou.OperationFailed, TypeError) as error:
        return {**report, "applied": False,
                "reason": f"Houdini refused the value: {error}. The parameter type is "
                          f"{template.type().name()}."}

    report["new"] = parm.eval()
    report["raw"] = parm.rawValue()
    report["applied"] = _took(parm, value, tokens)
    if replaced:
        report["replaced_expression"] = replaced
    left = _expression(parm)
    if left and not keyframes and report["applied"]:
        # The value matches only at this frame; the expression still decides.
        report["applied"] = False
        expression = left
    if tokens:
        report["menu_tokens"] = tokens
    warnings = []
    if target:
        report["wrote_to"] = target.path()
    clamped = _range_note(template, value, report["new"])
    if expression and not report["applied"]:
        report["expression"] = expression
        report["reason"] = ("the parameter carries an expression, which still decides the "
                            "value. Remove it with mode 'revert', or write the expression.")
    elif keyframes:
        report["keyframe_count"] = len(parm.keyframes())
        warnings.append("the parameter is animated: the value became a new key at this frame.")
    elif not report["applied"]:
        report["reason"] = clamped or _refused_reason(parm, template, tokens, value)
    elif clamped:
        warnings.append(clamped)

    if check_state:
        warnings += state_notes(parm, report)
    warnings += [text for _, text in _notes(parm, target, {}, before)]
    if cache.unticks_load_from_disk(parm, value):
        warnings.append(cache.UNTICK_RULE)
    if warnings:
        report["warnings"] = warnings
    return report


def locked_reason(parm):
    """Why a write to a locked parameter fails, and what to do."""
    expression = _expression(parm)
    if expression:
        return (f"the parameter is locked and Houdini derives it with {expression!r}, so "
                f"Houdini refuses a write. A mode menu of the node often holds such a lock "
                f"(res_mode holds resolutiony). Set the menu, then press it with parm_set mode "
                f"'press' or pressButton(): the press runs the callback that unlocks the "
                f"parameter, and a write to the menu alone does not.")
    return ("the parameter is locked, so Houdini refuses a write. Unlock it first with "
            "parm_set mode 'lock' and locked=false.")


def refused_live_cache():
    """The refusal of a write that unticks Load from Disk on a File Cache."""
    return (f"{cache.UNTICK_RULE} Nothing was written. Give allow_live_cache=true only when "
            f"the user asked for a live File Cache.")


def write_notes(node_path, parm_name):
    """The warnings after a write that sets no plain value (an expression or a
    key): what disables or hides the parameter, and a File Cache that now
    cooks live."""
    parm = _node(node_path).parm(parm_name)
    if parm is None:
        return []
    warnings = state_notes(parm, {})
    problem = cache.live_cache_problem(parm.node()) \
        if parm.name() == cache.LOAD_FROM_DISK else None
    return warnings + ([problem] if problem else [])


def state_notes(parm, report):
    """Add to `report` what disables or hides `parm` now, and return the
    warnings. Run it after every write of a call: a toggle that the same call
    turns on enables the parameters after it."""
    found = state(parm)
    report.update({f"{key}_by": found[key] for key in ("disabled", "hidden") if key in found})
    if "controlled_by" in found:
        report["controlled_by"] = found["controlled_by"]
    return _state_warnings(found)


def _refused_reason(parm, template, tokens, value):
    """Why a value did not take, named from the template instead of guessed."""
    if tokens:
        return (f"'{value}' is not a token of this menu. Tokens: {', '.join(map(str, tokens))}. "
                f"The parameter holds {parm.rawValue()!r} now.")
    return (f"Houdini kept {parm.eval()!r} for a write of {value!r}. The parameter type is "
            f"{template.type().name()}.")


def _bit_sum(bits, value):
    """The number to store in a bit-field menu for a token, a list of tokens,
    or tokens in one text with spaces between them."""
    names = value.split() if isinstance(value, str) else list(value)
    unknown = [name for name in names if name not in bits]
    if unknown:
        raise ValueError(f"{', '.join(map(repr, unknown))} is not a token of this bit-field "
                         f"menu. It stores the sum of the bits of the chosen items: "
                         f"{bits}. Write a token, a list of tokens or a number.")
    return sum(bits[name] for name in set(names))


def _range_note(template, asked, now):
    """The clamp of a strict range on a number that was written, or None."""
    if not hasattr(template, "minValue") or isinstance(asked, bool) \
            or not isinstance(asked, (int, float)):
        return None
    low, high = template.minValue(), template.maxValue()
    if (template.minIsStrict() and asked < low) or (template.maxIsStrict() and asked > high):
        return (f"Houdini clamped {asked} to {now}: this parameter accepts only "
                f"{low} to {high}. Values past that end all give the same result.")
    # A value past a soft slider range is kept, and it is often normal (a
    # focal length, a frame number), so it is not reported.
    return None


def _text(parm):
    try:
        return parm.unexpandedString()
    except hou.OperationFailed:
        return None


def _before(parm):
    """What a script write must compare with: the text and the expression that
    the parameter held before the write."""
    return _text(parm), _expression(parm)


def _notes(parm, target=None, found=None, before=None):
    """[(kind, sentence)] after a write to `parm` that the write itself cannot
    show: the node it really changed, a state that makes the cook ignore it,
    and text that Houdini expands. `found` is the state, read when None.
    `before` is the text the parameter held before the write."""
    notes = []
    if target:
        notes.append(("reference", f"the value went to {target.path()}, not to "
                                   f"{parm.path()}, because this parameter reads it "
                                   f"through a channel reference."))
    found = state(parm) if found is None else found
    kinds = [key for key in ("disabled", "hidden", "disabled_when", "hidden_when", "ignored",
                             "controlled_by") if key in found]
    notes += list(zip(kinds, _state_warnings(found)))
    expanded = _expansion_warning(parm, parm.parmTemplate(), before)
    if expanded:
        notes.append(("expanded", expanded))
    return notes


def script_write_notes(parm, value, target, before=(None, None)):
    """[(kind, line)] for a parameter that a script wrote in a way that changes
    nothing, or changes something else. Empty for a plain write. `target` is
    the parameter that a channel reference sent the write to, and `before` the
    text and the expression it held (see _before), both read before the write."""
    template = parm.parmTemplate()
    before, expression_before = before
    notes = _notes(parm, target, None, before)
    bits = _bits(template)
    if bits and isinstance(value, str):
        notes.append(("bit_field", f"this menu is a bit field, and Houdini stored {value!r} "
                                   f"as the item index {parm.eval()}, not as its bit. Write "
                                   f"the sum of the bits: {bits}."))
    range_note = _range_note(template, value, parm.eval())
    if range_note:
        notes.append(("clamped", range_note))
    if parm.name() == "snippet" and isinstance(value, str):
        from .vex import size_note
        rule = size_note(value)
        if rule:
            notes.append(("house_rule", rule))
    # A write at a frame without a key adds a key and keeps the expression
    # keys: the $F of a Time Shift whose default key is at frame 1001. Then
    # parm.expression() fails, so look for the old expression in the keys.
    expression = _expression(parm) or (expression_before if any(
        key.isExpressionSet() and key.expression() == expression_before
        for key in parm.keyframes()) else None)
    if expression and not target:
        notes.append(("expression", f"the parameter carries the expression {expression!r}, "
                                    f"which still decides the value. Call "
                                    f"deleteAllKeyframes() before set(), or use parm_set, "
                                    f"which does."))
    return [(kind, f"{parm.path()}: {line}") for kind, line in notes]


def script_expression_notes(parm):
    """[(kind, line)] for an expression that a script wrote on a parameter that
    another parameter disables or hides."""
    return [(kind, f"{parm.path()}: {line}") for kind, line in _notes(parm)]


# A number of the playbar: a text that names one wants the number.
TIME_VARIABLE = re.compile(r"\$\{?(F\d*|FF|FPS|T|FSTART|FEND|RFSTART|RFEND|NFRAMES|TLENGTH)\}?")


def _expansion_warning(parm, template, before=None):
    """Houdini expands $VAR and `backticks` in the text of a string parameter.

    The text that VEX or a file name then gets is not the text that was
    written, and nothing reports it: a `$1` in a regular expression becomes an
    empty string, and the node cooks a wrong result with no error.

    A file path is meant to expand ($HIP, $F4, and the variables that a node
    sets for itself, such as $SLICE on File Merge), and a write that puts back
    the text that was there changes nothing, so neither is reported.
    """
    if template.type() != hou.parmTemplateType.String:
        return None
    if template.stringType() == hou.stringParmType.FileReference:
        return None
    try:
        written, used = parm.unexpandedString(), parm.eval()
    except hou.OperationFailed:
        return None
    if written == used or written == before:
        return None
    # A plain string parameter can hold an output path too, such as
    # productName on a Render Product LOP: a frame or scene token, and a
    # file extension at the end.
    if re.search(r"\$(F\d*|HIP|JOB|OS)\b", written) and re.search(r"\.\w{2,5}$", written):
        return None
    found = [text for text in dict.fromkeys(re.findall(r"(?<!\\)\$\{?\w+\}?|`[^`]*`", written))
             if not TIME_VARIABLE.fullmatch(text)]
    if not found:
        return None
    values = ", ".join(f"{text[:60]} to {hou.text.expandString(text)[:60]!r}" for text in found[:5])
    return (f"Houdini expands variables in this text before the node reads it: {values}. "
            f"Escape a dollar sign as \\$ to keep it.")


def _write_tuple(parm_tuple, values, follow_reference, check_state=True):
    """A write to every component of a parameter tuple, for example t or scale."""
    node = parm_tuple.node()
    reports = [_write(node, parm.name(), value, follow_reference, check_state)
               for parm, value in zip(parm_tuple, values)]
    return {"parm": parm_tuple.name(), "components": reports,
            "applied": all(report.get("applied") for report in reports)}


def set_parameter(node_path, parm_name, value, follow_reference=False,
                  allow_live_cache=False):
    """Set a single parameter value."""
    node = _node(node_path)
    report = _write(node, parm_name, value, follow_reference,
                    allow_live_cache=allow_live_cache)
    if str(report.get("reason", "")).startswith("Parameter not found"):
        raise ValueError(report["reason"])
    return {"path": node_path, **_told(report)}


def _notable(change):
    """True when a write failed, or did more than the caller can expect."""
    return not change["applied"] or any(
        key in part for part in change.get("components") or [change]
        for key in ("warnings", "reason", "replaced_expression", "wrote_to"))


def _told(change):
    """A report without the menu, which only a failed write needs."""
    if change["applied"]:
        change.pop("menu_tokens", None)
    return change


def set_parameters(node_path, parameters, follow_reference=False, allow_live_cache=False):
    """Set several parameters. Names that do not exist come back in the result."""
    node = _node(node_path)
    changes = [_write(node, name, value, follow_reference, False, allow_live_cache)
               for name, value in parameters.items()]
    # The state is read after all the writes, so a toggle that the same call
    # turns on counts.
    for change in changes:
        for report in change.get("components") or [change]:
            parm = node.parm(report["parm"])
            if parm is None or "new" not in report:
                continue
            found = state_notes(parm, report)
            if found:
                report["warnings"] = report.get("warnings", []) + found
    # The caller sent the values, so a write that did what it says is a count.
    return {
        "path": node_path,
        "applied_count": sum(bool(change["applied"]) for change in changes),
        "changes": [_told(change) for change in changes if _notable(change)],
        "not_applied": [change["parm"] for change in changes if not change["applied"]],
    }


def press_button(node_path, parm_name, cook_after=True):
    """Press a button parameter, and report what the node says after it.

    A button starts work that fails later and in silence — a cache write, a
    reload, a resimulate — so the errors and the warnings of the node belong in
    the same answer as the press.
    """
    node = _node(node_path)
    parm = node.parm(parm_name)
    if not parm:
        raise ValueError(_no_such(node, parm_name))
    kind = parm.parmTemplate().type()
    if kind not in (hou.parmTemplateType.Button, hou.parmTemplateType.Toggle) \
            and not parm.parmTemplate().scriptCallback():
        raise ValueError(f"{node_path}/{parm_name} is a {kind.name()} parameter, not a button. "
                         f"Write a value to it with mode 'value'.")
    condition = state(parm).get("disabled")
    before = _raw_values(node)
    parm.pressButton()
    after = _raw_values(node)
    changed = {name: {"before": before[name], "after": text} for name, text in after.items()
               if name in before and before[name] != text}
    report = {"path": node_path, "parm": parm_name, "pressed": True,
              "changed": dict(list(changed.items())[:PRESS_CHANGE_LIMIT]),
              "errors": list(node.errors()), "warnings": list(node.warnings())}
    if len(changed) > PRESS_CHANGE_LIMIT:
        report["changed_count"] = len(changed)
    if condition:
        report["is_disabled"] = True
        report["reason"] = (f"the button is disabled by {condition}. The press may have done "
                            f"nothing.")
    elif kind == hou.parmTemplateType.Toggle and parm_name not in changed:
        report["applied"] = False
        report["reason"] = (f"the press did not change {parm_name}: it is still {parm.eval()}. "
                            f"Write 1 or 0 to a toggle with mode 'value'.")
    return report


PRESS_CHANGE_LIMIT = 20


def _raw_values(node):
    """{name: raw text} of every parameter of a node. Raw, so the read cooks nothing."""
    values = {}
    for parm in node.parms():
        try:
            values[parm.name()] = parm.rawValue()
        except hou.OperationFailed:
            continue
    return values


def get_parameter_schema(node_path, parm=None, pattern=None):
    """The templates of the parameters: type, range, menu tokens.

    `parm` reads one. `pattern` keeps the names that match, for example
    "*field*". A large node has thousands of templates, and an answer that
    holds all of them is too big for a client to read.
    """
    node = _node(node_path)
    parms = _selected_parms(node, parm, pattern)
    schema = []
    for one in parms:
        template = one.parmTemplate()
        info = {
            "name": one.name(),
            "label": template.label(),
            "type": template.type().name(),
            "is_at_default": one.isAtDefault(),
        }
        tokens, labels = _menu(template)
        if tokens:
            info["menu_items"] = tokens
            info["menu_labels"] = labels
        if hasattr(template, "minValue"):
            info["min"] = template.minValue()
            info["max"] = template.maxValue()
        found = state(one)
        info.update({f"{key}_by": found[key] for key in ("disabled", "hidden")
                     if key in found})
        bits = _bits(template)
        if bits:
            info["bit_field"] = bits
        schema.append(info)
    return {"path": node_path, "count": len(schema), "parameters": schema}


def matches(parm, pattern):
    """True when the name or the label of `parm` matches `pattern`.

    `|` separates alternatives, for example "time|step|cfl". Each one is a
    glob or a part of the name or of the label, with no case.
    """
    return match.matches(pattern, parm.name(), parm.parmTemplate().label())


def _selected_parms(node, parm=None, pattern=None):
    """The parameters that a caller asked for: one name, a pattern, or all."""
    if parm:
        one = node.parm(parm)
        if not one:
            raise ValueError(_no_such(node, parm))
        return [one]
    return [one for one in node.parms() if matches(one, pattern)]


# Templates that hold no value a person sets: they lay out the pane.
_LAYOUT = {"Folder", "FolderSet", "Label", "Separator", "Button"}


def _ramp_of(parm):
    """The ramp parameter that `parm` is a key of, or None."""
    parent = parm.parentMultiParm()
    return parent if parent and parent.parmTemplate().type() == hou.parmTemplateType.Ramp \
        else None


def _ramp_summary(parm):
    """One entry for a whole ramp: its keys, as (position, value) pairs."""
    ramp = parm.evalAsRamp()
    values = [tuple(round(part, 3) for part in value) if isinstance(value, tuple)
              else round(value, 3) for value in ramp.values()]
    return {"name": parm.name(), "label": parm.parmTemplate().label(), "type": "Ramp",
            "key_count": len(ramp.keys()),
            "keys": [[round(key, 3), value] for key, value in zip(ramp.keys(), values)][:12]}


def get_parameters(node_path, parm=None, pattern=None, has_expression=False,
                   changed_only=False, fields=None):
    """Read the parameters of a node, with a filter.

    `changed_only` keeps a parameter that is not at its default, that carries an
    expression, or that has keys. An expression usually sits on a parameter that
    is at its default value, so a filter on the value alone hides the part that
    makes a scene time dependent. It leaves out what a person does not set:
    folders, labels, buttons and parameters that the template hides. A ramp is
    one entry, not one entry for each key.

    `fields` keeps only these keys of each entry, for example
    ["value", "expression"]. The name is always kept.
    """
    node = _node(node_path)
    found, ramps = [], []
    for one in _selected_parms(node, parm, pattern):
        template = one.parmTemplate()
        if changed_only:
            if template.type().name() in _LAYOUT or template.isHidden():
                continue
            # A key of a ramp is not at its template default even when the
            # ramp is at the default of the node, so the ramp itself decides.
            if _ramp_of(one) is not None:
                continue
            if template.type() == hou.parmTemplateType.Ramp:
                if not one.isAtRampDefault():
                    ramps.append(one)
                continue
        expression = _expression(one)
        keys = one.keyframes() if not expression else ()
        if has_expression and not expression:
            continue
        reasons = []
        if not one.isAtDefault():
            reasons.append("value")
        if expression:
            reasons.append("expression")
        if keys:
            reasons.append("keyframes")
        if changed_only and not reasons:
            continue
        report = describe(one)
        if reasons:
            report["in_list_because"] = reasons
        found.append(report)
    if fields:
        found = [{key: report[key] for key in ["name", *fields] if key in report}
                 for report in found]
    found += [_ramp_summary(ramp) for ramp in ramps]
    return {"path": node_path, "count": len(found),
            "parameter_count": len(node.parms()), "parameters": found}


def readers(node_path, parm_name):
    """The parameters that read this one through a channel reference or an
    expression. A change here changes each of them."""
    node = _node(node_path)
    parm = node.parm(parm_name)
    if not parm:
        raise ValueError(_no_such(node, parm_name))
    found = [{"path": other.path(), "expression": _expression(other)}
             for other in parm.parmsReferencingThis() if other.path() != parm.path()]
    return {"path": node_path, "parm": parm_name, "count": len(found), "read_by": found}


def get_expression(node_path, parm_name):
    """Get the expression set on a parameter, if any."""
    node = hou.node(node_path)
    if not node:
        raise ValueError(f"Node not found: {node_path}")
    parm = node.parm(parm_name)
    if not parm:
        raise ValueError(f"Parameter not found: {parm_name} on {node_path}")
    try:
        expr = parm.expression()
        lang = str(parm.expressionLanguage())
        return {"path": node_path, "parm": parm_name, "expression": expr, "language": lang}
    except hou.OperationFailed:
        return {"path": node_path, "parm": parm_name, "expression": None}


def revert_parameter(node_path, parm_name):
    """Revert a parameter to its default value."""
    node = hou.node(node_path)
    if not node:
        raise ValueError(f"Node not found: {node_path}")
    parm = node.parm(parm_name)
    if not parm:
        raise ValueError(f"Parameter not found: {parm_name} on {node_path}")
    parm.deleteAllKeyframes()
    # A node can carry temporary defaults, as after a merge, and an expression
    # can be one of them: go back to the defaults of the node type.
    parm.revertToAndRestorePermanentDefaults()
    left = _expression(parm)
    report = {"path": node_path, "parm": parm_name, "value": parm.eval(), "reverted": True}
    if left:
        report["expression"] = left
    return report


def link_parameters(src_path, src_parm, dst_path, dst_parm):
    """Create a channel reference from dst_parm to src_parm."""
    src_node = hou.node(src_path)
    dst_node = hou.node(dst_path)
    if not src_node:
        raise ValueError(f"Source node not found: {src_path}")
    if not dst_node:
        raise ValueError(f"Destination node not found: {dst_path}")
    src_p = src_node.parm(src_parm)
    dst_p = dst_node.parm(dst_parm)
    if not src_p:
        raise ValueError(f"Source parameter not found: {src_parm}")
    if not dst_p:
        raise ValueError(f"Destination parameter not found: {dst_parm}")
    ref = f'ch("{src_p.path()}")'
    dst_p.setExpression(ref, hou.exprLanguage.Hscript)
    return {"src": src_p.path(), "dst": dst_p.path(), "expression": ref}


def lock_parameter(node_path, parm_name, locked=True):
    """Lock or unlock a parameter."""
    node = hou.node(node_path)
    if not node:
        raise ValueError(f"Node not found: {node_path}")
    parm = node.parm(parm_name)
    if not parm:
        raise ValueError(f"Parameter not found: {parm_name} on {node_path}")
    parm.lock(locked)
    return {"path": node_path, "parm": parm_name, "locked": locked}


def hold(parms):
    """What `parms` hold now, keyframes included, to put back after."""
    held = []
    for parm in parms:
        keys = parm.keyframes()
        text = parm.parmTemplate().type() == hou.parmTemplateType.String
        held.append((parm, keys, None if keys else
                     (parm.unexpandedString() if text else parm.eval())))
    return held


def put_back(held):
    for parm, keys, value in held:
        parm.deleteAllKeyframes()
        if keys:
            parm.setKeyframes(keys)
        else:
            parm.set(value)
