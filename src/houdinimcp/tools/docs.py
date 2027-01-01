"""The Houdini side of the docs tool: which page belongs to a node in the scene."""
from ..handlers import node_info

MUTATES = False


def run(node):
    return node_info.get_node_doc_meta(node)
