"""What build.luau makes of a mockup in Studio, and what motion.luau then does with it in the game. lune stands in for Studio, with the types and properties Roblox has: studio.luau says what else is made up."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import fixtures as fx  # first: it puts the skill's scripts on the path

import mockup
import test_render as drawn

STUDIO = Path(__file__).with_name("studio.luau")
READ = {
    "Model": [], "MeshPart": ["Anchored", "Color", "Material", "DoubleSided", "CastShadow", "Transparency"],
    "Part": ["Size", "Transparency", "Anchored", "CanCollide", "CanQuery", "CanTouch", "CastShadow"],
    "SurfaceAppearance": ["ColorMapContent", "NormalMapContent", "EmissiveMaskContent", "AlphaMode", "EmissiveStrength", "EmissiveTint"],
    "ParticleEmitter": ["Texture", "Color", "Size", "Transparency", "Lifetime", "Rate", "Speed", "SpreadAngle", "Acceleration", "FlipbookLayout", "Orientation", "LightEmission", "Enabled", "LockedToPart"],
    "Beam": ["Texture", "Attachment0", "Attachment1", "Width0", "Color", "Transparency", "TextureSpeed", "FaceCamera", "Enabled"],
    "Decal": ["Texture", "Face", "Color3", "Transparency", "EmissiveMaskContent", "EmissiveStrength", "EmissiveTint"],
    "Smoke": ["Opacity", "Enabled"], "PointLight": ["Brightness", "Range", "Color", "Shadows"], "SpotLight": ["Brightness", "Range", "Color", "Angle", "Face"], "SurfaceLight": ["Brightness", "Range", "Color", "Angle", "Face"],
    "Atmosphere": ["Density", "Color"], "BloomEffect": ["Intensity", "Size"], "Lighting": ["Ambient", "OutdoorAmbient", "EnvironmentSpecularScale"],
}


def find_lune():
    """The path of a lune that runs. A rokit shim is one only where a manifest asks for it."""
    for path in filter(None, (os.environ.get("LUNE"), shutil.which("lune"))):
        if subprocess.run([path, "--version"], capture_output=True).returncode == 0:
            return path
    if os.environ.get("LUNE"):
        raise SystemExit(f"LUNE is {os.environ['LUNE']}, and that does not run")
    return None


LUNE = find_lune()


def turned(point, degrees, by=(0, 0, 0)):
    """Where a point ends up when everything is turned about the Y axis and then moved."""
    a, (x, y, z) = math.radians(degrees), point
    return [x * math.cos(a) + z * math.sin(a) + by[0], y + by[1], -x * math.sin(a) + z * math.cos(a) + by[2]]


def imported(data, degrees=0, by=(0, 0, 0), pivot=None, scale=1, **more):
    """A place with the model in it, the way an importer leaves it: a Model for each part, inside one for the file."""
    def part(each):
        size = each["size"] if degrees % 180 == 0 else [each["size"][2], each["size"][1], each["size"][0]]
        return {"class": "Model", "name": each["name"], "children": [{"class": "MeshPart", "name": f"{each['name']}_Node", "set": {"Size": [v * scale for v in size]},
                                                                      "at": turned([v * scale for v in each["center"]], degrees, by), **more.get(each["name"], {})}]}
    return [{"class": "Model", "name": "model", "at": pivot or [*by, 0], "children": [part(each) for each in data["import"]["parts"]]}]


class Result:
    def __init__(self, found):
        self.output, self.recordings, self.made = found["output"] or [], found.get("recordings") or [], found["made"]  # an empty list is {} in Luau
        self.played = [Result(each) for each in found.get("played") or []]

    @property
    def said(self):
        return "\n".join(self.output)

    def all(self, kind, name=None):
        return [each for each in self.made if each["class"] == kind and name in (None, each["name"])]


@unittest.skipUnless(LUNE or os.environ.get("CI"), "lune is not installed")
class Studio(unittest.TestCase):
    def studio(self, data, place=None, runs=None, ids=None, change=lambda text: text, script=None, play=None, motion=None, **case):
        """`play` is a list of moments at which motion.luau is asked to show it."""
        text = change(script or mockup.build_script(data, ids or {}))
        if play is not None:
            case["play"] = {"model": "Workspace/model" if data["import"] else f"Workspace/{data['title']}", "at": play}
        place = imported(data) if place is None and data["import"] else place or []
        runs = [{"select": ["Workspace/model"] if data["import"] else []}] if runs is None else runs
        with tempfile.TemporaryDirectory() as folder:
            file, told, moves = Path(folder) / "build.luau", Path(folder) / "case.json", Path(folder) / "motion.luau"
            file.write_text(text, encoding="utf-8")
            moves.write_text(motion or mockup.motion_script(data) or "" if play is not None else "", encoding="utf-8")
            told.write_text(json.dumps({"place": place, "runs": runs, "read": READ, **case}), encoding="utf-8")
            done = subprocess.run([LUNE, "run", str(STUDIO), str(file), str(told), str(moves)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr or done.stdout)
        return Result(json.loads(done.stdout.strip().splitlines()[-1]))

    def one(self, result, kind, name=None):
        found = result.all(kind, name)
        self.assertEqual(len(found), 1, f"{kind} {name or ''}: {[each['path'] for each in found]}\n{result.said}")
        return found[0]

    def assert_near(self, found, expected, words=None):
        self.assertEqual(len(found), len(expected), words)
        for a, b in zip(found, expected):
            self.assertAlmostEqual(a, b, 3, f"{words or ''} {found} is not {expected}")


class Parts(Studio):
    def test_every_part_gets_what_the_file_could_not_hold(self):
        result = self.studio(fx.handoff())
        post, lamp = self.one(result, "MeshPart", "post_Node"), self.one(result, "MeshPart", "lamp_Node")
        self.assertEqual(post["set"], {"Anchored": True, "Color": "#b45a14", "Material": "Metal", "DoubleSided": True, "CastShadow": True, "Transparency": 0})
        self.assertTrue(lamp["set"]["Anchored"])
        skin = self.one(result, "SurfaceAppearance")
        self.assertEqual(skin["parent"], "lamp_Node", "one with nothing to say is not made")
        self.assertEqual((skin["set"]["EmissiveStrength"], skin["set"]["EmissiveTint"], skin["set"]["AlphaMode"]), (2.25, "#5affe6", "Transparency"))
        self.assertIn("Ember lantern: 2 parts set up, 2 effects and lights made.", result.output[0])

    def test_a_map_that_came_in_stays_and_only_the_missing_ones_are_asked_for(self):
        data = fx.handoff(flipbooks=[])
        place = imported(data, lamp={"texture": "rbxassetid://55"})
        first = self.studio(data, place)
        self.assertEqual(self.one(first, "SurfaceAppearance")["set"]["ColorMapContent"], "rbxassetid://55")
        self.assertRegex(first.said, r"without an asset ID.*: textures/lamp_emissive\.png$")
        second = self.one(self.studio(data, place, ids={"textures/lamp_emissive.png": 77, "textures/lamp_color.png": 78}), "SurfaceAppearance")["set"]
        self.assertEqual((second["ColorMapContent"], second["EmissiveMaskContent"]), ("rbxassetid://78", "rbxassetid://77"), "an ID that somebody filled in wins")
        skinned = imported(data, lamp={"children": [{"class": "SurfaceAppearance"}]})
        self.assertRegex(self.studio(data, skinned).said, r"textures/lamp_color\.png, textures/lamp_emissive\.png")

    def test_the_names_an_importer_may_give(self):
        data = fx.handoff()
        plain = [{"class": "Model", "name": "model", "children": [{"class": "MeshPart", "name": each["name"], "set": {"Size": each["size"]}, "at": each["center"]} for each in data["import"]["parts"]]}]
        around = [{"class": "Model", "name": "model", "children": [{"class": "Model", "name": f"{each['name']}_Node", "children": [
            {"class": "MeshPart", "name": each["name"], "set": {"Size": each["size"]}, "at": each["center"]}]} for each in data["import"]["parts"]]}]
        marked = [{**plain[0], "children": [{**each, "name": f"{each['name']}_Node"} for each in plain[0]["children"]]}]
        for place in (plain, around, marked, [{"class": "Model", "name": "model", "children": [{"class": "Folder", "name": "house", "children": plain}]}]):
            result = self.studio(data, place)
            self.assertIn("2 parts set up", result.said)
            self.assertEqual(len(result.output), 2, result.said)
        single = {**data, "import": {**data["import"], "parts": data["import"]["parts"][:1]}}
        renamed = [{"class": "Model", "name": "model", "children": [{"class": "MeshPart", "name": "Mesh_0", "set": {"Size": [1, 6, 1]}, "at": [-1, 3, 0]}]}]
        self.assertIn("1 parts set up", self.studio(single, renamed).said, "the only part there is needs no name")
        self.assertIn("lamp is not in the model you selected", self.studio(data, renamed[:0] + [{**plain[0], "children": plain[0]["children"][:1]}]).said)

    def test_a_model_of_another_size_or_with_a_part_that_moved(self):
        data = fx.handoff()
        self.assertIn("post is 0.0254 times as large as in the mockup: import it again with Scale Unit set to Studs", self.studio(data, imported(data, scale=0.0254)).said)
        place = imported(data)
        place[0]["children"][1]["children"][0]["at"] = [2, 7, 0.5]
        self.assertIn("post and lamp are up to 1.0 studs from where the mockup has them: were they moved or resized?", self.studio(data, place).said, "with two nobody can tell which one it was")

    def test_what_is_selected_has_to_be_the_model(self):
        data = fx.handoff()
        for select, words in (([], "Select the imported model first"), (["Workspace/other"], "none of the mockup's parts")):
            result = self.studio(data, [*imported(data), {"class": "Model", "name": "other"}], [{"select": select}])
            self.assertRegex(result.said, words)
            self.assertEqual((result.all("PointLight"), result.recordings), ([], ["Set up Ember lantern", "Cancel"]))
        inside = self.studio(data, runs=[{"select": ["Workspace/model/lamp/lamp_Node"]}])
        self.assertIn("lamp_Node", str(inside.made))


class Places(Studio):
    def test_everything_stands_where_the_mockup_has_it(self):
        """However the model was moved or turned, by a person or by the import, and wherever its pivot is."""
        data = fx.handoff(rebuild=[*fx.handoff()["rebuild"], fx.rebuilt("sparks", "ParticleEmitter", [1, 0.5, -2], size=[2, 0, 1])])
        for degrees, by, pivot, words in ((0, (0, 0, 0), None, ""), (0, (40, 2, -7), None, ""), (90, (40, 2, -7), [40, 2, -7, 90], ""), (30, (0, 1, 0), [0, 1, 0, 30], ""), (180, (0, 0, 0), None, "turned the model by 180 degrees"),
                                          (90, (5, 0, 5), None, "turned the model by 90 degrees"), (0, (40, 2, -7), [41, 6, -7, 0], ""), (180, (40, 2, -7), [41, 6, -7, 0], "turned the model by 180 degrees")):
            with self.subTest(degrees=degrees, by=by, pivot=pivot):
                result = self.studio(data, imported(data, degrees, by, pivot))
                self.assert_near(self.one(result, "Attachment", "lamplight")["at"], turned([2, 5, 0.5], degrees, by))
                self.assert_near(self.one(result, "Attachment", "flame")["at"], turned([2, 5, 0.5], degrees, by))
                area = self.one(result, "Part", "sparks")
                self.assert_near(area["at"], turned([1, 0.5, -2], degrees, by))
                self.assert_near(area["right"], turned([1, 0, 0], degrees))
                self.assertEqual("turned the model" in result.said, bool(words), result.said)
                self.assertIn(words, result.said)
                self.assertNotIn("studs from", result.said)

    def test_a_part_that_somebody_moved_does_not_take_the_rest_along(self):
        """Loose coins go wherever they suit the room. The lights stay with the chest, and the Output says which part it was."""
        data = fx.handoff()
        coins = [{**data["import"]["parts"][0], "name": f"coins_{i}", "size": [0.4, 0.2, 0.3], "center": [i, 0.1, 2]} for i in range(5)]
        data["import"]["parts"] += coins
        for degrees in (0, 90):
            for moved, words in ((1, "coins_4 is 20.0 studs from where the mockup has it: was it moved or resized?"), (3, "coins_2, coins_3 and coins_4 are up to 20.0 studs from where the mockup has them: were they moved or resized?")):
                with self.subTest(degrees=degrees, moved=moved):
                    place = imported(data, degrees, (40, 2, -7))
                    for part in place[0]["children"][-moved:]:
                        part["children"][0]["at"][0] += 20
                    result = self.studio(data, place)
                    self.assert_near(self.one(result, "Attachment", "lamplight")["at"], turned([2, 5, 0.5], degrees, (40, 2, -7)))
                    self.assertIn(words, result.said)
        for part in place[0]["children"][:-1]:
            part["children"][0]["at"][1] += 0.5 * place[0]["children"].index(part)
        self.assertRegex(self.studio(data, place).said, r"\w+, \w+, \w+ and \d more are up to", "not a list of everything there is")

    def test_a_part_taken_to_the_other_side_does_not_turn_the_rest_round(self):
        """Standing far out, it is where it would be if the import had turned the model by half. The others say it did not."""
        data = fx.handoff()
        data["import"]["parts"].append({**data["import"]["parts"][0], "name": "sign", "center": [10, 3, 0]})
        place = imported(data)
        place[0]["children"][-1]["children"][0]["at"][0] = -10
        result = self.studio(data, place)
        self.assert_near(self.one(result, "Attachment", "lamplight")["at"], [2, 5, 0.5])
        self.assertIn("sign is 20.0 studs from where the mockup has it", result.said)

    def test_a_single_part_tells_the_turn_by_where_the_pivot_is(self):
        data = fx.handoff(flipbooks=[], rebuild=[fx.rebuilt("glow", "PointLight", [0, 1, 3])])
        data["import"]["parts"] = data["import"]["parts"][1:]
        self.assert_near(self.one(self.studio(data, imported(data, 180, (9, 0, 9))), "Attachment", "glow")["at"], [9, 1, 6])
        # In the middle nothing tells it, and then a person has the last word.
        data["import"]["parts"][0]["center"] = [0, 5, 0]
        self.assert_near(self.one(self.studio(data), "Attachment", "glow")["at"], [0, 1, 3])
        self.assert_near(self.one(self.studio(data, change=lambda text: text.replace("local TURN: number? = nil", "local TURN: number? = 180")), "Attachment", "glow")["at"], [0, 1, -3])

    def test_parts_above_one_another_tell_the_turn_by_how_they_lie(self):
        """A torch, a lantern on its post: every part is in the middle, so where they are says nothing."""
        data = fx.handoff(flipbooks=[], rebuild=[fx.rebuilt("glow", "PointLight", [0, 1, 3])])
        for part, size, y in zip(data["import"]["parts"], ([1, 6, 1], [2, 1, 1.9]), (3, 6.5)):
            part.update(size=size, center=[0, y, 0])
        for degrees, spun in ((0, True), (90, False), (90, True), (180, True), (270, True)):
            with self.subTest(degrees=degrees, spun=spun):  # by the parts themselves, or by the corners in them
                place = imported(data, 0 if spun else degrees)
                for part in place[0]["children"] if spun else []:
                    part["children"][0]["at"].append(degrees)
                self.assert_near(self.one(self.studio(data, place), "Attachment", "glow")["at"], turned([0, 1, 3], degrees))

    def test_what_a_person_says_about_the_turn_is_final(self):
        data = fx.handoff(flipbooks=[], rebuild=[fx.rebuilt("glow", "PointLight", [0, 1, 3])])
        for degrees in (0, 180):
            result = self.studio(data, imported(data, 90), change=lambda text: text.replace("local TURN: number? = nil", f"local TURN: number? = {degrees}"))
            self.assertNotIn("turned the model", result.said)
            self.assert_near(self.one(result, "Part", "Ember lantern origin")["right"], turned([1, 0, 0], degrees))

    def test_an_area_is_an_invisible_part_and_a_point_an_attachment(self):
        data = fx.handoff(**{"import": None}, flipbooks=[], rebuild=[fx.rebuilt("snow", "ParticleEmitter", [0, 9, 0], size=[12, 0, 8]), fx.rebuilt("spark", "ParticleEmitter", [1, 2, 3], size=[0, 0, 0])])
        result = self.studio(data)
        area = self.one(result, "Part", "snow")
        self.assert_near(area["set"].pop("Size"), [12, 0.05, 8])
        self.assertEqual(area["set"], {"Transparency": 1, "Anchored": True, "CanCollide": False, "CanQuery": False, "CanTouch": False, "CastShadow": False})
        self.assertEqual(sorted(each["parent"] for each in result.all("ParticleEmitter")), ["snow", "spark"])
        self.assertEqual(self.one(result, "Attachment", "spark")["parent"], "Ember lantern origin")

    SIGN = {"size": [2, 1, 0], "set": {"Texture": "textures/sign.png", "EmissiveMaskContent": "textures/sign_glow.png", "EmissiveStrength": 4, "EmissiveTint": "#00aaff"}}

    def test_a_decal_lies_where_the_sheet_was_and_glows(self):
        """A plane in Three.js faces +Z, and that is the back of a part. Seen in Studio 0.751: the picture is upright there, and not mirrored."""
        data = fx.handoff(rebuild=[fx.rebuilt("sign", "Decal", [-4, 1, 0], orientation=[-40, 30, 20], color=[200, 100, 50], **self.SIGN)])
        result = self.studio(data, ids={"textures/sign.png": 11, "textures/sign_glow.png": 12})
        sheet, sign = self.one(result, "Part", "sign"), self.one(result, "Decal", "sign")
        self.assertEqual((sign["parent"], sheet["set"]["Transparency"], sheet["set"]["CanQuery"]), ("sign", 1, False))
        self.assert_near(sheet["set"]["Size"], [2, 1, 0.05])
        self.assert_near(sheet["at"], [-4, 1, 0])
        self.assert_near([-v for v in sheet["ahead"]], [0.383, 0.643, 0.663], "the way Studio turns a part with this Orientation")
        self.assertEqual({key: sign["set"][key] for key in ("Face", "Texture", "EmissiveMaskContent", "EmissiveStrength", "EmissiveTint", "Color3")},
                         {"Face": "Back", "Texture": "rbxassetid://11", "EmissiveMaskContent": "rbxassetid://12", "EmissiveStrength": 4, "EmissiveTint": "#00aaff", "Color3": "#c86432"})

    def test_a_decal_that_is_no_upright_sheet_is_left_to_them(self):
        for size in (None, [2, 0, 2], [2, 2, 2]):
            data = fx.handoff(rebuild=[fx.rebuilt("halo", "Decal", [0, 1, 0], **({"size": size} if size else {}))])
            result = self.studio(data)
            self.assertIn("halo is a Decal that is not a flat sheet facing its own Z: make it by hand.", result.said, size)
            self.assertEqual(result.all("Decal"), [])
            self.assertFalse(mockup.plays_itself(data["rebuild"][0]))

    def test_a_light_points_where_it_did(self):
        lights = [fx.rebuilt("lamp", "SpotLight", [0, 8, 0], look_at=[0, 0, 0]), fx.rebuilt("beamer", "SpotLight", [0, 2, 0], look_at=[4, 2, 3]),
                  fx.rebuilt("panel", "SurfaceLight", [0, 4, 0], turn=[-0.5, 0.5, 0.5, 0.5], three={"type": "RectAreaLight", "width": 3, "height": 2}),
                  fx.rebuilt("slit", "SurfaceLight", [0, 4, 0]), fx.rebuilt("bulb", "PointLight", [0, 4, 0], look_at=[0, 0, 0])]
        result = self.studio(fx.handoff(**{"import": None}, flipbooks=[], rebuild=lights))
        self.assertIn("5 effects and lights made", result.said)
        self.assertEqual(self.one(result, "Part", "slit")["set"]["Size"], self.one(result, "Part", "Ember lantern origin")["set"]["Size"], "a surface to shine from, as small as they come")
        for name, kind, ahead in (("lamp", "Attachment", [0, -1, 0]), ("beamer", "Attachment", [0.8, 0, 0.6]), ("panel", "Part", [0, -1, 0])):
            self.assert_near(self.one(result, kind, name)["ahead"], ahead, name)
        self.assert_near(self.one(result, "Part", "panel")["right"], [0, 0, -1], "its long side runs the way it did")
        self.assertEqual({each["set"]["Face"] for kind in ("SpotLight", "SurfaceLight") for each in result.all(kind)}, {"Front"})
        self.assert_near(self.one(result, "Part", "panel")["set"]["Size"], [3, 2, 0.05])

    def test_a_beam_runs_from_end_to_end_with_its_width_across(self):
        beams = [fx.rebuilt("ray", "Beam", **{"from": [0, 8, 0], "to": [4, 5, 0], "across": [0, 1, 1]}, set={"Width0": 2}), fx.rebuilt("shaft", "Beam", **{"from": [1, 0, 0], "to": [1, 9, 0]}),
                 fx.rebuilt("ribbon", "Beam", **{"from": [0, 1, 0], "to": [5, 1, 0]}), fx.rebuilt("lost", "Beam", [0, 1, 0]), fx.rebuilt("swarm", "ParticleEmitter")]
        result = self.studio(fx.handoff(**{"import": None}, flipbooks=[], rebuild=beams))
        for name, start, end, along, width in (("ray", [0, 8, 0], [4, 5, 0], [0.8, -0.6, 0], [0.3748, 0.4998, 0.7809]), ("shaft", [1, 0, 0], [1, 9, 0], [0, 1, 0], [0, 0, 1]), ("ribbon", [0, 1, 0], [5, 1, 0], [1, 0, 0], [0, 1, 0])):
            beam = self.one(result, "Beam", name)["set"]
            self.assertEqual([beam[key].rsplit(".", 1)[-1] for key in ("Attachment0", "Attachment1")], [f"{name} from", f"{name} to"])
            for which, place in (("from", start), ("to", end)):
                stands = self.one(result, "Attachment", f"{name} {which}")
                self.assert_near(stands["at"], place, name)
                self.assert_near(stands["right"], along, name)
                self.assert_near(stands["up"], width, name)
        self.assertEqual((self.one(result, "Beam", "ray")["set"]["Width0"], self.one(result, "Beam", "ray")["set"]["TextureSpeed"]), (2, 0), "a beam slides its picture along unless it is told not to")
        self.assertEqual({name: self.one(result, "Beam", name)["set"]["FaceCamera"] for name in ("ray", "shaft")}, {"ray": False, "shaft": True}, "one that never says which way its width runs faces the camera")
        self.assertEqual(result.all("Beam", "lost"), [])
        self.assertRegex(result.said, "lost is a Beam that does not say where it runs from and to")
        self.assertIn("swarm does not say where it is, so it stands at the mockup's 0, 0, 0.", result.said)
        self.assertIn("4 effects and lights made", result.output[0], "and the one that is lost does not count")


class Values(Studio):
    def emitter(self, **values):
        result = self.studio(fx.handoff(**{"import": None}, flipbooks=[], rebuild=[fx.rebuilt("sparks", "ParticleEmitter", [0, 0, 0], set=values)]))
        return self.one(result, "ParticleEmitter")["set"], result

    def test_each_value_arrives_as_the_type_its_property_takes(self):
        found, result = self.emitter(Color=[[0, "#ffaa33"], [1, "#331100"]], Size=[[0, 0.1], [0.2, 0.9, 0.05], [1, 0]], Transparency=0.5, Lifetime=[1, 2], Speed=3, SpreadAngle=[20, 40], Acceleration=[0, -9, 1],
                                     Rate=40, Orientation="VelocityParallel", LightEmission=1, Enabled=False, Texture="rbxassetid://9")
        self.assertEqual(len(result.output), 1, result.said)
        self.assertEqual((found["Color"], found["Lifetime"], found["Speed"], found["SpreadAngle"], found["Acceleration"], found["Rate"], found["Orientation"], found["LightEmission"], found["Enabled"], found["Texture"]),
                         ([[0, "#ffaa33"], [1, "#331100"]], [1, 2], [3, 3], [20, 40], [0, -9, 1], 40, "VelocityParallel", 1, False, "rbxassetid://9"))
        for keys, wanted in ((found["Size"], [[0, 0.1, 0], [0.2, 0.9, 0.05], [1, 0, 0]]), (found["Transparency"], [[0, 0.5, 0], [1, 0.5, 0]])):
            for key, want in zip(keys, wanted):
                self.assert_near(key, want)
        found, _ = self.emitter(Color="#ff0000", Size=[1, 3])
        self.assertEqual((found["Color"], [key[:2] for key in found["Size"]]), ([[0, "#ff0000"], [1, "#ff0000"]], [[0, 1], [1, 3]]))

    def test_what_drives_particles_turns_with_the_model(self):
        """Roblox has it along the axes of the world, and everything else here along those of the mockup."""
        data = fx.handoff(flipbooks=[], rebuild=[fx.rebuilt("smoke", "ParticleEmitter", [0, 1, 0], set={"Acceleration": [3, 2, 0]})])
        self.assert_near(self.one(self.studio(data, imported(data, 90)), "ParticleEmitter")["set"]["Acceleration"], turned([3, 2, 0], 90))

    def test_a_property_it_does_not_take_is_said_and_the_rest_is_still_set(self):
        found, result = self.emitter(Glow=3, Orientation="Sideways", Rate=12, **{"end": 1})
        self.assertEqual(found["Rate"], 12)
        for words in ("sparks: Glow could not be set", "sparks: Orientation could not be set", "sparks: end could not be set"):
            self.assertIn(words, result.said)

    def test_what_three_had_fills_in_what_nobody_set(self):
        three = {"type": "SpotLight", "intensity": 40, "distance": 18, "angle": math.pi / 6}
        lights = [fx.rebuilt("lamp", "SpotLight", [0, 8, 0], look_at=[0, 0, 0], color=[255, 200, 120], three=three), fx.rebuilt("own", "SpotLight", [0, 8, 0], look_at=[0, 0, 0], color=[255, 200, 120], three=three, set={"Range": 9, "Angle": 50, "Color": "#ffffff"}),
                  fx.rebuilt("wide", "SpotLight", [0, 8, 0], look_at=[0, 0, 0], three={**three, "distance": 0, "angle": 1.8})]
        result = self.studio(fx.handoff(**{"import": None}, flipbooks=[], rebuild=lights))
        lamp, own, wide = (self.one(result, "SpotLight", name)["set"] for name in ("lamp", "own", "wide"))
        self.assertEqual((lamp["Color"], lamp["Range"], round(lamp["Angle"], 2)), ("#ffc878", 18, 60))
        self.assertEqual((own["Color"], own["Range"], own["Angle"]), ("#ffffff", 9, 50))
        self.assertEqual((wide["Angle"], wide["Range"]), (180, 16), "a light with no end keeps the range Studio gives it")

    def test_the_id_of_a_picture_in_any_of_the_ways_it_is_copied(self):
        data = fx.handoff(**{"import": None}, rebuild=[])
        for given, wanted in (("123456789012345", "rbxassetid://123456789012345"), ('"rbxassetid://77"', "rbxassetid://77"), ('"77"', "rbxassetid://77")):
            result = self.studio(data, change=lambda text: re.sub(r'(\["flipbooks/flame\.png"\] = )0', lambda found: found[1] + given, text))
            self.assertEqual(self.one(result, "ParticleEmitter")["set"]["Texture"], wanted)
            self.assertNotIn("asset ID", result.said)

    def test_a_name_is_only_ever_text(self):
        """A title is somebody's words, and this script runs with every right Studio has."""
        for title in ('Lamp"] = 1 } error("ran") --', "灯笼 \\ `{1}`", "two\nlines --[[DATA]] ]]", "--[[PICTURES]] {}"):
            data = fx.handoff(title=title, flipbooks=[], rebuild=[fx.rebuilt(title, "PointLight", [0, 1, 0], note=title)])
            result = self.studio(data)
            self.assertEqual(self.one(result, "PointLight")["name"], title)
            self.assertIn("2 parts set up, 1 effects", result.said)


