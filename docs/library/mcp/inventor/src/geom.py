"""Mesh checks in plain numpy: sampling, straight-pull ray test, wall thickness by largest inside ball, face matching.

Input meshes: {V, N, T, F} as made by extract.mesh (mm, outward normals). No Inventor needed, so all of it is unit tested.
"""

import numpy as np
from scipy.spatial import cKDTree


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def direction(text: str) -> np.ndarray:
    """'+z', '-x', 'y' or 'x,y,z' numbers to a unit vector."""
    s = text.strip().lower()
    ax = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
    if s.lstrip("+-") in ax:
        return np.array(ax[s.lstrip("+-")], float) * (-1 if s[0] == "-" else 1)
    v = np.array([float(q) for q in s.split(",")])
    if v.shape != (3,) or not np.any(v):
        raise ValueError(f"direction '{text}' is not +x, -y, z or three numbers")
    return unit(v)


def sample(m: dict, spacing: float, limit: int = 60000):
    """Points spread over every triangle at about `spacing`: (P, n, face id, area). The spacing grows to respect the limit."""
    A, B, D = (m["V"][m["T"][:, k]] for k in range(3))
    na, nb, nd = (m["N"][m["T"][:, k]] for k in range(3))
    area = 0.5 * np.linalg.norm(np.cross(B - A, D - A), axis=1)
    ok = area > 1e-12
    A, B, D, na, nb, nd, area, F = A[ok], B[ok], D[ok], na[ok], nb[ok], nd[ok], area[ok], m["F"][ok]
    L = np.max([np.linalg.norm(B - A, axis=1), np.linalg.norm(D - B, axis=1), np.linalg.norm(A - D, axis=1)], axis=0)
    while True:
        k = np.maximum(1, np.ceil(L / spacing)).astype(int)
        k = np.minimum(k, 400)
        if (k * k).sum() <= limit or np.all(k == 1):
            break
        spacing *= 1.25
    P, n, f, a = [], [], [], []
    for q in np.unique(k):
        s = np.flatnonzero(k == q)
        # centroids of the q*q sub-triangles
        i, j = np.meshgrid(np.arange(q), np.arange(q), indexing="ij")
        up = i + j < q
        dn = i + j < q - 1
        u = np.concatenate([(i[up] + 1 / 3) / q, (i[dn] + 2 / 3) / q])
        v = np.concatenate([(j[up] + 1 / 3) / q, (j[dn] + 2 / 3) / q])
        w = 1 - u - v
        P.append((w[None, :, None] * A[s, None] + u[None, :, None] * B[s, None] + v[None, :, None] * D[s, None]).reshape(-1, 3))
        nn = (w[None, :, None] * na[s, None] + u[None, :, None] * nb[s, None] + v[None, :, None] * nd[s, None]).reshape(-1, 3)
        n.append(nn)
        f.append(np.repeat(F[s], len(u)))
        a.append(np.repeat(area[s] / len(u), len(u)))
    n = np.vstack(n)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    return np.vstack(P), n, np.concatenate(f), np.concatenate(a), spacing


