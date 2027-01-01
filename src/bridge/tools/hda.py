"""hda — digital assets: what is installed, and what is inside one."""
from mcp.types import ToolAnnotations

from ..connection import call_json

# uninstall and section_set change the asset for every node of its type.
ANNOTATIONS = ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                              idempotentHint=False, openWorldHint=False)

PARAMS = {
    "node_type": "get, sections, section_get, section_set: the asset type as list names it, "
                 'for example "labs::edge_damage::1.0" or "Sop/labs::edge_damage::1.0".',
    "category": 'list: keep one node category, for example "Sop".',
    "file_path": "install, uninstall, reload: the .hda file. create: the file to write.",
    "node_path": "update: the node to save into its asset. create: the subnet.",
    "name": "create: the type name.",
    "label": "create: the name in the TAB menu.",
    "section_name": 'section_get, section_set: the section, for example "PythonModule".',
    "content": "section_set: the text.",
}


def tool(mode: str = "list", node_type: str = None, category: str = None,
         file_path: str = None, node_path: str = None, name: str = None,
         label: str = None, section_name: str = None, content: str = None) -> str:
    """Read and change Houdini digital assets.

    mode:
      "list" — the installed assets.
      "get" — a definition: the file, the version and the tools.
      "install" — load a .hda file. It changes every node of its types.
      "uninstall" — unload a .hda file. It changes every node of its types.
      "reload" — read a .hda file again, after an edit on disk.
      "update" — save a node back into its asset.
      "create" — make an asset from a subnet.
      "sections" — the section names of an asset.
      "section_get" — the text of a section.
      "section_set" — write a section.
    """
    return call_json("hda", locals(), timeout=120.0)
