"""Wire nodes together, break a wire, or change input order."""
from . import items_of, unknown_mode
from ..handlers import wiring

MUTATES = True


def run(items=None, mode="connect", **defaults):
    wires = items_of(mode, items, defaults)
    if mode == "connect":
        return wiring.connect_nodes_batch([
            {"src_path": wire["src_path"], "dst_path": wire["dst_path"],
             "dst_input_index": wire.get("dst_input_index", 0),
             "src_output_index": wire.get("src_output_index", 0)}
            for wire in wires])
    if mode == "disconnect":
        return [wiring.disconnect_node_input(wire["path"], wire.get("input_index", 0))
                for wire in wires]
    if mode == "reorder":
        return wiring.reorder_inputs(wires[0]["path"], wires[0]["input_indices"])
    raise unknown_mode(mode)
