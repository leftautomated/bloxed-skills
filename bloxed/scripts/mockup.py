#!/usr/bin/env python3
"""Mock up a Roblox asset in Three.js, compare it with its reference, then hand over only what Roblox can take.

  new FOLDER [--title T] [--kind prop|effect|scene] [--style painterly]   start a mockup from the starter scene
  serve FOLDER [--port N]                             look at it live in a browser
  render FOLDER [--no-clip] [--software]              draw every shot, write the model and flipbooks, then check them
  compare FOLDER [--reference FILE | --capture FILE]  measure it against the reference, or a Studio capture against it
  check FOLDER [--json]                               check the last render against Roblox's limits
  pack FOLDER --approved "THEIR WORDS"                write the files and numbers for Studio, once a person likes the look

Python 3.9 or newer and any Chromium browser. Standard library only. Three.js comes from the project's node_modules when it has it, and is
otherwise downloaded once from npm and checked against a pinned hash. Clips need ffmpeg.
Guide: references/threejs-mockups.md
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import functools
import hashlib
import http.server
import io
import json
import math
import mimetypes
import os
import re
import secrets
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "threejs-mockup"
THREE = "0.188.0"
THREE_URL = f"https://registry.npmjs.org/three/-/three-{THREE}.tgz"
THREE_INTEGRITY = "sha512-GaivmqgAanchd5Jcw3qV2BY6HwWjkJsYDIuG7MHFNAiVFqrJJjgUtZR+wfCNNIfoWb7pFGcI5nywzfeyvCamYg=="

SCHEMA = 1  # of report.json: raise it when a check needs something an older report does not have
KINDS = ("prop", "effect", "scene")
STYLES = ("painterly",)
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
PICTURE_KEY = re.compile(r"Texture(?:Content|I[dD])?|Image(?:Content)?|(?:Color|Normal|Roughness|Metalness)Map(?:Content)?|EmissiveMask(?:Content)?|Skybox(?:Bk|Dn|Ft|Lf|Rt|Up)|(?:Sun|Moon)TextureI[dD]")
PICTURE_FILE = re.compile(r".+\.(?:png|jpe?g|tga|bmp|webp|gif|avif|tiff?|dds|svg)", re.IGNORECASE)
UPLOADS = (".png", ".jpg", ".jpeg", ".tga", ".bmp")  # the pictures Roblox takes
IN_ROBLOX = re.compile(r"rbx\w*://.+|https?://(?:www\.)?roblox\.com/asset/?\?.+", re.IGNORECASE)
FRAME = re.compile(NAME.pattern + "-(?:target|carries)")
GENERATED = ("out", "handoff", "reference")  # never sources, never in git
PATIENCE = 240  # seconds a page may go without a word
BUILDING = "Building the scene"  # what render.js says first

# Roblox's published limits, read from the Creator Hub on 2026-12-25. The guide links each page: check them again before relying on one.
TRIANGLES = 20_000          # per mesh: art/modeling/specifications
TEXTURE_ADVISED = 1024      # the largest advised map: art/modeling/texture-specifications
TEXTURE_LIMIT = 4096        # the largest supported texture, same page
PART_STUDS = 2048           # the longest side of a part: reference/engine/classes/BasePart
UPLOAD_BYTES = 20 * 1024 * 1024  # one Open Cloud upload: cloud/guides/usage-assets
FLIPBOOK_FPS = 30           # effects/particle-emitters
EMITTER_RATE = 400          # particles a second, same page
EMITTER_RATE_PHONE = 100    # the same on a phone
PARTICLE_SECONDS = 20       # the longest a particle lives, same page

# What `rebuilt` usually names: Roblox classes with their own version of the thing. Another one is a question, because Roblox adds classes.
REBUILT_AS = {
    "PointLight", "SpotLight", "SurfaceLight", "Lighting", "Atmosphere", "Sky", "Clouds", "BloomEffect", "BlurEffect", "ColorCorrectionEffect",
    "ColorGradingEffect", "DepthOfFieldEffect", "SunRaysEffect", "ParticleEmitter", "Beam", "Trail", "Highlight", "Fire", "Smoke", "Sparkles", "Explosion", "ForceField",
    "Part", "WedgePart", "CornerWedgePart", "TrussPart", "MeshPart", "UnionOperation", "Model", "RopeConstraint", "RodConstraint", "SpringConstraint",
    "Decal", "Texture", "MaterialVariant", "SurfaceAppearance", "Terrain", "BillboardGui", "SurfaceGui", "ViewportFrame", "VideoFrame",
}
# What build.luau makes in the model it leaves behind, and what it changes only when told to, because a place has one of each.
MADE = {"ParticleEmitter", "Fire", "Smoke", "Sparkles", "PointLight", "SpotLight", "SurfaceLight", "Beam", "Decal"}
SHARED = {"Lighting", "Atmosphere", "Sky", "Clouds", "BloomEffect", "BlurEffect", "ColorCorrectionEffect", "ColorGradingEffect", "DepthOfFieldEffect", "SunRaysEffect"}
MAP_ROLES = {"baseColorTexture": "color", "metallicRoughnessTexture": "metalness and roughness", "normalTexture": "normal",
             "emissiveTexture": "emissive", "occlusionTexture": "occlusion"}
FLAT = 0.001     # studs: a part thinner than this on one side is a flat sheet
WELD = 1e-4      # studs: corners this close are one corner when looking for open edges
UV_SLACK = 0.002  # rounding allowed at the edge of the UV square
CROP_OPACITY = 0.08   # how opaque a frame may be where it meets its own gap before it reads as cut off
EMPTY = 0.0005   # share of its fullest frame a flipbook has to cover before there is anything to see
SEAM = 2.0       # the last to first step of a loop, against a usual step
STAYS_BEHIND = 5  # percent of a picture that may visibly change once the target only pieces are gone


class Problem(Exception):
    """Something the person or agent running this can put right. Shown as one line, without a traceback."""


# Reading the exported model. Every number comes from the file that would be uploaded, not from what the page says about it.


def multiply(a, b):
    """a x b for column major 4 x 4 matrices, as glTF stores them."""
    return [sum(a[k * 4 + row] * b[column * 4 + k] for k in range(4)) for column in range(4) for row in range(4)]


def node_matrix(node):
    if "matrix" in node:
        return node["matrix"]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    tx, ty, tz = node.get("translation", (0, 0, 0))
    return [(1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0,
            2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0,
            2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0,
            tx, ty, tz, 1]


def image_size(data):
    """[width, height] of a PNG or JPEG, or None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return list(struct.unpack(">II", data[16:24]))
    if data[:2] == b"\xff\xd8":
        at = 2
        while at + 9 < len(data):
            if data[at] != 0xFF:
                at += 1
                continue
            marker = data[at + 1]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", data[at + 5:at + 9])
                return [width, height]
            at += 2 + (struct.unpack(">H", data[at + 2:at + 4])[0] if marker not in (0x01, *range(0xD0, 0xDA)) else 0)
    return None


class Glb:
    """A parsed GLB: its JSON and its binary chunk."""
    COMPONENTS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
    WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def __init__(self, data):
        if len(data) < 20 or data[:4] != b"glTF":
            raise Problem("model.glb is not a GLB file. Render the mockup again.")
        self.data, at, self.json, self.binary = data, 12, None, b""
        while at + 8 <= len(data):
            length, kind = struct.unpack("<II", data[at:at + 8])
            body = data[at + 8:at + 8 + length]
            if kind == 0x4E4F534A:
                self.json = json.loads(body)
            elif kind == 0x004E4942:
                self.binary = body
            at += 8 + length
        if self.json is None:
            raise Problem("model.glb is not a GLB file: it has no description inside.")

    def rows(self, index):
        """An accessor's rows as tuples."""
        accessor = self.json["accessors"][index]
        view = self.json["bufferViews"][accessor["bufferView"]]
        code, width = self.COMPONENTS[accessor["componentType"]], self.WIDTHS[accessor["type"]]
        size = struct.calcsize("<" + code) * width
        start, step = view.get("byteOffset", 0) + accessor.get("byteOffset", 0), view.get("byteStride") or size
        if step == size:
            values = struct.unpack_from(f"<{accessor['count'] * width}{code}", self.binary, start)
            return list(zip(*[iter(values)] * width)) if width > 1 else [(v,) for v in values]
        return [struct.unpack_from(f"<{width}{code}", self.binary, start + step * i) for i in range(accessor["count"])]

    def image(self, texture):
        """The bytes of a texture's image."""
        view = self.json["bufferViews"][self.json["images"][self.json["textures"][texture]["source"]]["bufferView"]]
        start = view.get("byteOffset", 0)
        return self.binary[start:start + view["byteLength"]]

    def placed(self):
        """(node, world matrix) for every node in the scene that has a mesh."""
        nodes, found = self.json.get("nodes", []), []
        scenes = self.json.get("scenes") or [{"nodes": list(range(len(nodes)))}]
        todo = [(index, None) for index in scenes[self.json.get("scene", 0)].get("nodes", [])]
        while todo:
            index, parent = todo.pop(0)
            matrix = node_matrix(nodes[index])
            matrix = multiply(parent, matrix) if parent else matrix
            if "mesh" in nodes[index]:
                found.append((nodes[index], matrix))
            todo += [(child, matrix) for child in nodes[index].get("children", [])]
        return found


def open_edges(corners, faces):
    """How many edges belong to only one face, once corners in the same place are treated as one."""
    welded, count = {}, {}
    places = {i: welded.setdefault(tuple(round(v / WELD) for v in corner), len(welded)) for i, corner in corners.items()}
    for face in faces:
        a, b, c = (places[i] for i in face)
        if a == b or b == c or a == c:
            continue
        for edge in ((a, b), (b, c), (c, a)):
            key = (min(edge), max(edge))
            count[key] = count.get(key, 0) + 1
    return sum(1 for seen in count.values() if seen == 1)


def thickness(corners, faces):
    """How thick a part is, straight through its largest face. A flat sheet has none, however it is turned."""
    largest, across = 0, None
    for face in faces:
        a, b, c = (corners[i] for i in face)
        (ux, uy, uz), (vx, vy, vz) = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        if math.hypot(*normal) > largest:
            largest, across = math.hypot(*normal), normal
    along = [sum(v * w for v, w in zip(corner, across)) / largest for corner in corners.values()] if across else [0]
    return max(along) - min(along)


def span(points):
    points = points or [(0, 0, 0)]
    low = [min(p[axis] for p in points) for axis in range(3)]
    high = [max(p[axis] for p in points) for axis in range(3)]
    return low, high


