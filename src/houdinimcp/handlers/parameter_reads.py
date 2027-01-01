"""Read the parameters of a node, with a filter."""

import hou

from . import find, match, parameter_kinds, parameter_state


def name_parameters(path, pattern=None):
    """The names and labels of the parameters of a node, and nothing else.

    The cheapest answer to "what is this parameter called". A full read of a
    solver has hundreds of thousands of characters and a client drops it.
    """
    node = find.node(path)
    found = []
    for parm in node.parms():
        if not matches(parm, pattern):
            continue
        found.append({"name": parm.name(), "label": parm.parmTemplate().label(),
                      "type": parm.parmTemplate().type().name()})
    return {"path": path, "count": len(found), "parameters": found}


def describe(parm, with_menu=True):
    """Everything a caller must know about one parameter before it writes."""
    template = parm.parmTemplate()
    tokens, labels = parameter_kinds.menu_of(template) if with_menu else (None, None)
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
    found = parameter_state.state(parm)
    for key in ("disabled", "hidden"):
        if key in found:
            report[f"{key}_by"] = found[key]
    # An undecided rule matters where a value was written: a written value that
    # the cook ignores reads as live data. At the default it is only noise.
    if not report["is_at_default"]:
        report.update({key: found[key] for key in ("disabled_when", "hidden_when")
                       if key in found})
    expression = parameter_kinds.expression(parm)
    if expression:
        report["expression"] = expression
        report["expression_language"] = str(parm.expressionLanguage())
    # An expression counts as one keyframe in Houdini. Only real keys matter
    # here, so an expression does not become a false "this is animated".
    if parm.keyframes() and not expression:
        report["keyframe_count"] = len(parm.keyframes())
    target = parameter_kinds.referenced(parm)
    if target:
        report["reads_from"] = target.path()
    if tokens:
        report["menu_tokens"] = tokens
        report["menu_labels"] = labels
        # eval() on a menu that stores an index never returns the token, so a
        # caller that compares them is always wrong. Give both.
        bits = parameter_kinds.bit_field(template)
        if bits:
            report["bit_field"] = bits
            report["bits_set"] = [token for token, bit in bits.items() if value & bit]
        elif isinstance(value, int) and 0 <= value < len(tokens):
            report["menu_token"] = tokens[value]
    return report


def get_parameter_schema(node_path, parm=None, pattern=None):
    """The templates of the parameters: type, range, menu tokens.

    `parm` reads one. `pattern` keeps the names that match, for example
    "*field*". A large node has thousands of templates, and an answer that
    holds all of them is too big for a client to read.
    """
    node = find.node(node_path)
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
        tokens, labels = parameter_kinds.menu_of(template)
        if tokens:
            info["menu_items"] = tokens
            info["menu_labels"] = labels
        if hasattr(template, "minValue"):
            info["min"] = template.minValue()
            info["max"] = template.maxValue()
        found = parameter_state.state(one)
        info.update({f"{key}_by": found[key] for key in ("disabled", "hidden")
                     if key in found})
        bits = parameter_kinds.bit_field(template)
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
            raise ValueError(find.no_parm(node, parm))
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
    node = find.node(node_path)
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
        expression = parameter_kinds.expression(one)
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
    parm = find.parm(node_path, parm_name)
    found = [{"path": other.path(), "expression": parameter_kinds.expression(other)}
             for other in parm.parmsReferencingThis() if other.path() != parm.path()]
    return {"path": node_path, "parm": parm_name, "count": len(found), "read_by": found}


def get_expression(node_path, parm_name):
    """Get the expression set on a parameter, if any."""
    parm = find.parm(node_path, parm_name)
    try:
        expr = parm.expression()
        lang = str(parm.expressionLanguage())
        return {"path": node_path, "parm": parm_name, "expression": expr, "language": lang}
    except hou.OperationFailed:
        return {"path": node_path, "parm": parm_name, "expression": None}
