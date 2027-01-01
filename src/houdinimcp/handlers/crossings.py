"""How often the wires of a layout cross, counted exactly from their level and upright
pieces. Each route that a wire can take is counted against each route of each other wire,
so the choice of the routes and of the places reads one table."""
import numpy

# Two pieces read as one wire when they share more than SHARED and stand closer than NEAR.
SHARED = 0.1
NEAR = 0.1


def table(paths, sources, readers):
    """The crossings between each two of `paths`, as a square array. A path is the list of
    the corners of one route, and its first piece is the level run under its source. Two
    runs on one level cross when their ends are in the other order. `sources` and `readers`
    name its ends with a number. Two wires from one source do not count, and two wires into
    one reader can share a run."""
    count = len(paths)
    pieces = numpy.array([(*first, *second, number) for number, path in enumerate(paths)
                          for first, second in zip(path, path[1:]) if first != second],
                         dtype=float).reshape(-1, 5)
    low = numpy.minimum(pieces[:, 0:2], pieces[:, 2:4])
    high = numpy.maximum(pieces[:, 0:2], pieces[:, 2:4])
    owner = pieces[:, 4].astype(int)
    level = high[:, 0] - low[:, 0] > high[:, 1] - low[:, 1]
    found = numpy.zeros(count * count, dtype=int)
    sources, readers = numpy.array(sources), numpy.array(readers)

    def add(first, second):
        nonlocal found
        found += numpy.bincount(first * count + second, minlength=count * count)

    def inside(value, lower, upper):
        return (lower + 1e-9 < value) & (value < upper - 1e-9)

    parted = inside(low[~level, 0], low[level, 0][:, None], high[level, 0][:, None]) & \
        inside(low[level, 1][:, None], low[~level, 1], high[~level, 1])
    one, other = numpy.nonzero(parted)
    add(owner[level][one], owner[~level][other])
    runs = numpy.array([(*path[0], path[1][0]) for path in paths])
    begin, height, stop = runs.T
    beside = abs(height[:, None] - height) < 1e-6
    swapped = beside & ((begin[:, None] - begin) * (stop[:, None] - stop) < -1e-9)
    for chosen, along in ((level, 0), (~level, 1)):
        across = 1 - along
        start, end, place = low[chosen, along], high[chosen, along], low[chosen, across]
        shared = numpy.minimum(end[:, None], end) - numpy.maximum(start[:, None], start) > SHARED
        one, other = numpy.nonzero(numpy.triu(shared & (abs(place[:, None] - place) < NEAR), 1))
        one, other = owner[chosen][one], owner[chosen][other]
        apart = (readers[one] != readers[other]) & ~swapped[one, other]
        add(one[apart], other[apart])
    found = found.reshape(count, count)
    found = found + found.T + swapped
    found[sources[:, None] == sources] = 0
    return found


def choose(found, choices):
    """For each wire, the one of its `choices` (row numbers of the table `found`, the best
    looking first) so that the fewest wires cross. Returns (the chosen rows, the
    crossings)."""
    chosen = numpy.array([rows[0] for rows in choices], dtype=int)
    crossed = found[:, chosen].sum(axis=1)
    better = True
    while better:
        better = False
        for wire, rows in enumerate(choices):
            best = min(rows, key=lambda row: crossed[row])
            if crossed[best] < crossed[chosen[wire]]:
                crossed += found[:, best] - found[:, chosen[wire]]
                chosen[wire], better = best, True
    return chosen, int(crossed[chosen].sum()) // 2
