"""The network dots that hold the long wires in their lanes."""
import hou

from . import drawing, spacing, wire_faults
from . import lanes as lane_rules

UNDER_SOURCE = 0.45    # from a source down to the dot of a wire that leaves it
ABOVE_READER = 0.3     # from the top of a reader up to the dot of its nearest wire
NEST = 0.12            # a wire from further away comes in this much higher


def route(wires, lanes, rewire=None):
    """Put the wires of `lanes` on dots, and take the dots out of the other `wires`, a list
    of (source, output, reader, input index, dots). Returns the nodes whose wiring
    changed: they cook again. So a dot that is there is moved, and not made again. With
    `rewire`, a wire into any other node keeps the count of its dots."""
    held = {(reader, index): dots for _, _, reader, index, dots in wires}
    unused = {dot: None for dots in held.values() for dot in dots}
    changed, straight = [], dict.fromkeys(held)

    def wire(item, source, output, index=None):
        """Wire an input, when it is not wired so already."""
        now = next((one for one in item.inputConnections()
                    if index is None or one.inputIndex() == index), None)
        # Behind a dot, a wire tells the output of the node, not of the dot.
        if now is not None and now.inputItem() == source and (
                isinstance(source, hou.NetworkDot) or now.outputIndex() == output):
            return False
        item.setInput(*(source, output) if index is None else (index, source, output))
        return True

    def fixed(pair, count):
        return rewire is not None and pair[0] not in rewire and len(held[pair]) != count

    for lane, stops in _stops(wires, lanes):
        if any(fixed(pair, number) for number, (_, readers) in enumerate(stops, 1)
               for pair in readers):
            for pair in lane.readers:
                straight.pop(pair)
                for dot in held[pair]:
                    unused.pop(dot, None)
            continue
        feeder, output, moved = lane.source, lane.output, False
        mine = [dot for pair in lane.readers for dot in held[pair]]
        for spot, readers in stops:
            # The dots of a wire are in order from its reader up to its source.
            last = [held[pair][0] for pair in readers if held[pair]] or \
                [held[pair][-1] for pair in lane.readers if held[pair]]
            dot = next((one for one in last + mine if one in unused), None)
            if dot is None:
                dot = lane.source.parent().createNetworkDot()
            unused.pop(dot, None)
            moved |= wire(dot, feeder, output)
            dot.setPosition(hou.Vector2(*spot))
            for reader, index in readers:
                straight.pop((reader, index))
                if wire(reader, dot, 0, index) or moved:
                    changed.append(reader)
            feeder, output = dot, 0
    for source, output, reader, index, dots in wires:
        if (reader, index) not in straight:
            continue
        if fixed((reader, index), 0):
            for dot in dots:
                unused.pop(dot, None)
        elif wire(reader, source, output, index):
            changed.append(reader)
    for dot in unused:
        dot.destroy()
    return list(dict.fromkeys(changed))


def split_levels(wires, lanes):
    """The lanes that keep rounded wires apart. A rounded wire runs across just under its
    source, so two sources in one row can draw their wires on one line: a dot under one of
    them brings its wires lower."""
    if not wires or not drawing.rounded(wires[0][0].parent()):
        return []
    way = {}        # (reader, input index) -> the dots on the way there
    for lane, stops in _stops(wires, lanes):
        passed = []
        for spot, readers in stops:
            passed.append(spot)
            way.update((pair, list(passed)) for pair in readers)
    runs, direct = {}, {}
    for source, output, reader, index, _ in wires:
        pair, feeder = (reader, index), (source, output)
        line = drawing.wire_line([drawing.out_point(source, output), *way.get(pair, []),
                                  drawing.in_point(reader, index)], True)
        runs.setdefault(feeder, []).append((reader, wire_faults.runs(line)))
        if pair not in way:
            direct.setdefault(feeder, []).append(pair)
    found = []
    # The source with the fewest wires gets the dot.
    for feeder, pairs in sorted(direct.items(), key=lambda item: len(item[1])):
        if any(reader != other_reader and wire_faults.on_top(line, other_line)
               for other, others in runs.items() if other[0] != feeder[0]
               for reader, line in runs[feeder] for other_reader, other_line in others):
            lane = lane_rules.Lane(*feeder, feeder[0], False)
            lane.readers, lane.under = pairs, True
            found.append(lane)
            runs.pop(feeder)
    return found


def _stops(wires, lanes):
    """[(lane, [(position of a dot, [(reader, input index) that it feeds])])]."""
    if not lanes:
        return []
    vertical = drawing.vertical(lanes[0].source.parent())
    side = 0 if vertical else 1     # the axis across the way of the wires
    across = {lane: _across(lane, vertical) for lane in lanes}

    def spot(lane, along):
        return (across[lane], along) if vertical else (along, across[lane])

    def after(source):
        return source.position()[1] - UNDER_SOURCE if vertical else \
            drawing.shape(source)[2] + UNDER_SOURCE

    def before(reader, distance):
        return drawing.shape(reader)[3] + distance if vertical else \
            drawing.shape(reader)[0] - distance

    # Where each wire comes from, for the order of the wires into one reader.
    origin = {(reader, index): source.position()[side] for source, _, reader, index, _ in wires}
    origin.update({pair: across[lane] for lane in lanes for pair in lane.readers})
    found = []
    for lane in lanes:
        stops = []
        if lane.under:
            found.append((lane, [(spot(lane, after(lane.source)), lane.readers)]))
            continue
        if lane.place is not None or lane.anchor != lane.source:
            stops.append((spot(lane, after(lane.source)), []))
        if lane.place is None and lane.anchor != lane.source:
            stops[0][1].extend(lane.readers)
        else:
            for reader in dict.fromkeys(reader for reader, _ in lane.readers):
                start = reader.position()[side]
                distance = across[lane] - start
                nearer = len({place for (one, _), place in origin.items() if one == reader
                              and 0 < (place - start) * distance < distance ** 2})
                stops.append((spot(lane, before(reader, ABOVE_READER + NEST * nearer)),
                              [pair for pair in lane.readers if pair[0] == reader]))
        found.append((lane, stops))
    return found


def _across(lane, vertical):
    """Where a lane stands, across the way of the wires."""
    if lane.place is None:
        if vertical:
            return lane.anchor.position()[0] + drawing.size(lane.anchor)[0] / 2
        if lane.anchor == lane.source:
            return drawing.out_point(lane.source, lane.output)[1]
        return drawing.in_point(*lane.readers[0])[1]
    if vertical:
        return lane.anchor.position()[0] - spacing.lane_offset(lane)
    return drawing.shape(lane.anchor)[3] + spacing.line_offset(lane)
