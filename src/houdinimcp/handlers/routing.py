"""The network dots that hold the long wires in their lanes."""
import hou

from . import drawing

UNDER_SOURCE = 0.45    # from a source down to the dot of a wire that leaves it
ABOVE_READER = 0.3     # from the top of a reader up to the dot of its nearest wire
ROUNDED_ABOVE_READER = 0.5      # the same, with room for the curves
UNDER_PASSED = 0.35    # from an item down to the dot of a wire that turns under it
NEST = 0.12            # a lane further in turns into its reader this much higher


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


def _stops(wires, lanes):
    """[(lane, [(position of a dot, [(reader, input index) that it feeds])])]."""
    if not lanes:
        return []
    network = lanes[0].source.parent()
    vertical, rounded = drawing.vertical(network), drawing.rounded(network)
    above = ROUNDED_ABOVE_READER if rounded else ABOVE_READER
    shapes = {node: drawing.shape(node) for node in network.children()} if rounded else {}
    side = 0 if vertical else 1     # the axis across the way of the wires
    across = {lane: _across(lane, vertical) for lane in lanes}

    def spot(lane, along):
        return (across[lane], along) if vertical else (along, across[lane])

    def under(item, distance):
        """Right of the item, in a network that reads from left to right."""
        return drawing.shape(item)[1] - distance if vertical else \
            drawing.shape(item)[2] + distance

    def before(reader, distance):
        return drawing.shape(reader)[3] + distance if vertical else \
            drawing.shape(reader)[0] - distance

    # The places of the lanes into each reader.
    places = {}
    for lane in lanes:
        for reader, _ in lane.readers:
            places.setdefault(reader, set()).add(across[lane])
    found = []
    for lane in lanes:
        stops = []
        in_reader_column = not lane.side and lane.anchor != lane.source
        if lane.side or in_reader_column:
            stops.append((spot(lane, under(lane.source, UNDER_SOURCE)), []))
        if in_reader_column:
            stops[0][1].extend(lane.readers)
        else:
            for reader in dict.fromkeys(reader for reader, _ in lane.readers):
                start = reader.position()[side]
                distance = across[lane] - start
                further = sum((place - start) * distance > distance ** 2
                              for place in places[reader])
                along = before(reader, above + NEST * further) if lane.passed is None \
                    else under(lane.passed, UNDER_PASSED - NEST * further)
                stops.append((spot(lane, along),
                              [pair for pair in lane.readers if pair[0] == reader]))
        if rounded and (lane.side or in_reader_column):
            # The editor itself turns a rounded wire into its lane.
            ends = [drawing.in_point(*pair) for pair in lane.readers] if in_reader_column \
                else [stops[1][0]]
            if all(_clear(lane, end, shapes) for end in ends):
                stops.pop(0)
        if stops:
            found.append((lane, stops))
    return found


def _clear(lane, end, shapes):
    """True when the curve from the source of a lane to `end` passes behind no node: the
    arc of a long curve is wide, and cuts the corner."""
    line = drawing.wire_line([drawing.out_point(lane.source, lane.output), end],
                             lane.source.parent())
    ends = {lane.source, *(reader for reader, _ in lane.readers)}
    around = [min(point[0] for point in line), min(point[1] for point in line),
              max(point[0] for point in line), max(point[1] for point in line)]
    near = [shape for node, shape in shapes.items()
            if node not in ends and drawing.overlap(around, shape)]
    return not any(drawing.crosses(*piece, shape) for shape in near
                   for piece in zip(line, line[1:]))


def _across(lane, vertical):
    """Where a lane stands, across the way of the wires."""
    side = 0 if vertical else 1
    if lane.side:
        return lane.anchor.position()[side] + lane.away
    return (drawing.out_point(lane.source, lane.output) if lane.anchor == lane.source
            else drawing.in_point(*lane.readers[0]))[side]
