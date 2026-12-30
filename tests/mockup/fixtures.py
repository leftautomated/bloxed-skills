"""Small GLB files and reports made by hand, so each limit can be tested with one planted fault and no browser."""
from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "bloxed" / "scripts"))
sys.dont_write_bytecode = True


def png(width, height, pixel=(200, 120, 60, 255)):
    """A real PNG of one colour."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + bytes(pixel) * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b"")


BOX = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
BOX_FACES = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def box():
    """A closed one stud box: 8 corners, 12 triangles, UVs inside 0 to 1."""
    return {"positions": list(BOX), "indices": list(BOX_FACES), "uvs": [(x, y) for x, y, _ in BOX]}


def sheet(cells):
    """A flat grid of cells x cells squares: open edges, no thickness, 2 x cells x cells triangles."""
    side = cells + 1
    positions = [(i / cells, j / cells, 0) for j in range(side) for i in range(side)]
    indices = []
    for j in range(cells):
        for i in range(cells):
            a = j * side + i
            indices += [(a, a + 1, a + side), (a + 1, a + side + 1, a + side)]
    return {"positions": positions, "indices": indices, "uvs": [(x, y) for x, y, _ in positions]}


def glb(meshes, extras=None):
    """GLB bytes. meshes: [{name, primitives: [{positions, indices, uvs, images: {role: png bytes}, mime, transform, texcoord}], translation, scale}].
    A primitive with shared uses the corners of the one before it, the way an exporter writes a mesh with several materials."""
    blob, views, accessors, images, textures, materials, nodes, out = bytearray(), [], [], [], [], [], [], []

    def view(data):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        blob.extend(data)
        return len(views) - 1

    def accessor(rows, kind, component, code):
        flat = [value for row in rows for value in (row if isinstance(row, tuple) else (row,))]
        accessors.append({"bufferView": view(struct.pack(f"<{len(flat)}{code}", *flat)), "componentType": component, "count": len(rows), "type": kind})
        return len(accessors) - 1

    for mesh in meshes:
        primitives = []
        for item in mesh["primitives"]:
            attributes = primitives[-1]["attributes"] if item.get("shared") else {"POSITION": accessor([tuple(map(float, p)) for p in item["positions"]], "VEC3", 5126, "f")}
            if item.get("normals"):
                attributes["NORMAL"] = accessor(item["normals"], "VEC3", 5126, "f")
            if item.get("uvs") and not item.get("shared"):
                attributes["TEXCOORD_0"] = accessor([tuple(map(float, p)) for p in item["uvs"]], "VEC2", 5126, "f")
            material = {"name": mesh["name"] + "_material", "pbrMetallicRoughness": {}}
            for role, data in (item.get("images") or {}).items():
                images.append({"bufferView": view(data), "mimeType": item.get("mime", "image/png")})
                textures.append({"source": len(images) - 1})
                info = {"index": len(textures) - 1}
                if item.get("texcoord"):
                    info["texCoord"] = item["texcoord"]
                if item.get("transform"):
                    info["extensions"] = {"KHR_texture_transform": item["transform"]}
                if role in ("baseColorTexture", "metallicRoughnessTexture"):
                    material["pbrMetallicRoughness"][role] = info
                else:
                    material[role] = info
            materials.append(material)
            primitives.append({"attributes": attributes, "indices": accessor([i for face in item["indices"] for i in face], "SCALAR", 5125, "I"),
                               "material": len(materials) - 1})
        out.append({"name": mesh["name"], "primitives": primitives})
        node = {"name": mesh["name"], "mesh": len(out) - 1}
        node.update({key: mesh[key] for key in ("translation", "scale", "rotation", "matrix") if key in mesh})
        nodes.append(node)
    document = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": out,
                "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}], "materials": materials}
    if meshes and meshes[0].get("rig"):
        attrs = out[0]["primitives"][0]["attributes"]
        count = accessors[attrs["POSITION"]]["count"]
        accessors[attrs["POSITION"]].update(min=[0, 0, 0], max=[1, 1, 1])
        attrs["JOINTS_0"] = accessor([(0, 0, 0, 0)] * count, "VEC4", 5123, "H")
        attrs["WEIGHTS_0"] = accessor([(1, 0, 0, 0)] * count, "VEC4", 5126, "f")
        nodes[0]["skin"] = 0
        nodes.append({"name": "Hand"})
        document["scenes"][0]["nodes"].append(1)
        document["skins"] = [{"joints": [1]}]
        times = accessor([0, 1], "SCALAR", 5126, "f")
        accessors[times].update(min=[0], max=[1])
        track = accessor([(0, 0, 0), (0, 2, 0)], "VEC3", 5126, "f")
        document["animations"] = [{"name": "Lift", "samplers": [{"input": times, "output": track}],
                                   "channels": [{"sampler": 0, "target": {"node": 1, "path": "translation"}}]}]
        document["buffers"][0]["byteLength"] = len(blob)
    if images:
        document.update(images=images, textures=textures)
    document.update(extras or {})
    text = json.dumps(document).encode()
    text += b" " * (-len(text) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    body = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


def report(**changes):
    """A stage report for a mockup with nothing wrong."""
    base = {
        "schema": 1, "three": "188", "renderer": "fixture", "size": [1280, 720], "fps": 24, "seconds": 2, "sources": {},
        "pieces": [{"name": "lamp", "fate": "imports", "lost": [], "blocked": [], "moves": False}],
        "undeclared": [], "repeatable": True, "glitches": [], "flipbooks": [],
        "shots": {"play": {"fov": 70, "position": [0, 5, 12], "look_at": [0, 3, 0]}},
        "gap": {"play": 4.2}, "warnings": [], "clips": ["play"], "filmed": ["play"],
    }
    base.update(changes)
    return base


def flipbook(**changes):
    base = {"name": "flame", "file": "flipbooks/flame.png", "sheet": [1024, 1024], "columns": 8, "rows": 8, "frames": 64, "fps": 24, "seconds": 64 / 24,
            "mode": "Loop", "blend": "add", "size": [3, 4], "center": [0, 5, 0], "gap": 4, "cropped": 0.0, "seam": 1.0, "peak": 1.0, "filled": 0.4, "broken": False}
    base.update(changes)
    return base


def rebuilt(name, kind, position=None, **more):
    return {"name": name, "fate": "rebuilt", "as": kind, "set": {}, "lost": [], "blocked": [], "moves": False, **({"position": position} if position else {}), **more}


def handoff(**changes):
    """What pack knows about a small lantern: two parts, one on each side of the middle, a flame and a light."""
    parts = [{"name": "post", "size": [1, 6, 1], "center": [-1, 3, 0], "triangles": 12}, {"name": "lamp", "size": [1, 1, 1], "center": [2, 5, 0.5], "triangles": 12}]
    told = [{"name": "post", "color": [180, 90, 20], "properties": {"Material": "Metal", "DoubleSided": True}, "surface": {}, "maps": {}},
            {"name": "lamp", "color": None, "properties": {}, "surface": {"EmissiveStrength": 2.25, "EmissiveTint": [90, 255, 230], "AlphaMode": "Transparency"},
             "maps": {"color": "textures/lamp_color.png", "emissive": "textures/lamp_emissive.png"}}]
    base = {"title": "Ember lantern", "kind": "prop", "approved": {"words": "yes, that is it", "on": "2026-12-01"}, "seconds": 2, "size": [1280, 720], "filmed": ["play"], "context": [], "to_look_at": [],
            "shots": {"play": {"fov": 70, "position": [0, 5, 12], "look_at": [0, 3, 0]}}, "import": {"file": "model.glb", "size": [4, 6, 1.5], "parts": parts, "pieces": [{"name": "lantern", "fate": "imports", "parts": told}]},
            "flipbooks": [{**flipbook(center=[2, 5, 0.5]), "emitter": {"FlipbookLayout": "Grid8x8", "Rate": 0.375, "Lifetime": 5.333, "Speed": 0, "Transparency": [[0, 1], [0.5, 0], [1, 1]]}}],
            "rebuild": [rebuilt("lamplight", "PointLight", [2, 5, 0.5], color=[255, 122, 42], set={"Brightness": 3, "Range": 24})], "target_only": []}
    return {**base, **changes}
