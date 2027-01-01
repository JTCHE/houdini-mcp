"""The layout faults that one write caused.

While a write runs, the calls that make, move or wire network items note the
network they change, and keep its items and its faults as they were before
the first change. After the write, the items that are new, moved or wired
differently are the items of the write: each goes into the network box whose
area it lies in, and the faults that involve them and that were not there
before go to the front of the result.

A network that was in the standard layout (see layout) stays in it: after a write that
adds, removes or wires nodes, it is laid out again. So what agents build from
nothing is always standard, and a network that the user placed by hand is left alone.
"""
import hou

from . import boxes, layout
from . import faults as layout_faults
from ..rules import saved_networks


def _parent(item, *rest, **named):
    return [item.parent()]


def _itself(network, *rest, **named):
    return [network]


def _ends(items, destination, *rest, **named):
    return [destination] + [item.parent() for item in items]


# (owner, method, the networks that a call changes, from its arguments)
WATCHED = [(hou.NetworkMovableItem, name, _parent) for name in ("setPosition", "move")] + \
    [(hou.Node, name, _parent) for name in ("setInput", "setFirstInput", "setNextInput",
                                            "insertInput", "setNamedInput", "destroy",
                                            "moveToGoodPosition")] + \
    [(hou.NetworkDot, name, _parent) for name in ("setInput", "insertInput", "destroy")] + \
    [(hou.NetworkBox, name, _parent) for name in ("addItem", "setBounds", "setSize",
                                                  "fitAroundContents")] + \
    [(hou.Node, name, _itself) for name in ("createNode", "copyItems", "createNetworkDot",
                                            "createNetworkBox", "createStickyNote",
                                            "layoutChildren", "pasteItemsFromClipboard")] + \
    [(hou.OpNode, "loadItemsFromFile", _itself)] + \
    [(hou, name, _ends) for name in ("copyNodesTo", "moveNodesTo")]

_running = []   # the outer watch; a write inside it reports through it


class Watch:
    """with Watch() as watch: <the write>, then watch.finish(result)."""

    def __enter__(self):
        self.outer = not _running
        self.saved = []
        if not self.outer:
            return self
        _running.append(self)
        self.networks = {}
        for owner, name, networks in WATCHED:
            original = getattr(owner, name)
            self.saved.append((owner, name, original))
            setattr(owner, name, self._watched(original, networks))
        return self

    def __exit__(self, *error):
        self._restore()
        return False

    def _restore(self):
        for owner, name, original in self.saved:
            setattr(owner, name, original)
        self.saved = []
        if self in _running:
            _running.remove(self)

    def _watched(self, original, networks):
        def watched(*arguments, **named):
            try:
                for network in networks(*arguments, **named):
                    self._note(network)
            except Exception:
                pass  # the call itself reports a bad argument
            return original(*arguments, **named)
        return watched

    def _note(self, network):
        if network is None or network.path() in self.networks or not network.isEditable():
            return
        faults = set(layout_faults.problems(network))
        self.networks[network.path()] = (network, _state(network), faults,
                                         layout.is_standard(network))
        saved_networks.touch(network.path(), faults)

    def finish(self, result):
        """The result, with the layout faults that the write caused first."""
        self._restore()
        if not self.outer:
            return result
        faults, placed, standard = {}, [], []
        for path, (network, before, old_faults, was_standard) in self.networks.items():
            try:
                after = _state(network)
            except hou.ObjectWasDeleted:
                continue
            new = {item for key, (item, _) in after.items() if key not in before}
            changed = {item for key, (item, signature) in after.items()
                       if key in before and before[key][1] != signature}
            # A box that is new or changed brings its nodes into the check.
            for frame in [item for item in new | changed if isinstance(item, hou.NetworkBox)]:
                changed |= {item for item in frame.items() if isinstance(item, hou.Node)}
            for item in new | changed:
                if isinstance(item, (hou.Node, hou.NetworkDot)):
                    line = boxes.adopt(item, item in new)
                    if line:
                        placed.append(line)
            rewired = {item for key, (item, signature) in after.items()
                       if isinstance(item, hou.Node) and signature[1:] != before.get(
                           key, (None, ()))[1][1:]}
            if was_standard and (rewired or before.keys() != after.keys()):
                if layout.layout(network, rewire=rewired)["moved"]:
                    standard.append(path)
            touched = [item for item in new | changed if not isinstance(item, hou.NetworkBox)]
            found = [fault for fault in layout_faults.problems(network, touched, finished=False)
                     if fault not in old_faults] if touched else []
            if found:
                faults[path] = found
        if not isinstance(result, dict):
            result = {"result": result}
        if standard:
            # The moves in the result are from before this layout.
            result = {**{key: value for key, value in result.items()
                         if not key.startswith("moved") and key != "placed_again"},
                      "laid_out_again": standard}
        if placed:
            result = {**result, "boxes": placed}
        if faults:
            faults = _brief(faults)
            # What a script printed is the answer that its caller asked for.
            result = ({**result, "layout_problems": faults} if "stdout" in result else
                      {"layout_problems": faults, **result})
        return result


def _brief(faults, most=6):
    """The first faults. A long script makes hundreds, and they hide its result."""
    kept, room = {}, most
    for path, lines in faults.items():
        if room > 0:
            kept[path] = lines[:room]
            room -= len(kept[path])
    left = {path: len(lines) - len(kept.get(path, ())) for path, lines in faults.items()}
    left = {path: count for path, count in left.items() if count}
    if left:
        kept["more"] = {"count": left, "read": "node_inspect mode 'layout' with the path of "
                                               "the network lists all its faults."}
    return kept


def _state(network):
    """{path: (item, what a change of it changes)} of the nodes, dots and
    boxes of a network: the place and the wires in, or the area and the
    members of a box."""
    state = {}
    for item in list(network.children()) + list(network.networkDots()):
        wires = tuple((connection.inputItem() and connection.inputItem().path(),
                       connection.outputIndex(), connection.inputIndex())
                      for connection in item.inputConnections())
        state[item.path()] = (item, (tuple(item.position()), wires))
    for frame in network.networkBoxes():
        state[frame.path()] = (frame, (tuple(frame.position()), tuple(frame.size()),
                                       tuple(item.path() for item in frame.items())))
    return state
