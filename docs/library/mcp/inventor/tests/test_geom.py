"""Mesh checks on shapes with known answers."""

import numpy as np
import pytest

from src import geom as G


def test_direction():
    assert G.direction("-y").tolist() == [0, -1, 0]
    assert G.direction("0,3,4").tolist() == [0, .6, .8]
    with pytest.raises(ValueError):
        G.direction("up")


def test_sample_covers_area_and_respects_limit():
    m = G.block((0, 0, 0), (10, 20, 30))
    P, n, f, a, s = G.sample(m, 1.0)
    assert a.sum() == pytest.approx(2 * (200 + 300 + 600))
    assert G.sample(m, 0.05, 5000)[0].shape[0] <= 5000


@pytest.mark.parametrize("d", [(0, 0, 1), (0, 1, 0), (1, 2, 3)])
def test_controls(d):
    assert G.pull_control(d) == ""


def test_undercut_only_across_the_pull():
    # a block with a horizontal tunnel-like cavity open along x: drawable along x, blocked along z
    m = G.join(G.block((0, 0, 0), (10, 10, 10)), G.block((-1, 4, 4), (11, 6, 6), True))
    z = G.pull_check(m, (0, 0, 1), 1)["faces"]
    assert z[10]["blocked"] > 0 and z[10]["min_draft"] == pytest.approx(90)
    x = G.pull_check(m, (1, 0, 0), 1)["faces"]
    assert x[10]["min_draft"] == pytest.approx(0)


def test_ball_gives_plate_thickness():
    b = G.balls(G.block((0, 0, 0), (40, 30, 1.7)), 0.8)
    w = b["d"][b["opposed"]]
    assert w.max() == pytest.approx(1.7, abs=1e-6)
    inner = b["opposed"] & (np.abs(b["P"][:, 0] - 20) < 15) & (np.abs(b["P"][:, 1] - 15) < 10)
    assert inner.sum() > 100 and b["d"][inner].min() == pytest.approx(1.7, abs=1e-6)


def f(box, area, t="Plane"):
    return {"box": list(map(float, box)), "area": area, "type": t}


def test_match_faces():
    a = [f((0, 0, 0, 1, 1, 0), 1), f((0, 0, 1, 1, 1, 1), 1), f((5, 5, 5, 6, 6, 6), 2, "Cyl")]
    b = [f((0, 0, 0, 1, 1, 0), 1.0), f((0, 0, 1, 1, 1, 1), .8), f((5, 5, 5, 6, 6, 6), 2)]
    assert G.match_faces(a, b) == ([1, 2], [1, 2])
    assert G.match_faces(a, a) == ([], [])
    assert G.match_faces([], a) == ([0, 1, 2], [])
