"""The wires between the nodes of a network, through the dots."""
import hou

# Node types that feed nothing on purpose: the end of a chain, and the input
# node of a subnet (a Material Builder), whose inputs are often not used.
TERMINAL = ("output", "null", "rop_", "filecache", "usdrender", "karma", "opengl",
            "ifd", "geometry", "alembic_rop", "fbx", "subnet", "matnet", "ropnet",
            "subinput")
# The flags that make a node a result.
END_FLAGS = ("isDisplayFlagSet", "isRenderFlagSet", "isMaterialFlagSet")


def source(item):
    """The node behind an item and the dots on the way."""
    dots = []
    while isinstance(item, hou.NetworkDot):
        dots.append(item)
        item = item.inputItem()
    return item, dots


def wires(nodes):
    """[(source, output, reader, input, dots)] for every wire into `nodes` that
    comes from a node or from an input of the subnet."""
    found = []
    for node in nodes:
        for connection in node.inputConnections():
            feeder, dots = source(connection.inputItem())
            if feeder is not None:
                found.append((feeder, connection.outputIndex(), node,
                              connection.inputIndex(), dots))
    return found


def readers(dot):
    """The nodes that a dot feeds, through other dots."""
    found = []
    for connection in dot.outputConnections():
        item = connection.outputItem()
        found += readers(item) if isinstance(item, hou.NetworkDot) else [item]
    return found


def _reached(start, neighbours):
    """Every node that `neighbours` leads to from `start`."""
    found, todo = set(), [start]
    while todo:
        for node in neighbours(todo.pop()):
            if node is not None and node not in found:
                found.add(node)
                todo.append(node)
    return found


def downstream(node):
    """Every node that cooks from `node`."""
    return _reached(node, lambda one: one.outputs())


def component(node):
    """Every node joined to `node` by wires, in either direction, and itself."""
    return _reached(node, lambda one: one.inputs() + one.outputs()) | {node}


def terminal(node):
    """True for a node that may feed nothing."""
    return node.name().upper().startswith("OUT") or \
        node.type().name().lower().startswith(TERMINAL) or \
        any(getattr(node, flag)() for flag in END_FLAGS if hasattr(node, flag)) or \
        (hasattr(node, "shaderType") and node.shaderType() != hou.shaderType.Generic) or \
        not node.outputConnectors()


def depths(nodes):
    """Row of each node: one more than the deepest input inside the set."""
    inside = set(nodes)
    depth = {}

    def walk(node, seen):
        if node in depth:
            return depth[node]
        if node in seen:          # a feedback loop, for example a solver SOP
            return 0
        seen.add(node)
        deepest = 0
        for parent in node.inputs():
            if parent in inside:
                deepest = max(deepest, walk(parent, seen) + 1)
        seen.discard(node)
        depth[node] = deepest
        return deepest

    for node in nodes:
        walk(node, set())

    # A node with no input inside the set would sit on the top row even when it
    # feeds something far down, which draws a long wire across the whole graph.
    # Drop it to just above the first node that reads it.
    for node in nodes:
        if any(parent in inside for parent in node.inputs()):
            continue
        readers = [reader for reader in node.outputs() if reader in inside]
        if readers:
            depth[node] = min(depth[reader] for reader in readers) - 1

    lowest = min(depth.values())
    return {node: row - min(lowest, 0) for node, row in depth.items()}
