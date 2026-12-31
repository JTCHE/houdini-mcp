"""A viewer does not cook a long simulation live.

A viewer cooks what it shows after the call ends, where guard.py holds nothing.
So the dispatch compares what the viewers show before and after a call.
"""
import hou

from . import live_simulation


class Watch:
    """The frame and the shown nodes before a call."""

    def __init__(self):
        self.frame = hou.frame()
        self.shown = shown_nodes()
        self.scene = hou.hipFile.path()

    def restore_frame(self):
        """An undo does not put the frame back."""
        if hou.frame() != self.frame:
            hou.setFrame(self.frame)

    def problem(self, command):
        """Why the viewers must not show the state after `command`, or None."""
        # A scene opens at the frame that its user saved, and an undo goes back
        # to a state that was there.
        if command == "scene_file" or hou.hipFile.path() != self.scene:
            return None
        now = shown_nodes()
        if hou.frame() == self.frame and now == self.shown:
            return None
        return problem_at(now, hou.frame())


def problem_at(nodes, frame):
    for node in nodes:
        found = live_simulation.problem(node, frame)
        if found:
            return (f"The viewer shows {node.path()} and would cook it at frame {frame:g}. {found} "
                    f"Or put the display flag on a node that is not simulated, then go to the frame.")
    return None


def shown_nodes():
    """The SOPs that the viewers in front cook. Empty when nothing cooks alone:
    no window, or the manual update mode."""
    # The server imports the tools, and the tools import this module.
    from ..server import user_update_mode
    if not hou.isUIAvailable() or user_update_mode() == "Manual":
        return []
    found = []
    for pane in hou.ui.paneTabs():
        if pane.type() == hou.paneTabType.SceneViewer and pane.isCurrentTab():
            found += _displayed(pane.pwd())
    return found


def _displayed(network):
    # ponytail: a LOP viewer is not read. Read it when the rules follow LOPs to SOPs.
    if network.childTypeCategory() == hou.sopNodeTypeCategory():
        objects = [network]
    elif network.childTypeCategory() == hou.objNodeTypeCategory():
        objects = [child for child in network.children()
                   if isinstance(child, hou.ObjNode) and child.isObjectDisplayed()
                   and child.childTypeCategory() == hou.sopNodeTypeCategory()]
    else:
        objects = []
    return [node for node in (one.displayNode() for one in objects) if node is not None]