class Whole(Studio):
    def test_what_the_whole_place_shares_waits_for_a_yes(self):
        shared = [fx.rebuilt("mist", "Atmosphere", set={"Density": 0.4, "Color": "#aabbcc"}), fx.rebuilt("sky", "Lighting", set={"Ambient": "#203040", "EnvironmentSpecularScale": 1})]
        data, place = fx.handoff(rebuild=shared), None
        before = self.studio(data, place)
        self.assertEqual((before.all("Atmosphere"), self.one(before, "Lighting")["set"]["Ambient"] == "#203040"), ([], False))
        self.assertIn("left alone: Atmosphere, Lighting. Set WHOLE_PLACE to true", before.said)
        after = self.studio(data, place, change=lambda text: text.replace("local WHOLE_PLACE = false", "local WHOLE_PLACE = true"), runs=[{"select": ["Workspace/model"]}] * 2)
        mist, lighting = self.one(after, "Atmosphere")["set"], self.one(after, "Lighting")["set"]
        self.assertAlmostEqual(mist["Density"], 0.4, 3)
        self.assertEqual((mist["Color"], lighting["Ambient"], lighting["EnvironmentSpecularScale"]), ("#aabbcc", "#203040", 1))
        self.assertRegex(after.said, r"Lighting has a new Atmosphere\.")
        self.assertEqual(len(re.findall(r"Lighting\.Ambient was ", after.said)), 1, "the second time it is the mockup's own already, and nobody wants that back")
        self.assertNotIn("Atmosphere.Density was", after.said)
        there = self.studio(data, [*imported(data)], change=lambda text: text.replace("local WHOLE_PLACE = false", "local WHOLE_PLACE = true"),
                            runs=[{"select": ["Workspace/model"]}, {"select": ["Workspace/model"], "replace": {"Density = 0.4": "Density = 0.7"}}])
        self.assertRegex(there.said, r"Atmosphere\.Density was 0\.4")

    def test_a_class_it_does_not_make_is_named(self):
        result = self.studio(fx.handoff(rebuild=[fx.rebuilt("swoosh", "Trail"), fx.rebuilt("mark", "Highlight")]))
        for words in ("swoosh is a Trail, which this does not make", "mark is a Highlight, which this does not make"):
            self.assertIn(words, result.said)

    def test_a_second_run_takes_the_place_of_the_first(self):
        data = fx.handoff()
        for select in ("Workspace/model", "Workspace/model/Ember lantern", "Workspace/model/lamp/lamp_Node"):
            result = self.studio(data, runs=[{"select": ["Workspace/model"]}, {"select": [select], "replace": {"Brightness = 3": "Brightness = 5"}}])
            self.assertEqual(self.one(result, "PointLight")["set"]["Brightness"], 5, select)
            self.assertEqual(self.one(result, "Model", "Ember lantern")["parent"], "model")
        self.assertEqual(result.recordings, ["Set up Ember lantern", "Commit"] * 2)

    def test_without_a_model_it_stands_where_it_was_put(self):
        data = fx.handoff(**{"import": None}, flipbooks=[])
        spot = [{"class": "Part", "name": "altar", "at": [30, 4, 0, 90]}]
        self.assert_near(self.one(self.studio(data, spot, [{"select": ["Workspace/altar"]}]), "Attachment", "lamplight")["at"], [30.5, 9, -2])
        self.assert_near(self.one(self.studio(data, spot), "Attachment", "lamplight")["at"], [2, 5, 0.5])
        origin = "Workspace/Ember lantern/Ember lantern origin"
        for select in ([], ["Workspace/Ember lantern"], [origin]):
            moved = self.studio(data, spot, [{"select": ["Workspace/altar"]}, {"select": select, "move": {origin: [100, 0, 0]}}])
            self.assert_near(self.one(moved, "Attachment", "lamplight")["at"], [102, 5, 0.5], f"a kit that was moved stays there: {select}")

    def test_it_asks_which_of_two_copies_to_replace(self):
        data = fx.handoff(**{"import": None}, flipbooks=[])
        kit = {"class": "Model", "name": "Ember lantern"}
        result = self.studio(data, [kit, kit], change=lambda text: text.replace(':GetAttribute("Mockup")', ".Name"))
        self.assertIn("There are 2 copies of this already. Select the one to replace.", result.said)
        self.assertEqual(result.all("PointLight"), [])

    def test_it_only_runs_while_the_game_is_stopped(self):
        result = self.studio(fx.handoff(), edit=False)
        self.assertEqual((result.said, result.all("PointLight"), result.recordings), ("WARNING Stop the game first: what is made while it runs is gone when it stops.", [], []))

    def test_it_works_when_another_recording_is_open(self):
        result = self.studio(fx.handoff(), busy=True)
        self.assertIn("2 effects and lights made", result.said)
        self.assertEqual(result.recordings, ["Set up Ember lantern"])

    def test_it_works_when_the_command_bar_joins_its_lines(self):
        data = fx.handoff(rebuild=[*fx.handoff()["rebuild"], fx.rebuilt("ray", "Beam", **{"from": [0, 8, 0], "to": [4, 5, 0]})])
        plain, joined = self.studio(data), self.studio(data, change=lambda text: " ".join(line.strip() for line in text.splitlines()))
        self.assertEqual((joined.output, joined.made), (plain.output, plain.made))


