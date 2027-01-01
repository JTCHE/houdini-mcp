"""Parameter read/write handlers.

Houdini accepts a write that changes nothing, and it says nothing. These cases
do it: an expression, a keyframe, a lock, a parameter that another parameter
disables or hides, a strict range that clamps the value, a bit field written
by its token, and a channel reference, which sends the value to another node.
One function, `_write`, looks for all of them, so every path that writes a
parameter reports the same truth. `execute` reports the same through
`script_write_notes`.
"""

import hou

from . import cache, find, parameter_kinds, parameter_notes, parameter_state


def set_expression(node_path, parm_name, expression, language="hscript"):
    """Set an expression on a node parameter."""
    parm = find.parm(node_path, parm_name)
    node = parm.node()
    lang = hou.exprLanguage.Hscript if language == "hscript" else hou.exprLanguage.Python
    parm.setExpression(expression, lang)
    return {
        "path": node.path(),
        "parm": parm_name,
        "expression": expression,
        "language": language,
    }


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
        return {"parm": parm_name, "applied": False, "reason": find.no_parm(node, parm_name)}

    template = parm.parmTemplate()
    tokens, _labels = parameter_kinds.menu_of(template)
    report = {"parm": parm_name, "old": parm.eval()}
    if cache.unticks_load_from_disk(parm, value) and not allow_live_cache:
        return {**report, "applied": False, "reason": refused_live_cache()}
    before = parameter_notes.raw_text(parm)
    bits = parameter_kinds.bit_field(template)
    if bits and isinstance(value, (str, list, tuple)):
        try:
            value = _bit_sum(bits, value)
        except ValueError as error:
            return {**report, "applied": False, "bit_field": bits, "reason": str(error)}
        report["bits"] = value

    target = parameter_kinds.referenced(parm)
    if target and not follow_reference:
        return {**report, "applied": False, "reads_from": target.path(),
                "reason": f"this parameter reads {target.path()} through a channel "
                          f"reference, so a write would change that node, not this one. "
                          f"Call again with follow_reference=true to write "
                          f"{target.path()}, or write that parameter by its own path."}

    expression = parameter_kinds.expression(parm)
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
    left = parameter_kinds.expression(parm)
    if left and not keyframes and report["applied"]:
        # The value matches only at this frame; the expression still decides.
        report["applied"] = False
        expression = left
    if tokens:
        report["menu_tokens"] = tokens
    warnings = []
    if target:
        report["wrote_to"] = target.path()
    clamped = parameter_notes.range_note(template, value, report["new"])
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
    warnings += [text for _, text in parameter_notes.notes_of(parm, target, {}, before)]
    if cache.unticks_load_from_disk(parm, value):
        warnings.append(cache.UNTICK_RULE)
    if warnings:
        report["warnings"] = warnings
    return report


def locked_reason(parm):
    """Why a write to a locked parameter fails, and what to do."""
    expression = parameter_kinds.expression(parm)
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
    parm = find.node(node_path).parm(parm_name)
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
    found = parameter_state.state(parm)
    report.update({f"{key}_by": found[key] for key in ("disabled", "hidden") if key in found})
    if "controlled_by" in found:
        report["controlled_by"] = found["controlled_by"]
    return parameter_state.state_warnings(found)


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
    node = find.node(node_path)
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
    node = find.node(node_path)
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
    parm = find.parm(node_path, parm_name)
    node = parm.node()
    kind = parm.parmTemplate().type()
    if kind not in (hou.parmTemplateType.Button, hou.parmTemplateType.Toggle) \
            and not parm.parmTemplate().scriptCallback():
        raise ValueError(f"{node_path}/{parm_name} is a {kind.name()} parameter, not a button. "
                         f"Write a value to it with mode 'value'.")
    condition = parameter_state.state(parm).get("disabled")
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


def revert_parameter(node_path, parm_name):
    """Revert a parameter to its default value."""
    parm = find.parm(node_path, parm_name)
    parm.deleteAllKeyframes()
    # A node can carry temporary defaults, as after a merge, and an expression
    # can be one of them: go back to the defaults of the node type.
    parm.revertToAndRestorePermanentDefaults()
    left = parameter_kinds.expression(parm)
    report = {"path": node_path, "parm": parm_name, "value": parm.eval(), "reverted": True}
    if left:
        report["expression"] = left
    return report


def link_parameters(src_path, src_parm, dst_path, dst_parm):
    """Create a channel reference from dst_parm to src_parm."""
    source, target = find.parm(src_path, src_parm), find.parm(dst_path, dst_parm)
    reference = f'ch("{source.path()}")'
    target.setExpression(reference, hou.exprLanguage.Hscript)
    return {"src": source.path(), "dst": target.path(), "expression": reference}


def lock_parameter(node_path, parm_name, locked=True):
    """Lock or unlock a parameter."""
    parm = find.parm(node_path, parm_name)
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
