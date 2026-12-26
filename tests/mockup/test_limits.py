"""Every Roblox limit the checker knows, each with one planted fault. No browser: the GLB files are made by hand."""
from __future__ import annotations

import math
import re
import tempfile
import unittest
from pathlib import Path

import fixtures as fx  # first: it puts the skill's scripts on the path

import mockup


def rows(report=None, meshes=None, data=None, pictures=None):
    """The checker's rows for a report and a GLB, keyed by check."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "model.glb"
        path.write_bytes(data if data is not None else fx.glb(meshes or [{"name": "lamp", "primitives": [fx.box()]}]))
        return {row["check"]: row for row in mockup.judge(report or fx.report(), {**mockup.read_glb(path), "pictures": pictures or {}})}


class ReadGlb(unittest.TestCase):
    def read(self, meshes, extras=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.glb"
            path.write_bytes(fx.glb(meshes, extras))
            return mockup.read_glb(path)

    def test_one_part_per_primitive_because_roblox_makes_one_meshpart_each(self):
        facts = self.read([{"name": "lamp", "primitives": [fx.box(), fx.box()]}, {"name": "base", "primitives": [fx.box()]}])
        self.assertEqual([part["name"] for part in facts["parts"]], ["lamp", "lamp", "base"])
        self.assertEqual([part["triangles"] for part in facts["parts"]], [12, 12, 12])

    def test_size_is_in_studs_after_the_nodes_transform(self):
        facts = self.read([{"name": "lamp", "primitives": [fx.box()], "translation": [10, 0, 0], "scale": [2, 3, 4]}])
        self.assertEqual([round(v, 4) for v in facts["parts"][0]["size"]], [2, 3, 4])
        self.assertEqual([round(v, 4) for v in facts["parts"][0]["center"]], [11, 1.5, 2])
        self.assertEqual([round(v, 4) for v in facts["size"]], [2, 3, 4])

    def test_a_rotated_node_is_measured_in_the_world(self):
        half = math.sqrt(0.5)
        facts = self.read([{"name": "beam", "primitives": [fx.box()], "scale": [4, 1, 1], "rotation": [0, 0, half, half]}])
        self.assertEqual([round(v, 4) for v in facts["parts"][0]["size"]], [1, 4, 1])

    def test_child_nodes_take_their_parents_transform(self):
        extras = {"nodes": [{"name": "root", "children": [1], "scale": [2, 2, 2]}, {"name": "lamp", "mesh": 0, "translation": [1, 0, 0]}], "scenes": [{"nodes": [0]}]}
        facts = self.read([{"name": "lamp", "primitives": [fx.box()]}], extras)
        self.assertEqual([round(v, 4) for v in facts["parts"][0]["size"]], [2, 2, 2])
        self.assertEqual([round(v, 4) for v in facts["parts"][0]["center"]], [3, 1, 1])

    def test_texture_sizes_come_from_the_images_themselves(self):
        part = dict(fx.box(), images={"baseColorTexture": fx.png(64, 32), "normalTexture": fx.png(16, 16)})
        facts = self.read([{"name": "lamp", "primitives": [part]}])
        self.assertEqual(facts["parts"][0]["maps"], {"color": [64, 32], "normal": [16, 16]})

    def test_open_edges_and_uv_range(self):
        facts = self.read([{"name": "leaf", "primitives": [fx.sheet(2)]}, {"name": "lamp", "primitives": [fx.box()]}])
        self.assertEqual([part["open_edges"] for part in facts["parts"]], [8, 0])
        self.assertEqual(facts["parts"][0]["uv"], [0, 0, 1, 1])

    def test_a_part_is_measured_by_the_corners_it_uses(self):
        """An exporter lets the materials of one mesh share their corners. One side of a box is still only one side."""
        whole = fx.box()
        side, rest = dict(whole, indices=whole["indices"][:2]), {"shared": True, "indices": whole["indices"][2:]}
        side["uvs"] = [(0.2, 0.4) if x == 0 else (4, 4) for x, _, _ in whole["positions"]]
        first, second = self.read([{"name": "crate", "primitives": [side, rest]}])["parts"]
        self.assertEqual((first["size"], first["center"], first["uv"]), ([0, 1, 1], [0, 0.5, 0.5], [0.2, 0.4, 0.2, 0.4]))
        self.assertEqual((second["size"], second["uv"]), ([1, 1, 1], [0.2, 0.4, 4, 4]))

    def test_a_file_that_is_not_a_glb_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.glb"
            path.write_bytes(b"not a model")
            with self.assertRaisesRegex(mockup.Problem, "not a GLB"):
                mockup.read_glb(path)


class Judge(unittest.TestCase):
    def test_a_clean_mockup_passes_every_check(self):
        found = rows()
        self.assertEqual([name for name, row in found.items() if not row["ok"]], [])
        self.assertTrue(all(row["measured"] for row in found.values()))

    def assert_trips(self, check, severity, words, **kwargs):
        found = rows(**kwargs)
        self.assertIn(check, found)
        self.assertFalse(found[check]["ok"], f"{check} passed a planted fault")
        self.assertEqual(found[check]["severity"], severity)
        self.assertRegex(" ".join(found[check]["findings"]), words)
        others = [name for name, row in found.items() if not row["ok"] and row["severity"] == "fail" and name != check]
        return others

    def test_too_many_triangles(self):
        tall = fx.sheet(101)  # 20,402 triangles
        tall["positions"] = [(x, y, math.sin(x * 9) * 0.2) for x, y, _ in tall["positions"]]
        self.assert_trips("roblox.triangles", "fail", "lamp has 20,402 triangles", meshes=[{"name": "lamp", "primitives": [tall]}])

    def test_exactly_the_limit_is_fine(self):
        full = fx.sheet(100)  # 20,000
        full["positions"] = [(x, y, math.sin(x * 9) * 0.2) for x, y, _ in full["positions"]]
        self.assertTrue(rows(meshes=[{"name": "lamp", "primitives": [full]}])["roblox.triangles"]["ok"])

    def test_a_flat_sheet_has_no_volume(self):
        self.assert_trips("roblox.volume", "fail", "lamp is a flat sheet", meshes=[{"name": "lamp", "primitives": [fx.sheet(2)]}])

    def test_a_flat_sheet_has_no_volume_whichever_way_it_is_turned(self):
        turned = [{"name": "leaf", "primitives": [fx.sheet(2)], "rotation": [0.2, math.sin(0.25), 0.1, math.cos(0.25)]}]
        self.assert_trips("roblox.volume", "fail", "leaf is a flat sheet", meshes=turned)
        self.assertTrue(rows(meshes=[dict(turned[0], primitives=[fx.box()])])["roblox.volume"]["ok"])

    def test_corners_that_are_not_numbers(self):
        for key, words in (("positions", "lamp has 1 corner that is not a number"), ("uvs", "lamp has 1 corner whose place on the texture is not a number")):
            for index in (0, 3, 7):
                with self.subTest(key=key, index=index):
                    part = dict(fx.box(), images={"baseColorTexture": fx.png(4, 4)})
                    part[key] = [tuple(math.nan if i == index else v for v in point) for i, point in enumerate(part[key])]
                    self.assert_trips("roblox.importable", "fail", words, meshes=[{"name": "lamp", "primitives": [part]}])

    def test_open_edges_warn(self):
        bent = fx.sheet(4)
        bent["positions"] = [(x, y, x * x) for x, y, _ in bent["positions"]]
        self.assert_trips("roblox.watertight", "warn", "lamp has 16 open edges", meshes=[{"name": "lamp", "primitives": [bent]}])

    def test_uvs_outside_the_square(self):
        tiled = fx.box()
        tiled["uvs"] = [(u * 4, v) for u, v in tiled["uvs"]]
        tiled["images"] = {"baseColorTexture": fx.png(64, 64)}
        self.assert_trips("roblox.uv", "fail", "lamp.*outside 0 to 1", meshes=[{"name": "lamp", "primitives": [tiled]}])

    def test_uvs_outside_the_square_do_not_matter_without_a_texture(self):
        tiled = fx.box()
        tiled["uvs"] = [(u * 4, v) for u, v in tiled["uvs"]]
        self.assertTrue(rows(meshes=[{"name": "lamp", "primitives": [tiled]}])["roblox.uv"]["ok"])

    def test_a_repeating_texture(self):
        tiled = dict(fx.box(), images={"baseColorTexture": fx.png(64, 64)}, transform={"scale": [8, 8]})
        self.assert_trips("roblox.uv", "fail", "lamp.*repeats", meshes=[{"name": "lamp", "primitives": [tiled]}])

    def test_a_turned_texture_or_one_on_other_uvs(self):
        for words, more in (("lamp.*turned", dict(transform={"rotation": 1.57})), ("lamp.*second set of UVs", dict(texcoord=1)), ("lamp.*second set of UVs", dict(transform={"texCoord": 1}))):
            with self.subTest(more=more):
                self.assert_trips("roblox.uv", "fail", words, meshes=[{"name": "lamp", "primitives": [dict(fx.box(), images={"baseColorTexture": fx.png(64, 64)}, **more)]}])

    def test_a_large_texture_warns_and_an_oversized_one_fails(self):
        def with_map(width, height):
            return [{"name": "lamp", "primitives": [dict(fx.box(), images={"baseColorTexture": fx.png(width, height)})]}]
        self.assert_trips("roblox.texture_size", "warn", "2048 x 16", meshes=with_map(2048, 16))
        self.assert_trips("roblox.texture_limit", "fail", "4100 x 4", meshes=with_map(4100, 4))
        self.assertTrue(rows(meshes=with_map(1024, 1024))["roblox.texture_size"]["ok"])

    def test_a_part_longer_than_roblox_allows(self):
        self.assert_trips("roblox.part_size", "fail", "lamp is 2100 studs", meshes=[{"name": "lamp", "primitives": [fx.box()], "scale": [2100, 1, 1]}])

    def test_an_unnamed_or_repeated_part(self):
        twice = [{"name": "lamp", "primitives": [fx.box()]}, {"name": "lamp", "primitives": [fx.box()]}]
        self.assert_trips("roblox.names", "warn", "lamp.*2 meshes", meshes=twice)

    def test_a_file_over_the_upload_limit(self):
        facts = {"bytes": 21 * 1024 * 1024, "parts": [], "size": [0, 0, 0], "center": [0, 0, 0]}
        found = {row["check"]: row for row in mockup.judge(fx.report(), facts)}
        self.assertFalse(found["roblox.file_size"]["ok"])

    def test_something_visible_that_nobody_declared(self):
        self.assert_trips("mockup.declared", "fail", "haze", report=fx.report(undeclared=["haze (Points)"]))
        self.assert_trips("mockup.declared", "fail", "the background.*surroundings.*show: true.*stage.context", report=fx.report(undeclared=["the background"]))

    def test_frames_that_do_not_repeat(self):
        self.assert_trips("mockup.repeatable", "fail", "same moment", report=fx.report(repeatable=False))

    def test_an_import_with_a_custom_shader_is_blocked(self):
        piece = {"name": "lamp", "fate": "imports", "lost": [], "blocked": ["glow uses a custom shader"], "moves": False}
        self.assert_trips("roblox.importable", "fail", "lamp: glow uses a custom shader", report=fx.report(pieces=[piece]))

    def test_what_an_import_loses_is_said(self):
        piece = {"name": "lamp", "fate": "imports", "lost": ["roughness 0.3 has no map"], "blocked": [], "moves": False}
        self.assert_trips("roblox.lost", "warn", "lamp: roughness 0.3 has no map", report=fx.report(pieces=[piece]))

    def test_a_one_frame_glitch_warns(self):
        self.assert_trips("look.glitch", "warn", "frame 31", report=fx.report(glitches=[31]))

    def test_a_shot_nobody_filmed_was_not_looked_at_for_glitches(self):
        self.assert_trips("look.glitch", "warn", "close was not filmed.*--no-clip", report=fx.report(clips=["play", "close"]))
        self.assertTrue(rows(report=fx.report(clips=[], filmed=[]))["look.glitch"]["ok"], "nothing was meant to be filmed")

    def test_a_look_that_mostly_stays_behind_warns(self):
        self.assert_trips("look.gap", "warn", "^what carries over differs from the target look in 31% of play", report=fx.report(gap={"play": 31.0, "close": 2.0}))

    def test_what_three_complained_about_is_passed_on(self):
        self.assert_trips("look.warnings", "warn", "roughnes", report=fx.report(warnings=["THREE.Material: 'roughnes' is not a property of THREE.MeshStandardMaterial."]))

    def test_a_reference_nobody_compared_with_warns(self):
        self.assert_trips("look.compared", "warn", "not been compared", report=fx.report(reference=True, compared=None))
        numbers = {"areas": {"embers": [{"what": "speed", "off": True, "says": "the mockup moves 2.4 times as fast"}, {"what": "black", "off": False, "says": "close"}]}}
        self.assert_trips("look.compared", "warn", "^embers: the mockup moves 2.4 times as fast$", report=fx.report(reference=True, compared=numbers))
        self.assertNotIn("look.compared", rows())
        for part, words in ((None, "nothing measured is far from the reference"), ([0, 2, 7], "nothing measured is far from the reference, of which only seconds 0 to 2 of 7 were looked at")):
            clean = {"areas": {"whole picture": []}, **({"part": part} if part else {})}
            self.assertEqual(rows(report=fx.report(reference=True, compared=clean))["look.compared"]["measured"], words)

    def test_a_mockup_with_nothing_to_bring_over(self):
        pieces = [{"name": "haze", "fate": "target_only", "stand_in": "a flipbook", "lost": [], "blocked": [], "moves": False}]
        facts = {"bytes": 0, "parts": [], "size": [0, 0, 0], "center": [0, 0, 0]}
        found = {row["check"]: row for row in mockup.judge(fx.report(pieces=pieces), facts)}
        self.assertFalse(found["mockup.carries"]["ok"])
        light = {"name": "glow", "fate": "rebuilt", "as": "PointLight", "set": {}, "lost": [], "blocked": [], "moves": False}
        found = {row["check"]: row for row in mockup.judge(fx.report(pieces=[*pieces, light]), facts)}["mockup.carries"]
        self.assertEqual((found["ok"], found["measured"]), (True, "1 of 2 pieces cross into Roblox"), "what Roblox makes itself crosses over too")

    def test_set_dressing_is_nothing_to_bring_over(self):
        haze = {"name": "haze", "fate": "target_only", "stand_in": "a flipbook", "lost": [], "blocked": [], "moves": False}
        floor = {"name": "the floor", "fate": "context", "lost": [], "blocked": [], "moves": False}
        light = {"name": "glow", "fate": "rebuilt", "as": "PointLight", "set": {}, "lost": [], "blocked": [], "moves": False}
        facts = {"bytes": 0, "parts": [], "size": [0, 0, 0], "center": [0, 0, 0]}
        for pieces, ok, measured in (([haze, floor], False, "0 of 1 piece crosses into Roblox"), ([haze, floor, light], True, "1 of 2 pieces cross into Roblox")):
            found = {row["check"]: row for row in mockup.judge(fx.report(pieces=pieces), facts)}["mockup.carries"]
            self.assertEqual((found["ok"], found["measured"]), (ok, measured))

    def test_flipbook_faults(self):
        cases = [
            ("roblox.flipbook", "fail", "36 frames a second", dict(fps=36)),
            ("roblox.flipbook", "fail", "does not divide", dict(sheet=[1020, 1024])),
            ("roblox.flipbook", "fail", "64 frames.*4 x 4", dict(columns=4, rows=4, frames=64)),
            ("roblox.flipbook", "fail", "as good as empty", dict(filled=0.0)),
            ("roblox.flipbook", "fail", "lasts 25 seconds.*20", dict(mode="OneShot", seconds=25, fps=2.5)),
            ("roblox.flipbook", "fail", "takes 21.3 seconds to come round.*20", dict(fps=3, seconds=64 / 3)),
            ("roblox.flipbook", "fail", "takes 25.2 seconds to come round.*20", dict(mode="PingPong", fps=5, seconds=64 / 5)),
            ("look.flipbook", "warn", "Color.*drawn without", dict(set={"Color": "#ff0000", "ZOffset": 1})),
            ("look.flipbook", "warn", "not numbers", dict(broken=True)),
            ("look.flipbook", "warn", "cut off", dict(cropped=0.3)),
            ("look.flipbook", "warn", "jumps", dict(seam=3.4)),
            ("look.flipbook", "warn", "2048 x 2048", dict(sheet=[2048, 2048])),
        ]
        for check, severity, words, change in cases:
            with self.subTest(change=change):
                self.assert_trips(check, severity, words, report=fx.report(flipbooks=[fx.flipbook(**change)]))
        # A one shot spreads its frames over the particle's life, and the limit on frames a second is not about it.
        for change in ({}, dict(mode="OneShot", seconds=0.8, fps=78.75, seam=0), dict(columns=1, rows=1, frames=1, fps=0.02, seconds=50), dict(set={"ZOffset": 1.5, "LockedToPart": True, "Enabled": False})):
            clean = rows(report=fx.report(flipbooks=[fx.flipbook(**change)]))
            self.assertTrue(clean["roblox.flipbook"]["ok"] and clean["look.flipbook"]["ok"], clean["roblox.flipbook"]["findings"])

    def test_particle_numbers_past_what_an_emitter_does(self):
        def emitter(**values):
            piece = {"name": "embers", "fate": "rebuilt", "as": "ParticleEmitter", "set": values, "lost": [], "blocked": [], "moves": False}
            return fx.report(pieces=fx.report()["pieces"] + [piece])
        self.assert_trips("roblox.rebuilt", "fail", "embers.*Rate 500", report=emitter(Rate=500))
        self.assert_trips("roblox.rebuilt", "fail", "embers.*Lifetime 25", report=emitter(Lifetime=[2, 25]))
        self.assert_trips("roblox.phones", "warn", "embers.*Rate 180", report=emitter(Rate=180))
        self.assertTrue(rows(report=emitter(Rate=40, Lifetime=[1, 2]))["roblox.rebuilt"]["ok"])
        self.assert_trips("roblox.rebuilt", "fail", "flame.*Rate 500", report=fx.report(flipbooks=[fx.flipbook(set={"Rate": 500})]))

    def named(self, texture, key="Texture", fate="rebuilt"):
        """A report in which a piece, a part or a flipbook asks for a picture. The mockup has sprites/ember.png, and the render made textures/embers_texture.png and flipbooks/flame.png."""
        values, plain = {key: texture}, {"lost": [], "blocked": [], "moves": False}
        piece = {"name": "embers", "fate": fate, "set": values, **({"as": "ParticleEmitter"} if fate == "rebuilt" else {"parts": [{"name": "embers", "properties": values, "maps": {}}]}), **plain}
        return fx.report(pieces=fx.report()["pieces"] + ([piece] if fate != "flipbook" else []), sources={"scene.js": "a", "sprites/ember.png": "b", "sprites/ember.webp": "c"},
                         flipbooks=[fx.flipbook(**({"name": "embers", "set": values} if fate == "flipbook" else {}))])

    PICTURES = {"sprites/ember.png": [64, 64], "textures/embers_texture.png": [128, 128]}

    def test_a_picture_that_is_named_and_is_not_there(self):
        for fate in ("rebuilt", "imports", "flipbook"):
            for texture, words in (("sprites/embr.png", "embers: its Texture is sprites/embr.png, and the mockup has no such picture"), ("reference/theirs.png", "reference/theirs.png"), ("ember", "its Texture is ember, and"),
                                   ("https://assets.example/x.png", "https://assets.example/x.png.*uploaded"), ("file:///Users/me/x.png", "uploaded"), ("C:/art/x.png", "uploaded"), ("/home/me/x.png", "no such picture")):
                with self.subTest(fate=fate, texture=texture):
                    self.assert_trips("roblox.rebuilt", "fail", words, report=self.named(texture, fate=fate), pictures=self.PICTURES)
            for texture in ("sprites/ember.png", "textures/embers_texture.png", "flipbooks/flame.png", "rbxassetid://123", "rbxasset://textures/particles/sparkles_main.dds", "http://www.roblox.com/asset/?id=123"):
                self.assertTrue(rows(report=self.named(texture, fate=fate), pictures=self.PICTURES)["roblox.rebuilt"]["ok"], texture)

    def test_a_picture_is_known_by_its_property_or_by_its_ending(self):
        for key in ("TextureContent", "TextureID", "ColorMapContent", "EmissiveMaskContent", "SkyboxUp", "SunTextureId", "Image"):
            self.assert_trips("roblox.rebuilt", "fail", f"its {key} is ember, and", report=self.named("ember", key))
        self.assert_trips("roblox.rebuilt", "fail", "its Sprite is embr.png, and", report=self.named("embr.png", "Sprite"))
        for key, value in (("TextureMode", "Wrap"), ("TextureSpeed", 0), ("Material", "Neon"), ("Shape", "Box")):
            self.assertTrue(rows(report=self.named(value, key))["roblox.rebuilt"]["ok"], key)

    def test_a_picture_that_cannot_be_uploaded(self):
        self.assert_trips("roblox.rebuilt", "fail", "sprites/ember.webp.*png, jpg, tga and bmp", report=self.named("sprites/ember.webp"))
        self.assert_trips("roblox.rebuilt", "fail", "sprites/ember.png.*cannot be read", report=self.named("sprites/ember.png"), pictures={"sprites/ember.png": None})
        self.assert_trips("roblox.texture_limit", "fail", "embers: sprites/ember.png is 5000 x 64 and Roblox stops at 4096", report=self.named("sprites/ember.png"), pictures={"sprites/ember.png": [5000, 64]})
        self.assert_trips("roblox.texture_size", "warn", "embers: sprites/ember.png is 2048 x 64, and Roblox advises 1024", report=self.named("sprites/ember.png"), pictures={"sprites/ember.png": [2048, 64]})

    def test_a_name_that_two_pictures_have(self):
        facts = {"bytes": 0, "parts": [], "size": [0, 0, 0], "center": [0, 0, 0], "pictures": {"textures/x.png": [8, 8]}, "twice": ["textures/x.png"]}
        found = {row["check"]: row for row in mockup.judge(self.named("textures/x.png"), facts)}["roblox.rebuilt"]
        self.assertRegex(" ".join(found["findings"]), "textures/x.png.*the render makes one with that name too: rename yours")

    def test_a_flipbook_that_somebody_else_draws(self):
        self.assert_trips("roblox.lost", "warn", "embers.*FlipbookLayout.*stage.flipbook", report=self.named("Grid4x4", "FlipbookLayout"))

    def test_a_class_this_checker_does_not_know_is_a_question_and_never_a_stop(self):
        def as_class(name):
            piece = {"name": "rays", "fate": "rebuilt", "as": name, "set": {}, "lost": [], "blocked": [], "moves": False}
            return fx.report(pieces=fx.report()["pieces"] + [piece])
        self.assertEqual(self.assert_trips("roblox.class", "warn", "rays.*GodRays", report=as_class("GodRays")), [])
        for name in ("WedgePart", "MeshPart", "RopeConstraint", "Fire", "SurfaceLight"):
            self.assertTrue(rows(report=as_class(name))["roblox.class"]["ok"], name)


class WrittenTwice(unittest.TestCase):
    """What two languages need stands in two files, and has to be the same in both."""

    def read(self, name):
        return (mockup.ASSETS / name).read_text(encoding="utf-8")

    def test_the_classes_that_the_script_for_studio_makes(self):
        for name in ("MADE", "SHARED"):
            listed = re.search(rf"^local {name} = {{(.*?)^}}", self.read("build.luau"), re.DOTALL | re.MULTILINE)[1]
            self.assertEqual(set(re.findall(r"^\t(\w+) = ", listed, re.MULTILINE)), getattr(mockup, name))

    def test_the_properties_that_name_a_picture(self):
        theirs = re.search(r"^const PICTURES = /\^\((.*?)\)\$/ ", self.read("stage/settings.js"), re.MULTILINE)[1]
        self.assertEqual(theirs, mockup.PICTURE_KEY.pattern.replace("(?:", "("))


if __name__ == "__main__":
    unittest.main()
