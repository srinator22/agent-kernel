#!/usr/bin/env python3
"""stl_bbox.py - bounding box of an STL file, with optional size checks.

Purpose: prove that an exported or uploaded STL has the size the design says,
in millimetres, before it is sliced, sent to a client or uploaded. Catches a
unit slip (cm or inch export), a stale export of an older design and a part
that does not fit the build plate.
Inputs: one or more STL files, binary or ASCII.
Outputs: one line per file with min, max and size per axis and the triangle
count; with --json, one JSON object per file.
Checks: --expect X Y Z (size equals, within --tol, axis for axis);
--expect-sorted X Y Z (same, orientation ignored); --max X Y Z (fits inside,
orientation ignored unless --max-oriented).
Exit: 0 pass, 1 a check failed, 2 could not run (missing or malformed file).
Dependencies: Python standard library only.
Assumptions: STL carries no unit; this tool reports the numbers as written and
the project convention is millimetres.
"""
import argparse
import json
import os
import struct
import sys


class StlError(Exception):
    pass


def _binary_expected_size(data):
    if len(data) < 84:
        return None
    (count,) = struct.unpack_from("<I", data, 80)
    return 84 + count * 50, count


def read_vertices(path):
    """Return (min xyz, max xyz, triangle count) for the STL at path."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise StlError(f"cannot read {path}: {exc}") from exc
    if not data:
        raise StlError(f"{path} is empty")
    mn = [float("inf")] * 3
    mx = [float("-inf")] * 3
    expected = _binary_expected_size(data)
    if expected is not None and expected[0] == len(data):
        count = expected[1]
        if count == 0:
            raise StlError(f"{path} holds no triangles")
        off = 84
        for _ in range(count):
            vals = struct.unpack_from("<12f", data, off)
            for v in range(3):
                for a in range(3):
                    c = vals[3 + v * 3 + a]
                    if c != c or c in (float("inf"), float("-inf")):
                        raise StlError(f"{path} holds a non-finite coordinate")
                    if c < mn[a]:
                        mn[a] = c
                    if c > mx[a]:
                        mx[a] = c
            off += 50
        return mn, mx, count
    head = data[:256].lstrip().lower()
    if not head.startswith(b"solid"):
        raise StlError(f"{path} is neither a complete binary STL nor an ASCII STL")
    nverts = 0
    try:
        text = data.decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise StlError(f"{path} looks ASCII but is not: {exc}") from exc
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0].lower() == "vertex":
            try:
                xyz = [float(p) for p in parts[1:]]
            except ValueError as exc:
                raise StlError(f"{path} has a malformed vertex line: {line.strip()}") from exc
            for a in range(3):
                c = xyz[a]
                if c != c or c in (float("inf"), float("-inf")):
                    raise StlError(f"{path} holds a non-finite coordinate")
                if c < mn[a]:
                    mn[a] = c
                if c > mx[a]:
                    mx[a] = c
            nverts += 1
    if nverts == 0 or nverts % 3:
        raise StlError(f"{path} has {nverts} vertex lines; want a positive multiple of 3")
    return mn, mx, nverts // 3


def check_size(size, args):
    """Return a list of failure strings for the size checks asked for."""
    fails = []
    tol = args.tol
    if args.expect:
        for axis, got, want in zip("XYZ", size, args.expect):
            if abs(got - want) > tol:
                fails.append(f"{axis} size {got:.3f} is not {want:.3f} within {tol}")
    if args.expect_sorted:
        for got, want in zip(sorted(size), sorted(args.expect_sorted)):
            if abs(got - want) > tol:
                fails.append(f"sorted size {got:.3f} is not {want:.3f} within {tol}")
    if args.max:
        if args.max_oriented:
            pairs = zip(size, args.max)
        else:
            pairs = zip(sorted(size), sorted(args.max))
        for got, limit in pairs:
            if got > limit + tol:
                fails.append(f"size {got:.3f} exceeds the limit {limit:.3f}")
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bounding box of STL files, with optional size checks (millimetres).")
    ap.add_argument("files", nargs="+", help="STL files, binary or ASCII")
    ap.add_argument("--expect", nargs=3, type=float, metavar=("X", "Y", "Z"), help="expected size per axis")
    ap.add_argument("--expect-sorted", nargs=3, type=float, metavar=("A", "B", "C"), help="expected size, orientation ignored")
    ap.add_argument("--max", nargs=3, type=float, metavar=("X", "Y", "Z"), help="largest allowed size, for example the build volume")
    ap.add_argument("--max-oriented", action="store_true", help="compare --max axis for axis instead of sorted")
    ap.add_argument("--tol", type=float, default=0.05, help="tolerance in mm (default 0.05)")
    ap.add_argument("--json", action="store_true", help="print one JSON object per file")
    args = ap.parse_args(argv)
    if args.tol < 0:
        print("stl_bbox: --tol must not be negative", file=sys.stderr)
        return 2
    failed = False
    for path in args.files:
        try:
            mn, mx, count = read_vertices(path)
        except StlError as exc:
            print(f"stl_bbox: {exc}", file=sys.stderr)
            return 2
        size = [mx[a] - mn[a] for a in range(3)]
        fails = check_size(size, args)
        name = os.path.basename(path)
        if args.json:
            print(json.dumps({"file": path, "min": mn, "max": mx, "size": size, "triangles": count, "failures": fails}))
        else:
            print(
                f"{name}: size {size[0]:.3f} x {size[1]:.3f} x {size[2]:.3f} mm, "
                f"min ({mn[0]:.3f}, {mn[1]:.3f}, {mn[2]:.3f}), max ({mx[0]:.3f}, {mx[1]:.3f}, {mx[2]:.3f}), "
                f"{count} triangles"
            )
        for f in fails:
            print(f"STL CHECK FAILED: {name}: {f}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