class Motion(Studio):
    """What moves and changes in the mockup does the same in the game."""
    AWAY = {"degrees": 90, "by": (30, 2, -4)}  # how the import turned and where somebody put it

    def play(self, data, at, **more):
        result = self.studio(data, imported(data, **self.AWAY) if data["import"] else None, play=at, **more)
        self.assertEqual(len(result.played), len(at), result.said)
        return result

    def away(self, point):
        return turned(point, self.AWAY["degrees"], self.AWAY["by"])

    def way(self, direction):
        return turned(direction, self.AWAY["degrees"])

    def lantern(self, **lamp):
        data = fx.handoff(flipbooks=[], rebuild=[])
        data["import"]["pieces"][0]["parts"][1].update(lamp)
        return data

    def effects(self, *pieces, flipbooks=()):
        return fx.handoff(flipbooks=list(flipbooks), rebuild=list(pieces))

    def test_a_part_goes_where_the_mockup_has_it_and_starts_over(self):
        half = math.sqrt(0.5)
        rows = [[1, 5, 0.5, 0, 0, 0, 1], [1, 6, 0.5, 0, 0, 0, 1], [2, 6, 0.5, 0, half, 0, half], [1, 5, 1.5, 0, 0, 0, 1]]  # its hinge is a stud to the left of its middle
        result = self.play(self.lantern(motion={"every": 0.5, "frames": rows}), [0, 0.25, 0.5, 1, 1.75, 2.5, 1.7e9])
        for seen, middle in zip(result.played, ([2, 5, 0.5], [2, 5.5, 0.5], [2, 6, 0.5], [2, 6, -0.5], [2, 5, 1], [2, 6, 0.5], [2, 5, 0.5])):
            self.assert_near(self.one(seen, "MeshPart", "lamp_Node")["at"], self.away(middle))
            self.assert_near(self.one(seen, "MeshPart", "post_Node")["at"], self.away([-1, 3, 0]), "what does not move")
        self.assert_near(self.one(result.played[3], "MeshPart", "lamp_Node")["ahead"], [-1, 0, 0], "a quarter turn about its hinge, and an import has its own turn in the mesh")

    def test_a_light_flickers_moves_and_turns(self):
        every = {"every": 0.5}
        result = self.play(self.effects(
            fx.rebuilt("glow", "PointLight", [0, 2, 0], set={"Brightness": 4}, strength={**every, "values": [0, 1, 0.5, 0.5]}, motion={**every, "frames": [[0, 1, 0], [0, 2, 0], [0, 3, 0], [0, 2, 0]]}),
            fx.rebuilt("beacon", "SpotLight", [0, 5, 0], look_at=[0, 5, 10], motion={**every, "frames": [[0, 5, 0, 0, 5, 10], [0, 5, 0, 10, 5, 0], [0, 5, 0, 0, 5, -10], [0, 5, 0, 0, -5, 0]]}),
            fx.rebuilt("window", "SurfaceLight", [1, 2, 3], turn=[0, 1, 0, 0], three={"width": 4, "height": 2}, motion={**every, "frames": [[1, 2, 3, 0, 1, 0, 0], [1, 4, 3, 0, -math.sqrt(0.5), 0, math.sqrt(0.5)], [1, 2, 3, 0, 1, 0, 0], [1, 2, 3, 0, 1, 0, 0]]})),
            [0, 0.5, 0.75, 1.5])
        for seen, high, strength in zip(result.played, (1, 2, 2.5, 2), (0, 4, 3, 2)):
            self.assert_near(self.one(seen, "Attachment", "glow")["at"], self.away([0, high, 0]), "it was off at 0 s, so where it stands in build.luau is where it was later")
            self.assertAlmostEqual(self.one(seen, "PointLight")["set"]["Brightness"], strength, 5)
        self.assert_near(self.one(result.played[0], "Attachment", "beacon")["ahead"], self.way([0, 0, 1]))
        self.assert_near(self.one(result.played[1], "Attachment", "beacon")["ahead"], self.way([1, 0, 0]))
        self.assert_near(self.one(result.played[3], "Attachment", "beacon")["ahead"], self.way([0, -1, 0]), "straight down is a way too")
        panel = self.one(result.played[1], "Part", "window")
        self.assert_near(panel["at"], self.away([1, 4, 3]))
        self.assert_near(panel["ahead"], self.way([1, 0, 0]))
        self.assert_near(panel["right"], self.way([0, 0, 1]))
        self.assert_near(panel["set"]["Size"], [4, 2, 0.05], "as wide and as high as it was")

    def test_an_effect_swells_and_fades(self):
        swells = {"every": 0.5, "values": [1, 0.5, 0, 0.5]}
        result = self.play(self.effects(fx.rebuilt("ray", "Beam", **{"from": [0, 4, 0], "to": [0, 0, 0]}, set={"Transparency": 0.5}, strength=swells),
                                        fx.rebuilt("dust", "ParticleEmitter", [0, 1, 0], set={"Transparency": [[0, 1], [0.5, 0.2, 0.1], [1, 1]]}, strength=swells),
                                        fx.rebuilt("puff", "Smoke", [0, 1, 0], set={"Opacity": 0.6}, strength=swells)), [0, 0.25, 0.5, 1])
        for seen, much in zip(result.played, (1, 0.75, 0.5, 0)):
            self.assertAlmostEqual(self.one(seen, "Smoke")["set"]["Opacity"], 0.6 * much, 5)
            for key in self.one(seen, "Beam")["set"]["Transparency"]:
                self.assertAlmostEqual(key[1], 1 - 0.5 * much, 5)
            (_, first, _), (_, middle, spread), (_, last, _) = self.one(seen, "ParticleEmitter")["set"]["Transparency"]
            self.assert_near([first, middle, spread, last], [1, 1 - 0.8 * much, 0.1 * much, 1])

    def test_a_decal_fades_comes_and_goes(self):
        sign = fx.rebuilt("sign", "Decal", [0, 1, 0], size=[2, 1, 0], set={"Transparency": 0.2}, strength={"every": 1, "values": [1, 0.5]})
        blink = fx.rebuilt("blink", "Decal", [0, 3, 0], size=[2, 1, 0], shown=[[0, 1]])
        result = self.play(self.effects(sign, blink), [0, 1])
        for name, expected in (("sign", [0.2, 0.6]), ("blink", [0, 1])):
            self.assert_near([self.one(each, "Decal", name)["set"]["Transparency"] for each in result.played], expected, name)

    def test_an_effect_that_moves_takes_its_ends_and_its_space_along(self):
        half = math.sqrt(0.5)
        result = self.play(self.effects(
            fx.rebuilt("ray", "Beam", **{"from": [3, 4, 0], "to": [3, 0, 0], "across": [1, 0, 0]}, motion={"every": 1, "frames": [[3, 0, 0, 0, 0, 0, 1], [4, 0, 0, 0, 0, half, half]]}),
            fx.rebuilt("dust", "ParticleEmitter", [0, 1, 0], size=[2, 2, 2], motion={"every": 1, "frames": [[5, 0, 0], [5, 3, 0]]}),
            fx.rebuilt("sparks", "ParticleEmitter", [0, 1, 0], motion={"every": 1, "frames": [[5, 0, 0], [5, 3, 0]]})), [0, 1])
        for seen, ends, high in zip(result.played, (([3, 4, 0], [3, 0, 0]), ([0, 0, 0], [4, 0, 0])), (1, 4)):
            self.assert_near(self.one(seen, "Attachment", "ray from")["at"], self.away(ends[0]))
            self.assert_near(self.one(seen, "Attachment", "ray to")["at"], self.away(ends[1]))
            self.assert_near(self.one(seen, "Part", "dust")["at"], self.away([0, high, 0]))
            self.assert_near(self.one(seen, "Attachment", "sparks")["at"], self.away([0, high, 0]))

    def test_what_comes_and_goes(self):
        flame = fx.handoff()["flipbooks"][0]
        data = self.effects(fx.rebuilt("ray", "Beam", **{"from": [0, 4, 0], "to": [0, 0, 0]}, shown=[[0.5, 1.5]]), fx.rebuilt("sparks", "ParticleEmitter", [0, 1, 0], set={"Enabled": False}, shown=[[0.5, 1.5]]),
                            flipbooks=[{**flame, "shown": [[0, 0.4], [0.5, 1.5]]}])
        data["import"]["pieces"][0]["parts"][1].update(shown=[[0.5, 1.5]], properties={"Transparency": 0.25})
        result = self.play(data, [0.1, 0.45, 0.5, 1, 1.5])
        self.assertEqual([self.one(seen, "MeshPart", "lamp_Node")["set"]["Transparency"] for seen in result.played], [1, 1, 0.25, 0.25, 1])
        self.assertEqual([self.one(seen, "Beam")["set"]["Enabled"] for seen in result.played], [False, False, True, True, False])
        self.assertEqual([self.one(seen, "ParticleEmitter", "flame")["set"]["Enabled"] for seen in result.played], [True, False, True, True, False])
        self.assertEqual([seen.output for seen in result.played], [["flame emits 1"], ["flame is cleared"], ["flame emits 1"], [], ["flame is cleared"]], "it neither lingers nor waits for its rate")
        self.assertEqual({self.one(seen, "ParticleEmitter", "sparks")["set"]["Enabled"] for seen in result.played}, {False}, "this one waits for a script of theirs")

    def test_what_plays_once_plays_at_its_moment(self):
        flame = {**fx.handoff()["flipbooks"][0], "mode": "OneShot"}
        def heard(begins, *at):
            return [bool(seen.output) for seen in self.play(self.effects(flipbooks=[{**flame, "begins": begins}]), list(at)).played]
        self.assertEqual(heard(0.4, 0.1, 0.39, 0.41, 0.6, 1.9, 2.1, 2.5, 2.6), [False, False, True, False, False, False, True, False])
        self.assertEqual(heard(0, 0.01, 0.2, 1.9, 2.01), [True, False, False, True])
        self.assertEqual(heard(1.9, 1.8, 2.1), [False, True], "the picture after it may be in the next round")
        self.assertEqual(heard(0.4, 1.2), [False], "somebody who comes later does not see what is over")

    def test_what_ends_somewhere_else_does_not_glide_back(self):
        """A shard that flew off, or a flash that went out: the last row stays until it starts over."""
        off = [[2, 5 + i, 0.5, 0, 0, 0, 1] for i in range(4)]
        data = self.effects(fx.rebuilt("flash", "PointLight", [0, 2, 0], set={"Brightness": 4}, strength={"every": 0.5, "values": [1, 0.75, 0.5, 0]}),
                            fx.rebuilt("glow", "PointLight", [0, 2, 0], set={"Brightness": 4}, strength={"every": 0.5, "values": [1, 0.75, 0.5, 0.75]}))
        data["import"]["pieces"][0]["parts"][1]["motion"] = {"every": 0.5, "frames": off}
        for seen, high, flash, glow in zip(self.play(data, [1.25, 1.5, 1.75, 1.99, 2]).played, (7.5, 8, 8, 8, 5), (1, 0, 0, 0, 4), (2.5, 3, 3.5, 3.98, 4)):
            self.assertAlmostEqual(self.one(seen, "MeshPart", "lamp_Node")["at"][1] - 2, high, 3)
            self.assertAlmostEqual(self.one(seen, "PointLight", "flash")["set"]["Brightness"], flash, 3)
            self.assertAlmostEqual(self.one(seen, "PointLight", "glow")["set"]["Brightness"], glow, 3, "this one does run on into its beginning")

    def test_what_is_not_there_is_named_and_the_rest_still_moves(self):
        rows = {"every": 1, "frames": [[2, 5, 0.5, 0, 0, 0, 1], [2, 6, 0.5, 0, 0, 0, 1]]}
        data = self.lantern(motion=rows)
        data["import"]["pieces"][0]["parts"][0]["motion"] = {"every": 1, "frames": [[-1, 3, 0, 0, 0, 0, 1], [-1, 2, 0, 0, 0, 0, 1]]}
        place = imported(data, **self.AWAY)
        del place[0]["children"][0]
        result = self.studio(data, place, play=[1])
        self.assert_near(self.one(result.played[0], "MeshPart", "lamp_Node")["at"], self.away([2, 6, 0.5]))
        self.assertIn("WARNING post is not in model, so it stays as it is.", result.output)
        self.assertRegex(self.studio(data, runs=[], play=[1], place=imported(data)).said, "model has nothing in it that build.luau made")

    def test_it_finds_its_own_things(self):
        """Another mockup may stand in the same model, and a light may be called what a beam calls one of its ends."""
        data = self.effects(fx.rebuilt("ray to", "PointLight", [0, 2, 0], motion={"every": 1, "frames": [[0, 6, 0], [0, 3, 0]]}), fx.rebuilt("ray", "Beam", **{"from": [0, 4, 0], "to": [0, 0, 0]}))
        runs = [{"select": ["Workspace/model"]}, {"select": ["Workspace/model"], "replace": {'name = "Ember lantern"': 'name = "Torch"'}}]
        seen = self.play(data, [1], runs=runs).played[0]
        for title, high in (("Ember lantern", 3), ("Torch", 2)):
            light = next(each["path"] for each in seen.all("PointLight") if f".{title}." in each["path"])
            holder = next(each for each in seen.all("Attachment") if f"{each['path']}.ray to" == light)
            self.assert_near(holder["at"], self.away([0, high, 0]), title)

    def test_it_is_only_there_when_it_has_something_to_do(self):
        self.assertIsNone(mockup.motion_script(fx.handoff()))
        self.assertIsNone(mockup.motion_script(self.effects(fx.rebuilt("sun", "Lighting", [0, 9, 0], motion={"every": 1, "frames": [[0, 9, 0]]}), fx.rebuilt("sparks", "ParticleEmitter", [0, 1, 0], set={"Enabled": False}, shown=[[0.5, 1.5]]))),
                          "the whole place has one sun, and nobody knows how many sparks")
        self.assertIsNotNone(mockup.motion_script(self.lantern(shown=[[0, 1]])))

    def test_it_fits_in_a_script_however_much_moves(self):
        rows = [[2, 5 + i / 1000, 0.5, 0, 0, 0, 1] for i in range(901)]
        data = self.lantern(motion={"every": 0.0022, "frames": rows})
        more = [{"name": f"stone_{i}", "color": None, "properties": {}, "motion": {"every": 0.0022, "frames": [[v + 0.1234 for v in row] for row in rows]}} for i in range(30)]
        data["import"]["pieces"].append({"name": "stones", "fate": "imports", "parts": more})
        up_and_down = [[-1, 3 + 100 * (1 - abs(2 * i / 901 - 1)), 0, 0, 0, 0, 1] for i in range(901)]
        data["import"]["pieces"][0]["parts"][0]["motion"] = {"every": 0.0022, "frames": up_and_down}
        self.assertLess(len(mockup.motion_script(data)), 200_000, "Studio takes no more than that")
        for seen, lamp, post in zip(self.play(data, [0, 0.5, 1.9, 2 * 900 / 901]).played, (5, 5.225, 5.856, 5.896), (3, 53, 13, 3.222)):
            self.assertAlmostEqual(self.one(seen, "MeshPart", "lamp_Node")["at"][1] - 2, lamp, 2)
            self.assertAlmostEqual(self.one(seen, "MeshPart", "post_Node")["at"][1] - 2, post, 2, "with rows left out, it still gets back to its beginning just in time")


