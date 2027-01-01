"""What a write to a parameter did that the write itself does not show."""
import re

import hou

from . import parameter_kinds, parameter_state


def range_note(template, asked, now):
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


def raw_text(parm):
    try:
        return parm.unexpandedString()
    except hou.OperationFailed:
        return None


def held_before(parm):
    """What a script write must compare with: the text and the expression that
    the parameter held before the write."""
    return raw_text(parm), parameter_kinds.expression(parm)


def notes_of(parm, target=None, found=None, before=None):
    """[(kind, sentence)] after a write to `parm` that the write itself cannot
    show: the node it really changed, a state that makes the cook ignore it,
    and text that Houdini expands. `found` is the state, read when None.
    `before` is the text the parameter held before the write."""
    notes = []
    if target:
        notes.append(("reference", f"the value went to {target.path()}, not to "
                                   f"{parm.path()}, because this parameter reads it "
                                   f"through a channel reference."))
    found = parameter_state.state(parm) if found is None else found
    kinds = [key for key in ("disabled", "hidden", "disabled_when", "hidden_when", "ignored",
                             "controlled_by") if key in found]
    notes += list(zip(kinds, parameter_state.state_warnings(found)))
    expanded = expansion_warning(parm, parm.parmTemplate(), before)
    if expanded:
        notes.append(("expanded", expanded))
    return notes


def script_write_notes(parm, value, target, before=(None, None)):
    """[(kind, line)] for a parameter that a script wrote in a way that changes
    nothing, or changes something else. Empty for a plain write. `target` is
    the parameter that a channel reference sent the write to, and `before` the
    text and the expression it held (see held_before), both read before the write."""
    template = parm.parmTemplate()
    before, expression_before = before
    notes = notes_of(parm, target, None, before)
    bits = parameter_kinds.bit_field(template)
    if bits and isinstance(value, str):
        notes.append(("bit_field", f"this menu is a bit field, and Houdini stored {value!r} "
                                   f"as the item index {parm.eval()}, not as its bit. Write "
                                   f"the sum of the bits: {bits}."))
    clamped = range_note(template, value, parm.eval())
    if clamped:
        notes.append(("clamped", clamped))
    if parm.name() == "snippet" and isinstance(value, str):
        from .vex import size_note
        rule = size_note(value)
        if rule:
            notes.append(("house_rule", rule))
    # A write at a frame without a key adds a key and keeps the expression
    # keys: the $F of a Time Shift whose default key is at frame 1001. Then
    # parm.expression() fails, so look for the old expression in the keys.
    expression = parameter_kinds.expression(parm) or (expression_before if any(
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
    return [(kind, f"{parm.path()}: {line}") for kind, line in notes_of(parm)]

# A number of the playbar: a text that names one wants the number.
TIME_VARIABLE = re.compile(r"\$\{?(F\d*|FF|FPS|T|FSTART|FEND|RFSTART|RFEND|NFRAMES|TLENGTH)\}?")


def expansion_warning(parm, template, before=None):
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
