"""The column of each block of a graph. The chain that ends in the main result is
one straight line. A branch that joins it stands to its right, or to its left when
fewer wires cross there, and a branch is laid out by the same rule."""

TRIES = 250     # the most layouts that one search counts


def columns(blocks, wires, main_input, results, row, heights, widths, drawn, allowed, start):
    """{block: column} for one connected graph. `wires` is a list of (source,
    reader) in the order of the inputs. `main_input` gives the source that a block stands
    under, if it is in this graph. `results` are the blocks that hold an Output node.
    `drawn` gives (crossings, width of the wires, work) for {block: column}. The search
    stops after the work `allowed`. It starts from `start`, the order that another search
    returned, or None. Returns (the columns, the crossings, the work, the order)."""
    readers = {block: [] for block in blocks}
    for source, reader in wires:
        readers[source].append(reader)
    chains = _chains(blocks, main_input, readers, results)
    chain_of = {block: number for number, chain in enumerate(chains) for block in chain}
    port = {}
    for number, (source, _) in enumerate(wires):
        port.setdefault(source, number)

    def parent(number):
        """The chain that this one joins, or the one it leaves when it is an end."""
        chain = chains[number]
        if readers[chain[-1]]:
            return chain_of[max(readers[chain[-1]], key=row.get)]
        return chain_of[main_input[chain[0]]] if chain[0] in main_input else 0

    branches = {number: [] for number in range(len(chains))}
    for number in range(1, len(chains)):
        above, seen = parent(number), {number}
        while above and above not in seen:
            seen.add(above)
            above = parent(above)
        branches[0 if above else parent(number)].append(number)
    taken = [_taken(chain, main_input, readers, row, heights, widths) for chain in chains]

    def nearest(number):
        chain = chains[number]
        return (max(line for line, _ in taken[number]), port.get(chain[-1], 0),
                -row[chain[0]], blocks.index(chain[0]))

    for number in branches:
        branches[number].sort(key=nearest)
    order = [0]
    for number in order:
        order += branches[number]
    left = set()
    if start:
        left.update(start[0])
        for number, siblings in start[1].items():
            if set(siblings) == set(branches[number]):
                branches[number] = list(siblings)

    def placed():
        place = _places(order, branches, left, taken)
        return {block: place[number] for number, chain in enumerate(chains) for block in chain}

    def cost(column):
        crossed, width, pairs = drawn(column)
        return (crossed, len(left), round(width, 3)), pairs

    best = placed()
    lowest, work = cost(best)
    tries = min(TRIES, allowed // max(work, 1))
    spent, better = work, True

    def result():
        kept = {number: tuple(siblings) for number, siblings in branches.items()}
        return best, lowest[0], spent, (frozenset(left), kept)

    while better and lowest[0]:
        better = False
        for change in _changes(order, branches, left):
            if not tries or not lowest[0]:
                return result()
            tries -= 1
            spent += work
            undo = change()
            column = placed()
            now = cost(column)[0]
            if now < lowest:
                best, lowest, better = column, now, True
            else:
                undo()
    return result()


def _changes(order, branches, left):
    """Functions that each make one change, and return the function that undoes it."""
    def turn(number):
        left.symmetric_difference_update({number})
        return lambda: left.symmetric_difference_update({number})

    def move(siblings, place, target):
        siblings.insert(target, siblings.pop(place))
        return lambda: siblings.insert(place, siblings.pop(target))

    for number in order[1:]:
        yield lambda: turn(number)
    for number in order:
        siblings = branches[number]
        for place in range(len(siblings)):
            for target in dict.fromkeys((0, place - 1, len(siblings) - 1)):
                if 0 <= target != place:
                    yield lambda: move(siblings, place, target)


def _taken(chain, main_input, readers, row, heights, widths):
    """The (row, column) cells of a chain that stands in column 0, with the wire down to
    its last reader and the wire down to its first block."""
    found = {(line, column) for block in chain for column in range(widths[block])
             for line in range(row[block], row[block] + heights[block])}
    first, last = row[chain[0]], row[chain[-1]] + heights[chain[-1]]
    if chain[0] in main_input:
        above = main_input[chain[0]]
        first = min(first, row[above] + heights[above])
    last = max([last] + [row[reader] for block in chain for reader in readers[block]])
    return found | {(line, 0) for line in range(first, last)}


def _places(order, branches, left, taken):
    """The column of each chain. A branch is placed as one piece, in the nearest free
    columns right or left of the chain that it joins."""
    filled, offset = {}, {0: 0}
    for number in reversed(order):
        cells = set(taken[number])
        for branch in branches[number]:
            shape = filled.pop(branch)
            if branch in left:
                shift, step = -1 - max(column for _, column in shape), -1
            else:
                shift, step = 1 - min(column for _, column in shape), 1
            while any((line, column + shift) in cells for line, column in shape):
                shift += step
            offset[branch] = shift
            cells.update((line, column + shift) for line, column in shape)
        filled[number] = cells
    for number in order:
        for branch in branches[number]:
            offset[branch] += offset[number]
    return offset


def _chains(blocks, main_input, readers, results):
    """The straight chains, the main one first. Each block goes on into one
    reader that takes it as its main input."""
    inputs = {block: [] for block in blocks}
    for source in blocks:
        for reader in readers[source]:
            inputs[reader].append(source)
    below = {block: len(_reach(block, readers.get)) for block in blocks}
    ends = [block for block in blocks if not readers[block]]
    spine = [max(ends, key=lambda block: (
        block in results, len(_reach(block, inputs.get)), -blocks.index(block)))]
    while spine[-1] in main_input:
        spine.append(main_input[spine[-1]])
    spine_set = set(spine)
    following = {}
    for block in blocks:
        heirs = [reader for reader in readers[block] if main_input.get(reader) == block]
        if heirs:
            following[block] = max(heirs, key=lambda reader: (
                reader in spine_set, below[reader], -blocks.index(reader)))
    followed = set(following.values())
    chains = []
    for block in [spine[-1]] + [one for one in blocks if one != spine[-1]]:
        if block in followed:
            continue
        chain = [block]
        while chain[-1] in following:
            chain.append(following[chain[-1]])
        chains.append(chain)
    return chains


def _reach(start, neighbours):
    found, todo = {start}, [start]
    while todo:
        for block in neighbours(todo.pop()):
            if block not in found:
                found.add(block)
                todo.append(block)
    return found