class Written(unittest.TestCase):
    """What a reader and an editor see of it. This needs no lune."""

    def test_the_effects_pictures_come_first_and_those_with_an_id_keep_it(self):
        text = mockup.build_script(fx.handoff(), {"textures/lamp_color.png": 78})
        block = text[text.index("local PICTURES"):text.index("--[[PICTURES]]")]
        self.assertEqual(re.findall(r'\["(.+?)"\] = (\d+),', block), [("flipbooks/flame.png", "0"), ("textures/lamp_color.png", "78"), ("textures/lamp_emissive.png", "0")])

    def test_it_can_be_read(self):
        text = mockup.build_script(fx.handoff(), {})
        self.assertTrue(all(len(line.replace("\t", "    ")) <= 160 for line in text[text.index("local DATA"):text.index("--[[DATA]]")].splitlines()), "no endless lines")
        self.assertIn('Brightness = 3', text)
        self.assertNotIn("nil", text[text.index("local DATA"):text.index("--[[DATA]]")])
        self.assertEqual([line for line in text.splitlines() if re.match(r"\s*\(", line) or re.search(r"--(?!\[\[)", re.sub(r'"[^"]*"|`[^`]*`', "", line))], [], "no line that breaks when it is joined to the one before")



class FromTheScene(drawn.Page, Studio):
    """From the scene to Studio with nothing made up on the way: drawn in a browser, handed over, and built."""
    SCENE = drawn.scene(drawn.SUN + """
      const lid = new THREE.Mesh(new THREE.BoxGeometry(2, 0.5, 1).translate(1, 0, 0), new THREE.MeshStandardMaterial({ map: stage.texture(16, () => [0.8, 0.5, 0.2]) })); lid.position.set(-1, 3, 0)
      const base = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 1), new THREE.MeshStandardMaterial({ color: '#806040', roughness: 0.8 })); base.position.y = 1
      const chest = new THREE.Group(); chest.name = 'chest'; lid.name = 'lid'; base.name = 'base'; chest.add(lid, base); stage.imports('chest', chest, { set: { Material: 'Wood' } })
      const lamp = new THREE.PointLight('#ff8800', 40, 12); lamp.position.set(0.5, 2.5, 1); lamp.name = 'lamp'; stage.rebuilt('lamp', lamp, { as: 'PointLight', set: { Brightness: 3 } })
      const ray = new THREE.Mesh(new THREE.PlaneGeometry(1, 4), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.5 })); ray.position.set(3, 2, 0)
      stage.rebuilt('ray', ray, { as: 'Beam', from: [3, 4, 0], to: [3, 0, 0], across: [1, 0, 0], set: { Width0: 1, Width1: 1, Transparency: 0.5 } })
      const sparks = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([2, 1, 0], 3)), new THREE.PointsMaterial({ size: 0.2 }))
      stage.rebuilt('sparks', sparks, { as: 'ParticleEmitter', center: [2, 1, 0], set: { Rate: 5, Texture: 'rbxassetid://7' } })
      const panel = new THREE.RectAreaLight('#ffffff', 5, 3, 1); panel.rotation.set(-Math.PI / 2, 0, Math.PI / 2); stage.rebuilt('panel', panel, { as: 'SurfaceLight', set: { Brightness: 2, Range: 16 } })
""" + drawn.FIRE % ("AdditiveBlending", "0.9, 0.35, 0.05") + "stage.flipbook('flame', fire, { size: [2.4, 3.4], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.5, sheet: 256 })",
        "const { lid, lamp, ray, sparks, panel } = Object.fromEntries(['lid', 'lamp', 'ray', 'sparks', 'panel'].map((name) => [name, stage.scene.getObjectByName(name)])); lid.rotation.z = t; lid.position.y = 3 + t; lamp.intensity = 40 - 20 * t;"
        "ray.material.opacity = 0.5 - 0.25 * t; ray.position.z = 2 * t; sparks.position.x = t; panel.position.set(0, 5, 3 * t)")

    def test_what_was_drawn_is_what_is_built(self):
        self.mock(self.SCENE, title="Camp chest", stills=[0], shots={"play": {"fov": 50, "position": [0, 3, 10], "look_at": [0, 2, 0]}})
        self.draw(clip=bool(mockup.ffmpeg()))
        with contextlib.redirect_stdout(io.StringIO()) as said:
            handoff = mockup.pack(self.folder, "that is the one")
        self.assertIsNotNone(handoff, said.getvalue())
        data, turn, by = json.loads((handoff / "handoff.json").read_text()), 90, (30, 2, -4)
        t = 9 / 12  # pictures a second
        result = self.studio(data, imported(data, turn, by), script=(handoff / "build.luau").read_text(encoding="utf-8"), motion=(handoff / "motion.luau").read_text(encoding="utf-8"), play=[t])
        self.assertIn("Camp chest: 2 parts set up, 5 effects and lights made.", result.output[0])
        for kind, name, at in (("Attachment", "flame", [0, 2, 0]), ("Attachment", "lamp", [0.5, 2.5, 1]), ("Attachment", "ray from", [3, 4, 0]), ("Attachment", "ray to", [3, 0, 0]), ("Attachment", "sparks", [2, 1, 0]), ("Part", "panel", [0, 5, 0])):
            self.assert_near(self.one(result, kind, name)["at"], turned(at, turn, by), name)
        self.assert_near(self.one(result, "Part", "panel")["right"], turned([0, 0, -1], turn), "its long side")
        self.assertEqual({part["name"]: part["set"]["Material"] for part in result.all("MeshPart")}, {"chest_lid_Node": "Wood", "chest_base_Node": "Wood"})
        self.assertEqual((self.one(result, "PointLight")["set"]["Brightness"], self.one(result, "PointLight")["set"]["Range"]), (3, 12))
        asked = re.search(r"Still without an asset ID.*: (.+)", result.said)[1].split(", ")
        self.assertEqual(asked, ["flipbooks/flame.png", "textures/chest_lid_color.png"])
        for name in asked:
            self.assertTrue((handoff / name).is_file(), name)

        # And in the game everything is where the scene had it at that moment. The lid turned about its hinge and was lifted.
        seen = result.played[0]
        for kind, name, at in (("MeshPart", "chest_lid_Node", [-1 + math.cos(t), 3 + t + math.sin(t), 0]), ("MeshPart", "chest_base_Node", [0, 1, 0]), ("Attachment", "lamp", [0.5, 2.5, 1]),
                               ("Attachment", "ray from", [3, 4, 2 * t]), ("Attachment", "ray to", [3, 0, 2 * t]), ("Attachment", "sparks", [2 + t, 1, 0]), ("Part", "panel", [0, 5, 3 * t])):
            self.assert_near(self.one(seen, kind, name)["at"], turned(at, turn, by), f"{name} later")
        self.assert_near(self.one(seen, "MeshPart", "chest_lid_Node")["up"], turned([-math.sin(t), math.cos(t), 0], turn), "the lid is open")
        self.assert_near(self.one(seen, "Part", "panel")["ahead"], [0, -1, 0], "it still shines down")
        self.assertAlmostEqual(self.one(seen, "PointLight")["set"]["Brightness"], 3 * (40 - 20 * t) / 40, 2)
        for key in self.one(seen, "Beam")["set"]["Transparency"]:
            self.assertAlmostEqual(key[1], 1 - 0.5 * (1 - t / 2), 2)
        self.assertNotIn("WARNING", result.said)


if __name__ == "__main__":
    unittest.main()
