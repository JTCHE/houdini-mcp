"""The column of each block of a graph. The chain that ends in the main result is
one straight line on the left. All that feeds it stands to its right, and what
it feeds last stands furthest right, so the long wires nest and do not cross."""


def columns(blocks, wires, main_input, results, row, heights, widths, ports_up):
    """{block: column} for one connected graph. `wires` is a list of (source,
    reader) in the order of the inputs. `main_input` gives the source that a block stands
    under, if it is in this graph. `results` are the blocks that hold an Output node.
    `ports_up` is true when the inputs are on the top side of a node, and false when they
    are on its left side."""
    readers = {block: [] for block in blocks}
    for source, reader in wires:
        readers[source].append(reader)
    chains = _chains(blocks, main_input, readers, results)
    chain_of = {block: chain for chain in chains for block in chain}
    port = {}
    for number, (source, reader) in enumerate(wires):
        port.setdefault(source, -number if ports_up else number)

    def parent(chain):
        """The chain that this one joins, or the one it leaves when it is an end."""
        if readers[chain[-1]]:
            return chain_of[max(readers[chain[-1]], key=row.get)]
        return chain_of[main_input[chain[0]]] if chain[0] in main_input else None

    def span(chain):
        """The rows that a chain takes, with the wire down to its last reader."""
        last = max([row[block] + heights[block] - 1 for block in chain] +
                   [row[reader] - 1 for block in chain for reader in readers[block]])
        return row[chain[0]], last

    beside = {id(chain): [] for chain in chains}
    for chain in chains[1:]:
        above, seen = parent(chain), {id(chain)}
        while above is not None and above is not chains[0] and id(above) not in seen:
            seen.add(id(above))
            above = parent(above)
        joined = parent(chain) if above is chains[0] else chains[0]
        beside[id(joined)].append(chain)

    column, taken = {}, {}
    todo = [(chains[0], 0)]
    while todo:
        chain, start = todo.pop()
        first, last = span(chain)
        place = max([start] + [taken.get(line, 0) for line in range(first, last + 1)])
        width = max(widths[block] for block in chain)
        for line in range(first, last + 1):
            taken[line] = place + width
        for block in chain:
            column[block] = place
        nearest = sorted(beside[id(chain)], key=lambda one: (
            span(one)[1], port.get(one[-1], 0), -row[one[0]], blocks.index(one[0])))
        todo += [(one, place + width) for one in reversed(nearest)]
    return column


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
