"""The layout faults of a network: what a person sees at once in the network
editor, and no result of a node shows."""
import hou

from . import box_faults, cache, drawing, fit, graph, wire_faults
from ..rules import house


def problems(network, nodes=None, finished=True):
    """One line for each fault of the network, the house rules of the user
    included. With `nodes`, only the faults that involve one of them. A network
    that is not `finished` can have ends that feed nothing yet."""
    children = list(network.children())
    dots = list(network.networkDots())
    mine = set(children) | set(dots) if nodes is None else set(nodes)
    faults = wire_faults.problems(network, children, mine)
    faults += _covered(network, children, mine)
    if finished:
        faults += _dead_ends(children, dots, mine)
    faults += [fault for node in children if node in mine
               for fault in [cache.live_cache_problem(node)] if fault]
    faults += box_faults.problems(network, children, None if nodes is None else mine)
    faults += fit.problems(network, children, mine)
    if house.on("clean-networks"):
        faults += _untidy(network, children, mine)
    return faults


def _covered(network, children, mine):
    """Two nodes, or a sticky note and a node, that the editor draws on top of
    each other: names, comments and path text included."""
    boxes = {node: drawing.box(node) for node in children}
    faults = []
    for number, node in enumerate(children):
        for other in children[number + 1:]:
            if (node in mine or other in mine) and drawing.overlap(boxes[node], boxes[other]):
                faults.append(f"{node.name()} and {other.name()} overlap: a name, a comment or "
                              f"a path covers the other")
    for note in network.stickyNotes():
        covered = next((node for node in children if node in mine
                        and drawing.overlap(drawing.shape(note), boxes[node])), None)
        if covered is not None:
            faults.append(f"the sticky note {note.name()} covers {covered.name()}")
    return faults


def _dead_ends(children, dots, mine):
    return [f"the dot {dot.name()} feeds nothing" for dot in dots
            if dot in mine and not dot.outputConnections()] + \
           [f"{node.name()} feeds nothing and is not an OUT_ or Output node" for node in children
            if node in mine and not node.outputConnections() and not graph.terminal(node)]


def _untidy(network, children, mine):
    """The faults of the house rule clean-networks."""
    faults = [f"{node.name()} has a node comment: put the text in a sticky note "
              f"(node_edit mode note) and clear the comment"
              for node in children if node in mine and node.comment()]
    if network.childTypeCategory() == hou.sopNodeTypeCategory() and not any(
            node.type().name() == "output" for node in children):
        faults += [f"the display node {node.name()} is a Null: end the network with one Output "
                   f"SOP named OUT_<NAME>; a Null OUT_ is for a result that another network reads"
                   for node in children if node in mine and node.type().name() == "null"
                   and node.name().upper().startswith("OUT") and node.isDisplayFlagSet()]
    return faults