class Rays:
    """Parallel rays against a mesh: a 2D grid of the triangles seen along the direction."""

    def __init__(self, m: dict, d):
        self.d = unit(d)
        h = np.array([1.0, 0, 0]) if abs(self.d[0]) < 0.9 else np.array([0, 1.0, 0])
        self.u = unit(np.cross(self.d, h))
        self.w = np.cross(self.d, self.u)
        X = m["V"][m["T"]]
        self.P = np.stack([X @ self.u, X @ self.w], axis=-1)
        self.h = X @ self.d
        lo, hi = self.P.min(axis=1), self.P.max(axis=1)
        self.o = lo.min(axis=0) - 1e-6
        ext = hi.max(axis=0) + 1e-6 - self.o
        n = int(np.clip(np.sqrt(len(X)) * 1.5, 8, 400))
        self.cell = max(ext.max() / n, 1e-9)
        self.n = np.maximum(1, np.ceil(ext / self.cell).astype(int))
        a = np.floor((lo - self.o) / self.cell).astype(int)
        b = np.minimum(np.floor((hi - self.o) / self.cell).astype(int), self.n - 1)
        sz = b - a + 1
        cnt = sz[:, 0] * sz[:, 1]
        t = np.repeat(np.arange(len(X)), cnt)
        k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        cx = a[t, 0] + k // sz[t, 1]
        cy = a[t, 1] + k % sz[t, 1]
        c = cx * self.n[1] + cy
        s = np.argsort(c, kind="stable")
        self.tri = t[s]
        self.start = np.searchsorted(c[s], np.arange(self.n[0] * self.n[1] + 1))

    def hits(self, p, chunk: int = 2_000_000):
        """(forward, backward) booleans: the line through each point meets the mesh after / before it."""
        q = np.stack([p @ self.u, p @ self.w], axis=-1)
        h = p @ self.d
        ci = np.floor((q - self.o) / self.cell).astype(int)
        inside = np.all((ci >= 0) & (ci < self.n), axis=1)
        c = np.where(inside, ci[:, 0] * self.n[1] + ci[:, 1], 0)
        cnt = np.where(inside, self.start[c + 1] - self.start[c], 0)
        fw, bw = np.zeros(len(p), bool), np.zeros(len(p), bool)
        ends = np.cumsum(cnt)
        i0 = 0
        while i0 < len(p):
            i1 = max(i0 + 1, int(np.searchsorted(ends, (ends[i0 - 1] if i0 else 0) + chunk, "right")))
            n = cnt[i0:i1]
            r = np.repeat(np.arange(i0, i1), n)
            k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
            t = self.tri[self.start[c[r]] + k]
            A, B, D = self.P[t, 0], self.P[t, 1], self.P[t, 2]
            e1, e2, e = B - A, D - A, q[r] - A
            det = e1[:, 0] * e2[:, 1] - e2[:, 0] * e1[:, 1]
            with np.errstate(all="ignore"):
                a = (e[:, 0] * e2[:, 1] - e2[:, 0] * e[:, 1]) / det
                b = (e1[:, 0] * e[:, 1] - e[:, 0] * e1[:, 1]) / det
                on = (np.abs(det) > 1e-12) & (a >= 0) & (b >= 0) & (a + b <= 1)
            r, t, a, b = r[on], t[on], a[on], b[on]
            z = self.h[t, 0] + a * (self.h[t, 1] - self.h[t, 0]) + b * (self.h[t, 2] - self.h[t, 0]) - h[r]
            fw[r[z > 0]] = True
            bw[r[z < 0]] = True
            i0 = i1
        return fw, bw


def pull_check(m: dict, d, spacing: float, off: float = 0.02, limit: int = 60000) -> dict:
    """Straight pull along +d and -d. A point can be drawn if a ray from just off its surface leaves the part one way.

    Returns per face id: min_draft (deg, surface against d, 0 = parallel), blocked and total sample counts, blocked area and box.
    """
    d = unit(d)
    P, n, f, a, used = sample(m, spacing, limit)
    fw, bw = Rays(m, d).hits(P + off * n)
    bad = fw & bw
    vd = np.degrees(np.arcsin(np.clip(np.abs(m["N"] @ d), 0, 1)))
    tri_min = vd[m["T"]].min(axis=1)
    out = {}
    for k in np.unique(f):
        s = f == k
        b = s & bad
        out[int(k)] = {"min_draft": float(tri_min[m["F"] == k].min()), "samples": int(s.sum()), "blocked": int(b.sum()),
                       "blocked_area": float(a[b].sum()), "area": float(a[s].sum()),
                       "box": np.concatenate([P[b].min(axis=0), P[b].max(axis=0)]).round(2).tolist() if b.any() else None}
    return {"faces": out, "spacing": used}