def read_glb(path):
    """Facts about the model as Roblox will see it: one part per primitive, measured in the world, in studs."""
    data = Path(path).read_bytes()
    glb = Glb(data)
    document, parts, everything = glb.json, [], []
    for node, matrix in glb.placed():
        mesh = document["meshes"][node["mesh"]]
        for primitive in mesh["primitives"]:
            points = glb.rows(primitive["attributes"]["POSITION"])
            order = [row[0] for row in glb.rows(primitive["indices"])] if "indices" in primitive else list(range(len(points)))
            used = set(order)  # the materials of one mesh may share its corners, and a part is only the ones its own triangles use
            corners = {i: tuple(matrix[axis] * points[i][0] + matrix[4 + axis] * points[i][1] + matrix[8 + axis] * points[i][2] + matrix[12 + axis] for axis in range(3)) for i in used}
            corners = {i: corner for i, corner in corners.items() if all(map(math.isfinite, corner))}
            faces = [face for face in zip(*[iter(order)] * 3) if all(i in corners for i in face)]
            material = document.get("materials", [{}])[primitive["material"]] if "material" in primitive else {}
            maps, repeats, turned, second = {}, False, False, False
            for role, label in MAP_ROLES.items():
                info = material.get(role) or material.get("pbrMetallicRoughness", {}).get(role)
                if info is None:
                    continue
                maps[label] = image_size(glb.image(info["index"])) or [0, 0]
                moved = info.get("extensions", {}).get("KHR_texture_transform", {})
                repeats = repeats or any(abs(a - b) > 1e-6 for a, b in zip([*moved.get("scale", (1, 1)), *moved.get("offset", (0, 0))], (1, 1, 0, 0)))
                turned = turned or abs(moved.get("rotation", 0)) > 1e-6
                second = second or bool(moved.get("texCoord", info.get("texCoord", 0)))
            all_uvs = glb.rows(primitive["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in primitive["attributes"] else None
            uvs = [all_uvs[i] for i in used if all(map(math.isfinite, all_uvs[i]))] if all_uvs else []
            low, high = span(list(corners.values()))
            everything += [low, high]
            parts.append({
                "name": node.get("name") or mesh.get("name") or "", "triangles": len(order) // 3,
                "size": [round(b - a, 5) for a, b in zip(low, high)], "center": [round((a + b) / 2, 5) for a, b in zip(low, high)], "thick": round(thickness(corners, faces), 5),
                "open_edges": open_edges(corners, faces), "maps": maps, "repeats": repeats, "turned": turned, "second_uvs": second,
                "uv": [round(v, 5) for v in (min(u for u, _ in uvs), min(v for _, v in uvs), max(u for u, _ in uvs), max(v for _, v in uvs))] if uvs else None,
                "broken_corners": len(used) - len(corners), "broken_uvs": len(used) - len(uvs) if all_uvs else 0,
            })
    low, high = span(everything)
    return {"bytes": len(data), "parts": parts, "size": [round(b - a, 5) for a, b in zip(low, high)],
            "center": [round((a + b) / 2, 5) for a, b in zip(low, high)]}


# The checks. Each gives one row; a failing `fail` row stops the handoff, a `warn` row is a person's call.


def number(value):
    return f"{value:.0f}" if float(value).is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")


def many(count, noun):
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def once(book):
    """The seconds a flipbook takes to come back to where it began. One picture has nowhere to go, so a second does for it."""
    return 1 if book["frames"] == 1 else (2 * (book["frames"] - 1) if book["mode"] == "PingPong" else book["frames"]) / book["fps"]


def highest(value):
    """The largest number in a property that is one number or a range."""
    values = [v for v in (value if isinstance(value, (list, tuple)) else [value]) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return max(values, default=0)


def named(piece):
    """{property: path} for each picture that `set` asks for and Roblox does not have yet, such as the sprite of an emitter."""
    return {key: value for key, value in (piece.get("set") or {}).items()
            if isinstance(value, str) and (PICTURE_KEY.fullmatch(key) or PICTURE_FILE.fullmatch(value)) and not IN_ROBLOX.fullmatch(value)}


def judge(report, glb):
    """Every check on a render: [{check, severity, ok, findings, measured}]."""
    rows, parts, pieces = [], glb["parts"], report["pieces"]

    def row(check, severity, findings, measured):
        findings = [finding for finding in findings if finding]
        rows.append({"check": check, "severity": severity, "ok": not findings, "findings": findings, "measured": measured})

    own = [piece for piece in pieces if piece["fate"] != "context"]  # set dressing is there to judge the rest against, and never handed over
    crossing = [piece for piece in own if piece["fate"] != "target_only"]
    row("mockup.declared", "fail", ["the background is drawn and nobody says what it is in Roblox: give its color as surroundings in mockup.json, draw it with stage.sky and show: true, or put a backdrop up with stage.context"
                                    if name == "the background" else f"{name} is visible but the scene never says whether it imports, is rebuilt or is target only" for name in report["undeclared"]],
        f"{many(len(pieces), 'piece')} declared")
    row("mockup.repeatable", "fail", [] if report["repeatable"] else ["the same moment drew two different pictures: drive every movement from t, never from a clock"],
        "the same moment draws the same picture" if report["repeatable"] else "two different pictures")
    row("mockup.carries", "fail", [] if crossing else ["nothing in this mockup crosses into Roblox: decide which pieces are meshes, which are flipbooks, and which Roblox makes itself"],
        f"{len(crossing)} of {many(len(own), 'piece')} {'crosses' if len(own) == 1 else 'cross'} into Roblox")

    row("roblox.importable", "fail", [f"{piece['name']}: {reason}" for piece in pieces for reason in piece["blocked"]]
        + [f"{part['name']} has {many(part['broken_corners'], 'corner')} that {'is not a number' if part['broken_corners'] == 1 else 'are not numbers'}: "
           "look for a division by zero, or a root of something below zero, in the code that makes it" for part in parts if part["broken_corners"]]
        + [f"{part['name']} has {many(part['broken_uvs'], 'corner')} whose place on the texture is not a number" for part in parts if part["broken_uvs"]],
        "no import uses something a file cannot hold")
    row("roblox.triangles", "fail", [f"{part['name']} has {part['triangles']:,} triangles and Roblox takes {TRIANGLES:,} a mesh: split it or simplify it"
                                     for part in parts if part["triangles"] > TRIANGLES],
        f"{many(sum(part['triangles'] for part in parts), 'triangle')} in {many(len(parts), 'part')}, most in one {max((part['triangles'] for part in parts), default=0):,}")
    row("roblox.volume", "fail", [f"{part['name']} is a flat sheet with no volume: give it some depth, or rebuild it as a Beam, a Decal or a ParticleEmitter"
                                  for part in parts if part["thick"] < FLAT], "every part has volume")
    row("roblox.part_size", "fail", [f"{part['name']} is {number(max(part['size']))} studs long and a part stops at {PART_STUDS}"
                                     for part in parts if max(part["size"]) > PART_STUDS],
        "the model is " + " x ".join(number(round(v, 2)) for v in glb["size"]) + " studs")
    textured = [part for part in parts if part["maps"]]
    row("roblox.uv", "fail",
        [f"{part['name']}: its texture repeats, which does not import: bake the repeats into the picture, or use a MaterialVariant" for part in textured if part["repeats"]]
        + [f"{part['name']}: its texture is turned, and the turn does not import: turn the picture or the UVs" for part in textured if part["turned"]]
        + [f"{part['name']}: its texture is placed by a second set of UVs, and only the first set imports" for part in textured if part["second_uvs"]]
        + [f"{part['name']}: its UVs run outside 0 to 1 ({', '.join(number(round(v, 2)) for v in part['uv'])})" for part in textured
           if not part["repeats"] and part["uv"] and (min(part["uv"]) < -UV_SLACK or max(part["uv"]) > 1 + UV_SLACK)]
        + [f"{part['name']} has a texture and no UVs to place it with" for part in textured if not part["uv"]], many(len(textured), "textured part"))
    asked = [(piece["name"], key, value) for piece in [*(piece for piece in pieces if piece["fate"] != "flipbook"), *report["flipbooks"]] for key, value in named(piece).items()]
    pictures = glb.get("pictures", {})
    sizes = [(part["name"], f"its {label} map", size) for part in parts for label, size in part["maps"].items()] + [(name, value, pictures[value]) for name, _, value in asked if pictures.get(value)]
    row("roblox.texture_limit", "fail", [f"{name}: {what} is {w} x {h} and Roblox stops at {TEXTURE_LIMIT}" for name, what, (w, h) in sizes if max(w, h) > TEXTURE_LIMIT]
        + [f"{name}: {what} cannot be read" for name, what, (w, h) in sizes if not w], many(len(sizes), "picture"))
    row("roblox.file_size", "fail", [f"the model is {glb['bytes'] / 1048576:.1f} MB and one upload stops at {UPLOAD_BYTES // 1048576} MB"] if glb["bytes"] > UPLOAD_BYTES else [],
        f"{glb['bytes'] / 1048576:.2f} MB")

    broken, weak = [], []
    for book in report["flipbooks"]:
        name, (width, height), cells = book["name"], book["sheet"], book["columns"] * book["rows"]
        if book["frames"] != cells:
            broken.append(f"{name} has {book['frames']} frames in a {book['columns']} x {book['rows']} grid")
        if width % book["columns"] or height % book["rows"]:
            broken.append(f"{name}: a {width} x {height} sheet does not divide into {book['columns']} x {book['rows']} whole frames")
        # OneShot spreads its frames over the particle's life, and takes no notice of a number of frames a second.
        if book["mode"] == "OneShot" and book["seconds"] > PARTICLE_SECONDS:
            broken.append(f"{name} lasts {number(round(book['seconds'], 1))} seconds and a particle lives {PARTICLE_SECONDS} at most")
        if book["mode"] in ("Loop", "PingPong") and book["frames"] > 1 and once(book) > PARTICLE_SECONDS:
            broken.append(f"{name} takes {number(round(once(book), 1))} seconds to come round and a particle lives {PARTICLE_SECONDS} at most")
        if book["mode"] != "OneShot" and book["fps"] > FLIPBOOK_FPS + 0.01:
            broken.append(f"{name} plays {number(round(book['fps'], 1))} frames a second and an emitter stops at {FLIPBOOK_FPS}")
        if book["filled"] < EMPTY:
            broken.append(f"{name}: its sheet is as good as empty: size and center have to cover the effect, and it has to show between start and start + seconds")
        if max(width, height) > TEXTURE_LIMIT:
            broken.append(f"{name} is {width} x {height} and Roblox stops at {TEXTURE_LIMIT}")
        elif max(width, height) > TEXTURE_ADVISED:
            weak.append(f"{name} is {width} x {height}: phones drop flipbooks when memory runs low, so {TEXTURE_ADVISED} is safer")
        if book["cropped"] > CROP_OPACITY:
            weak.append(f"{name} is cut off by the edge of its frame: give the flipbook a larger size")
        if book["broken"]:
            weak.append(f"{name} draws pixels that are not numbers, and every graphics card shows those its own way: its shader divides by zero, or takes a root or a power of something below zero")
        if book["mode"] == "Loop" and book["seam"] > SEAM:
            weak.append(f"{name} jumps when it loops: the last frame to the first is {number(round(book['seam'], 1))} times a usual step")
        unseen = [key for key in book.get("set") or {} if key not in ("ZOffset", "LockedToPart", "Enabled")]
        if unseen:
            weak.append(f"{name}: {', '.join(unseen)} in its set is for Studio only, and the picture here is drawn without it")
    said = "; ".join(f"{b['name']} {b['frames']} frames at {number(round(b['fps'], 1))} a second" for b in report["flipbooks"]) or "nothing here is baked to a flipbook"
    row("roblox.flipbook", "fail", broken, said)

    wrong, heavy = [], []
    rebuilt = [piece for piece in pieces if piece["fate"] == "rebuilt"]
    for name, values in [(piece["name"], piece.get("set") or {}) for piece in rebuilt if piece.get("as") == "ParticleEmitter"] + [(book["name"], book.get("set") or {}) for book in report["flipbooks"]]:
        rate, life, fps = highest(values.get("Rate", 0)), highest(values.get("Lifetime", 0)), highest(values.get("FlipbookFramerate", 0))
        if rate > EMITTER_RATE:
            wrong.append(f"{name}: Rate {number(rate)}, and one emitter stops at {EMITTER_RATE} a second")
        elif rate > EMITTER_RATE_PHONE:
            heavy.append(f"{name}: Rate {number(rate)}, and a phone stops at {EMITTER_RATE_PHONE} a second")
        if life > PARTICLE_SECONDS:
            wrong.append(f"{name}: Lifetime {number(life)}, and a particle lives {PARTICLE_SECONDS} seconds at most")
        if fps > FLIPBOOK_FPS:
            wrong.append(f"{name}: FlipbookFramerate {number(fps)}, and an emitter stops at {FLIPBOOK_FPS}")
    there = {*report["sources"], *(book["file"] for book in report["flipbooks"]), *pictures}
    for name, key, value in asked:
        reason = ("Roblox only shows what was uploaded to it: save the picture beside scene.js and give its name" if re.match(r"\w+:", value) else "the mockup has no such picture" if value not in there
                  else "the render makes one with that name too: rename yours" if value in glb.get("twice", [])
                  else "Roblox takes png, jpg, tga and bmp" if not value.lower().endswith(UPLOADS)
                  else "that file cannot be read" if value in pictures and not pictures[value] else None)
        if reason:
            wrong.append(f"{name}: its {key} is {value}, and {reason}")
    row("roblox.rebuilt", "fail", wrong, f"{many(len(rebuilt), 'piece')} that Roblox makes itself")

    row("roblox.class", "warn", [f"{piece['name']} is rebuilt as {piece.get('as')}, a class this checker does not know: make sure Roblox has it" for piece in pieces
                                 if piece["fate"] == "rebuilt" and piece.get("as") not in REBUILT_AS], "every class is one Roblox has")
    row("roblox.phones", "warn", heavy, "no emitter past a phone's rate")
    row("roblox.lost", "warn", [f"{piece['name']}: {reason}" for piece in pieces for reason in piece["lost"]]
        + [f"{piece['name']} has a FlipbookLayout, and nothing here has looked at its sheet: draw it with stage.flipbook, which does" for piece in rebuilt if "FlipbookLayout" in (piece.get("set") or {})],
        "nothing is lost on the way")
    row("roblox.watertight", "warn", [f"{part['name']} has {part['open_edges']:,} open edges: Roblox asks for closed meshes, and an open one shows its missing back"
                                      for part in parts if part["open_edges"] and part["thick"] >= FLAT], "every part is closed")
    row("roblox.texture_size", "warn", [f"{name}: {what} is {w} x {h}, and Roblox advises {TEXTURE_ADVISED} at most"
                                        for name, what, (w, h) in sizes if TEXTURE_ADVISED < max(w, h) <= TEXTURE_LIMIT], many(len(sizes), "picture"))
    row("look.gap", "warn", [f"what carries over differs from the target look in {number(round(share, 1))}% of {shot}: that is the picture to judge the look on"
                             for shot, share in report["gap"].items() if share > STAYS_BEHIND],
        "what carries over differs from the target look in " + ", ".join(f"{number(round(share, 1))}% of {shot}" for shot, share in report["gap"].items()))
    row("look.warnings", "warn", [f"Three.js said: {words}" for words in report["warnings"]], "Three.js had no complaints")
    seen = {}
    for part in parts:
        seen[part["name"]] = seen.get(part["name"], 0) + 1
    row("roblox.names", "warn", [f"{name or 'a part with no name'} is {count} meshes: repairs after an import match parts by name" for name, count in seen.items() if count > 1 or not name],
        many(len(seen), "name"))
    row("look.flipbook", "warn", weak, said)
    if report.get("reference") or report.get("compared"):
        areas, part = (report.get("compared") or {}).get("areas", {}), (report.get("compared") or {}).get("part")
        row("look.compared", "warn", [f"{area}: {line['says']}" for area, lines in areas.items() for line in lines if line["off"]] if areas else
            ["it has a reference and has not been compared with it since it last changed: run compare"],
            "nothing measured is far from the reference" + (", of which only seconds {} to {} of {} were looked at".format(*map(number, part)) if part else ""))
    row("look.glitch", "warn", [f"{shot} was not filmed, so nothing has looked for a flash in it: render with ffmpeg installed and without --no-clip" for shot in report["clips"] if shot not in report["filmed"]]
        + (["a single picture jumps out at frame " + ", ".join(map(str, report["glitches"])) + ": step through it at full size"] if report["glitches"] else []),
        "no single frame jumps out" if report["filmed"] else "nothing here is meant to be filmed")
    return rows


# The mockup folder: mockup.json says what to draw, scene.js draws it, everything else in it is a source too.


def new(folder, title=None, kind=None, style=None):
    folder = Path(folder)
    name = folder.resolve().name  # "." has none of its own
    taken = [name for name in ("mockup.json", "scene.js") if (folder / name).exists()]
    if taken:
        raise Problem(f"{folder} already has a {taken[0]}. Pick another folder.")
    if style is not None and style not in STYLES:
        raise Problem(f"style is one of {', '.join(STYLES)}")
    if style and kind not in (None, "scene"):
        raise Problem(f"{style} starts a scene. Leave out --kind or use --kind scene.")
    if kind is None:
        kind = "scene" if style else "prop"
    if kind not in KINDS:
        raise Problem(f"kind is one of {', '.join(KINDS)}")
    folder.mkdir(parents=True, exist_ok=True)
    starter = ASSETS / (style or "starter")
    config = json.loads((starter / "mockup.json").read_text(encoding="utf-8"))
    config.update(title=title or name.replace("-", " ").replace("_", " ").capitalize(), kind=kind)
    (folder / "mockup.json").write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shutil.copyfile(starter / "scene.js", folder / "scene.js")
    ignore = folder / ".gitignore"
    own = ignore.read_text(encoding="utf-8") if ignore.is_file() else ""  # the folder may be somebody's project already
    known = {line.strip().strip("/") for line in own.splitlines()}
    ignore.write_text(own + ("\n" if own and not own.endswith("\n") else "") + "".join(f"/{each}/\n" for each in GENERATED if each not in known), encoding="utf-8")
    return folder


def is_number(value, low=-math.inf, high=math.inf):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and low <= value <= high


def is_point(value):
    return isinstance(value, list) and len(value) == 3 and all(is_number(v) for v in value)


def load(folder):
    """mockup.json with its defaults filled in, or a Problem that says what to fix."""
    path = Path(folder) / "mockup.json"
    if not path.is_file():
        raise Problem(f"{folder} has no mockup.json. Start one with: new {folder}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Problem(f"mockup.json is not valid JSON: {error}") from None

    def need(ok, words):
        if not ok:
            raise Problem(f"mockup.json: {words}")

    def known(given, what, *takes):  # a misspelled setting would do nothing and say nothing
        for key in given:
            need(key in takes, f"{what} has no setting called {key}. It takes {', '.join(takes)}")

    need(isinstance(data, dict), "it holds one object, {...}, with the shots and the other settings in it")
    known(data, "it", "schema", "title", "kind", "about", "size", "fps", "seconds", "seed", "surroundings", "shots", "stills", "clips", "reference")
    config = {"title": Path(folder).resolve().name, "kind": "prop", "size": [1280, 720], "fps": 24, "seconds": 4, "seed": 1, "surroundings": "#1b1e24", **data}
    need(isinstance(config["title"], str) and config["title"].strip(), "title is what it is called")
    need(is_number(config["seed"]), "seed is a number")
    need(config["kind"] in KINDS, f"kind is one of {', '.join(KINDS)}")
    need(isinstance(config["size"], list) and len(config["size"]) == 2 and all(isinstance(v, int) and 64 <= v <= 3840 and v % 2 == 0 for v in config["size"]),
         "size is [width, height] in even pixels, from 64 to 3840")
    need(is_number(config["fps"], 1, 60), "fps is from 1 to 60")
    need(is_number(config["seconds"], 0.1, 30), "seconds is from 0.1 to 30")
    shots = config.get("shots")
    need(isinstance(shots, dict) and "play" in shots, "shots needs a shot called play: the distance a player really sees this from")
    for name, shot in shots.items():
        need(NAME.fullmatch(name), f"the shot {name!r} needs a name in lower case letters, digits, _ or -")
        need(isinstance(shot, dict), f"the shot {name} is {{position, look_at, fov}}")
        known(shot, f"the shot {name}", "position", "look_at", "fov")
        shot.setdefault("fov", 70)  # Camera.FieldOfView starts at 70
        need(is_point(shot.get("position")) and is_point(shot.get("look_at")), f"the shot {name} needs a position and a look_at, each [x, y, z] in studs")
        need(shot["position"] != shot["look_at"], f"the shot {name}: position and look_at are the same place")
        need(is_number(shot["fov"], 1, 120), f"the shot {name}: fov is the vertical field of view, from 1 to 120")
    config.setdefault("stills", [0, round(config["seconds"] / 2, 3)])
    need(isinstance(config["stills"], list) and 0 < len(config["stills"]) <= 8, "stills is a list of 1 to 8 times in seconds")
    for at in config["stills"]:
        need(is_number(at, 0, config["seconds"]), f"stills has {at}, which is outside the {config['seconds']} seconds")
    config["stills"] = [round(at, 3) for at in config["stills"]]
    clips = config.setdefault("clips", ["play"])
    need(isinstance(clips, list) and all(isinstance(name, str) and name in shots for name in clips), "clips lists the shots to film, by name")
    reference = config.get("reference")
    if reference is not None:
        need(isinstance(reference, dict), "reference is {about, source, file, start, at, shot, regions}")
        known(reference, "reference", "about", "source", "file", "start", "at", "shot", "regions")
        file = reference.get("file")
        need(file is None or isinstance(file, str) and re.fullmatch(r"reference/[^\\\0]+", file) and ".." not in file.split("/"),
             "reference.file is a path under reference/, which git leaves out, so nobody else's picture is committed with yours")
        need(isinstance(reference.setdefault("shot", "play"), str) and reference["shot"] in shots, "reference.shot names the shot it is compared with")
        need(is_number(reference.setdefault("start", 0), 0), "reference.start is in seconds")
        at = reference.setdefault("at", config["stills"][0])
        reference["at"] = round(at, 3) if is_number(at) else at
        need(reference["at"] in config["stills"], "reference.at is one of the times in stills, for a reference that is a single picture")
        need(isinstance(reference.setdefault("regions", {}), dict), "reference.regions is {name: [left, top, width, height]}")
        for name, box in reference["regions"].items():
            fits = isinstance(box, list) and len(box) == 4 and all(is_number(v, 0, 1) for v in box) and box[2] > 0 and box[3] > 0 and box[0] + box[2] <= 1.001 and box[1] + box[3] <= 1.001
            need(NAME.fullmatch(name), f"the region {name!r} needs a name in lower case letters, digits, _ or -")
            need(fits, f"the region {name} is [left, top, width, height] as shares of the reference, 0 to 1")
    if not (Path(folder) / "scene.js").is_file():
        raise Problem(f"{folder} has no scene.js")
    return config


def stamp(value):
    """A number to a thousandth, written the way the page writes a time in the name of a still."""
    value = round(float(value), 3)
    return str(int(value)) if value.is_integer() else repr(value)


def listed(folder):
    """{name: path} of every file a picture may be made from. A scene gets these and no others, so none can change without anybody noticing."""
    folder, found = Path(folder), {}
    for place, folders, files in os.walk(folder):
        inside = Path(place).relative_to(folder).parts
        links = [name for name in folders if (Path(place) / name).is_symlink()]
        folders[:] = sorted(name for name in folders if not name.startswith(".") and name != "node_modules" and (inside or name not in GENERATED))
        for name in sorted([*files, *(name for name in links if name in folders)]):
            if not name.startswith("."):
                found["/".join([*inside, name])] = Path(place) / name
    return found


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sources(folder):
    """A hash of every file the picture is made from."""
    found = {}
    for name, path in listed(folder).items():
        if path.is_symlink():
            raise Problem(f"{name} is a link: put the file itself in the folder, so that the mockup is whole wherever it goes")
        found[name] = digest(path)
    return found


def fresh_report(folder):
    """The last render's report. Refuses one made from other sources than the ones here now."""
    path = Path(folder) / "out" / "report.json"
    if not path.is_file():
        raise Problem(f"there is no render yet. Run: render {folder}")
    report, now = json.loads(path.read_text(encoding="utf-8")), sources(folder)
    if report.get("schema") != SCHEMA:
        raise Problem("the last render was made by another version of this tool. Render again first.")
    changed = sorted(name for name in {*now, *report["sources"]} if now.get(name) != report["sources"].get(name))
    if changed:
        raise Problem(f"{', '.join(changed)} changed since the last render. Render again first.")
    rig = next((p["rig"] for p in report.get("pieces", []) if p["fate"] == "rig"), None)
    if rig:
        model = Path(folder) / "out/model.glb"
        if not model.is_file() or digest(model) != now.get(rig["file"]):
            raise Problem("The rendered rig changed. Render again before review")
    path, told = Path(folder) / "out" / "compare" / "numbers.json", load(folder).get("reference") or {}
    numbers, theirs = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None, Path(folder) / (told.get("file") or "")
    if numbers and told.get("file") and (digest(theirs) != numbers["sha256"] if theirs.is_file() else theirs.name != numbers["against"]):
        numbers = None  # they are about something else, or another file has its place now
    report.update(reference=bool(told), compared=numbers)
    return report


def facts(folder):
    """The model as Roblox will see it, the size of each picture that a piece can ask for, and the names that two of those have."""
    out = Path(folder) / "out"
    model = read_glb(out / "model.glb") if (out / "model.glb").is_file() else {"bytes": 0, "parts": [], "size": [0, 0, 0], "center": [0, 0, 0]}
    here, made = listed(folder), {f"textures/{path.name}": path for path in (out / "textures").glob("*.png")}
    return {**model, "pictures": {name: image_size(path.read_bytes()) for name, path in sorted({**here, **made}.items()) if name.lower().endswith((".png", ".jpg", ".jpeg"))},
            "twice": sorted({*here} & {*made})}


# Three.js and a browser.


def usable(path):
    return (path / "build" / "three.module.js").is_file() and (path / "examples" / "jsm").is_dir()


def find_three(folder, given=None, cache=None):
    """The folder of a Three.js package: the one asked for, the project's own, the downloaded one, or a new download."""
    if given:
        if not usable(Path(given)):
            raise Problem(f"{given} is not a three package: it needs build/three.module.js and examples/jsm")
        return Path(given).resolve()
    for parent in [Path(folder).resolve(), *Path(folder).resolve().parents]:
        if usable(parent / "node_modules" / "three"):
            return (parent / "node_modules" / "three").resolve()
    cache = Path(cache) if cache else Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "bloxed" / f"three-{THREE}"
    if not usable(cache):
        print(f"Downloading Three.js {THREE} from npm, once, to {cache}")
        try:
            with urllib.request.urlopen(THREE_URL, timeout=60) as reply:
                data = reply.read(64 * 1024 * 1024)
        except OSError as error:
            raise Problem(f"Three.js could not be downloaded ({error}). Install it with npm install three@{THREE}, or pass --three FOLDER") from None
        unpack_three(data, cache)
    return cache


def unpack_three(data, target, integrity=THREE_INTEGRITY):
    kind, wanted = integrity.split("-", 1)
    if base64.b64encode(hashlib.new(kind, data).digest()).decode() != wanted:
        raise Problem("the Three.js download does not match its pinned hash, so it was not used")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as holder:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for member in tar:
                name = member.name[len("package/"):] if member.name.startswith("package/") else ""
                if not member.isfile() or ".." in name.split("/") or not re.fullmatch(r"build/[\w.]+\.js|examples/jsm/[\w./-]+|package\.json|LICENSE", name):
                    continue
                path = Path(holder) / "three" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(member).read())
        for attempt in range(5):
            try:
                (Path(holder) / "three").rename(target)
                return target
            except OSError:
                if usable(target):  # another run got there first
                    return target
                with contextlib.suppress(OSError):  # what is there is damaged
                    target.rename(Path(holder) / f"damaged {attempt}")
    raise Problem(f"{target} could not be replaced. Delete it and try again")


def find_browsers(given=None):
    """[[path, flags], ...] of the Chromium browsers here, best first. A headless shell has no window at all, so it comes first."""
    def quiet(path):
        return [str(path), [] if "headless" in Path(path).name else ["--headless=new"]]
    asked = given or os.environ.get("MOCKUP_BROWSER")
    if asked:
        if not Path(asked).is_file():
            raise Problem(f"there is no browser at {asked}")
        return [quiet(asked)]
    home, shells = Path.home(), []
    for cache in (home / "Library/Caches/ms-playwright", home / ".cache/ms-playwright", Path(os.environ.get("LOCALAPPDATA", home)) / "ms-playwright"):
        for pattern in ("chromium_headless_shell-*/*/chrome-headless-shell*", "chromium_headless_shell-*/*/headless_shell*"):
            shells += [path for path in cache.glob(pattern) if path.is_file() and path.suffix in ("", ".exe")]
    shells = sorted(shells, key=lambda path: [int(n) for n in re.findall(r"-(\d+)", path.parents[1].name)])[-1:]
    names = [shutil.which(name) for name in ("chrome-headless-shell", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser")]
    apps = [f"/Applications/{name}.app/Contents/MacOS/{name}" for name in ("Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser")]
    windows = [str(Path(root) / rest) for root in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", "")) if root
               for rest in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")]
    found = [quiet(path) for path in dict.fromkeys([*shells, *names, *apps, *windows]) if path and Path(path).is_file()]
    if not found:
        # Ubuntu only lets Chrome itself use the sandbox a browser needs, so on Linux nothing else is worth advising.
        raise Problem("no Chromium browser was found. Install Google Chrome" + ("" if sys.platform.startswith("linux") else ", or run npx playwright install chromium --only-shell") + ", or pass --browser PATH")
    return found


def ffmpeg():
    return shutil.which("ffmpeg")


# The local server. It serves the stage, Three.js and the mockup to this computer alone, and takes pictures back only from the page it gave this run's secret to.

TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".hdr": "application/octet-stream"}
SAVED = re.compile(r"model\.glb|sheet\.png|(?:stills|flipbooks|textures|compare|studio)/[a-z0-9][a-z0-9_-]*(?:\.[0-9]+)?[a-z0-9_-]*\.png")
POLICY = ("default-src 'none'; script-src 'self' 'nonce-{nonce}' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; font-src 'self'; "
          "connect-src 'self' blob: data:; worker-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Server:
    """Started for one page. Without `save` nothing can be written through it. `job` is what the page is told to do, or a function that says it anew each time."""

    def __init__(self, folder, three, job, save=None, frame=None, port=0, reference=None, pictures=None):
        self.token, self.job, self.save, self.frame, self.reference = secrets.token_urlsafe(24), job, save, frame, reference
        self.folder, self.roots = Path(folder), {"three": Path(three).resolve(), "stage": (ASSETS / "stage").resolve()}
        if pictures:
            self.roots["pictures"] = Path(pictures).resolve()
        self.finished, self.result, self.failure, self.opened, self.said, self.heard = threading.Event(), None, None, False, None, time.monotonic()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def do_GET(self):
                outer.get(self)

            def do_POST(self):
                outer.post(self)

        try:
            self.http = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError as error:
            raise Problem(f"port {port} is taken ({error}). Pass another with --port") from None
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        self.address = f"http://127.0.0.1:{self.port}/"

    def start(self):
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()

    def reply(self, request, status, body=b"", kind="text/plain", headers=()):
        request.send_response(status)
        for key, value in [("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                           ("Referrer-Policy", "no-referrer"), *headers]:
            request.send_header(key, value)
        if status >= 400:
            request.send_header("Connection", "close")  # a refused body is never read
            request.close_connection = True
        request.end_headers()
        request.wfile.write(body)

    def local(self, request):
        """False, after a 403, for a request that came in under another name: a web page cannot reach this server by pointing its own name here."""
        if request.headers.get("Host") in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            return True
        self.reply(request, 403)
        return False

    def get(self, request):
        self.heard = time.monotonic()
        if not self.local(request):
            return
        path = urllib.parse.unquote(urllib.parse.urlsplit(request.path).path)
        if path == "/":
            if self.save and self.opened:  # the secret is for the browser this started, and for nobody who asks after it
                return self.reply(request, 403)
            self.opened, nonce = True, secrets.token_urlsafe(16)
            page = (ASSETS / "stage" / "index.html").read_text(encoding="utf-8").replace("NONCE", nonce).replace("TOKEN", self.token if self.save else "")
            self.reply(request, 200, page.encode(), "text/html; charset=utf-8", [("Content-Security-Policy", POLICY.format(nonce=nonce))])
        elif path == "/job":
            try:
                job = self.job() if callable(self.job) else self.job
            except Problem as problem:
                job = {"problem": str(problem)}
            self.reply(request, 200, json.dumps(job).encode(), "application/json")
        else:
            file = self.reference if path == "/reference" else self.file(path)
            if file is None:
                return self.reply(request, 404)
            body, kind = file.read_bytes(), TYPES.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            part = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("Range") or "")
            if part and int(part[1]) < len(body):  # a browser only seeks in a clip it can ask for in parts
                first, last = int(part[1]), min(int(part[2] or len(body)), len(body) - 1)
                return self.reply(request, 206, body[first:last + 1], kind, [("Content-Range", f"bytes {first}-{last}/{len(body)}")])
            self.reply(request, 200, body, kind, [("Accept-Ranges", "bytes")])

    def file(self, path):
        parts = path.split("/")[1:]
        if parts[0] == "mockup":
            found = listed(self.folder).get("/".join(parts[1:]))
            return None if found is None or found.is_symlink() else found
        root = self.roots.get(parts[0])
        if root is None or len(parts) < 2 or any(not part or part.startswith(".") or "\\" in part or "\0" in part for part in parts):
            return None
        target = root.joinpath(*parts[1:]).resolve()
        return target if root in target.parents and target.is_file() else None

    def post(self, request):
        self.heard = time.monotonic()
        if not self.local(request):
            return
        if self.save is None:
            return self.reply(request, 404)
        if not secrets.compare_digest(request.headers.get("X-Mockup") or "", self.token):
            return self.reply(request, 403)
        what, _, name = urllib.parse.urlsplit(request.path).path[1:].partition("/")
        size = int(request.headers.get("Content-Length") or 0)
        if size > 512 * 1024 * 1024 or what not in ("save", "frame", "say", "done", "fail"):
            return self.reply(request, 404)
        if what == "save" and not SAVED.fullmatch(name) or what == "frame" and not FRAME.fullmatch(name):
            return self.reply(request, 400)
        body = request.rfile.read(size)
        try:
            if what == "save":
                self.save(name, body)
            elif what == "frame":
                self.frame(name, body)
            elif what == "say":
                if body:  # an empty one only says that the page is still at work
                    self.said = body.decode("utf-8", "replace")[:400]
                    print("  " + self.said, flush=True)
            elif what == "done":
                self.result = json.loads(body)
                self.finished.set()
            elif not self.failure:
                self.failure = body.decode("utf-8", "replace")[:4000]
                self.finished.set()
        except (Problem, OSError, ValueError) as error:
            self.failure = self.failure or str(error)
            self.finished.set()
            return self.reply(request, 500)
        self.reply(request, 204)


def quiet(server):
    """What to say about a page that stopped talking, from the last thing it said."""
    if not server.opened:
        return f"the browser did not open the page within {PATIENCE} seconds. Is this computer very busy?"
    if server.job["mode"] == "compare":
        return f"nothing was heard for {PATIENCE} seconds while the page measured the pictures. Is this computer very busy?"
    if server.said in (None, BUILDING):
        return (f"nothing was heard for {PATIENCE} seconds while the page built the scene. The usual reason is maps that scene.js paints pixel by pixel: "
                "paint them at 256 or 512 while you work, or save them as pictures beside scene.js. A loop that never ends looks the same.")
    return f"nothing was heard for {PATIENCE} seconds after the page said: {server.said}. A scene that takes that long for one picture is too heavy to mock up, or its script never ends."


def open_page(server, path, flags):
    """Wait for the page in this browser to report. Returns the browser's own words when it closed before it even asked for the page."""
    server.heard = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="mockup-", ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory(prefix="mockup-") as profile:
        with open(Path(profile) / "log.txt", "w+b") as log:
            process = subprocess.Popen([path, *flags, "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-component-update",
                                        "--disable-background-networking", "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--mute-audio",
                                        "--use-mock-keychain", "--password-store=basic",  # an empty profile has no passwords, so never ask the system for its key
                                        "--disable-dev-shm-usage",  # a container's shared memory is often too small for one picture
                                        "--hide-scrollbars", "--force-color-profile=srgb", f"--user-data-dir={profile}/profile",
                                        server.address], stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            try:
                while not server.finished.wait(0.2):
                    if process.poll() is not None:
                        log.seek(0)
                        words = f"the browser closed by itself ({path}). It said:\n{log.read().decode('utf-8', 'replace')[-800:]}"
                        if server.opened:
                            raise Problem(words)
                        return words
                    if time.monotonic() - server.heard > PATIENCE:
                        raise Problem(quiet(server))
            finally:
                process.terminate()
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    return None


def run_page(server, browser=None, software=False):
    """Open the server's page in a browser nobody sees, and return what it reports. The browser and its profile are gone afterwards."""
    if software:
        look = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    elif sys.platform == "darwin":
        look = ["--use-angle=metal", "--enable-gpu"]
    else:
        look = ["--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        look.append("--no-sandbox")  # Chromium will not start as root with its sandbox on
    server.start()
    try:
        for path, flags in find_browsers(browser):
            words = open_page(server, path, [*flags, *look])
            if words is None:
                break
        else:
            raise Problem(words + ("\nHere only Google Chrome may use the sandbox a browser needs. Install it, or pass --browser PATH" if "No usable sandbox" in words else ""))
    finally:
        server.close()
    if server.failure:
        raise Problem(server.failure)
    return server.result


# The commands.


def alone(work):
    """One command at a time on one mockup, because two would empty each other's folders. The system lets go of the lock when a command ends, however it ends."""
    @functools.wraps(work)
    def locked(folder, *args, **kwargs):
        try:
            here = os.stat(folder)
        except OSError:  # there is nothing to share, and the command itself says so
            return work(folder, *args, **kwargs)
        name = f"bloxed-mockup-{os.getuid() if hasattr(os, 'getuid') else 0}-{here.st_dev}-{here.st_ino}.lock"
        handle = os.open(Path(tempfile.gettempdir()) / name, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            try:
                if fcntl:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                else:
                    msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
            except OSError:
                raise Problem("another command is at work on this mockup. Wait for it to finish") from None
            return work(folder, *args, **kwargs)
        finally:
            os.close(handle)
    return locked


def remove(path):
    """Delete a file or a folder, and name what will not go, such as a film that a player has open on Windows."""
    try:
        shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)
    except OSError as error:
        raise Problem(f"{error.filename or path} cannot be removed ({error.strerror}). Close whatever has it open, then try again") from None


def move(path, place):
    try:
        path.rename(place)
    except OSError as error:
        raise Problem(f"{path} cannot be moved ({error.strerror}). Close whatever has something in it open, then try again") from None


def clear(out):
    """Remove what a render wrote before, so nothing old can be mistaken for new."""
    for name in ("report.json", "model.glb", "sheet.png", "stills", "clips", "flipbooks", "textures", "compare", "studio"):
        remove(out / name)


# The last filters, then how every clip is written. It says that it is sRGB, because a Mac shows any other clip a tenth brighter than its own pixels.
FILM = ("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-movflags", "+faststart")


class Clips:
    """Frames from the page go straight into ffmpeg, so none of them touch the disk."""

    def __init__(self, out, fps):
        self.out, self.fps, self.running, self.said = out, fps, {}, {}

    def add(self, name, frame):
        if name not in self.running:
            (self.out / "clips").mkdir(parents=True, exist_ok=True)
            self.said[name] = tempfile.TemporaryFile()  # not a pipe: a full one would stop ffmpeg for good
            self.running[name] = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(self.fps), "-c:v", "png", "-i", "-",
                                                   "-vf", *FILM, str(self.out / "clips" / f"{name}.mp4")],
                                                  stdin=subprocess.PIPE, stderr=self.said[name])
        try:
            self.running[name].stdin.write(frame)
        except OSError:  # it has stopped, and its own words say why
            self.finish(name)
            raise Problem(f"ffmpeg stopped before the clip {name} was whole. Render with --no-clip to do without clips") from None

    def finish(self, name):
        process = self.running.pop(name)
        with contextlib.suppress(OSError):
            process.stdin.close()
        failed, said = process.wait(), self.said.pop(name)
        with said:
            said.seek(0)
            if failed:
                raise Problem(f"ffmpeg could not write the clip {name}: {said.read().decode('utf-8', 'replace').strip()[:400]}\nRender with --no-clip to do without clips")

    def close(self):
        for name in list(self.running):
            self.finish(name)

    def drop(self):
        for process in self.running.values():
            process.kill()
            with contextlib.suppress(OSError):
                process.stdin.close()
            process.wait()
        for said in self.said.values():
            said.close()
        self.running, self.said = {}, {}


@alone
def render(folder, clip=True, software=False, browser=None, three=None):
    folder = Path(folder)
    config, out, before = load(folder), folder / "out", sources(folder)
    package = find_three(folder, three)
    clear(out)
    clips, filming = Clips(out, config["fps"]), bool(clip and ffmpeg())
    if clip and not filming:
        print("  ffmpeg is not installed, so there are no clips. Judge movement with serve instead.")

    def save(name, body):
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(body)

    try:
        report = run_page(Server(folder, package, {"mode": "render", "config": config, "clip": filming}, save, clips.add), browser, software)
        clips.close()
        if sources(folder) != before:
            raise Problem("a source changed while it was being drawn. Render again.")
        for piece in report["pieces"]:
            if piece["fate"] == "rig":
                source = piece["rig"]["file"]
                if source not in before or (out / "model.glb").exists():
                    raise Problem("The rig needs one local GLB as its only model")
                shutil.copyfile(folder / source, out / "model.glb")
        report.update(schema=SCHEMA, sources=before, clips=config["clips"], filmed=config["clips"] if filming else [])
        out.mkdir(exist_ok=True)
        (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    except BaseException:
        clips.drop()
        clear(out)  # a failed render leaves nothing to look at
        raise
    return report


def show(rows):
    """Print the checks and say whether they allow a handoff."""
    for row in rows:
        mark = "ok  " if row["ok"] else "FAIL" if row["severity"] == "fail" else "look"
        print(f"  {mark}  {row['check']:<22} {row['measured'] if row['ok'] else row['findings'][0]}")
        for finding in row["findings"][1:]:
            print(f"{'':30} {finding}")
    failed = [row for row in rows if row["severity"] == "fail" and not row["ok"]]
    print(f"{len(failed)} to fix before Roblox." if failed else "Nothing here stops it going to Roblox. Whether it looks right is a person's call.")
    return not failed


CLIPS = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".gif")
PICTURES = (".png", ".jpg", ".jpeg", ".webp")
HDR = ("arib-std-b67", "smpte2084")  # what ffprobe calls the two ways of storing it
WIDE = 480  # pixels across, for measuring movement
MEASURED = 6  # seconds of movement: more takes too long
EXACT = "flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24|rgba"  # ffmpeg's quick way from video to RGB comes out two levels too dark
NO_LABEL = "setparams=color_primaries=unknown:color_trc=unknown"  # a browser shows the same pixels darker when a picture repeats what its clip says about color
OVER_BLACK = "format=gbrap,premultiply=inplace=1,format=gbrp"  # what is clear shows black, as the page draws it


def abilities():
    """What this ffmpeg can do to a picture, in its own words."""
    return subprocess.run([ffmpeg(), "-hide_banner", "-filters"], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL).stdout


def media(path):
    """{path, clip, width, height, seconds, times, hdr, reader, colors} of a picture or clip, as large as it looks once it is turned the way its file says. `times` is when each picture of a clip begins.
    `reader` and `colors` are what ffmpeg has to be told to see what a browser sees."""
    path = Path(os.path.abspath(Path(path).expanduser()))
    if not path.is_file():
        raise Problem(f"there is no file at {path}")
    kind = path.suffix.lower()
    if kind not in CLIPS + PICTURES:
        raise Problem(f"{path.name} is not a picture or clip this can read ({', '.join(PICTURES + CLIPS)})")
    probe, item = shutil.which("ffprobe"), {"path": path, "clip": False, "seconds": 0, "times": [0], "hdr": False, "reader": [], "colors": ""}
    if not probe or not ffmpeg():
        size = image_size(path.read_bytes()) if kind in PICTURES and kind != ".webp" else None
        if not size:
            raise Problem(f"reading {path.name} needs ffmpeg and ffprobe. Install ffmpeg, or compare a PNG or JPEG")
        return {**item, "width": size[0], "height": size[1]}
    if kind in CLIPS:
        found = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,dts_time,duration_time,flags:stream=codec_name,pix_fmt,height,color_space,color_transfer,start_time,duration:stream_tags=alpha_mode:format=start_time",
                                "-of", "json", "-i", str(path)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        data = json.loads(found.stdout or "{}")
        first, track = float(data.get("format", {}).get("start_time") or 0), (data.get("streams") or [{}])[0]
        shown = [(float(each.get("pts_time") or each.get("dts_time") or 0) - first, float(each.get("duration_time") or 0)) for each in data.get("packets", []) if "D" not in each.get("flags", "")]
        if not shown:
            raise Problem(f"{path.name} has no picture in it that ffmpeg can read. {found.stderr.strip()[:300]}")
        shown.sort()
        ends = [shown[-1][0] + (shown[-1][1] or (shown[-1][0] - shown[0][0]) / max(1, len(shown) - 1))]
        with contextlib.suppress(KeyError, ValueError):  # not every file says how long it is, and one whose last picture rests may say it nowhere else
            ends.append(float(track["start_time"]) + float(track["duration"]) - first)
        item.update(clip=len(shown) > 1, seconds=round(max(ends), 3), times=[at for at, _ in shown], hdr=track.get("color_transfer") in HDR)
        if track.get("tags", {}).get("alpha_mode") == "1":  # its own reader leaves out what is clear
            item["reader"] = ["-c:v", {"vp8": "libvpx"}.get(track.get("codec_name"), "libvpx-vp9")]
        if track.get("color_space", "unknown") == "unknown" and track.get("pix_fmt", "").startswith("yuv") and track.get("height", 0) >= 720:  # ffmpeg reads these the way small clips are stored
            item["colors"] = "setparams=colorspace=bt709,"
    with tempfile.TemporaryDirectory() as holder:
        first = Path(holder) / "first.png"
        take(item, "null", str(first), **({"start": 0} if item["clip"] else {}))
        size = image_size(first.read_bytes())
    return {**item, "width": size[0], "height": size[1]}


def moment(item, t):
    """Where to look for the picture that is on the screen at this time. It began a little earlier, and ffmpeg gives the first one that begins from there on."""
    return max(0, max((at for at in item["times"] if at < t + 0.001), default=item["times"][0]) - 0.001)


def rate(item):
    """How many pictures a second a clip has where it moves. One that rests on a picture for a while still has the rate it moves at."""
    steps = sorted(b - a for a, b in zip(item["times"], item["times"][1:]) if b > a)
    return max(8, 1 / steps[len(steps) // 2]) if steps else 30


def stretch(item, start, long):
    """What to read of a clip for this stretch of it: from the picture that is on the screen when it starts."""
    began = moment(item, start)
    return ["-ss", f"{began:.6f}", "-t", f"{max(start, began) - began + long:.6f}"]


def even(item, start, fps, long):
    """Pictures at an even rate for exactly this long, from exactly this time: what `stretch` reads begins with a picture that may have been there for a while, or may come later.
    It goes before any scaling, which forgets how long the last picture rests, and it holds that picture for files that do not say."""
    skip = round((start - moment(item, start)) * fps)  # counted in even pictures: leaving out time before they are even can leave none
    return f"fps={fps}:start_time=0,tpad=stop_mode=clone:stop_duration={long + max(0, skip) / fps:.6f},setpts=PTS-({skip}),fps={fps}:start_time=0,trim=duration={long},"


def take(item, filters, *target, start=None, long=None, first=""):
    """Read a picture, the picture of a clip that is on the screen at `start`, or a stretch of it. Returns what ffmpeg said."""
    where = [] if start is None else stretch(item, start, long) if long is not None else ["-ss", f"{moment(item, start):.6f}"]
    # A name such as level%20design.png looks like a numbered series to ffmpeg. So a picture goes in through a pipe, and -update writes to just this name.
    one = [] if long is not None else ["-frames:v", "1"] + ([] if target[-1] == "-" else ["-update", "1"])
    exact, label = ("", "," + NO_LABEL) if item["clip"] else (":" + EXACT, "")  # a picture may have a palette, which ffmpeg swaps for a poorer one unless it is told not to
    with open(item["path"] if not item["clip"] else os.devnull, "rb") as source:
        run = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-v", "info" if target[-1] == "-" else "error", "-y", *where, *item["reader"], "-i", str(item["path"]) if item["clip"] else "-", "-map", "0:v:0", "-an",
                              "-vf", f"{item['colors']}{first}scale=round(iw*sar):ih{exact},setsar=1,{filters}{label}", *one, *target], capture_output=True, text=True, errors="replace", stdin=source)
    if run.returncode or target[-1] != "-" and not Path(target[-1]).is_file():
        raise Problem(f"ffmpeg could not read {item['path'].name}: {run.stderr.strip()[:300]}")
    return run.stderr


def cut(item, aspect):
    """Trim the sides, never the top or bottom: a field of view is vertical, so equal heights show the same thing at the same size."""
    width = min(item["width"], 2 * round(item["height"] * aspect / 2))
    return f"crop={width}:{item['height']}"


def grays(item, crop, fps, wide, tall, target, start, long):
    """How bright each pixel is, picture after picture, for measuring movement."""
    take(item, f"{crop},scale={wide}:{tall}:flags=area,{OVER_BLACK},format=gray", "-f", "rawvideo", str(target), start=start, long=long, first=even(item, start, fps, long))


def beside(sides, aspect, fps, long, target):
    """Both clips as one film, the first on the left, playing together."""
    tall = 2 * (min(720, *(item["height"] for item, _, _ in sides)) // 2)
    size = f"{2 * round(tall * aspect / 2)}:{tall}"
    reads = [word for item, first, _ in sides for word in (*stretch(item, first, long), *item["reader"], "-i", str(item["path"]))]
    halves = "".join(f"[{i}:v:0]{item['colors']}{even(item, first, fps, long)}scale=round(iw*sar):ih,setsar=1,{cut(item, aspect)},scale={size}:{EXACT},{OVER_BLACK}[{i}];" for i, (item, first, _) in enumerate(sides))
    run = subprocess.run([ffmpeg(), "-v", "error", "-y", *reads, "-filter_complex", f"{halves}[0][1]hstack=shortest=1,{FILM[0]}", "-an", *FILM[1:], str(target)], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
    if run.returncode:
        raise Problem(f"ffmpeg could not put the two clips side by side: {run.stderr.strip()[:300]}")


def bars(item, start, long):
    """The crop that takes off black bars, when there are any: two dark edges across from each other, equally wide."""
    look = "format=gray,cropdetect=limit=8:round=2:skip=0:reset=0"
    said = take(item, f"fps=6,{look}" if item["clip"] else look, "-f", "null", "-", **({"start": start, "long": max(long, 0.2)} if item["clip"] else {}))
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", said)
    if not found:
        return None
    wide, tall, left, top = map(int, found[-1])
    width, height = item["width"], item["height"]
    for whole, inside, before, other in ((height, tall, top, width - wide), (width, wide, left, height - tall)):
        after = whole - inside - before
        if inside > 0 and before >= 0.04 * whole and abs(before - after) <= max(2, 0.01 * whole) and other <= 2:
            return f"crop={wide}:{tall}:{left}:{top}"
    return None


def shared_part(name, box, kept, file):
    """A region as shares of the picture that is compared. The sides of a reference that is wider than the mockup are not a part of that."""
    left, right = ((x - (1 - kept) / 2) / kept for x in (box[0], box[0] + box[2]))
    left, right = max(0, left), min(1, right)
    if right - left < 0.001:
        raise Problem(f"the region {name} is at a side of {file} that the mockup does not show, because it is not as wide. Give size in mockup.json the shape of the reference")
    return [left, box[1], right - left, box[3]]


VIEWS = {"target": "the target look", "carries": "what carries over"}


def redone(item, filters, named):
    """What to do about a file that has to be changed before it can be compared: the command, and where its result goes."""
    path = item["path"]
    better = path.with_name(f"{path.stem}-ready{'.mp4' if item['clip'] else '.png'}")
    command = shlex.join(["ffmpeg", "-i", str(path), "-vf", filters, *["-crf", "14"] * item["clip"], str(better)])
    lacks = "zscale" in filters and " zscale " not in abilities()
    return (f"{command}, then {'name that file in mockup.json and render again' if named else 'compare with that file'}"
            + ". This ffmpeg has no zscale filter, which that needs. With Homebrew, install ffmpeg-full and run $(brew --prefix ffmpeg-full)/bin/ffmpeg in its place" * lacks)


@alone
def compare(folder, reference=None, capture=None, shot=None, start=None, at=None, view=None, software=False, browser=None, three=None):
    """Put the mockup beside its reference, or a capture from Studio beside the mockup, and measure both the same way."""
    folder = Path(folder)
    config, report = load(folder), fresh_report(folder)
    told = config.get("reference") or {}
    shot, view = shot or told.get("shot", "play"), view or ("carries" if capture else "target")  # a build can only ever look like what carries over
    if shot not in config["shots"]:
        raise Problem(f"there is no shot called {shot}")
    given = capture or reference or (folder / told["file"] if told.get("file") else None)
    if not given:
        raise Problem("there is no reference to compare with. Pass --reference FILE, or name it in mockup.json under reference.file")
    other, at = media(given), round(at if at is not None else told.get("at", config["stills"][0]), 3)
    if at not in config["stills"]:
        raise Problem(f"--at is one of the times in stills: {', '.join(map(stamp, config['stills']))}")
    begin = start if start is not None else 0 if capture else told.get("start", 0)
    if begin < 0:
        raise Problem("--start is in seconds, 0 or more")
    out = folder / "out" / ("studio" if capture else "compare")
    if out.resolve() in other["path"].resolve().parents:
        raise Problem(f"{other['path'].name} is in {out}, which is emptied before every comparison. Keep it somewhere else, such as {folder / ('handoff' if capture else 'reference')}")
    still, film = folder / "out" / "stills" / f"{shot}-{stamp(at)}-{view}.png", folder / "out" / "clips" / f"{shot}-{view}.mp4"
    moving = other["clip"] and film.is_file()
    if other["clip"] and not moving:
        print(f"  There is no clip of {shot}, so only stills are compared. {'Render without --no-clip' if shot in config['clips'] else 'Add it to clips in mockup.json'} to compare movement.")
    own = media(film if moving else still)
    sides = [(own, 0, "mockup"), (other, begin, "Studio")] if capture else [(other, begin, "reference"), (own, 0, "mockup")]
    names, regions = [name for _, _, name in sides], {} if capture else told.get("regions", {})
    if other["clip"] and begin >= other["seconds"]:
        raise Problem(f"{other['path'].name} is {number(round(other['seconds'], 2))} seconds long, so it cannot start at {number(begin)}")

    remove(out)
    out.mkdir(parents=True)
    aspect = min(item["width"] / item["height"] for item, _, _ in sides)
    regions = {name: shared_part(name, box, min(1, aspect * other["height"] / other["width"]), other["path"].name) for name, box in regions.items()}
    fps = min(config["fps"], 30, *(rate(item) for item, _, _ in sides if item["clip"]))
    shared = min(item["seconds"] - first for item, first, _ in sides) if moving else 0
    long, part = min(MEASURED, shared), None
    if moving:
        part = [round(each, 1) for each in (begin, begin + shared, other["seconds"])]
        first, last, whole = map(number, part)
        rest = f", which goes on to {whole}. Set seconds in mockup.json to compare more of it" if part[2] > part[1] + 0.1 and not capture else ""
        print(f"  Comparing {VIEWS[view]} of {shot} with seconds {first} to {last} of {other['path'].name}{rest}")
        part = part if rest else None
    else:
        print(f"  Comparing {VIEWS[view]} of {shot} at {number(at)} s with {other['path'].name}" + (f" at {number(round(begin + at, 3))} s" if other["clip"] else ""))
    lamps = (report["shots"][shot].get("lamps") or []) if capture else []
    if lamps:
        print(f"  The mockup lit {shot} with {together(lamps)}, which {'are' if lamps[1:] else 'is'} not handed over: compare its shapes and colors, and not how bright it is.")
    measured, tall = moving and long >= 0.5 and long * fps >= 8, 2 * round(WIDE / aspect / 2)
    if moving and not measured:
        print(f"  The two share {number(round(shared, 2))} seconds and {many(int(shared * fps), 'picture')}. Movement needs half a second and 8 pictures, so only stills are compared.")
    elif shared > long + 0.1:
        print(f"  Movement is measured over the first {MEASURED} seconds. Watch the rest of it in side-by-side.mp4.")
    times = [round(shared * (i + 0.5) / 3, 3) for i in range(3)] if moving else [at]
    strip = [round(max(0, long / 2 - 0.25) + i / 12, 3) for i in range(6)] if long > 0.6 else []
    job = {"mode": "compare", "config": config, "names": names, "times": times, "strip": strip, "fps": fps, "folder": out.name, "regions": regions, "raw": [WIDE, tall] if measured else None}
    try:
        for item, first, name in sides:
            crop = cut(item, aspect)
            if not ffmpeg():  # two plain pictures: the page can cut them itself
                shutil.copyfile(item["path"], out / f"{name.lower()}-0.png")
                continue
            for i, t in enumerate([*times, *strip]):
                take(item, f"{crop},scale='min(1280,iw)':-2:{EXACT}", str(out / f"{name.lower()}-{i}.png"), **({"start": first + t} if item["clip"] else {}))
            if measured:
                grays(item, crop, fps, WIDE, tall, out / f"{name.lower()}.raw", first, long)
        filmed = shared * config["fps"] >= 1
        if filmed:
            beside(sides, aspect, config["fps"], shared, out / "side-by-side.mp4")

        def save(name, body):
            (folder / "out" / name).write_bytes(body)

        result = run_page(Server(folder, find_three(folder, three), job, save, pictures=out), browser, software)
        theirs, named = "Studio capture" if capture else "reference", not capture and not reference
        edges = bars(other, begin, long) if ffmpeg() else None
        plain = "zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709:t=bt709:m=bt709:r=tv:npl=203,format=yuv420p"
        for what, wrong, says, change in (
            ("HDR", other["hdr"], f"the {theirs} is an HDR clip, so its brightness and colors cannot be compared. Make an ordinary clip of it first", plain),
            ("black bars", edges and not bars(own, 0, long), f"the {theirs} has black bars, so nothing lines up. Cut them off first", edges)):
            if wrong:
                result["areas"]["whole picture"].insert(0, {"what": what, **{key: "yes" if item is other else "no" for key, (item, _, _) in zip("ab", sides)}, "off": True, "says": f"{says}: {redone(other, change, named)}"})
    except BaseException:
        shutil.rmtree(out, ignore_errors=True)
        raise
    for path in out.glob("*.raw"):
        path.unlink()
    result.update(against=other["path"].name, sha256=digest(other["path"]), shot=shot, view=view, start=begin, part=part, rendered=report["sources"])
    (out / "numbers.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    for area, rows in result["areas"].items():
        print(f"{area}: {names[0]} against {names[1]}")
        for line in rows:
            values = f"{line['a']} against {line['b']}" if line["a"] else ""
            print(f"  {'look' if line['off'] else 'ok  '}  {line['what']:<14} {values:<26} {line['says'] if line['off'] else ''}".rstrip())
    print(f"Look at {out / 'sheet.png'}" + (f" and {out / 'strip.png'}, where each picture is a twelfth of a second after the last" if strip else ""))
    if filmed:
        print(f"{out / 'side-by-side.mp4'} plays both, the {names[0]} on the left")
    print("The numbers point at what to look at. They cannot say it looks right.")
    return result


def place(point):
    return ", ".join(map(stamp, point))


def origin_of(title):
    """Luau for the place in Studio that the mockup's 0, 0, 0 has, with the way the model is turned there."""
    return f"workspace:FindFirstChild({luau(title + ' origin')}, true).CFrame"


def camera_line(shot, title):
    """Luau that puts Studio's camera where the mockup's was. Both are right handed, Y up and looking down -Z, and both fields of view are vertical."""
    points = ", ".join(f"Vector3.new({place(shot[key])})" for key in ("position", "look_at", "up") if shot.get(key))
    return (f"local origin = {origin_of(title)}; local c = workspace.CurrentCamera; c.CameraType = Enum.CameraType.Scriptable; "
            f"c.FieldOfView = {stamp(shot['fov'])}; c.CFrame = origin * CFrame.lookAt({points}); c.Focus = origin * CFrame.new({place(shot['look_at'])})")


def cameras(shots):
    """[(shot, moment or None, camera)] for every place a camera has to stand: one for each still when it moves."""
    for name, shot in shots.items():
        yield from ((name, still["t"], still) for still in shot["stills"]) if shot.get("stills") else [(name, None, shot)]


def emitter(book):
    """A flipbook as ParticleEmitter properties.

    A steady effect is two particles that stand still on the same frame, one fading in while the other fades out, so together they are always one whole effect."""
    grid, still = (book["columns"], book["rows"]), book["frames"] == 1
    values = {} if still else {"FlipbookLayout": {(2, 2): "Grid2x2", (4, 4): "Grid4x4", (8, 8): "Grid8x8"}.get(grid, "Custom"), "FlipbookMode": book["mode"], "FlipbookBlendFrames": True, "FlipbookStartRandom": False}
    if values.get("FlipbookLayout") == "Custom":
        values.update(FlipbookSizeX=grid[0], FlipbookSizeY=grid[1])
    if book["mode"] == "OneShot":
        values.update(Enabled=False, Lifetime=round(book["seconds"], 3))  # OneShot ignores the framerate and spreads its frames over the particle's life
    else:
        long = once(book)
        life = min(2 * long, PARTICLE_SECONDS)
        fade = round((life - long) / life, 3)
        values.update({} if still else {"FlipbookFramerate": round(book["fps"], 2)}, Lifetime=round(life, 3), Rate=round(1 / long, 4),
                      Transparency=[[0, 1], [0.5, 0], [1, 1]] if fade == 0.5 else [[0, 1], [fade, 0], [round(1 - fade, 3), 0], [1, 1]])
    values.update(Speed=0, Size=round(book.get("particle") or max(book["size"]), 3), LightEmission=1 if book["blend"] == "add" else 0,
                  LightInfluence=0, Brightness=round(book["peak"], 2), Orientation=book.get("orientation", "FacingCameraWorldUp"))
    return {**values, **(book.get("set") or {})}


MAPS = {"color": "ColorMapContent", "normal": "NormalMapContent", "roughness": "RoughnessMapContent", "metalness": "MetalnessMapContent", "emissive": "EmissiveMaskContent"}
KEYWORDS = frozenset("and break do else elseif end false for function if in local nil not or repeat return then true until while".split())


def luau(value, indent=""):
    """A plain value as Luau. Text stays text, whatever somebody called something: the script runs with every right Studio has."""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str):
        return '"' + "".join(each if each.isprintable() and each not in '"\\' else "".join(f"\\{byte:03d}" for byte in each.encode("utf-8", "replace")) for each in value) + '"'
    if not isinstance(value, (dict, list, tuple)):
        return repr(value)
    rows = [("", each) for each in value] if not isinstance(value, dict) else [
        (f"{key} = " if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) and key not in KEYWORDS else f"[{luau(key)}] = ", each) for key, each in value.items()]
    if not rows:
        return "{}"
    line = "{ " + ", ".join(head + luau(each) for head, each in rows) + " }"
    if len(line) + 4 * len(indent) <= 120:
        return line
    return "{\n" + "".join(f"{indent}\t{head}{luau(each, indent + chr(9))},\n" for head, each in rows) + indent + "}"


def hexed(color):
    return "#" + "".join(f"{v:02x}" for v in color)


def known(piece):
    """What the scene knows about a rebuilt piece, for whatever its `set` leaves out."""
    kind, three, found = piece["as"], piece.get("three") or {}, {}
    if piece.get("color") and kind in ("PointLight", "SpotLight", "SurfaceLight", "ParticleEmitter", "Beam", "Fire", "Smoke"):
        found["Color"] = hexed(piece["color"])
    if piece.get("color") and kind == "Decal":
        found["Color3"] = hexed(piece["color"])
    if three.get("distance"):
        found["Range"] = three["distance"]
    if three.get("angle") and kind == "SpotLight":
        found["Angle"] = round(min(180, 2 * math.degrees(three["angle"])), 1)  # Three.js measures from the middle, Roblox from side to side
    if kind == "Beam":
        found["TextureSpeed"] = 0  # Roblox slides the picture along unless it is told not to
        if piece.get("from") and not piece.get("across"):
            found["FaceCamera"] = True  # `across` is for one that does not
    return found


def made(piece):
    """Whether build.luau makes this: a Beam has to have its ends, and a Decal has to be a sheet that faces its own Z, as a plane does."""
    size = piece.get("size") or [0, 0, 0]
    return piece["as"] in MADE and not (piece["as"] == "Beam" and not piece.get("from")) and not (piece["as"] == "Decal" and not (size[0] > 0.01 and size[1] > 0.01 and size[2] <= 0.01))


def studio(data):
    """What build.luau works from: {name, parts, pieces}."""
    model = data["import"] or {"parts": [], "pieces": []}
    told, parts = {part["name"]: part for piece in model["pieces"] for part in piece.get("parts") or []}, []
    # Rig bones and weights belong to the imported file. Never anchor its meshes as independent parts.
    for part in ([] if model.get("rig") else model["parts"]):
        more = told.get(part["name"], {})
        parts.append({"name": part["name"], "size": part["size"], "center": part["center"],
                      "set": {"Anchored": True, **({"Color": hexed(more["color"])} if more.get("color") else {}), **more.get("properties", {})},
                      "surface": more.get("surface") or {}, "maps": {MAPS[role]: file for role, file in (more.get("maps") or {}).items()}})
    pieces = [{"name": book["name"], "as": "ParticleEmitter", "at": book["center"], "set": {"Texture": book["file"], **book["emitter"]}} for book in data["flipbooks"]]
    for piece in data["rebuild"]:
        three = piece.get("three") or {}
        size = [three.get("width") or 0, three.get("height") or 0, 0] if piece["as"] == "SurfaceLight" else piece.get("size") if piece["as"] == "ParticleEmitter" or piece["as"] == "Decal" and made(piece) else None
        where = {"at": piece.get("position"), "look_at": piece.get("look_at"), "turn": piece.get("turn"), "orientation": piece.get("orientation") if piece["as"] == "Decal" else None, "size": size if size and any(size) else None, **{key: piece.get(key) for key in ("from", "to", "across")}}
        pieces.append({"name": piece["name"], "as": piece["as"], **{key: value for key, value in where.items() if value is not None}, "set": {**known(piece), **(piece.get("set") or {})}})
    return {"name": data["title"], "parts": parts, "pieces": pieces}


def uploads(kit, maps=True):
    """The pictures that need an asset ID, each of them once. The maps of a part come in with the model, or ought to."""
    return list(dict.fromkeys([*(file for each in [*kit["pieces"], *kit["parts"]] for file in named(each).values()), *(file for part in kit["parts"] if maps for file in part["maps"].values())]))


def filled(name, **holes):
    """One of the Luau files with this mockup's own values in the tables it leaves open."""
    return re.sub(r"\{[^\n]*\} (--\[\[([A-Z]+)\]\])", lambda found: f"{holes[found[2]]} {found[1]}", (ASSETS / name).read_text(encoding="utf-8"))


def build_script(data, ids, answers=None):
    """build.luau for this mockup. `ids` has the asset ID of each picture that somebody has uploaded, `answers` what else they filled in."""
    kit = studio(data)
    files = uploads(kit)
    script = filled("build.luau", PICTURES="{\n" + "".join(f"\t[{luau(file)}] = {ids.get(file, 0)},\n" for file in files) + "}" if files else "{}", DATA=luau(kit))
    for name, answer in (answers or {}).items():
        script = re.sub(ANSWERS[name], lambda _: answer, script, count=1, flags=re.M | re.S)
    return script


def plays_itself(piece):
    """Whether motion.luau can do what this rebuilt piece does over time. The rest is in no model, or waits for something that only the game knows."""
    return made(piece) and not (piece["as"] == "ParticleEmitter" and (piece.get("set") or {}).get("Enabled") is False)


def motion_script(data):
    """motion.luau for this mockup, or None when it has nothing to do."""
    model = data["import"] or {"pieces": []}
    parts = [part for piece in model["pieces"] for part in piece.get("parts") or []]
    pieces = [piece for piece in data["rebuild"] if plays_itself(piece)] + [{**book, "as": "ParticleEmitter"} for book in data["flipbooks"]]

    def loops(rows):
        """Whether the last row is as near to the first as others are to the next, or it is over there, like a spark that went out."""
        flat = [row if isinstance(row, list) else [row] for row in rows]
        *steps, back = (max(abs(a - b) for a, b in zip(one, other)) for one, other in zip(flat, flat[1:] + flat[:1]))
        return back <= 1.5 * max(steps, default=0)

    def does(thing, skip):
        found = {key: {"every": round(data["seconds"] / len(rows) * skip, 6), "loops": loops(rows), "rows": rows[::skip]}
                 for key, rows in (("motion", (thing.get("motion") or {}).get("frames")), ("strength", (thing.get("strength") or {}).get("values"))) if rows}
        once_only = thing.get("mode") == "OneShot"
        return {**found, **({"shown": thing["shown"]} if thing.get("shown") and not once_only else {}), **({"begins": thing.get("begins") or 0} if once_only else {})}

    for skip in (2 ** i for i in range(11)):  # a script in Roblox has 200,000 characters at most, and from one row to the next it goes in a straight line
        kit = {"name": data["title"], "seconds": data["seconds"], "parts": {part["name"]: told for part in parts for told in [does(part, skip)] if told},
               "pieces": {piece["name"]: {"as": piece["as"], **told} for piece in pieces for told in [does(piece, skip)] if told}}
        script = filled("motion.luau", DATA=luau(kit)) if kit["parts"] or kit["pieces"] else None
        if script is None or len(script) < 200_000:
            break
    return script


# Handing over. The folder belongs to the people who work from it as much as to this tool, so what they did in it is theirs.

# What build.luau asks people to fill in. A handoff that is written again keeps their answers, and they do not count as a change to the file.
ANSWERS = {"PICTURES": r"(?<=^local PICTURES: any = ).*?(?= --\[\[PICTURES\]\])", "WHOLE_PLACE": r"(?<=^local WHOLE_PLACE = )(?:true|false)\b", "TURN": r"(?<=^local TURN: number\? = )(?:nil|-?\d+(?:\.\d+)?)"}


def inside(folder):
    """{name: path} of everything in a folder, hidden files too. A link is one thing, whatever it leads to."""
    found = {}
    for place, folders, files in os.walk(folder):
        for name in [*files, *(name for name in folders if (Path(place) / name).is_symlink())]:
            found[(Path(place) / name).relative_to(folder).as_posix()] = Path(place) / name
    return dict(sorted(found.items()))


def mark(path):
    """A hash of a file in a handoff. What people were asked to fill in does not change it, and nor does how an editor ends its lines."""
    if path.is_symlink():
        return "a link"
    if path.suffix not in (".md", ".luau", ".json"):
        return digest(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.name == "build.luau":
        for pattern in ANSWERS.values():
            text = re.sub(pattern, "", text, count=1, flags=re.M | re.S)
    elif path.name == "handoff.json":  # it cannot hold a hash of itself, so this is one of the rest
        with contextlib.suppress(ValueError, AttributeError):
            text = json.dumps({key: value for key, value in json.loads(text).items() if key != "files"}, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def marks(handoff):
    return {name: mark(path) for name, path in inside(handoff).items()}


def wrote(handoff):
    """{name: hash} of what this tool wrote in a handoff, from its own list. Without one, everything there is somebody else's."""
    try:
        return dict(json.loads((handoff / "handoff.json").read_text(encoding="utf-8"))["files"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def approval(handoff):
    """(words, day) of the approval that a handoff was made with."""
    try:
        said = json.loads((handoff / "handoff.json").read_text(encoding="utf-8"))["approved"]
        return said["words"], said["on"]
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def answered(handoff):
    """What people filled in in the build.luau of the last handoff: ({hash of a picture: its asset ID}, {WHOLE_PLACE, TURN})."""
    script, files = handoff / "build.luau", wrote(handoff)
    text = script.read_text(encoding="utf-8", errors="replace") if script.is_file() else ""
    found = {name: match[0] for name, pattern in ANSWERS.items() for match in [re.search(pattern, text, re.M | re.S)] if match}
    ids = {}
    for name, value in re.findall(r"""\[\s*"((?:[^"\\\n]|\\.)*)"\s*\]\s*=\s*("[^"\n]*"|'[^'\n]*'|`[^`\n]*`|\d+)""", found.pop("PICTURES", "")):
        name = re.sub(rb"\\([01]\d\d|2[0-4]\d|25[0-5])", lambda code: bytes([int(code[1])]), name.encode()).decode("utf-8", "replace")
        number = re.search(r"\d+", value)
        if number and int(number[0]) and name in files:
            ids[files[name]] = int(number[0])
    return ids, found


def keep(last, fresh):
    """Bring what people did in the last handoff into a new one. What they added stays at its place. One of this tool's own files that they changed goes to edited/, and so does
    anything in the way of a new one. Returns the names of those."""
    ours, moved = wrote(last), []
    for name, path in inside(last).items():
        now, place, new = mark(path), name, fresh / name
        if ours.get(name) == now or new.is_file() and mark(new) == now:
            continue
        if name in ours or os.path.lexists(new):
            moved.append(name)
            stem, dot, kind = name.rpartition(".")
            tries = (f"edited/{name if n == 1 else f'{stem}-{n}.{kind}' if dot else f'{name}-{n}'}" for n in range(1, 10_000))
            place = next(each for each in tries if not os.path.lexists(last / each) and not os.path.lexists(fresh / each))
        (fresh / place).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, fresh / place, follow_symlinks=False)
    return moved


@alone
def pack(folder, approved, on=None):
    """Write handoff/ from the last render, or return None when a check fails. `on` is the day of an approval that was already given, which may have come without words."""
    folder, words = Path(folder).resolve(), " ".join((approved or "").split())  # whoever stands in handoff/ is moved along with it
    if not words and not on:
        raise Problem("a person has to like the look first. Show them the render, then pass what they said: --approved \"THEIR WORDS\"")
    config, report, glb = load(folder), fresh_report(folder), facts(folder)
    rows = judge(report, glb)
    if not show(rows):
        return None
    out, target = folder / "out", folder / "handoff"
    fresh, before = out / "handoff", out / "handoff-before"  # the new one is made aside, so that whenever this stops there is a whole one left
    if before.exists():  # the last time was stopped between its two last steps, or just after them
        remove(before) if target.exists() else move(before, target)
    remove(fresh)
    try:
        ids, answers = answered(target)
        said, day = approval(target)
        old, new = {name.partition("/")[2]: value for name, value in wrote(target).items() if name.startswith("pictures/")}, {path.name: digest(path) for path in pictures(out)}
        others = sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name)) if said == words and not on else []
        same = said == words and not others  # the same words about the same pictures were said that day
        kept = fill(fresh, folder, config, report, glb, rows, {"words": words, "on": on or (day if same else date.today().isoformat())}, ids, answers)
        moved = keep(target, fresh)
    except BaseException:
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    if target.exists():
        move(target, before)
    move(fresh, target)
    shutil.rmtree(before, ignore_errors=True)  # the next time takes what will not go now
    if others:
        print(f'These are not the pictures that somebody said "{words}" about on {day}: {", ".join(others[:6])}{f" and {len(others) - 6} more" if others[6:] else ""}. Show them again if anybody could see the difference.')
    if kept:
        print(f"{many(kept, 'asset ID')} kept from the last handoff.")
    if moved:
        print(f"{', '.join(moved)}: somebody had changed {'this' if len(moved) == 1 else 'these'}, so what they had is in {target / 'edited'} now.")
    return target


def pictures(out):
    """What a handoff shows of the look."""
    return [path for path in (out / "sheet.png", *(out / "clips").glob("*.mp4"), *(out / "stills").glob("*-carries.png")) if path.is_file()]


def fill(fresh, folder, config, report, glb, rows, approved, ids, answers):
    """Write one whole handoff in a new folder. Returns how many of its pictures have an asset ID already."""
    out, pieces = folder / "out", report["pieces"]
    fresh.mkdir()
    for name in ("model.glb", "flipbooks", "textures"):
        if (out / name).is_dir() and any((out / name).iterdir()):
            shutil.copytree(out / name, fresh / name)
        elif (out / name).is_file():
            shutil.copyfile(out / name, fresh / name)
    (fresh / "pictures").mkdir()
    for path in pictures(out):
        shutil.copyfile(path, fresh / "pictures" / path.name)
    for settings in [*(each.get("set") or {} for each in [*pieces, *report["flipbooks"]]), *(part.get("properties") or {} for piece in pieces for part in piece.get("parts") or [])]:
        for key, value in named({"set": settings}).items():
            if value in report["sources"]:  # one the render made is in flipbooks/ or textures/ already
                (fresh / "images" / value).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / value, fresh / "images" / value)
                settings[key] = f"images/{value}"
    told = {piece["name"]: {key: piece.get(key) for key in ("note", "shown")} for piece in pieces}
    data = {
        "schema": 1, "title": config["title"], "kind": config["kind"], "approved": approved, "sources": report["sources"], "size": report["size"], "seconds": report["seconds"], "filmed": report["filmed"],
        "import": {"file": "model.glb", "unit": "studs", "size": glb["size"], "parts": glb["parts"], "pieces": [piece for piece in pieces if piece["fate"] == "imports"]} if glb["parts"] else None,
        "flipbooks": [{**book, "emitter": emitter(book), **told.get(book["name"], {})} for book in report["flipbooks"]],
        "rebuild": [piece for piece in pieces if piece["fate"] == "rebuilt"],
        "target_only": [piece for piece in pieces if piece["fate"] == "target_only"], "context": [piece["name"] for piece in pieces if piece["fate"] == "context"],
        "shots": report["shots"], "to_look_at": [row for row in rows if not row["ok"]],
    }
    for piece in pieces:
        if piece["fate"] == "rig":
            data["import"]["rig"] = piece["rig"]
    known = {name: ids[each] for name, each in marks(fresh).items() if each in ids}
    (fresh / "build.luau").write_text(build_script(data, known, answers), encoding="utf-8")
    motion = motion_script(data)
    if motion:
        (fresh / "motion.luau").write_text(motion, encoding="utf-8")
    (fresh / "HANDOFF.md").write_text(handoff_text(data), encoding="utf-8")
    for _ in range(2):  # the second time with the hashes of everything, its own among them
        (fresh / "handoff.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        data["files"] = marks(fresh)
    return sum(1 for file in uploads(studio(data)) if file in known)


def codes(names):
    return ", ".join(f"`{name}`" for name in names)


def cell(words):
    """Words that stay inside one cell of a table."""
    return " ".join(str(words or "").split()).replace("|", "\\|")


def together(names):
    """a, b and c"""
    return " and ".join([", ".join(names[:-1]), names[-1]] if names[1:] else names)


def spans(shown):
    return " and ".join(f"from {stamp(start)} to {stamp(end)} s" for start, end in shown)


def handoff_text(data):
    """HANDOFF.md, for somebody who has never seen the mockup. The numbers are in build.luau and handoff.json, so that each is written in one place only."""
    said, kit, films, steps = data["approved"], studio(data), data["filmed"], []
    model = data["import"] or {"parts": [], "pieces": []}
    wanted = [part for piece in model["pieces"] for part in piece.get("parts") or []]
    effects = uploads(kit, maps=False)

    rows = []
    for piece in model["pieces"]:
        names = [part["name"] for part in piece.get("parts") or []]
        rows.append((piece["name"], f"{codes(names[:4])}{f' and {len(names) - 4} more' if len(names) > 4 else ''} in `{model['file']}`".strip(), "", piece.get("note")))
    for book in data["flipbooks"]:
        rows.append((book["name"], f"a ParticleEmitter that {'plays' if book['frames'] > 1 else 'shows'} `{book['file']}`", place(book["center"]), book.get("note")))
    for piece in data["rebuild"]:
        pictures = codes(dict.fromkeys(named(piece).values()))
        where = f"{place(piece['from'])} to {place(piece['to'])}" if piece.get("from") else place(piece["position"]) if piece.get("position") and piece["as"] not in SHARED else ""
        where += f", turned {place(piece['orientation'])}" if piece.get("orientation") else ""
        rows.append((piece["name"], piece["as"] + (f" with {pictures}" if pictures else ""), where, piece.get("note")))
    for piece in data["target_only"]:
        instead = cell(piece["stand_in"]).rstrip(".")
        rows.append((piece["name"], "nothing" if instead.lower() in ("", "nothing", "none") else f"nothing. Instead: {instead}", "", piece.get("note")))

    if effects:
        steps.append(("Upload the pictures of the effects", [
            f"Upload {'this as an image' if len(effects) == 1 else 'these as images'}: {codes(effects)}. Do it first, because Roblox reviews every picture before anybody else can see it, and do it as whoever owns the game."]))
    if model["parts"]:
        low, high = ([pick(part["center"][i] + side * part["size"][i] / 2 for part in model["parts"]) for i in range(3)] for pick, side in ((min, -1), (max, 1)))
        steps.append(("Import the model", [
            f"Import `{model['file']}` with Scale Unit set to Studs and Creator set to whoever owns the game. It is {' x '.join(number(round(v, 2)) for v in model['size'])} studs, "
            f"in {many(len(model['parts']), 'part')} with {many(sum(part['triangles'] for part in model['parts']), 'triangle')}. Then put it where it belongs. "
            f"In the mockup it reaches from {place(low)} to {place(high)}, so its lowest point is at height {stamp(low[1])}."]))
    if model.get("rig"):
        action = model["rig"].get("action")
        steps.append(("Check the rig", [
            "Keep the skeleton and weights in model.glb together. Check the bind pose and scale in Studio.",
            f"Play the embedded action {cell(action)} and verify its timing and deformation. The setup script does not play animations." if action else "This is the rest pose without an animation."]))
    stands = "select the imported model" if model["parts"] else "select the part or model that it belongs to, or nothing to have it at the place's 0, 0, 0"
    by_hand = [f"{piece['name']}, {'an' if piece['as'][0] in 'AEIO' else 'a'} {piece['as']}" for piece in data["rebuild"] if not made(piece) and piece["as"] not in SHARED]
    steps.append(("Run `build.luau`", [
        ("Put the asset IDs at the top of it. A picture that was uploaded as a Decal has two: the one of its Image counts. " if effects else "")
        + f"Stop the game, {stands}, and run the whole file in the Command Bar or through a Studio tool."
        + (" An agent can select the model with `game:GetService(\"Selection\"):Set({ workspace[\"ITS NAME\"] })`." if model["parts"] else ""), "",
        "The Output says what it made and what is missing" + (", such as a map in `textures/` that the import left out: upload that one too" if any(part.get("maps") for part in wanted) else "")
        + ". Run it again after every change. It takes away what it made before, so keep your own things out of its model." + (" When the effects are on the wrong side of the model, set `TURN`." if model["parts"] else ""),
        *(["", f"It does not make everything. Make {'this' if len(by_hand) == 1 else 'these'} by hand: {'; '.join(by_hand)}."] if by_hand else [])]))

    shared, light = list(dict.fromkeys(piece["as"] for piece in data["rebuild"] if piece["as"] in SHARED)), []
    if shared:
        light += [f"The whole place shares {together(shared)}, so `build.luau` leaves {'them' if shared[1:] else 'it'} alone. If this mockup may decide how the whole place looks, "
                  "set `WHOLE_PLACE` to `true` at the top of it and run it again. The first time, the Output says what everything was before.", ""]
    suns = [piece for piece in data["rebuild"] if piece["as"] == "Lighting" and piece.get("position") and piece.get("look_at")]
    for piece in suns:
        away, clock = [a - b for a, b in zip(piece["position"], piece["look_at"])], (piece.get("set") or {}).get("ClockTime")
        which = "Moon" if is_number(clock) and not 6 <= clock % 24 < 18 else "Sun"
        light += [f"Turn `ClockTime` and `GeographicLatitude` until this prints about {place(v / (math.hypot(*away) or 1) for v in away)}, which is where the mockup's {which.lower()} is: "
                  f"`print({origin_of(data['title'])}:VectorToObjectSpace(game.Lighting:Get{which}Direction()))`", ""]
    if not suns and not all(shot.get("lamps") for shot in data["shots"].values()):
        light += ["The mockup has no sun. To see it as it was in a place that has one, set `Brightness` of `Lighting` to 0.", ""]
    for sky in (piece["sky"] for piece in data["rebuild"] if piece.get("sky")):
        light += [f"The light from all around is {sky['top']} from above, {sky['horizon']} at the horizon and {sky['ground']} from below. Metal mirrors the Sky of the place, so one with colors like these comes closest.", ""]
    if light:
        steps.append(("Light the place", light[:-1]))

    ours, theirs = {}, {}  # {what it does, for one and for many: everything that does it}
    for name, each, does in [*((f"`{part['name']}`", part, ours) for part in wanted), *((piece["name"], piece, ours if plays_itself(piece) else theirs) for piece in data["rebuild"]),
                             *((book["name"], book, ours) for book in data["flipbooks"])]:
        if each.get("motion"):
            does.setdefault(("moves", "move"), []).append(name)
        if each.get("mode") == "OneShot":
            does.setdefault(tuple(f"{plays} once, at {stamp(each.get('begins') or 0)} s" for plays in ("plays", "play")), []).append(name)
        elif each.get("shown"):
            does.setdefault((f"is there {spans(each['shown'])}", f"are there {spans(each['shown'])}"), []).append(name)
        if each.get("strength"):
            low, high = (number(round(v, 2)) for v in (min(each["strength"]["values"]), max(each["strength"]["values"])))
            whole = ("the strength it has in `build.luau`", "the strength they have in `build.luau`") if made(each) or each["as"] in SHARED else ("its full strength", "their full strength")
            does.setdefault(tuple(f"{goes} between {low} and {high} times {of}" for goes, of in zip(("goes", "go"), whole)), []).append(name)
        if each.get("as") == "ParticleEmitter" and not plays_itself(each):
            does.setdefault(("waits for a script to call `Emit`", "wait for a script to call `Emit`"), []).append(name)
    done, todo = ([f"- {together(names)} {many if names[1:] else one}." for (one, many), names in does.items()] for does in (ours, theirs))
    moves, seconds = [], number(round(data["seconds"], 2))
    if done:
        moves += [f"`motion.luau` does what changes over time, and starts over every {seconds} seconds:", "", *done, "",
                  f"Make it a ModuleScript called `{data['title']} motion` in `ReplicatedStorage`, and run it from a LocalScript in `StarterPlayerScripts`. Keep both with the game's own code, because git leaves this folder out.", "",
                  "```lua", f"local model = workspace:WaitForChild({luau('THE IMPORTED MODEL' if model['parts'] else data['title'])}) -- set its ModelStreamingMode to Atomic, so that all of it comes at once",
                  f'local play = require(game:GetService("ReplicatedStorage"):WaitForChild({luau(data["title"] + " motion")}))(model)', 'game:GetService("RunService").PreRender:Connect(function()',
                  "\tplay(workspace:GetServerTimeNow()) -- everybody has this clock", "end)", "```", "", f"For something that happens once, call `play` with the seconds since it began, and stop after {seconds}.", ""]
    if todo:
        moves += [f"{'The rest' if done else 'What changes over time'} is left to you. Its numbers are in `handoff.json`.", "", *todo, ""]
    if moves:
        steps.append(("Set it in motion", moves[:-1]))

    lines = [f"Set Studio's Editor Quality Level to the highest, and make the view {data['size'][0]} x {data['size'][1]}, or wider for its height. Each of these lines stands the camera where the mockup's was. "
             "Run one, save a picture under the name above it, and run that command in the mockup's folder, where `<skill-dir>` is the folder of the bloxed skill. It measures the picture against what carries over. "
             "If you have neither, compare it by eye with the same shot in `pictures/`, the one that ends in `-carries.png`.", "",
             "Light and glow never match one to one, so tune them in `build.luau` and run that again. Then look at the lowest level too, because a phone may show that.", "", "```lua"]
    for shot, t, camera in cameras(data["shots"]):
        lamps = data["shots"][shot].get("lamps")
        if lamps:
            lines.append(f"-- The mockup lit this one with {together(lamps)}, which {'are' if lamps[1:] else 'is'} not handed over: compare its shapes and colors, and not how bright it is.")
        lines += [f"-- python3 <skill-dir>/scripts/mockup.py compare . --capture handoff/{shot}{'' if t is None else f'-{stamp(t)}'}.png --shot {shot}{'' if t is None else f' --at {stamp(t)}'}", camera_line(camera, data["title"])]
    steps.append(("Compare it with the mockup", [*lines, "```", "", "This gives you the camera back: `workspace.CurrentCamera.CameraType = Enum.CameraType.Fixed; workspace.CurrentCamera.FieldOfView = 70`"]))

    look = [f"What was approved is `pictures/{films[0]}-target.mp4`. What is left of it once only the pieces below cross over is `pictures/{films[0]}-carries.mp4`, so build towards that. "
            f"{'The other shots are beside them, and ' if films[1:] else ''}`pictures/sheet.png` has stills of both."] if films else [
            "What was approved is in `pictures/sheet.png`, and beside it is what is left of that once only the pieces below cross over. Build towards the second."]
    text = [f"# {data['title']}: from the mockup to Roblox", "", f"Approved on {said['on']}: \"{said['words']}\"" if said["words"] else f"Approved on {said['on']}, without a comment.", "", *look, "",
            "| What | In Roblox | Where | Note |", "|---|---|---|---|", *(f"| {' | '.join(map(cell, row))} |" for row in rows), "",
            "Places are in studs from the mockup's 0, 0, 0. Every other number is in `build.luau`, and in `handoff.json` for scripts to read. When the mockup is handed over again, "
            "what you added to this folder stays, asset IDs stay with their pictures, and a file you changed moves to `edited/`.", "",
            *([f"Also in the pictures, and only there to look at or to see by: {together(data['context'])}.", ""] if data["context"] else [])]
    for i, (title, lines) in enumerate(steps, 1):
        text += [f"## {i}. {title}", "", *lines, ""]
    if data["to_look_at"]:
        text += ["## Known differences", "", *(f"- {finding}" for row in data["to_look_at"] for finding in row["findings"]), ""]
    return "\n".join(text)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mockup.py", description=__doc__.split("\n")[0], epilog="Guide: references/threejs-mockups.md")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, words):
        sub = commands.add_parser(name, help=words, description=words)
        sub.add_argument("folder", type=Path, help="the mockup's folder")
        return sub

    def drawing(sub):
        sub.add_argument("--software", action="store_true", help="draw without the graphics card: slower, and the same on every computer")
        sub.add_argument("--browser", help="a Chromium browser to use")
        sub.add_argument("--three", help="a three package to use")

    sub = command("new", "start a mockup from the starter scene")
    sub.add_argument("--title")
    sub.add_argument("--kind", choices=KINDS)
    sub.add_argument("--style", choices=STYLES, help="start a Painterly 3D Pixel Art forest scene")
    sub = command("serve", "look at it live in a browser")
    sub.add_argument("--port", type=int, default=0, help="a fixed port, for a tab you keep open")
    sub.add_argument("--three", help="a three package to use")
    sub = command("render", "draw every shot, write the model and flipbooks, then check them")
    sub.add_argument("--no-clip", action="store_true", help="stills only, for a quick look")
    drawing(sub)
    sub = command("compare", "measure it against the reference, or a Studio capture against it")
    sub.add_argument("--reference", help="a picture or clip to compare the mockup with. mockup.json can name one")
    sub.add_argument("--capture", help="a picture or clip from Studio to compare with the mockup")
    sub.add_argument("--shot", help="which shot, play unless mockup.json says otherwise")
    sub.add_argument("--start", type=float, help="where in the other clip to begin, in seconds")
    sub.add_argument("--at", type=float, help="which moment of the mockup a single picture shows, one of the times in stills")
    sub.add_argument("--view", choices=[*VIEWS], help="which picture of the mockup: a capture is compared with what carries over, a reference with the target look")
    drawing(sub)
    sub = command("check", "check the last render against Roblox's limits")
    sub.add_argument("--json", action="store_true")
    sub = command("pack", "write the files and numbers for Studio")
    sub.add_argument("--approved", default="", metavar="WORDS", help="what the person said when they approved the look")
    args = parser.parse_args(argv)
    try:
        if args.command == "new":
            folder = new(args.folder, args.title, args.kind, args.style)
            print(f"{folder} is ready. Change scene.js and mockup.json, then: render {folder}")
        elif args.command == "serve":
            def job():  # asked again by every page that opens, so a change to mockup.json shows
                config = load(args.folder)
                told = args.folder / ((config.get("reference") or {}).get("file") or "")
                server.reference = told if told.is_file() else None
                kind = "clip" if told.suffix.lower() in CLIPS and told.suffix.lower() != ".gif" else "picture"  # a browser shows a GIF as a picture
                return {"mode": "live", "config": config, "beside": {"kind": kind, "name": told.name} if server.reference else None}

            load(args.folder)
            server = Server(args.folder, find_three(args.folder, args.three), job, port=args.port)
            print(f"Open {server.address} to look at it live. Ctrl C stops it.", flush=True)
            try:
                server.http.serve_forever()
            except KeyboardInterrupt:
                pass
        elif args.command == "render":
            report = render(args.folder, not args.no_clip, args.software, args.browser, args.three)
            films = [str(args.folder / "out" / "clips" / f"{shot}-{view}.mp4") for shot in report["filmed"] for view in VIEWS]
            print(f"Drew {many(len(report['shots']), 'shot')} with {report['renderer']}. Look at {args.folder / 'out' / 'sheet.png'}" + (f", and play {' and '.join(films[:2])}" if films else ""))
            rows = judge(report, facts(args.folder))
            return 0 if show([row for row in rows if row["check"] != "look.glitch" or not args.no_clip]) else 1  # whoever left the clips out knows it, and the checks before a handoff still say it
        elif args.command == "compare":
            compare(args.folder, args.reference, args.capture, args.shot, args.start, args.at, args.view, args.software, args.browser, args.three)
        elif args.command == "check":
            report = fresh_report(args.folder)
            rows = judge(report, facts(args.folder))
            if args.json:
                print(json.dumps({"checks": rows}, indent=1))
                return 0 if all(row["ok"] or row["severity"] != "fail" for row in rows) else 1
            return 0 if show(rows) else 1
        elif args.command == "pack":
            target = pack(args.folder, args.approved)
            if target is None:
                return 1
            print(f"Wrote {target}. Start with {target / 'HANDOFF.md'}")
    except (Problem, OSError) as problem:
        print(f"Stopped: {problem}", file=sys.stderr)
        return 1
    return 0


def tidily(work):
    """Run a command so that stopping it leaves nothing running and nothing half written, and a title in any alphabet can be printed on any screen."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

    def stop(number, _):
        raise SystemExit(128 + number)

    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    try:
        return work()
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(tidily(main))
