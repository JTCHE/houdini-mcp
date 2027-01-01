"""TOP networks: cook them, read their state, dirty or cancel them."""
from . import unknown_mode
from ..handlers import pdg as handler
from ..rules import cache_version

MUTATES = True

MODES = ("cook", "status", "workitems", "dirty", "cancel")


def run(path, mode="status", state=None, dirty_all=False, overwrite=False):
    if overwrite and mode != "cook":
        raise ValueError(f"mode '{mode}' does not read overwrite. 'cook' does.")
    if mode == "cook":
        with cache_version.overwriting(overwrite):
            return handler.pdg_cook(path)
    if mode == "status":
        return handler.pdg_status(path)
    if mode == "workitems":
        return handler.pdg_workitems(path, state)
    if mode == "dirty":
        return handler.pdg_dirty(path, dirty_all)
    if mode == "cancel":
        return handler.pdg_cancel(path)
    raise unknown_mode(mode, MODES)
