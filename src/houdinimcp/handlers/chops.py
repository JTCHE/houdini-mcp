"""CHOP (channel) handlers."""
import hou

from . import find


def get_chop_data(path, channel=None, start=None, end=None):
    """Get CHOP channel data, optionally for a specific channel and frame range."""
    node = find.node(path)
    tracks = node.tracks()
    result = []
    for track in tracks:
        if channel and track.name() != channel:
            continue
        samples = list(track.allSamples())
        if start is not None or end is not None:
            s = start or 0
            e = end or len(samples)
            samples = samples[s:e]
        result.append({
            "name": track.name(),
            "num_samples": len(samples),
            "samples": [float(s) for s in samples[:1000]],  # cap at 1000
        })
    return {"path": path, "channels": result}


def list_chop_channels(path):
    """List all channels in a CHOP node."""
    node = find.node(path)
    channels = []
    for track in node.tracks():
        channels.append({
            "name": track.name(),
            "num_samples": track.numSamples(),
        })
    return {"path": path, "count": len(channels), "channels": channels}


def export_chop_to_parm(chop_path, channel_name, target_path, parm_name):
    """Export a CHOP channel to a parameter."""
    find.node(chop_path)
    parm = find.parm(target_path, parm_name)
    # Set a CHOP export expression
    expr = f'chop("{chop_path}/{channel_name}")'
    parm.setExpression(expr, hou.exprLanguage.Hscript)
    return {"chop": chop_path, "channel": channel_name, "target_parm": parm.path(), "expression": expr}
