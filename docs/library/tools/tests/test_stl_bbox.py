"""Tests for stl_bbox.py (stdlib only).

Run: python -I -B -m unittest discover -s docs/library/tools/tests -p test_stl_bbox.py
"""
import contextlib
import io
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import stl_bbox  # noqa: E402

# A box 10 x 20 x 30 with its minimum corner at (-5, 0, 2): two triangles per face would be 12;
# the bounding box only needs triangles that touch every extreme, so two are enough.
TRIS = [
    ((-5.0, 0.0, 2.0), (5.0, 0.0, 2.0), (5.0, 20.0, 2.0)),
    ((-5.0, 20.0, 32.0), (5.0, 20.0, 32.0), (-5.0, 0.0, 32.0)),
]


def binary_stl(tris):
    out = bytearray(b"test".ljust(80, b" "))
    out += struct.pack("<I", len(tris))
    for tri in tris:
        out += struct.pack("<3f", 0.0, 0.0, 0.0)
        for v in tri:
            out += struct.pack("<3f", *v)
        out += struct.pack("<H", 0)
    return bytes(out)


def ascii_stl(tris):
    lines = ["solid test"]
    for tri in tris:
        lines += [" facet normal 0 0 0", "  outer loop"]
        lines += [f"   vertex {v[0]} {v[1]} {v[2]}" for v in tri]
        lines += ["  endloop", " endfacet"]
    lines.append("endsolid test")
    return "\n".join(lines).encode("ascii")


class StlBboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, data):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = stl_bbox.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_binary_and_ascii_agree(self):
        b = self.write("b.stl", binary_stl(TRIS))
        a = self.write("a.stl", ascii_stl(TRIS))
        for path in (a, b):
            mn, mx, count = stl_bbox.read_vertices(path)
            self.assertEqual(mn, [-5.0, 0.0, 2.0])
            self.assertEqual(mx, [5.0, 20.0, 32.0])
            self.assertEqual(count, 2)

    def test_binary_file_that_starts_with_solid(self):
        data = bytearray(binary_stl(TRIS))
        data[0:5] = b"solid"
        mn, mx, count = stl_bbox.read_vertices(self.write("s.stl", bytes(data)))
        self.assertEqual((mn[0], mx[2], count), (-5.0, 32.0, 2))

    def test_expect_passes_and_fails(self):
        p = self.write("b.stl", binary_stl(TRIS))
        self.assertEqual(self.run_main(p, "--expect", "10", "20", "30")[0], 0)
        code, _, err = self.run_main(p, "--expect", "10", "20", "31")
        self.assertEqual(code, 1)
        self.assertIn("Z size 30.000 is not 31.000", err)

    def test_expect_sorted_ignores_orientation(self):
        p = self.write("b.stl", binary_stl(TRIS))
        self.assertEqual(self.run_main(p, "--expect-sorted", "30", "10", "20")[0], 0)
        self.assertEqual(self.run_main(p, "--expect", "30", "10", "20")[0], 1)

    def test_max_plate(self):
        p = self.write("b.stl", binary_stl(TRIS))
        self.assertEqual(self.run_main(p, "--max", "30", "20", "10")[0], 0)
        self.assertEqual(self.run_main(p, "--max", "30", "20", "10", "--max-oriented")[0], 1)
        self.assertEqual(self.run_main(p, "--max", "9", "40", "40")[0], 1)

    def test_tolerance_boundary(self):
        p = self.write("b.stl", binary_stl(TRIS))
        self.assertEqual(self.run_main(p, "--expect", "10.04", "20", "30")[0], 0)
        self.assertEqual(self.run_main(p, "--expect", "10.2", "20", "30")[0], 1)
        self.assertEqual(self.run_main(p, "--expect", "10.2", "20", "30", "--tol", "0.25")[0], 0)

    def test_cannot_run_cases(self):
        self.assertEqual(self.run_main(os.path.join(self.tmp.name, "missing.stl"))[0], 2)
        self.assertEqual(self.run_main(self.write("empty.stl", b""))[0], 2)
        self.assertEqual(self.run_main(self.write("trunc.stl", binary_stl(TRIS)[:-10]))[0], 2)
        self.assertEqual(self.run_main(self.write("zero.stl", binary_stl([])))[0], 2)
        self.assertEqual(self.run_main(self.write("junk.stl", b"solid x\n vertex 1 2 nope\nendsolid x"))[0], 2)
        self.assertEqual(self.run_main(self.write("partial.stl", b"solid x\n vertex 1 2 3\nendsolid x"))[0], 2)
        nan = binary_stl([((float("nan"), 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))])
        self.assertEqual(self.run_main(self.write("nan.stl", nan))[0], 2)

    def test_json_output(self):
        import json

        p = self.write("b.stl", binary_stl(TRIS))
        code, out, _ = self.run_main(p, "--json")
        self.assertEqual(code, 0)
        rec = json.loads(out)
        self.assertEqual(rec["size"], [10.0, 20.0, 30.0])
        self.assertEqual(rec["triangles"], 2)


if __name__ == "__main__":
    unittest.main()