def block(lo, hi, flip=False) -> dict:
    """Mesh of a box, for controls and tests."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    V, N, T = [], [], []
    for ax in range(3):
        for s in (0, 1):
            u, w = [i for i in range(3) if i != ax]
            c = np.array([lo, lo, lo, lo])
            c[:, ax] = (lo, hi)[s][ax]
            c[1, u] = c[2, u] = hi[u]
            c[2, w] = c[3, w] = hi[w]
            nn = np.zeros(3)
            nn[ax] = 1 if s else -1
            k = len(V) * 4
            V.append(c)
            N.append(np.tile(-nn if flip else nn, (4, 1)))
            T += [[k, k + 1, k + 2], [k, k + 2, k + 3]]
    T = np.array(T)
    return {"V": np.vstack(V), "N": np.vstack(N), "T": T, "F": np.arange(len(T)) // 2}


def join(*ms) -> dict:
    nv = nf = 0
    V, N, T, F = [], [], [], []
    for m in ms:
        V.append(m["V"]); N.append(m["N"]); T.append(m["T"] + nv); F.append(m["F"] + nf)
        nv += len(m["V"]); nf += int(m["F"].max()) + 1
    return {"V": np.vstack(V), "N": np.vstack(N), "T": np.vstack(T), "F": np.concatenate(F)}


def pull_control(d) -> str:
    """The ray test on a shape known to be free (a block) and one known to be blocked (a closed cavity). '' when right."""
    free = pull_check(block((0, 0, 0), (10, 10, 10)), d, 2)["faces"]
    cav = pull_check(join(block((0, 0, 0), (10, 10, 10)), block((3, 3, 3), (7, 7, 7), True)), d, 2)["faces"]
    if any(v["blocked"] for v in free.values()):
        return "control failed: a plain block was reported as blocked"
    if any(cav[k]["blocked"] != cav[k]["samples"] for k in range(6, 12)) or any(cav[k]["blocked"] for k in range(6)):
        return "control failed: a closed cavity was not reported as blocked"
    return ""


def balls(m: dict, spacing: float, queries: int = 6000, limit: int = 120000) -> dict:
    """Largest inside ball touching each sample point: (P, face id, diameter, opposed, centre).

    Ball shrinking against dense surface samples, then an exact step with the tangent plane at the touching sample.
    opposed: the ball touches a wall that faces the start point (a wall thickness, not a corner).
    """
    P, n, f, _, used = sample(m, spacing, limit)
    tree = cKDTree(P)
    pick = np.arange(len(P))
    if len(P) > queries:
        rng = np.random.default_rng(1)
        # some points on every face, so that small faces are never missed
        order = rng.permutation(len(P))
        fo = f[order]
        s = np.argsort(fo, kind="stable")
        rank = np.empty(len(P), int)
        cnt = np.unique(fo, return_counts=True)[1]
        rank[s] = np.arange(len(P)) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        first = order[rank < 4]
        rest = order[rank >= 4]
        pick = np.concatenate([first, rest[:max(0, queries - len(first))]])
    p, inw = P[pick], -n[pick]
    r = np.full(len(p), float(np.linalg.norm(np.ptp(m["V"], axis=0))))
    hit = np.full(len(p), -1)
    live = np.arange(len(p))
    for _ in range(40):
        c = p[live] + inw[live] * r[live, None]
        dist, q = tree.query(c)
        e = P[q] - p[live]
        proj = (e * inw[live]).sum(axis=1)
        new = (e * e).sum(axis=1) / np.maximum(2 * proj, 1e-12)
        go = (dist < r[live] * (1 - 1e-6)) & (proj > 1e-9) & (new < r[live] * (1 - 1e-6))
        hit[live[go]] = q[go]
        r[live[go]] = new[go]
        live = live[go]
        if not len(live):
            break
    ok = hit >= 0
    p, inw, r, hit, pick = p[ok], inw[ok], r[ok], hit[ok], pick[ok]
    nq = n[hit]
    cosq = (nq * inw).sum(axis=1)
    with np.errstate(all="ignore"):
        rt = (nq * (P[hit] - p)).sum(axis=1) / (1 + cosq)
    c = p + inw * rt[:, None]
    foot = c + nq * rt[:, None]
    fine = np.isfinite(rt) & (rt > 0) & (rt <= r * 1.001) & (np.linalg.norm(foot - P[hit], axis=1) < 1.5 * used)
    r = np.where(fine, rt, r)
    return {"P": p, "f": f[pick], "hit_f": f[hit], "d": 2 * r, "opposed": cosq > 0.7, "c": p + inw * r[:, None], "spacing": used}


def match_faces(old: list[dict], new: list[dict], tol: float = 0.02):
    """Pair faces of two versions by type, box and area. Returns (changed or added positions in new, missing positions in old)."""
    def sig(f):
        return f["box"] + [f["area"] ** 0.5]

    if not old or not new:
        return list(range(len(new))), list(range(len(old)))
    A, B = np.array([sig(f) for f in old]), np.array([sig(f) for f in new])
    tree = cKDTree(A)
    used, changed = set(), []
    for j, near in enumerate(tree.query_ball_point(B, tol, p=np.inf)):
        near = [i for i in near if i not in used and old[i]["type"] == new[j]["type"]]
        if near:
            used.add(min(near, key=lambda i: np.abs(A[i] - B[j]).max()))
        else:
            changed.append(j)
    return changed, [i for i in range(len(old)) if i not in used]
