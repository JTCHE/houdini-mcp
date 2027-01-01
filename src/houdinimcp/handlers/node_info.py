"""What one node is: type, flags, wires and changed parameters."""

from . import find


def _parm_default_value(parm):
    """Return the default scalar value for one parm component, or None on failure."""
    try:
        defaults = parm.parmTemplate().defaultValue()
        if isinstance(defaults, (tuple, list)):
            idx = parm.componentIndex()
            return defaults[idx] if idx < len(defaults) else (defaults[0] if defaults else None)
        return defaults
    except Exception:
        return None


def _menu_label(template, val):
    """Map a menu parm's value to its label, or None if the parm has no menu.

    Handles both integer-indexed menus (Int/Menu templates, eval -> index) and
    string-token menus (String templates, eval -> token).
    """
    try:
        labels = template.menuLabels()
        if not labels:
            return None
        if isinstance(val, bool):
            return None
        if isinstance(val, (int, float)):
            idx = int(val)
            if 0 <= idx < len(labels):
                return labels[idx]
            return None
        if isinstance(val, str):
            items = template.menuItems()
            if items and val in items:
                return labels[items.index(val)]
    except Exception:
        pass
    return None


def get_node_info(path, include_all_parms=False):
    """Returns detailed information about a node.

    By default only changed parameters are returned (token-lean).
    Pass include_all_parms=True for the full parameter table.
    """
    node = find.node(path)

    node_type = node.type()
    color = node.color()

    node_info = {
        "name": node.name(),
        "path": node.path(),
        "type": node_type.name(),
        "type_label": node_type.description(),
        "category": node_type.category().name(),
        "position": [node.position()[0], node.position()[1]],
        "color": list(color.rgb()),
        "is_bypassed": getattr(node, "isBypassed", lambda: None)(),
        "is_displayed": getattr(node, "isDisplayFlagSet", lambda: None)(),
        "is_rendered": getattr(node, "isRenderFlagSet", lambda: None)(),
        "inputs": [],
        "outputs": [],
    }

    changed = []
    unchanged_count = 0

    for parm in node.parms():
        template = parm.parmTemplate()
        ptype = template.type()
        is_at_default = parm.isAtDefault()

        if is_at_default and not include_all_parms:
            unchanged_count += 1
            continue

        try:
            val = parm.eval()
        except Exception:
            val = parm.rawValue()

        entry = {
            "id": parm.name(),
            "label": template.label(),
            "value": str(val),
            "type": ptype.name(),
        }

        # Resolve a human-readable label for menu parms (returns None if not a menu)
        lbl = _menu_label(template, val)
        if lbl is not None:
            entry["value_label"] = lbl

        if not is_at_default:
            default = _parm_default_value(parm)
            if default is not None:
                entry["default"] = str(default)
                dlbl = _menu_label(template, default)
                if dlbl is not None:
                    entry["default_label"] = dlbl

        changed.append(entry)

    node_info["changed_parameters"] = changed
    node_info["parameter_count"] = len(node.parms())
    node_info["unchanged_count"] = unchanged_count

    for connection in node.inputConnections():
        in_node = connection.inputNode()
        entry = {"index": connection.inputIndex()}
        item = connection.inputItem()
        if item is not None and item != in_node:
            # A dot (or a subnet input) is what is wired here; the node is behind it.
            entry["via"] = item.path() if hasattr(item, "path") else str(item)
        if in_node is not None:
            entry.update(name=in_node.name(), path=in_node.path(), type=in_node.type().name())
        node_info["inputs"].append(entry)

    for out_conn in node.outputConnections():
        out_node = out_conn.outputNode()
        if out_node is None:
            # The wire goes into a dot; list the readers behind it.
            node_info.setdefault("outputs_via_dots", []).extend(
                reader.path() for reader in out_conn.outputItem().outputs())
            continue
        node_info["outputs"].append({
            "name": out_node.name(),
            "path": out_node.path(),
            "type": out_node.type().name(),
            "input_index": out_conn.inputIndex(),
        })

    return node_info


def get_node_doc_meta(path):
    """Return type/category/defaultHelpUrl for a node so the bridge can fetch its docs."""
    node = find.node(path)
    node_type = node.type()
    try:
        help_url = node_type.defaultHelpUrl()
    except Exception:
        help_url = None
    return {
        "type_name": node_type.name(),
        "category": node_type.category().name(),
        "default_help_url": help_url,
    }
