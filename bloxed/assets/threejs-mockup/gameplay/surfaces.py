"""Inspect a local Mockup Lab model.glb for surface risks. No render, upload or approval changes."""
import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from mockup import Glb


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return tuple(a[i - 2] * b[i - 1] - a[i - 1] * b[i - 2] for i in range(3))


def overlap(a, b, normal):
    # Separating axes in the common plane. Shared vertices and edges have no area.
    for triangle in (a, b):
        for i, point in enumerate(triangle):
            axis = cross(normal, sub(point, triangle[i - 1]))
            left, right = [dot(axis, p) for p in a], [dot(axis, p) for p in b]
            if min(max(left), max(right)) - max(min(left), min(right)) <= 1e-8 * math.hypot(*axis):
                return False
    return True


def inspect(data, gap=0.0001):
    model = Glb(data)
    counts, examples, faces = Counter(), [], []
    def warn(issue, *parts):
        counts[issue] += 1
        if counts[issue] <= 5:
            examples.append({"issue": issue, "faces": parts})

    for index, (node, matrix) in enumerate(model.placed()):
        mesh = model.json["meshes"][node["mesh"]]
        name = node.get("name") or mesh.get("name") or "mesh"
        edges = defaultdict(list)
        volume = 0
        for group, primitive in enumerate(mesh["primitives"]):
            if primitive.get("mode", 4) != 4:
                raise ValueError("Only triangle meshes can be inspected")
            attrs = primitive["attributes"]
            local = model.rows(attrs["POSITION"])
            points = [tuple(sum(matrix[j * 4 + k] * p[j] for j in range(3)) + matrix[12 + k] for k in range(3)) for p in local]
            normals = model.rows(attrs["NORMAL"]) if "NORMAL" in attrs else None
            uv = model.rows(attrs["TEXCOORD_0"]) if "TEXCOORD_0" in attrs else None
            order = [r[0] for r in model.rows(primitive["indices"])] if "indices" in primitive else list(range(len(points)))
            if len(order) % 3:
                raise ValueError("Incomplete triangle")
            for start in range(0, len(order), 3):
                label = f"{name}[{index}].{group}.{start // 3}"
                ids = order[start:start + 3]
                tri = [points[i] for i in ids]
                if not all(math.isfinite(x) for p in tri for x in p):
                    raise ValueError("Nonfinite geometry")
                a, b, c = tri
                n = cross(sub(b, a), sub(c, a))
                length = math.hypot(*n)
                if length <= 1e-12:
                    warn("degenerate", label)
                    continue
                if normals:
                    p, q, r = [local[i] for i in ids]
                    face = cross(sub(q, p), sub(r, p))
                    if sum(dot(face, normals[i]) for i in ids) < 0:
                        warn("reversed normal", label)
                if uv:
                    lengths = [math.dist(uv[j], uv[ids[i-1]]) / math.dist(tri[i], tri[i-1]) for i, j in enumerate(ids)]
                    p, q, r = [uv[i] for i in ids]
                    d, e = sub(q, p), sub(r, p)
                    if abs(d[0] * e[1] - d[1] * e[0]) <= 1e-12 or max(lengths) > 8 * min(lengths):
                        warn("uv stretch", label)
                volume += dot(a, cross(b, c))
                for i, p in enumerate(tri):
                    q = tri[i-1]
                    edges[tuple(sorted((p, q)))].append((p < q, label))
                low, high = [tuple(fn(axis) for axis in zip(*tri)) for fn in (min, max)]
                faces.append((low, high, tri, tuple(x / length for x in n), label))
        for pair in edges.values():
            if len(pair) == 2 and pair[0][0] == pair[1][0]:
                warn("inconsistent winding", pair[0][1], pair[1][1])
        if volume < -1e-9 and all(len(pair) == 2 for pair in edges.values()):
            warn("inside out shell", f"{name}[{index}]")

    if not faces:
        raise ValueError("No usable triangles")
    # Sweep along the widest dimension, then test plane separation and actual overlap.
    axis = max(range(3), key=lambda k: max(f[1][k] for f in faces) - min(f[0][k] for f in faces))
    active = []
    for item in sorted(faces, key=lambda f: f[0][axis]):
        low, high, tri, n, label = item
        active = [f for f in active if f[1][axis] + gap >= low[axis]]
        for lo, hi, other, m, key in active:
            if any(lo[k] > high[k] + gap or hi[k] + gap < low[k] for k in range(3)):
                continue
            if abs(dot(n, m)) < 0.999999 or any(abs(dot(n, sub(p, tri[0]))) > gap for p in other):
                continue
            if overlap(tri, other, n):
                warn("depth conflict", key, label)
        active.append(item)
    return {"triangles": len(faces), "gapStuds": gap, "counts": counts, "examples": examples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--gap", type=float, default=0.0001)
    args = parser.parse_args()
    if not math.isfinite(args.gap) or args.gap < 0:
        parser.error("Supply a finite nonnegative gap in studs")
    result = inspect(args.model.read_bytes(), args.gap)
    print(json.dumps(result, indent=2))
    sys.exit(int(bool(result["counts"])))
