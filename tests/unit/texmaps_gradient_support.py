# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the Gradient, Gradient Ramp and Tiles tests share: the evaluator of a converted pattern's graph in plain
Python, and a fixture's renderMap samples."""
import json
import os

from maxdrop_unit_tests.texmaps_support import FIXTURE_DIR, tx


def _rgb(v):
    return tuple(v[:3]) if isinstance(v, tuple) else (v,) * 3


def _lerp(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _curve(points, x):
    """A polyline (x ascending) at x, flat past its ends: what a Remap and a Color Ramp's stops give."""
    if x <= points[0][0]:
        return _rgb(points[0][1])
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return _lerp(_rgb(y0), _rgb(y1), (x - x0) / (x1 - x0) if x1 > x0 else 1.0)
    return _rgb(points[-1][1])


def evaluate(n, u, v, cosine=None):
    """The RGB a texture graph of Constant, Gradient, Checker, Tiles, Remap, Mix and ColorRamp nodes gives at UV (u, v):
    the builder's nodes in plain Python (a float socket on a color input is its mean). A TileTint is the middle of its
    ends: which tile gets which value is Blender's. cosine: N . V there, for a graph with a perpendicular Facing."""
    if isinstance(n, tx.Constant):
        return _rgb(n.value)
    if isinstance(n, tx.Gradient):
        return (tx.gradient_value(n, u, v),) * 3
    if isinstance(n, tx.Checker):
        return (tx.checker_value(n, u, v),) * 3
    if isinstance(n, tx.Tiles):
        return (tx.tiles_value(n, u, v),) * 3
    if isinstance(n, tx.TileTint):
        return _lerp(_rgb(n.low), _rgb(n.high), 0.5)
    if isinstance(n, tx.Facing) and n.mode == tx.PERPENDICULAR:
        return (1.0 - abs(cosine),) * 3
    if isinstance(n, tx.Invert):
        return tuple(1.0 - c for c in evaluate(n.input, u, v, cosine))
    if isinstance(n, (tx.Remap, tx.ColorRamp)):
        x = sum(evaluate(n.input, u, v, cosine)) / 3.0
        return _curve(n.points if isinstance(n, tx.Remap) else n.stops, x)
    if isinstance(n, tx.Mix):
        f = n.factor if n.mask is None else sum(evaluate(n.mask, u, v, cosine)) / 3.0
        return _lerp(evaluate(n.a, u, v, cosine), evaluate(n.b, u, v, cosine), f)
    raise AssertionError("not evaluated: %r" % (n,))


def samples(fixture):
    """{map name: its [u, v, r, g, b] samples} of tests/fixtures/<fixture>.maps.jsonl."""
    with open(os.path.join(FIXTURE_DIR, fixture + ".maps.jsonl"), encoding="utf-8") as fh:
        return {d["name"]: d["samples"] for d in map(json.loads, fh)}


def line_samples(fixture):
    """{map name: the [u, v, r, g, b] samples of all its lines} of the same file, for the maps that have lines."""
    with open(os.path.join(FIXTURE_DIR, fixture + ".maps.jsonl"), encoding="utf-8") as fh:
        return {d["name"]: [s for line in d["lines"] for s in line["samples"]] for d in map(json.loads, fh)
                if "lines" in d}


def sphere_samples(fixture):
    """{map name: its [x, y, r, g, b] sphere samples} of the same file, for the maps that have them: a sphere seen
    without perspective, x and y in radii from its center."""
    with open(os.path.join(FIXTURE_DIR, fixture + ".maps.jsonl"), encoding="utf-8") as fh:
        return {d["name"]: d["sphere"] for d in map(json.loads, fh) if "sphere" in d}


def deviation(graph, cells):
    """(worst, mean) over the cells of the largest channel difference between the graph and the samples."""
    d = [max(abs(a - b) for a, b in zip(evaluate(graph, u, v), rgb)) for u, v, *rgb in cells]
    return max(d), sum(d) / len(d)
