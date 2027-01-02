"""Real renders in a real browser. Each scene plants something the tool has to notice. Skipped, loudly, when there is no browser."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import fixtures as fx  # first: it puts the skill's scripts on the path

import mockup

SOFTWARE = os.environ.get("MOCKUP_SOFTWARE") == "1"  # for a computer with no graphics card
mockup.PATIENCE = 90  # a page that hangs should not hang the tests


def missing():
    try:
        mockup.find_browsers()
    except mockup.Problem as problem:
        return str(problem)
    return ""


@unittest.skipIf(missing() and not os.environ.get("CI"), missing())
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.three = mockup.find_three(fx.REPO, os.environ.get('MOCKUP_THREE'))

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name).resolve() / "mock"

    def mock(self, scene=None, **changes):
        """A small, quick mockup folder with this scene in it."""
        mockup.new(self.folder)
        path = self.folder / "mockup.json"
        config = {**json.loads(path.read_text()), "size": [320, 180], "fps": 12, "seconds": 1, "stills": [0, 0.5],
                  "shots": {"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}}, **changes}
        path.write_text(json.dumps(config))
        if scene is not None:
            (self.folder / "scene.js").write_text(scene)

    def mock_again(self, *scene, **changes):
        shutil.rmtree(self.folder)
        self.mock(*scene, **changes)

    def draw(self, clip=False):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            report = mockup.render(self.folder, clip=clip, software=SOFTWARE, three=self.three)
        self.said = said.getvalue()
        self.rows = {row["check"]: row for row in mockup.judge(report, mockup.facts(self.folder))}
        return report

    def stopped(self, clip=False):
        with self.assertRaises(mockup.Problem) as caught:
            self.draw(clip)
        left = [str(path) for path in (self.folder / "out").rglob("*") if path.is_file()] if (self.folder / "out").exists() else []
        self.assertEqual(left, [], "a failed render left files behind")
        return str(caught.exception)

    def pixels(self, name):
        """(width, height, rows of RGB) of a PNG the page made. Compare two with ==, because unittest takes minutes to describe how long lists differ."""
        import zlib
        data, at, body = (self.folder / "out" / name).read_bytes(), 8, b""
        while at < len(data):
            length, kind = struct.unpack(">I4s", data[at:at + 8])
            if kind == b"IHDR":
                width, height, depth, color = struct.unpack(">IIBB", data[at + 8:at + 18])
            if kind == b"IDAT":
                body += data[at + 8:at + 8 + length]
            if kind == b"IEND":
                break
            at += 12 + length
        size, raw, lines, last = {6: 4, 2: 3, 0: 1}[color], zlib.decompress(body), [], None
        for y in range(height):
            start = y * (width * size + 1)
            kind, line = raw[start], bytearray(raw[start + 1:start + 1 + width * size])
            last = last or bytearray(width * size)
            for i in range(len(line)):
                left, up, corner = line[i - size] if i >= size else 0, last[i], last[i - size] if i >= size else 0
                if kind == 1:
                    line[i] = (line[i] + left) & 255
                elif kind == 2:
                    line[i] = (line[i] + up) & 255
                elif kind == 3:
                    line[i] = (line[i] + (left + up) // 2) & 255
                elif kind == 4:
                    guess = left + up - corner
                    a, b, c = abs(guess - left), abs(guess - up), abs(guess - corner)
                    line[i] = (line[i] + (left if a <= b and a <= c else up if b <= c else corner)) & 255
            lines.append([(line[x],) * 3 if size == 1 else tuple(line[x * size:x * size + 3]) for x in range(width)])
            last = line
        return width, height, lines

    def average(self, name, box=(0, 0, 1, 1)):
        width, height, lines = self.pixels(name)
        found = [lines[y][x] for y in range(int(box[1] * height), int((box[1] + box[3]) * height)) for x in range(int(box[0] * width), int((box[0] + box[2]) * width))]
        return [sum(pixel[c] for pixel in found) / len(found) for c in range(3)]


def piece(report, name):
    return next(each for each in report["pieces"] if each["name"] == name)


SUN = "stage.rebuilt('sun', new THREE.DirectionalLight('#ffffff', 3), { as: 'Lighting' }).position.set(3, 6, 5)\n"
BOX = "const box = new THREE.Mesh(new THREE.BoxGeometry(2, 4, 1), new THREE.MeshStandardMaterial({ color: '#c04020', roughness: 0.8 })); box.position.set(0, 2, 0); stage.imports('block', box)\n"


def scene(body, moves=""):
    return f"export default function build({{ THREE, scene, stage }}) {{\n{body}\nreturn ({{ t, camera }}) => {{ {moves} }}\n}}\n"


class Starter(Page):
    def test_painterly_grid_stays_in_the_target_but_the_action_crosses(self):
        mockup.new(self.folder, style="painterly")
        path = self.folder / "mockup.json"
        config = json.loads(path.read_text())
        # Keep a multiple of the three pixel step. Test the same attack from the play camera.
        path.write_text(json.dumps({**config, "size": [576, 324], "shots": {"play": config["shots"]["play"]}}))
        report = self.draw()
        self.assertFalse([row for row in self.rows.values() if row["severity"] == "fail" and not row["ok"]])
        self.assertTrue(report["repeatable"])
        self.assertTrue(piece(report, "Stepped silhouettes")["stand_in"])
        self.assertTrue(piece(report, "Painted trail")["parts"][0]["maps"]["color"])
        for name in ("Daybreak", "Persimmon scarf", "Sedge 0"):
            self.assertTrue(piece(report, name)["parts"][0]["motion"]["frames"])
        for name in ("Sweep", "Sparks"):
            for part in piece(report, name)["parts"]:
                ((start, end),) = part["shown"]
                self.assertTrue(1.25 < start < 1.542 < end < 1.875)
        # Allow the final one-level dither. A pass mistakenly enabled on both views fails this.
        def edges(view):
            width, _, lines = self.pixels(f"stills/play-1.542-{view}.png")
            return sum(abs(row[x][1] - row[x - 1][1]) > 3 for row in lines for x in range(1, width) if x % 3)
        self.assertEqual(edges("target"), 0)
        self.assertGreater(edges("carries"), 1000)

    def test_the_starter_renders_and_shows_every_fate(self):
        mockup.new(self.folder, "Rune stone")
        path = self.folder / "mockup.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "size": [480, 270], "seconds": 1, "fps": 12, "stills": [0.5]}))
        report = self.draw(clip=True)
        self.assertEqual([row for row in self.rows.values() if row["severity"] == "fail" and not row["ok"]], [])
        self.assertEqual({piece["fate"] for piece in report["pieces"]}, {"imports", "flipbook", "rebuilt", "target_only", "context"})
        self.assertEqual(self.rows["roblox.lost"]["findings"], [], "a new mockup begins with something to clear up")
        out = self.folder / "out"
        for shot in ("play", "close"):
            for view in ("target", "carries"):
                self.assertTrue((out / "stills" / f"{shot}-0.5-{view}.png").is_file())
        self.assertTrue((out / "sheet.png").is_file())
        if mockup.ffmpeg():
            self.assertEqual(sorted(path.name for path in (out / "clips").iterdir()), ["play-carries.mp4", "play-target.mp4"])
        target, carries = self.average("stills/play-0.5-target.png"), self.average("stills/play-0.5-carries.png")
        self.assertGreater(sum(target), 30, "the picture is black")
        self.assertNotEqual(target, carries, "what carries over looks the same as the target, so one of them is not being drawn")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNotNone(mockup.pack(self.folder, "I like it"))


class Faults(Page):
    def test_a_shader_that_does_not_compile_stops_the_render(self):
        self.mock(scene(SUN + BOX + "stage.targetOnly('glow', new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({ fragmentShader: 'void main() { gl_FragColor = vec4(oops, 1.0); }' })), { standIn: 'none' })"))
        said = self.stopped()
        self.assertIn("oops", said)
        self.assertIn("shader", said)

    def test_a_mistake_in_the_scene_is_said_with_its_place(self):
        self.mock(scene(SUN + BOX + "nothingCalledThis()"))
        self.assertRegex(self.stopped(), r"nothingCalledThis.*\n?.*scene\.js:\d+")

    def test_a_file_that_does_not_parse_is_said_with_its_line(self):
        self.mock("export default function build() {\n  const a = ;\n}\n")
        self.assertRegex(self.stopped(), r"scene\.js:2")

    def test_nothing_is_loaded_from_the_internet(self):
        self.mock("import 'https://cdn.example/three.js'\n" + scene(SUN + BOX))
        self.assertRegex(self.stopped(), r"cdn\.example.*folder")

    def test_a_file_that_is_not_part_of_the_mockup_is_not_loaded(self):
        """It could change without anybody noticing that the picture is no longer the one that was approved."""
        load = "%s\nconst m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ map })); stage.context('plate', m)"
        for body, words in (("const map = new THREE.TextureLoader().load(new URL('./reference/plate.png', import.meta.url).href)", r"reference/plate\.png is not part of the mockup.*beside scene\.js"),
                            ("const map = await new THREE.TextureLoader().loadAsync(new URL('./out/plate.png', import.meta.url).href)", r"out/plate\.png is not part of the mockup.*beside scene\.js"),
                            ("const map = await new THREE.TextureLoader().loadAsync(new URL('./gone.png', import.meta.url).href)", r"gone\.png could not be loaded")):
            with self.subTest(body=body):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX + load % body).replace("export default function", "export default async function"))
                (self.folder / "reference").mkdir()
                (self.folder / "reference" / "plate.png").write_bytes(fx.png(16, 16))
                self.assertRegex(self.stopped(), words)

    def test_webassembly_runs(self):
        """Loaders for packed models and physics engines bring some along."""
        self.mock(scene(SUN + BOX + "await WebAssembly.compile(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0]))").replace("export default function", "export default async function"))
        self.draw()

    def test_a_render_says_what_to_look_at(self):
        if not mockup.ffmpeg():
            self.skipTest("clips need ffmpeg")
        self.mock(scene(SUN + BOX), shots={"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}, "close": {"fov": 50, "position": [0, 2, 5], "look_at": [0, 2, 0]}})
        words = ["render", str(self.folder), "--three", str(self.three), *["--software"] * SOFTWARE]
        for extra, seen, unseen in (([], ["sheet.png", "play-target.mp4", "play-carries.mp4"], ["not filmed"]), (["--no-clip"], ["sheet.png"], [".mp4", "not filmed"])):
            said = io.StringIO()
            with self.subTest(extra=extra), contextlib.redirect_stdout(said):
                self.assertEqual(mockup.main([*words, *extra]), 0)
                for word in seen:
                    self.assertIn(word, said.getvalue())
                for word in unseen:
                    self.assertNotIn(word, said.getvalue())
        self.assertFalse({row["check"]: row for row in mockup.judge(mockup.fresh_report(self.folder), mockup.facts(self.folder))}["look.glitch"]["ok"], "the checks before a handoff still say it")

    def test_a_fault_while_it_is_filmed_leaves_nothing_behind(self):
        if not mockup.ffmpeg():
            self.skipTest("clips need ffmpeg")
        made, own = [], mockup.Clips

        class Noted(own):
            def finish(self, name):
                made.append(self.running[name])
                own.finish(self, name)

            def drop(self):
                made.extend(self.running.values())
                own.drop(self)

        mockup.Clips = Noted
        self.addCleanup(setattr, mockup, "Clips", own)
        self.mock(scene(SUN + BOX + "let filming = false; const send = window.fetch; window.fetch = (to, ...rest) => { filming ||= String(to).startsWith('/frame/'); return send(to, ...rest) };",
                        "if (filming && t > 0.5) stage.scene.getObjectByName('block').nothing.here"))
        self.assertRegex(self.stopped(clip=True), r"(?s)here.*scene\.js:")
        self.assertEqual([process.poll() is None for process in made], [False], "ffmpeg is still running")

    def test_the_longest_name_a_shot_may_have(self):
        name = "a" * 41
        self.mock(scene(SUN + BOX), shots={"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}, name: {"position": [3, 2, 8], "look_at": [0, 2, 0]}}, clips=[name], stills=[0.125])
        self.draw(clip=bool(mockup.ffmpeg()))
        self.assertTrue((self.folder / "out" / "stills" / f"{name}-0.125-carries.png").is_file())

    def test_what_is_visible_and_undeclared_is_named(self):
        self.mock(scene(SUN + BOX + "const haze = new THREE.Mesh(new THREE.SphereGeometry(1), new THREE.MeshBasicMaterial()); haze.name = 'haze'; scene.add(haze); scene.add(new THREE.PointLight());"
                        "scene.fog = new THREE.Fog('#fff', 1, 90)"))
        self.draw()
        said = " ".join(self.rows["mockup.declared"]["findings"])
        for words in ("haze", "PointLight", "fog"):
            self.assertIn(words, said)

    def test_nothing_undeclared_slips_past_between_the_stills_or_in_another_shot(self):
        haze = "const haze = new THREE.Mesh(new THREE.SphereGeometry(1), new THREE.MeshBasicMaterial()); haze.name = 'haze'; scene.add(haze);"
        near = {"fov": 50, "position": [0, 2, 6], "look_at": [0, 2, 0]}
        for body, moves, words, changes in ((haze, "haze.visible = t > 0.2 && t < 0.45", "haze", {}), (haze, "haze.visible = shot === 'close'", "haze", {"shots": {"play": {**near, "position": [0, 2, 8]}, "close": near}}),
                                            ("scene.environment = new THREE.Texture()", "", "environment light", {}), ("stage.renderer.toneMapping = THREE.ACESFilmicToneMapping", "", "tone mapping", {}),
                                            ("stage.composer.addPass(new Pass())", "", "HalfPass", {}), ("scene.background = stage.texture(16, (u, v) => [u, v, 0.2])", "", "background", {})):
            with self.subTest(words=words, moves=moves):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock("import { FullScreenQuad, Pass as Base } from 'three/addons/postprocessing/Pass.js'\nclass HalfPass extends Base { render() {} }\nconst Pass = HalfPass\n"
                          + scene(SUN + BOX + body, moves).replace("({ t, camera })", "({ t, camera, shot })"), **changes)
                self.draw()
                self.assertIn(words, " ".join(self.rows["mockup.declared"]["findings"]))

    def test_a_sky_that_shows_is_not_undeclared(self):
        self.mock(scene(SUN + BOX + "stage.sky('sky', { show: true })"))
        self.draw()
        self.assertTrue(self.rows["mockup.declared"]["ok"], self.rows["mockup.declared"]["findings"])

    def test_movement_from_a_clock_is_caught(self):
        self.mock(scene(SUN + BOX, "stage.scene.getObjectByName('block').rotation.y = performance.now() / 300"))
        self.draw()
        self.assertFalse(self.rows["mockup.repeatable"]["ok"])

    def test_chance_is_the_same_every_time(self):
        self.mock(scene(SUN + "for (let i = 0; i < 9; i++) { const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: '#888' }));"
                        "m.position.set(Math.random() * 4 - 2, stage.random() * 4, 0); stage.imports('rock ' + i, m) }"))
        self.draw()
        self.assertTrue(self.rows["mockup.repeatable"]["ok"])
        first = self.pixels("stills/play-0-target.png")
        self.draw()
        self.assertTrue(first == self.pixels("stills/play-0-target.png"), "the same mockup drew another picture")

    def test_chance_while_it_plays_belongs_to_the_moment(self):
        """A flicker may use chance, as long as the same moment always gets the same one."""
        self.mock(scene(SUN + BOX, "box.position.x = Math.random() - 0.5; box.rotation.y = stage.random()"))
        report = self.draw()
        self.assertTrue(self.rows["mockup.repeatable"]["ok"])
        self.assertGreater(len({tuple(frame) for frame in report["pieces"][1]["parts"][0]["motion"]["frames"]}), 8, "and every moment has its own")

    def test_a_slow_creep_is_caught(self):
        self.mock(scene(SUN + BOX, "box.rotation.y += 0.002"))
        self.draw()
        self.assertFalse(self.rows["mockup.repeatable"]["ok"])

    def test_a_creep_that_shows_after_a_while_is_caught(self):
        """The first two times it is drawn it has hardly moved. By the time the stills are drawn it has."""
        self.mock(scene(SUN + BOX, "box.position.x += 0.00001"), seconds=30, fps=30, stills=[0])
        self.draw()
        self.assertFalse(self.rows["mockup.repeatable"]["ok"])

    def test_lamps_that_are_only_there_to_see_by_are_named_with_their_shot(self):
        """A picture from Studio has none of that light, so nobody should tune the brightness to it."""
        lamps = "const lamps = new THREE.Group(); lamps.add(new THREE.PointLight('#ffffff', 60)); stage.context('work lamps', lamps); const off = new THREE.PointLight('#ffffff', 0); const spare = new THREE.Group(); spare.add(off); stage.context('spare', spare);"
        near = {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}
        self.mock(scene(SUN + BOX + lamps, "lamps.visible = shot === 'plain'").replace("({ t, camera })", "({ t, camera, shot })"), shots={"play": near, "plain": near})
        self.assertEqual({name: shot.get("lamps") for name, shot in self.draw()["shots"].items()}, {"play": None, "plain": ["work lamps"]})

    def test_every_moment_is_drawn_twice_and_not_only_the_last(self):
        self.mock(scene(SUN + BOX, "box.rotation.y = t < 0.3 ? performance.now() / 300 : 0"))
        self.draw()
        self.assertFalse(self.rows["mockup.repeatable"]["ok"])

    def test_a_pass_the_scene_switches_off_stays_off(self):
        flash = "stage.bloom('halo', { strength: 3, radius: 1, threshold: 0 });"
        names = ("0-target", "0-carries", "0.5-target", "0.5-carries")
        self.mock(scene(SUN + BOX))
        self.draw()
        plain = {name: self.pixels(f"stills/play-{name}.png") for name in names}
        self.mock_again(scene(SUN + BOX + flash, "stage.pieces.at(-1).pass.enabled = t > 0.3"))
        self.draw()
        self.assertEqual([self.pixels(f"stills/play-{name}.png") == plain[name] for name in names], [True, True, False, False])

    def test_a_camera_that_leans_or_moves_is_handed_over_as_it_is(self):
        shots = {"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}, "above": {"fov": 50, "position": [0, 20, 0], "look_at": [0, 0, 0]}, "still": {"fov": 40, "position": [1, 2, 8], "look_at": [0, 2, 0]}}
        self.mock(scene(SUN + BOX, "if (shot === 'play') { camera.position.x = t; camera.rotation.z = -0.3 }").replace("({ t, camera })", "({ t, camera, shot })"), shots=shots)
        told = self.draw()["shots"]
        self.assertEqual(told["still"], {"fov": 40, "position": [1, 2, 8], "look_at": [0, 2, 0]})
        self.assertEqual(told["above"], {"fov": 50, "position": [0, 20, 0], "look_at": [0, 0, 0], "up": [0, 0, -1]})
        self.assertEqual([(still["t"], still["position"]) for still in told["play"]["stills"]], [(0, [0, 2, 8]), (0.5, [0.5, 2, 8])])
        for still in told["play"]["stills"]:
            for a, b in zip(still["up"], (0.2955, 0.9553, 0)):
                self.assertAlmostEqual(a, b, 2)

    def test_an_import_with_nothing_to_see_in_it_is_blocked(self):
        for body in ("stage.imports('empty', new THREE.Group())", "const ghost = new THREE.Mesh(new THREE.BoxGeometry()); ghost.visible = false; stage.imports('empty', ghost)"):
            with self.subTest(body=body):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX + body))
                self.draw()
                self.assertIn("empty: has no mesh in it that is ever visible", " ".join(self.rows["roblox.importable"]["findings"]))

    def test_a_piece_no_file_can_hold_is_blocked(self):
        self.mock(scene(SUN + BOX + "const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.ShaderMaterial()); stage.imports('odd', m);"
                        "stage.imports('many', new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial(), 3))"))
        self.draw()
        said = " ".join(self.rows["roblox.importable"]["findings"])
        self.assertRegex(said, "odd.*shader")
        self.assertRegex(said, "many.*InstancedMesh")

    def test_one_odd_frame_is_pointed_at(self):
        if not mockup.ffmpeg():
            self.skipTest("clips need ffmpeg")
        self.mock(scene(SUN + BOX, "stage.scene.getObjectByName('block').visible = Math.abs(t - 0.5) > 0.01"))
        self.draw(clip=True)
        self.assertIn("frame 6", self.rows["look.glitch"]["findings"][0])

    def test_a_misspelled_material_is_passed_on(self):
        self.mock(scene(SUN + BOX.replace("roughness:", "roughnes:")))
        self.draw()
        self.assertIn("roughnes", " ".join(self.rows["look.warnings"]["findings"]))

    def test_a_look_that_stays_behind_is_measured(self):
        wall = "const wall = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.MeshBasicMaterial({ color: '#ff8800' })); wall.position.z = -3; stage.targetOnly('wall', wall, { standIn: 'nothing' })"
        self.mock(scene(SUN + BOX + wall))
        self.draw()
        self.assertRegex(self.rows["look.gap"]["findings"][0], r"in 9[01](\.\d)?% of play")  # everything but the box, which covers 9% of the shot

    def test_declaring_something_twice_or_wrongly_says_how(self):
        for body, words in ((BOX + "stage.imports('block', new THREE.Group())", "block.*already"), ("stage.rebuilt('x', new THREE.PointLight())", "as:"),
                            ("stage.targetOnly('x', new THREE.PointLight())", "standIn"), ("stage.flipbook('x', new THREE.Group(), {})", "size"),
                            ("stage.imports('x', 5)", "x.*object"),
                            ("stage.imports('x', new THREE.Group(), { material: 'Metal' })", "x: imports has no option material.*set, note"),
                            ("stage.targetOnly('x', new THREE.PointLight(), { standIn: 'nothing', only: 'carries' })", "x: targetOnly has no option only"),
                            ("stage.flipbook('x', new THREE.Group(), { size: [1, 1], center: [0, 0, 0], seconds: 1, fps: 30 })", "x: flipbook has no option fps.*seconds"),
                            ("stage.flipbook('x', new THREE.Group(), { size: [1, 1], center: [0, 0, 0], seconds: 1, gap: 2.5 })", "x: gap is a whole number"),
                            ("stage.flipbook('x', new THREE.Group(), { size: [1, 1], center: [0, 0, 0], seconds: 1, gap: 0 })", "x: gap is a whole number"),
                            ("stage.flipbook('x', new THREE.Group(), { size: [1, 1], center: [0, 0, 0], seconds: 1, orientation: 'FaceCamera' })", "x: orientation is FacingCamera or FacingCameraWorldUp"),
                            ("stage.texture(8, (u, v) => [stage.noise(u, v, 6.5), 0, 0])", "noise.*cells.*whole number"),
                            ("stage.context('x', new THREE.Group(), { only: 'carries' })", "x: context has no option only.*It takes none"),
                            ("stage.bloom('x', { size: 24 })", "x: bloom has no option size.*strength")):
            with self.subTest(body=body):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(body))
                self.assertRegex(self.stopped(), words)


class Carries(Page):
    def test_rig_plays_and_crosses_intact(self):
        self.mock("export default async ({stage}) => { await stage.rig('Glove', 'glove.glb') }", clips=[])
        path = self.folder / "glove.glb"
        mesh = {"name": "Glove", "primitives": [fx.box()]}
        path.write_bytes(fx.glb([mesh]))
        self.assertIn("no skinned mesh", self.stopped())
        path.write_bytes(fx.glb([{**mesh, "rig": True}]))
        report = self.draw()
        self.assertTrue(report["repeatable"])
        self.assertEqual(report["pieces"][0]["rig"]["action"], "Lift")
        self.assertNotEqual(self.pixels("stills/play-0-carries.png")[2], self.pixels("stills/play-0.5-carries.png")[2])
        with contextlib.redirect_stdout(io.StringIO()):
            handoff = mockup.pack(self.folder, "fixture")
        self.assertEqual((handoff / "model.glb").read_bytes(), path.read_bytes())
        data = json.loads((handoff / "handoff.json").read_text())
        self.assertEqual(mockup.studio(data)["parts"], [])
        self.assertIn("Lift", (handoff / "HANDOFF.md").read_text())
        (self.folder / "out/model.glb").write_bytes(b"changed")
        with self.assertRaisesRegex(mockup.Problem, "rig changed"):
            mockup.fresh_report(self.folder)

    """What crosses is really what the file holds."""

    def test_a_piece_inside_another_is_its_own(self):
        """A lantern swings with its light and its flame, and only the iron becomes a mesh."""
        lamp = ("const lamp = new THREE.Group(); lamp.position.y = 2; const cage = new THREE.Mesh(new THREE.BoxGeometry(1, 0.3, 1), new THREE.MeshStandardMaterial({ color: '#888877' })); cage.position.y = -1;"
                "const bulb = new THREE.PointLight('#ffaa55', 10, 12), flame = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ color: '#ff8020', transparent: true })); lamp.add(cage, flame, bulb);")
        calls = ["stage.imports('lamp', lamp);", "stage.targetOnly('flame', flame, { standIn: 'nothing' });", "stage.rebuilt('bulb', bulb, { as: 'PointLight' });"]
        for order in (calls, calls[::-1]):
            with self.subTest(order=order):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + lamp + "".join(order), "lamp.rotation.z = 0.2 * Math.sin(t * 3)"))
                self.draw()
                self.assertEqual([part["name"] for part in mockup.facts(self.folder)["parts"]], ["lamp"])
                self.assertEqual([row["check"] for row in self.rows.values() if row["severity"] == "fail" and not row["ok"]], [])
                middle = (0.47, 0.42, 0.06, 0.12)
                self.assertGreater(self.average("stills/play-0-target.png", middle)[0], 200)
                self.assertLess(self.average("stills/play-0-carries.png", middle)[0], 60, "the flame stays behind on its own")

    def test_hiding_what_stays_behind_leaves_the_pieces_inside_it(self):
        self.mock(scene(SUN + "const glass = new THREE.Mesh(new THREE.BoxGeometry(6, 6, 0.1), new THREE.MeshBasicMaterial({ color: '#00ff00' })); glass.position.set(0, 2, -1);" + BOX + "scene.add(glass); glass.attach(box); stage.targetOnly('glass', glass, { standIn: 'nothing' })"))
        self.draw()
        red, green, _ = self.average("stills/play-0-carries.png", (0.48, 0.4, 0.04, 0.2))
        self.assertGreater(red, green + 30)

    def test_the_model_is_in_studs_with_its_faces_outward(self):
        self.mock(scene(SUN + "const g = new THREE.Group(); g.position.set(10, 0, 0); g.scale.set(-2, 2, 2);"
                        "const m = new THREE.Mesh(new THREE.BoxGeometry(1, 2, 3), new THREE.MeshStandardMaterial({ color: '#808080' })); m.position.set(1, 1, 0); m.rotation.y = Math.PI / 2; g.add(m); stage.imports('crate', g)"))
        self.draw()
        part = mockup.facts(self.folder)["parts"][0]
        self.assertEqual([round(v, 3) for v in part["size"]], [6, 4, 2])
        self.assertEqual([round(v, 3) for v in part["center"]], [8, 2, 0])
        glb = mockup.Glb((self.folder / "out" / "model.glb").read_bytes())
        item = glb.json["meshes"][0]["primitives"][0]
        points = glb.rows(item["attributes"]["POSITION"])
        order = [row[0] for row in glb.rows(item["indices"])] if "indices" in item else range(len(points))
        volume = 0
        for a, b, c in zip(*[iter([points[i] for i in order])] * 3):
            volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
        self.assertAlmostEqual(volume, 48, 1, "a mirrored part came out inside out")

    def test_what_a_material_loses_is_listed_and_a_chosen_roblox_material_settles_it(self):
        metal = "const m = new THREE.Mesh(new THREE.BoxGeometry(2, 4, 1), new THREE.MeshStandardMaterial({ color: '#808890', metalness: 0.9, roughness: 0.3 })); m.position.y = 2; "
        self.mock(scene(SUN + metal + "stage.imports('gate', m)"))
        self.draw()
        self.assertRegex(" ".join(self.rows["roblox.lost"]["findings"]), "gate.*metal")
        shutil.rmtree(self.folder)
        self.mock(scene(SUN + metal + "stage.imports('gate', m, { set: { Material: 'Metal' } })"))
        report = self.draw()
        self.assertTrue(self.rows["roblox.lost"]["ok"])
        self.assertEqual(report["pieces"][1]["parts"][0]["properties"]["Material"], "Metal")

    def test_maps_come_out_as_files_with_their_color_baked_in(self):
        self.mock(scene(SUN + "const maps = { map: stage.texture(64, () => [1, 1, 1]), roughnessMap: stage.texture(64, (u, v) => [u, u, u], { data: true }), normalMap: stage.normalMap(64, (u, v) => stage.noise(u, v, 8), 0.02) };"
                        "const m = new THREE.Mesh(new THREE.BoxGeometry(2, 4, 1), new THREE.MeshStandardMaterial({ color: '#ff0000', ...maps })); m.position.y = 2; stage.imports('wall', m)"))
        self.draw()
        self.assertEqual(sorted(path.name for path in (self.folder / "out" / "textures").iterdir()), ["wall_color.png", "wall_normal.png", "wall_roughness.png"])
        self.assertEqual([round(v) for v in self.average("textures/wall_color.png")], [255, 0, 0])
        self.assertEqual(set(mockup.facts(self.folder)["parts"][0]["maps"]), {"color", "normal", "metalness and roughness"})
        self.assertTrue(self.rows["roblox.lost"]["ok"], self.rows["roblox.lost"]["findings"])

    def test_loose_maps_are_the_same_way_up_as_the_ones_in_the_model(self):
        """They go on a part that has the model's UVs."""
        self.mock(scene(SUN + "const top = (u, v) => (v > 0.5 ? [1, 0.4, 0.2] : [0.1, 0.1, 0.4]); const m = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), new THREE.MeshStandardMaterial({ map: stage.texture(32, top), emissive: '#ffffff',"
                        "emissiveMap: stage.texture(32, top), normalMap: stage.normalMap(32, (u, v) => (v > 0.5 ? v * 2 : 0), 0.05), roughnessMap: stage.texture(32, top, { data: true }) })); m.position.y = 2; stage.imports('sign', m)"))
        self.draw()
        glb = mockup.Glb((self.folder / "out" / "model.glb").read_bytes())
        material = glb.json["materials"][0]
        packed = material["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"]
        for role, index in (("color", material["pbrMetallicRoughness"]["baseColorTexture"]["index"]), ("normal", material["normalTexture"]["index"]), ("emissive", material["emissiveTexture"]["index"]), ("roughness", packed)):
            (self.folder / "out" / "inside.png").write_bytes(glb.image(index))
            for box in ((0, 0, 1, 0.45), (0, 0.55, 1, 0.45)):
                loose, inside = self.average(f"textures/sign_{role}.png", box), self.average("inside.png", box)
                for a, b in zip([loose[1]] if role == "roughness" else loose, [inside[1]] if role == "roughness" else inside):
                    self.assertAlmostEqual(a, b, delta=1.5, msg=f"{role}: beside the model {loose}, inside it {inside}")

    def test_the_same_picture_is_one_file(self):
        """Every one of them is uploaded, reviewed by Roblox and paid for in memory."""
        same = "stage.texture(32, (u, v) => [u, v, 0.5])"
        self.mock(scene(SUN + f"for (const [i, name] of ['left', 'right', 'other'].entries()) {{ const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({{ map: i < 2 ? {same} : stage.texture(32, (u, v) => [v, u, 0.5]) }})); m.position.set(i * 2 - 2, 2, 0); stage.imports(name, m) }}"))
        report = self.draw()
        self.assertEqual([part["maps"]["color"] for each in report["pieces"] for part in each.get("parts") or []], ["textures/left_color.png", "textures/left_color.png", "textures/other_color.png"])
        self.assertEqual(sorted(path.name for path in (self.folder / "out" / "textures").iterdir()), ["left_color.png", "other_color.png"])
        glb = mockup.Glb((self.folder / "out" / "model.glb").read_bytes())
        self.assertEqual(len(glb.json["images"]), 2)
        self.assertEqual([glb.image(material["pbrMetallicRoughness"]["baseColorTexture"]["index"]) == (self.folder / "out" / "textures" / "left_color.png").read_bytes() for material in glb.json["materials"]], [True, True, False])

    def test_a_map_of_one_number_is_a_gray_picture(self):
        """Roblox asks for one channel of eight bits for roughness, metalness and the glow, and for color in the others."""
        self.mock(scene(SUN + "const k = (u) => [u, u, u], maps = { map: stage.texture(16, k), roughnessMap: stage.texture(16, k, { data: true }), metalnessMap: stage.texture(16, k, { data: true }), normalMap: stage.normalMap(16, (u) => u % 0.5, 0.02), emissive: '#ffffff', emissiveMap: stage.texture(16, k) };"
                        "const m = new THREE.Mesh(new THREE.BoxGeometry(2, 4, 1), new THREE.MeshStandardMaterial(maps)); m.position.y = 2; stage.imports('wall', m)"))
        self.draw()
        kinds = {path.stem[5:]: path.read_bytes()[25] for path in (self.folder / "out" / "textures").iterdir()}
        self.assertEqual(kinds, {"color": 2, "normal": 2, "roughness": 0, "metalness": 0, "emissive": 0})
        self.assertGreater(self.average("textures/wall_roughness.png", (0.75, 0, 0.25, 1))[0], 200)

    def test_each_material_becomes_a_part_of_its_own(self):
        self.mock(scene(SUN + "const red = new THREE.MeshStandardMaterial({ color: '#ff0000' }), blue = new THREE.MeshStandardMaterial({ color: '#0000ff', transparent: true, opacity: 0.3 });"
                        "const m = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), [red, red, red, red, blue, blue]); m.position.y = 2; stage.imports('crate', m)"))
        parts = self.draw()["pieces"][1]["parts"]
        self.assertEqual([(part["name"], part["color"], part["properties"]) for part in parts], [("crate_1", [255, 0, 0], {}), ("crate_2", [0, 0, 255], {"Transparency": 0.7})])
        self.assertEqual([(part["name"], part["triangles"]) for part in mockup.facts(self.folder)["parts"]], [("crate_1", 8), ("crate_2", 4)])

    def test_the_file_holds_what_is_drawn_and_nothing_else(self):
        self.mock(scene(SUN + "const g = new THREE.Group(), stuff = new THREE.MeshStandardMaterial({ color: '#888888' }), part = (name, geometry) => { const m = new THREE.Mesh(geometry, stuff); m.name = name; g.add(m); return m };"
                        "part('body', new THREE.BoxGeometry(1, 1, 1)); part('collider', new THREE.BoxGeometry(3, 3, 3)).visible = false; part('later', new THREE.BoxGeometry(1, 2, 1)).visible = false;"
                        "const half = new THREE.BoxGeometry(1, 1, 1); half.clearGroups(); half.setDrawRange(0, 30); part('half', half); g.position.y = 2; stage.imports('x', g)", "stage.scene.getObjectByName('later').visible = t > 0.6"))
        report = self.draw()
        self.assertEqual([(part["name"], part["triangles"]) for part in mockup.facts(self.folder)["parts"]], [("x_body", 12), ("x_later", 12), ("x_half", 10)])
        told = report["pieces"][1]
        self.assertEqual(([part.get("shown") for part in told["parts"]], told["lost"]), ([None, [[0.667, 1]], None], []), "when it is there says it all")

    def test_a_material_that_is_switched_off_is_neither_drawn_nor_saved(self):
        self.mock(scene(SUN + "const off = new THREE.MeshStandardMaterial({ color: '#ff0000', visible: false }), on = new THREE.MeshStandardMaterial({ color: '#0000ff' });"
                        "const m = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), [on, on, on, on, off, on]); m.position.y = 2; stage.imports('crate', m)"))
        self.draw()
        self.assertEqual([(part["name"], part["triangles"]) for part in mockup.facts(self.folder)["parts"]], [("crate", 10)])
        self.assertTrue(self.pixels("stills/play-0-target.png") == self.pixels("stills/play-0-carries.png"), "the two views differ")

    def test_color_under_clear_pixels_stays(self):
        """Filtering at the edge of a leaf mixes in whatever lies under the clear pixels beside it."""
        leaf = "const m = new THREE.Mesh(new THREE.PlaneGeometry(4, 4), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, alphaTest: 0.5, map: stage.texture(64, (u, v) => (Math.hypot(u - 0.5, v - 0.5) < 0.25 ? [0.2, 0.6, 0.1, 1] : [%s, 0])) })); m.position.y = 2; stage.imports('leaf', m)"
        for under in ("0, 0, 0", "1, 0, 1"):
            with self.subTest(under=under):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + leaf % under))
                self.draw()
                glb = mockup.Glb((self.folder / "out" / "model.glb").read_bytes())
                loose = (self.folder / "out" / "textures" / "leaf_color.png").read_bytes()
                self.assertEqual(glb.image(glb.json["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"]), loose, "the file beside the model is the one inside it")
                _, _, lines = self.pixels("textures/leaf_color.png")
                self.assertEqual({lines[32][x] for x in range(4, 60)}, {(51, 153, 26)}, "green all the way through and past the edge")

    def test_a_bumpy_mesh_has_tangents(self):
        """Roblox asks for them. They point along the picture: across for the tangent and up for the one it makes with the normal."""
        bump = "new THREE.MeshStandardMaterial({ color: '#888888', normalMap: stage.normalMap(64, (u, v) => stage.noise(u, v, 8), 0.05) })"
        for shape in ("new THREE.BoxGeometry(3, 3, 1)", "new THREE.TorusKnotGeometry(1, 0.35, 60, 12)", "new THREE.SphereGeometry(1.5, 16, 12).toNonIndexed()"):
            for mirror in ("1", "-1"):
                with self.subTest(shape=shape, mirror=mirror):
                    shutil.rmtree(self.folder, ignore_errors=True)
                    self.mock(scene(SUN + f"const g = new THREE.Group(); g.scale.x = {mirror}; const m = new THREE.Mesh({shape}, {bump}); m.position.y = 2; g.add(m); stage.imports('rock', g)"))
                    self.draw()
                    glb = mockup.Glb((self.folder / "out" / "model.glb").read_bytes())
                    item = glb.json["meshes"][0]["primitives"][0]
                    self.assertIn("TANGENT", item["attributes"])
                    place, normal, tangent, uv = (glb.rows(item["attributes"][key]) for key in ("POSITION", "NORMAL", "TANGENT", "TEXCOORD_0"))
                    order, right, up = [row[0] for row in glb.rows(item["indices"])], [], []
                    for i in range(0, len(order), 3):
                        a, b, c = order[i:i + 3]
                        e1, e2 = ([place[k][n] - place[a][n] for n in range(3)] for k in (b, c))
                        d1, d2 = ([uv[k][n] - uv[a][n] for n in range(2)] for k in (b, c))
                        area = d1[0] * d2[1] - d2[0] * d1[1]
                        if abs(area) < 1e-9:
                            continue
                        across, down = [(d2[1] * p - d1[1] * q) / area for p, q in zip(e1, e2)], [(d1[0] * q - d2[0] * p) / area for p, q in zip(e1, e2)]
                        n, t = normal[a], tangent[a]
                        other = [(n[1] * t[2] - n[2] * t[1]) * t[3], (n[2] * t[0] - n[0] * t[2]) * t[3], (n[0] * t[1] - n[1] * t[0]) * t[3]]
                        right.append(sum(p * q for p, q in zip(across, t)) > 0)
                        up.append(sum(p * q for p, q in zip(down, other)) < 0)
                    self.assertGreater(sum(right) / len(right), 0.98)
                    self.assertGreater(sum(up) / len(up), 0.98)

    def test_what_roblox_can_hold_looks_the_same_in_both_pictures_and_in_the_file(self):
        """The file is loaded back into the same light. The materials have the roughness of a plain part, so nothing stays behind."""
        ball = "const add = (name, x, y, material, geometry = new THREE.SphereGeometry(1, 40, 24)) => { const m = new THREE.Mesh(geometry, material); m.position.set(x, y, 0); stage.imports(name, m); return m };"
        looks = {
            "bumps": "add('a', -2, 2, new THREE.MeshStandardMaterial({ color: '#b0a090', roughness: 0.7, normalMap: stage.normalMap(64, (u, v) => stage.noise(u, v, 6), 0.05), normalScale: new THREE.Vector2(1.5, 1.5) }));"
                     "add('b', 2, 2, new THREE.MeshStandardMaterial({ color: '#b0a090', roughness: 0.7, normalMap: stage.normalMap(64, (u, v) => (v * 6) % 1 * 0.5, 0.05) }), new THREE.BoxGeometry(2, 2, 2)).rotation.set(0.5, 0.6, 0);",
            "vertex colors": "const g = new THREE.SphereGeometry(1.5, 24, 16), p = g.attributes.position; g.setAttribute('color', new THREE.Float32BufferAttribute(Array.from({ length: p.count }, (_, i) => [p.getX(i) > 0 ? 1 : 0.1, 0.4, p.getY(i) > 0 ? 1 : 0.1]).flat(), 3));"
                             "add('a', 0, 2, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7 }), g);",
            "glow": "add('a', 0, 2, new THREE.MeshStandardMaterial({ roughness: 0.7, emissive: '#30ff60', emissiveIntensity: 1.5, emissiveMap: stage.texture(64, (u, v) => { const k = Math.sin(u * 40) > 0 ? 0.8 : 0; return [k, k, k] }) }));",
            "holes and half clear": "add('a', -2, 2, new THREE.MeshStandardMaterial({ roughness: 0.7, side: THREE.DoubleSide, alphaTest: 0.5, map: stage.texture(64, (u, v) => [0.2, 0.7, 0.2, Math.sin(u * 30) > 0 ? 1 : 0]) }));"
                                    "add('b', 2, 2, new THREE.MeshStandardMaterial({ color: '#4060ff', roughness: 0.7, transparent: true, opacity: 0.4 }));",
            "two materials": "const color = (hex) => new THREE.MeshStandardMaterial({ color: hex, roughness: 0.7 }); add('a', 0, 2, [color('#ff4020'), color('#20ff40'), color('#ffffff'), color('#ffffff'), color('#4020ff'), color('#ffffff')], new THREE.BoxGeometry(2, 2, 2)).rotation.set(0.4, 0.7, 0);",
        }
        again = ("import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'\nexport default async function build({ THREE, scene, stage }) {\n%s\n"
                 "stage.imports('model', (await new GLTFLoader().loadAsync(new URL('./model.glb', import.meta.url).href)).scene)\n}") % SUN
        for look, body in looks.items():
            with self.subTest(look=look):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + ball + body), stills=[0])
                self.draw()
                model, (width, height, shown) = (self.folder / "out" / "model.glb").read_bytes(), self.pixels("stills/play-0-carries.png")
                others = {"the target look": self.pixels("stills/play-0-target.png")[2]}
                self.mock_again(again, stills=[0])
                (self.folder / "model.glb").write_bytes(model)
                self.draw()
                others["the file"] = self.pixels("stills/play-0-target.png")[2]
                for name, other in others.items():
                    far = sum(max(abs(p - q) for p, q in zip(a, b)) > 16 for one, two in zip(shown, other) for a, b in zip(one, two)) / (width * height) * 100
                    self.assertLess(far, 0.5, f"{far:.2f}% of the picture is another color in {name}")

    def test_a_picture_too_large_for_roblox_is_not_shrunk_behind_your_back(self):
        self.mock(scene(SUN + "const c = document.createElement('canvas'); c.width = 4200; c.height = 64; c.getContext('2d').fillRect(0, 0, 4200, 64); const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace;"
                        "const m = new THREE.Mesh(new THREE.BoxGeometry(4, 1, 1), new THREE.MeshStandardMaterial({ map })); m.position.y = 2; stage.imports('banner', m)"))
        self.draw()
        self.assertRegex(" ".join(self.rows["roblox.texture_limit"]["findings"]), "4200")

    def test_every_picture_is_saved_as_a_png(self):
        if not mockup.ffmpeg():
            self.skipTest("making a WebP needs ffmpeg")
        self.mock("""import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
export default async function build({ THREE, stage }) {
  %s
  const lamp = (await new GLTFLoader().loadAsync(new URL('./lamp.glb', import.meta.url).href)).scene
  lamp.position.set(-0.5, 1, 0)
  stage.imports('lamp', lamp)
}""" % SUN)
        made = subprocess.run([mockup.ffmpeg(), "-v", "error", "-i", "-", "-c:v", "libwebp", "-lossless", "1", "-f", "webp", "-"], input=fx.png(16, 16, (250, 240, 10, 255)), capture_output=True)
        if made.returncode:
            self.skipTest("this ffmpeg cannot make a WebP")
        (self.folder / "lamp.glb").write_bytes(fx.glb([{"name": "glass", "primitives": [{**fx.box(), "images": {"baseColorTexture": made.stdout}, "mime": "image/webp"}]}]))
        self.draw()
        self.assertEqual([row["check"] for row in self.rows.values() if row["severity"] == "fail" and not row["ok"]], [])
        self.assertTrue(mockup.facts(self.folder)["parts"][0]["maps"]["color"])

    def test_a_map_nobody_gave_a_color_space_still_looks_the_same(self):
        """TextureLoader leaves it unset, and Three.js then reads the picture as plain numbers. A file always means colors."""
        body = "const map = stage.texture(16, () => [0.5, 0.4, 0.3]); map.colorSpace = THREE.NoColorSpace; const m = new THREE.Mesh(new THREE.BoxGeometry(6, 6, 1), new THREE.MeshStandardMaterial({ map })); m.position.y = 2; stage.imports('wall', m)"
        self.mock(scene(SUN + body))
        self.draw()
        self.assertEqual([round(v) for v in self.average("textures/wall_color.png")], [188, 170, 149])
        for a, b in zip(self.average("stills/play-0-target.png"), self.average("stills/play-0-carries.png")):
            self.assertAlmostEqual(a, b, delta=2)

    def test_a_solid_material_has_no_clear_parts(self):
        hole = "const hole = (u, v) => (Math.hypot(u - 0.5, v - 0.5) < 0.3 ? 0 : 1); const m = new THREE.Mesh(new THREE.BoxGeometry(6, 6, 1), new THREE.MeshStandardMaterial({ %s })); m.position.y = 2; stage.imports('wall', m)"
        self.mock(scene(SUN + hole % "color: '#888888', alphaMap: stage.texture(64, (u, v) => { const k = hole(u, v); return [k, k, k] }, { data: true })"))
        self.draw()
        for a, b in zip(self.average("stills/play-0-target.png"), self.average("stills/play-0-carries.png")):
            self.assertAlmostEqual(a, b, delta=2)
        self.assertTrue(self.rows["roblox.lost"]["ok"], self.rows["roblox.lost"]["findings"])
        shutil.rmtree(self.folder)
        self.mock(scene(SUN + hole % "map: stage.texture(64, (u, v) => [0.5, 0.5, 0.5, hole(u, v)])"))
        self.draw()
        self.assertRegex(" ".join(self.rows["roblox.lost"]["findings"]), "wall.*clear parts")

    def test_looks_with_no_way_across_are_named(self):
        ball = "const ball = (name, x, material, set = {}) => { const m = new THREE.Mesh(new THREE.SphereGeometry(0.5, 12, 8), material); m.position.set(x, 2, 0); stage.imports(name, m, { set }) };"
        self.mock(scene(SUN + ball + "ball('halo', -2, new THREE.MeshStandardMaterial({ color: '#ff8020', transparent: true, opacity: 0.5, blending: THREE.AdditiveBlending }));"
                        "ball('wax', 0, new THREE.MeshPhongMaterial({ color: '#333344', specular: '#ffffff', shininess: 200 }));"
                        "ball('sign', 2, new THREE.MeshBasicMaterial({ map: stage.texture(16, (u) => [u, u, u]) }), { Material: 'Neon' });"
                        "const g = new THREE.SphereGeometry(0.5, 12, 8); g.setAttribute('uv1', g.attributes.uv.clone()); const map = stage.texture(16, (u) => [u, u, u]); map.channel = 1; const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map })); stage.imports('second', m)"))
        self.draw()
        said = " ".join(self.rows["roblox.lost"]["findings"])
        for words in ("halo: adds its light", "wax: is shiny", "sign: is Neon with a color map"):
            self.assertIn(words, said)
        self.assertRegex(" ".join(self.rows["roblox.importable"]["findings"]), "second: .*second set of UVs")

    def test_what_changes_as_it_plays_is_said(self):
        body = ("const g = new THREE.Group(); const part = (name, x) => { const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: '#808080' })); m.name = name; m.position.set(x, 2, 0); g.add(m); return m };"
                "const hue = part('hue', -3), late = part('late', -1.5), arm = part('arm', 0), still = part('still', 1.5); stage.imports('toy', g); const stretched = new THREE.Group(); stretched.scale.set(1, 2, 1); g.add(stretched); stretched.add(arm);")
        self.mock(scene(SUN + body, "hue.material.color.set(t < 0.5 ? '#ff0000' : '#0000ff'); late.position.y = t > 11 ? 3 : 2; arm.rotation.z = t * 0.2"), seconds=12, fps=4, stills=[0, 6])
        report = self.draw()
        piece = report["pieces"][1]
        self.assertRegex(" ".join(piece["lost"]), "hue changes its color")
        self.assertRegex(" ".join(piece["lost"]), "arm changes size or shape")
        self.assertNotRegex(" ".join(piece["lost"]), "still|late")
        moving = {part["name"]: part["motion"] for part in piece["parts"] if "motion" in part}
        self.assertEqual(sorted(moving), ["toy_arm", "toy_late"])
        self.assertEqual((moving["toy_late"]["every"], len(moving["toy_late"]["frames"])), (0.25, 48))
        self.assertAlmostEqual(moving["toy_late"]["frames"][-1][1], 3, 3)
        self.assertEqual(next(part["color"] for part in piece["parts"] if part["name"] == "toy_hue"), [255, 0, 0], "it is handed over as it is at 0 s")
        self.assertLess(self.average("stills/play-6-carries.png", (0, 0.3, 0.3, 0.4))[2], self.average("stills/play-6-target.png", (0, 0.3, 0.3, 0.4))[2] - 5, "and shown that way")

    def test_a_shape_that_changes_is_said(self):
        """A file has one shape, and Three.js has many ways to change it."""
        body = ("const g = new THREE.Group(), part = (name, x, geometry = new THREE.BoxGeometry(1, 1, 1), more = {}) => { const m = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: '#808080', ...more })); m.name = name; m.position.set(x, 2, 0); g.add(m); return m };"
                "const bent = new THREE.BoxGeometry(1, 1, 1); bent.morphAttributes.position = [new THREE.Float32BufferAttribute(Array.from(bent.attributes.position.array, (v) => v * 2), 3)];"
                "const tinted = new THREE.BoxGeometry(1, 1, 1); tinted.setAttribute('color', new THREE.Float32BufferAttribute(new Array(72).fill(1), 3));"
                "const pushed = part('pushed', -3), rope = part('rope', -2, new THREE.BoxGeometry(1, 1, 1).toNonIndexed()), heart = part('heart', -1, bent), vine = part('vine', 0), sign = part('sign', 1, tinted, { vertexColors: true }), net = part('net', 3); part('still', 2); stage.imports('toy', g);")
        self.mock(scene(SUN + body, "pushed.geometry.attributes.position.setX(0, 0.5 + t).needsUpdate = true; if (t > 0) rope.geometry = new THREE.SphereGeometry(0.5 + t / 4, 12, 8).toNonIndexed(); if (t > 0) net.geometry.setIndex([0, 1, 2]); heart.morphTargetInfluences[0] = Math.sin(t); vine.geometry.setDrawRange(0, 24 + Math.round(t * 12)); sign.geometry.attributes.color.setX(0, 1 - t).needsUpdate = true"))
        lost = " ".join(self.draw()["pieces"][1]["lost"])
        for name in ("pushed", "rope", "heart", "vine", "net"):
            self.assertRegex(lost, f"{name} changes its shape")
        self.assertRegex(lost, "sign changes its color")
        self.assertNotIn("still", lost)

    def test_what_comes_late_is_in_the_file_where_its_path_begins(self):
        """It is placed only while it shows, so before that it is wherever the last moment left it. Its path and its file have to mean the same place."""
        crate = "const crate = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: '#806040' })); stage.imports('crate', crate);"
        fall = "crate.position.set(-4 + 2 * t, 8 - 3 * t, 0); crate.rotation.z = -t"
        for name, moves in (("hidden", f"crate.visible = t >= 1; if (t < 1) return; {fall}"), ("taken away", f"if (t < 1) {{ scene.remove(crate); return }} scene.add(crate); {fall}")):
            with self.subTest(name=name):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + crate, moves), seconds=3, stills=[0, 1.5, 2.5])
                part = self.draw()["pieces"][1]["parts"][0]
                first, last = part["motion"]["frames"][0], part["motion"]["frames"][-1]
                for a, b in zip(mockup.facts(self.folder)["parts"][0]["center"], first):
                    self.assertAlmostEqual(a, b, 2)
                self.assertEqual(part["shown"], [[1, 3]])
                t = 35 / 12
                for a, b in zip(last, (-4 + 2 * t, 8 - 3 * t, 0)):
                    self.assertAlmostEqual(a, b, 3, "where it is when it shows")

    def test_what_only_another_shot_shows_is_in_the_file(self):
        """The gameplay camera looks into a hut, so its front is left out of that shot. It is a part of the hut all the same."""
        hut = ("const hut = new THREE.Group(), wall = (name, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(4, 4, 0.2), new THREE.MeshStandardMaterial({ color: '#806040' })); m.name = name; m.position.set(0, 2, z); return m };"
               "const back = wall('back', -2), front = wall('front', 2), door = wall('door', 2.4), never = wall('never', 3); hut.add(back, front, never); stage.imports('hut', hut); stage.imports('door', door); never.visible = false;")
        shots = {"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}, "outside": {"fov": 50, "position": [6, 4, 8], "look_at": [0, 2, 0]}}
        self.mock(scene(SUN + hut, "front.visible = door.visible = shot !== 'play'").replace("({ t, camera })", "({ t, camera, shot })"), shots=shots)
        report = self.draw()
        self.assertEqual(sorted(part["name"] for part in mockup.facts(self.folder)["parts"]), ["door", "hut_back", "hut_front"])
        self.assertTrue(self.rows["roblox.importable"]["ok"], self.rows["roblox.importable"]["findings"])
        self.assertRegex(" ".join(piece(report, "hut")["lost"]), "front is hidden in play and seen in another shot")
        self.assertRegex(" ".join(piece(report, "door")["lost"]), "is hidden in play and seen in another shot")
        self.assertTrue(all("shown" not in part for name in ("hut", "door") for part in piece(report, name)["parts"]), "a script would hide it for good")

    def test_what_has_no_size_at_the_start_is_said(self):
        """The file has everything as it is at 0 s, and a crystal that grows out of nothing is nothing there. It is no flat sheet."""
        grow = "const make = (name, x) => { const m = new THREE.Mesh(new THREE.OctahedronGeometry(1), new THREE.MeshStandardMaterial({ color: '#80c0ff' })); m.position.set(x, 2, 0); return stage.imports(name, m) }; const crystal = make('crystal', -2), plant = make('plant', 2);"
        self.mock(scene(SUN + BOX + grow, "crystal.scale.setScalar(t); plant.scale.y = t"))
        self.draw()
        for name in ("crystal", "plant"):
            self.assertRegex(" ".join(self.rows["roblox.importable"]["findings"]), f"{name}: has no size at 0 s")
        self.assertTrue(self.rows["roblox.volume"]["ok"], self.rows["roblox.volume"]["findings"])

    def test_a_turn_is_handed_over_through_a_stretched_part(self):
        body = "const g = new THREE.Group(); const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: '#808080' })); m.rotation.z = 0.5; m.scale.set(1, 3, 1); const mid = new THREE.Group(); mid.scale.set(2, 1, 1); mid.add(m); g.add(mid); g.position.y = 2; stage.imports('arm', g)"
        self.mock(scene(SUN + body, "g.rotation.y = t"))
        x, y, z, w = self.draw()["pieces"][1]["parts"][0]["motion"]["frames"][-1][3:]
        self.assertAlmostEqual(2 * __import__("math").atan2(y, w), 11 / 12, 2)
        self.assertLess(abs(x) + abs(z), 0.002)
        self.assertTrue(self.rows["roblox.lost"]["ok"], self.rows["roblox.lost"]["findings"])

    def test_a_part_that_casts_no_shadow_still_stands_in_one(self):
        roof = ("const roof = new THREE.Mesh(new THREE.BoxGeometry(8, 0.2, 8), new THREE.MeshStandardMaterial({ color: '#888888' })); roof.position.y = 5; stage.context('roof', roof);"
                "const sun = new THREE.DirectionalLight('#ffffff', 3); sun.position.set(0, 9, 0.5); sun.castShadow = true; stage.rebuilt('sun', sun, { as: 'Lighting' });"
                "const m = new THREE.Mesh(new THREE.BoxGeometry(3, 1, 3), new THREE.MeshStandardMaterial({ color: '#ffffff' })); m.position.y = 1; stage.imports('crate', m, { set: { CastShadow: %s } })")
        seen = []
        for cast in ("true", "false"):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.mock(scene(roof % cast))
            self.draw()
            seen.append(sum(self.average("stills/play-0-carries.png", (0.4, 0.5, 0.2, 0.2))))
        self.assertAlmostEqual(*seen, delta=6)

    def test_a_group_filled_after_it_was_declared_casts_its_shadow(self):
        """Declaring gives the group back, so filling it afterwards reads naturally. A piece inside it may also be declared after it."""
        make = ("const sun = new THREE.DirectionalLight('#ffffff', 3); sun.position.set(0, 9, 0.5); sun.castShadow = true; stage.rebuilt('sun', sun, { as: 'Lighting' });"
                "const floor = new THREE.Mesh(new THREE.BoxGeometry(12, 0.2, 12), new THREE.MeshStandardMaterial({ color: '#ffffff' })); stage.context('floor', floor);"
                "const g = new THREE.Group(), fill = () => { const m = new THREE.Mesh(new THREE.BoxGeometry(3, 0.2, 3), new THREE.MeshStandardMaterial({ color: '#888888' })); m.position.y = 3; g.add(m) };")
        seen = []
        for calls in ("fill(); stage.imports('table', g)", "stage.imports('table', g); fill()", "fill(); stage.imports('table', g); stage.imports('top', g.children[0])"):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.mock(scene(make + calls))
            self.draw()
            seen.append([self.pixels(f"stills/play-0-{view}.png") for view in ("target", "carries")])
        self.assertTrue(seen[0] == seen[1] == seen[2], "one of them casts no shadow")

    def test_what_its_settings_say_is_drawn_too(self):
        """The second picture is what somebody builds towards, so it shows what is handed over."""
        ball = "const ball = new THREE.Mesh(new THREE.SphereGeometry(0.8, 24, 16), new THREE.MeshStandardMaterial({ color: '#ff0000' })); ball.position.set(0, 2, -3); stage.context('ball', ball);"
        pane = "const pane = new THREE.Mesh(new THREE.BoxGeometry(2, 4, 0.2), new THREE.MeshPhysicalMaterial({ color: '#cfe8ff', transmission: 1, roughness: 0.05 })); pane.position.y = 2; stage.imports('pane', pane, { set: { Material: 'Glass'SET } });"
        side = "const side = (name, x, set) => { const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ color: '#808080' })); m.position.set(x, 2, 0); stage.imports(name, m, { set }) }; side('green', -2.5, { Color: '#20c040' }); side('ghost', 2.5, { Transparency: 1 });"
        self.mock(scene(SUN + ball + pane.replace("SET", ", Transparency: 0.7") + side))
        self.draw()
        red, green, _ = self.average("stills/play-0-carries.png", (0.48, 0.46, 0.04, 0.08))
        self.assertGreater(red, green + 40, "the ball shows through the glass")
        self.assertEqual(self.rows["roblox.lost"]["findings"], [])
        red, green, _ = self.average("stills/play-0-carries.png", (0.29, 0.46, 0.03, 0.08))
        self.assertGreater(green, red + 60, "the green one is green")
        behind, ghost = (self.average("stills/play-0-carries.png", (x, 0.46, 0.03, 0.08)) for x in (0.9, 0.68))
        for a, b in zip(behind, ghost):
            self.assertAlmostEqual(a, b, delta=3, msg="nobody sees what is all clear")
        self.mock_again(scene(SUN + ball + pane.replace("SET", "")))
        self.draw()
        self.assertRegex(" ".join(self.rows["roblox.lost"]["findings"]), "pane: lets light through.*Transparency")

    def test_neon_is_one_plain_color(self):
        """It has no strength of its own, so three that glow more and less are three alike in Roblox."""
        body = "for (const [name, x, strength] of [['strong', -2, 4], ['plain', 0, 1], ['weak', 2, 0.4]]) { const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ emissive: '#ff6a00', emissiveIntensity: strength })); m.position.set(x, 2, 0); stage.imports(name, m, { set: { Material: 'Neon' } }) }"
        self.mock(scene(SUN + body))
        self.draw()
        for x in (0.31, 0.485, 0.66):
            for a, b in zip(self.average("stills/play-0-carries.png", (x, 0.46, 0.03, 0.06)), (255, 106, 0)):
                self.assertAlmostEqual(a, b, delta=3)
        said = self.rows["roblox.lost"]["findings"]
        self.assertEqual([line.split(":")[0] for line in said], ["strong", "weak"])
        self.assertRegex(said[0], "4 times.*Neon")

    def test_a_glow_is_set_for_the_color_under_it(self):
        """Roblox adds glow to the light and multiplies the sum by the color. Three.js adds glow whatever the color is."""
        glow = ("const m = new THREE.Mesh(new THREE.BoxGeometry(6, 6, 1), new THREE.MeshStandardMaterial({ %s, emissive: '#ffffff', emissiveIntensity: 0.5, emissiveMap: stage.texture(16, () => [1, 1, 1]) }));"
                "m.position.y = 2; stage.imports('rune', m)")
        linear = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        middle = (0.45, 0.45, 0.1, 0.1)
        for under, color in (("map: stage.texture(16, () => [0.5, 0.35, 0.3])", (0.5, 0.35, 0.3)), ("color: '#334455'", (0.2, 4 / 15, 1 / 3))):
            with self.subTest(under=under):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(glow % under))
                surface = self.draw()["pieces"][0]["parts"][0]["surface"]
                for share, own in zip(surface["EmissiveTint"], color):
                    self.assertAlmostEqual(surface["EmissiveStrength"] * linear(share / 255) * linear(own), 0.5, delta=0.02)
                for a, b in zip(self.average("stills/play-0-target.png", middle), self.average("stills/play-0-carries.png", middle)):
                    self.assertAlmostEqual(a, b, delta=4)
                self.assertTrue(self.rows["roblox.lost"]["ok"], self.rows["roblox.lost"]["findings"])
        shutil.rmtree(self.folder)
        self.mock(scene(glow % "map: stage.texture(16, () => [0, 0, 0])"))
        self.draw()
        self.assertLess(max(self.average("stills/play-0-carries.png", middle)), 10, "nothing glows on black in Roblox")
        self.assertRegex(" ".join(self.rows["roblox.lost"]["findings"]), "rune.*glow.*color")

    def test_a_picture_and_a_model_beside_the_scene_come_across(self):
        self.mock("""import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
export default async function build({ THREE, stage }) {
  %s
  const map = await new THREE.TextureLoader().loadAsync(new URL('./pictures/rock face.png', import.meta.url).href)
  map.colorSpace = THREE.SRGBColorSpace
  const rock = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), new THREE.MeshStandardMaterial({ map }))
  rock.position.y = 2
  stage.imports('rock', rock)
  const lamp = (await new GLTFLoader().loadAsync(new URL('./lamp.glb', import.meta.url).href)).scene
  lamp.position.set(2, 1, 0)
  stage.imports('lamp', lamp)
}""" % SUN)
        (self.folder / "pictures").mkdir()
        (self.folder / "pictures" / "rock face.png").write_bytes(fx.png(32, 32, (10, 200, 30, 255)))
        (self.folder / "lamp.glb").write_bytes(fx.glb([{"name": "glass", "primitives": [{**fx.box(), "images": {"baseColorTexture": fx.png(16, 16, (250, 240, 10, 255))}}]}]))
        report = self.draw()
        self.assertLessEqual({"pictures/rock face.png", "lamp.glb"}, set(report["sources"]))
        self.assertTrue(self.rows["mockup.repeatable"]["ok"])
        parts = {part["name"]: part for part in mockup.facts(self.folder)["parts"]}
        self.assertEqual(sorted(parts), ["lamp", "rock"])
        self.assertEqual([round(v, 3) for v in parts["lamp"]["center"]], [2.5, 1.5, 0.5])
        self.assertEqual([round(v) for v in self.average("textures/rock_color.png")], [10, 200, 30])
        self.assertEqual([round(v) for v in self.average("textures/lamp_color.png")], [250, 240, 10])

    def test_a_picture_in_the_settings_of_an_import(self):
        self.mock(scene(SUN + BOX.replace("stage.imports('block', box)", "stage.imports('block', box, { set: { TextureContent: stage.texture(16, () => [1, 0, 0]) } })")))
        told = piece(self.draw(), "block")
        self.assertEqual((told["set"], told["parts"][0]["properties"]), ({"TextureContent": "textures/block_texturecontent.png"},) * 2, "the part is what somebody sets up in Studio")
        self.assertEqual([round(v) for v in self.average("textures/block_texturecontent.png")], [255, 0, 0])

    def test_a_picture_for_a_mesh_lies_the_way_its_maps_do(self):
        two = "const two = () => stage.texture(16, (u, v) => v > 0.5 ? [1, 0, 0] : [0, 0, 1]);"
        self.mock(scene(SUN + two + BOX.replace("color: '#c04020'", "map: two()").replace("stage.imports('block', box)", "stage.imports('block', box, { set: { TextureContent: two() } })")))
        self.draw()
        self.assertTrue(self.pixels("textures/block_color.png") == self.pixels("textures/block_texturecontent.png"))

    def test_a_moving_import_hands_over_where_it_goes(self):
        self.mock(scene(SUN + BOX, "stage.scene.getObjectByName('block').position.y = 2 + t"))
        report = self.draw()
        motion = report["pieces"][1]["parts"][0]["motion"]
        self.assertEqual((motion["every"], len(motion["frames"])), (0.0833, 12), "one for each frame of the clip")
        self.assertEqual([round(v, 2) for v in motion["frames"][0][:3]], [0, 2, 0])
        self.assertAlmostEqual(motion["frames"][-1][1], 2 + 11 / 12, 3)


FIRE = """
const fire = new THREE.Mesh(new THREE.PlaneGeometry(2, 3), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.%s, uniforms: { t: { value: 0 } },
  vertexShader: 'varying vec2 p; void main() { p = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: 'varying vec2 p; uniform float t; void main() { float d = length((p - 0.5) * vec2(2.0, 2.0)); float a = smoothstep(0.8, 0.1, d + 0.12 * sin(p.y * 14.0 - t * 9.0)); gl_FragColor = vec4(%s, a); }' }))
fire.position.set(0, 2, 0)
"""


class Flipbooks(Page):
    def test_an_effect_close_by_is_drawn_from_above_and_from_below(self):
        """Its picture stands upright, so a part of it can be behind a camera that looks down on it from nearby."""
        disc = ("const disc = new THREE.Mesh(new THREE.CircleGeometry(1.5, 48), new THREE.MeshBasicMaterial({ color: '#ff0000', transparent: true, depthWrite: false })); disc.position.y = 2; scene.add(disc);"
                "stage.flipbook('disc', disc, { size: [8, 8], center: [0, 2, 0], columns: 1, rows: 1, seconds: 1, sheet: 512, blend: 'alpha', set: { ZOffset: OFFSET } });")
        for eye in ([0, 4.6, 1.5], [0, -0.6, 1.5]):
            for offset in (0, 0.5):
                with self.subTest(eye=eye, offset=offset):
                    shutil.rmtree(self.folder, ignore_errors=True)
                    self.mock(scene(SUN + BOX.replace("0, 2, 0", "9, 0, -3") + disc.replace("OFFSET", str(offset)), "disc.rotation.y = Math.atan2(camera.position.x, camera.position.z)"),
                              shots={"play": {"fov": 60, "position": eye, "look_at": [0, 2, 0]}}, stills=[0])
                    self.draw()
                    wanted, baked = (sum(r > 200 and b < 60 for line in self.pixels(f"stills/play-0-{view}.png")[2] for r, _, b in line) for view in ("target", "carries"))
                    self.assertGreater(wanted, 2000)
                    self.assertAlmostEqual(baked / wanted, 1, delta=0.03)

    def test_a_one_shot_has_its_frames_where_roblox_plays_them(self):
        """OneShot divides a particle's life evenly by the number of frames, so the last frame begins before the end and is no copy of it."""
        self.mock(scene(SUN + BOX + self.DOT % "mode: 'OneShot'", self.ROUND), seconds=2, stills=[0])
        self.assertEqual(self.draw()["flipbooks"][0]["fps"], 10, "16 frames in 1.6 seconds")

    def test_an_effect_the_scene_takes_away_is_gone(self):
        self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 0, -3") + self.DOT % "mode: 'Loop'", self.ROUND + "; t < 0.5 ? scene.add(ring) : scene.remove(ring)"), stills=[0.25, 0.75])
        report = self.draw()
        self.assertEqual([bool(self.where(f"stills/play-{at}-{view}.png")) for at in ("0.25", "0.75") for view in ("target", "carries")], [True, True, False, False])
        self.assertEqual(piece(report, "dot")["shown"], [[0, 0.5]])
        self.assertEqual(self.rows["roblox.lost"]["findings"], [], "when it is there says it all")

    def test_a_z_offset_puts_it_in_front_the_way_an_emitter_does(self):
        """Behind a board, and drawn over it, no larger than it would be in its own place."""
        board = "const board = new THREE.Mesh(new THREE.BoxGeometry(6, 6, 0.2), new THREE.MeshBasicMaterial({ color: '#0000ff' })); board.position.set(0, 2, 1); stage.imports('board', board);"
        disc = "const disc = new THREE.Mesh(new THREE.CircleGeometry(1, 48), new THREE.MeshBasicMaterial({ color: '#ff0000', transparent: true })), all = new THREE.Group(); all.position.y = 2; all.add(disc); scene.add(all);"
        wide = {}
        for offset in (0, 2):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.mock(scene(SUN + board + disc + f"stage.flipbook('disc', all, {{ size: [3, 3], center: [0, 2, 0], columns: 1, rows: 1, seconds: 1, sheet: 512, blend: 'alpha', set: {{ ZOffset: {offset} }} }});"),
                      shots={"play": {"fov": 40, "position": [0, 2, 9], "look_at": [0, 2, 0]}}, stills=[0])
            self.draw()
            width, height, lines = self.pixels("stills/play-0-carries.png")
            wide[offset] = sum(r > 200 and b < 60 for r, _, b in lines[height // 2]) / width
        self.assertEqual(wide[0], 0, "the board hides it")
        self.assertAlmostEqual(wide[2], 2 / (2 * 9 * 0.36397 * 16 / 9), 2, "as wide as two studs nine studs away")

    def test_settings_of_its_own_and_the_flicker_of_a_light_are_in_the_report(self):
        self.mock(scene(SUN + BOX + FIRE % ("AdditiveBlending", "0.9, 0.35, 0.05") + "stage.flipbook('flame', fire, { size: [2, 3], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.5, sheet: 256, set: { ZOffset: 1.5 } });"
                        "const light = new THREE.PointLight('#ff8800', 40); stage.rebuilt('firelight', light, { as: 'PointLight' }); const lamp = new THREE.PointLight('#ffffff', 5); stage.rebuilt('lamp', lamp, { as: 'PointLight' });",
                        "light.intensity = 40 * (1 + 0.5 * Math.sin(t * Math.PI)); lamp.visible = t < 1"), seconds=2, fps=12)
        report = self.draw()
        self.assertEqual(report["flipbooks"][0]["set"], {"ZOffset": 1.5})
        strength = {piece["name"]: piece.get("strength") for piece in report["pieces"]}
        self.assertIsNone(strength["sun"], "it is steady")
        self.assertEqual((strength["firelight"]["every"], len(strength["firelight"]["values"])), (0.0833, 24))
        for name, low in (("firelight", 1 / 3), ("lamp", 0)):  # the lamp is off for half of it
            values = strength[name]["values"]
            self.assertAlmostEqual(min(values), low, 2, name)
            self.assertEqual(max(values), 1, "a share of its strongest moment, so nothing ever goes past what set says")

    def test_a_baked_flame_looks_like_the_flame(self):
        for blend, color, kind in (("AdditiveBlending", "0.9, 0.35, 0.05", "add"), ("NormalBlending", "0.3, 0.5, 0.8", "alpha")):
            with self.subTest(blend=kind):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX.replace("0, 2, 0", "3, 1, -2") + FIRE % (blend, color) + f"stage.flipbook('flame', fire, {{ size: [2, 3], center: [0, 2, 0], columns: 4, rows: 4, seconds: 0.698, blend: '{kind}', sheet: 512 }})",
                                "fire.material.uniforms.t.value = t"), shots={"play": {"fov": 40, "position": [0, 2, 9], "look_at": [0, 2, 0]}}, stills=[0.3])
                report = self.draw()
                book = report["flipbooks"][0]
                self.assertEqual((book["frames"], book["sheet"], book["cropped"] < 0.05), (16, [512, 512], True))
                self.assertLess(book["seam"], 2)
                self.assertTrue(self.rows["roblox.flipbook"]["ok"] and self.rows["look.flipbook"]["ok"], self.rows["look.flipbook"]["findings"])
                box = (0.35, 0.2, 0.3, 0.6)
                wanted, baked = self.average("stills/play-0.3-target.png", box), self.average("stills/play-0.3-carries.png", box)
                for a, b in zip(wanted, baked):
                    self.assertAlmostEqual(a, b, delta=6, msg=f"target {wanted} against baked {baked}")

    DOT = ("const dot = new THREE.Mesh(new THREE.CircleGeometry(0.35, 24), new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, depthWrite: false })), ring = new THREE.Group(); ring.position.y = 2; ring.add(dot); scene.add(ring);"
           "stage.flipbook('dot', ring, { size: [3, 3], center: [0, 2, 0], columns: 4, rows: 4, seconds: 1.6, sheet: 512, blend: 'alpha', %s });")
    ROUND = "dot.position.set(Math.cos(t * Math.PI / 0.8), Math.sin(t * Math.PI / 0.8), 0)"

    def where(self, name):
        """The middle of everything white in a picture, or None."""
        found = [(x, y) for y, line in enumerate(self.pixels(name)[2]) for x, pixel in enumerate(line) if min(pixel) > 100]
        return tuple(sum(values) / len(found) for values in zip(*found)) if found else None

    def test_frames_play_in_the_order_roblox_plays_them(self):
        """A dot goes round in a circle, so where it is says which frame is up."""
        seen, near = {}, lambda a, b: abs(a[0] - b[0]) + abs(a[1] - b[1]) < 4
        for mode in ("Loop", "OneShot", "PingPong", "Random"):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 0, -3") + self.DOT % f"mode: '{mode}'", self.ROUND), seconds=3, stills=[0, 0.35, 0.8, 1.2, 2, 2.45])
            self.draw()
            self.assertTrue(self.rows["mockup.repeatable"]["ok"], mode)
            seen[mode] = [self.where(f"stills/play-{at}-carries.png") for at in ("0", "0.35", "0.8", "1.2", "2", "2.45")]
        true = [self.where(f"stills/play-{at}-target.png") for at in ("0", "0.35", "0.8", "1.2", "2", "2.45")]
        for a, b in zip(seen["Loop"], true):
            self.assertTrue(near(a, b), seen)
        for a, b in zip(seen["OneShot"][:4], true):
            self.assertTrue(near(a, b), seen)
        self.assertEqual(seen["OneShot"][4:], [None, None], "it plays once and is gone")
        self.assertTrue(near(seen["PingPong"][3], true[3]) and near(seen["PingPong"][4], true[3]), "there and back again: 0.4 s after the turn is where it was 0.4 s before it")
        self.assertGreater(sum(not near(a, b) for a, b in zip(seen["Random"], true)), 3, "a random order is not the order of a loop")

    def test_an_effect_the_scene_hides_is_hidden_in_both_pictures(self):
        """A shot without the fire, to look at the metal, must not show the fire Roblox would play."""
        shots = {name: {"fov": 40, "position": [0, 2, 9], "look_at": [0, 2, 0]} for name in ("play", "plain", "bare")}
        self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 0, -3") + "const holder = new THREE.Group(); scene.add(holder);" + self.DOT.replace("scene.add(ring)", "holder.add(ring)") % "mode: 'Loop'",
                        self.ROUND + "; ring.visible = shot !== 'plain'; holder.visible = shot !== 'bare'").replace("({ t, camera })", "({ t, camera, shot })"), shots=shots, stills=[0.35])
        self.draw()
        self.assertTrue(all(self.where(f"stills/play-0.35-{view}.png") for view in ("target", "carries")))
        self.assertEqual([(name, view) for name in ("plain", "bare") for view in ("target", "carries") if self.where(f"stills/{name}-0.35-{view}.png")], [])

    def test_clear_pixels_beside_the_effect_have_its_color(self):
        """An emitter blurs the sheet a little as it draws it, and black under the clear pixels would give everything a dark edge."""
        self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 0, -3") + self.DOT % "mode: 'Loop'", self.ROUND), stills=[0])
        self.draw()
        white, dot = sum(min(pixel) == 255 for line in self.pixels("flipbooks/dot.png")[2] for pixel in line) / 16, 3.14 * (0.35 * 120 / 3) ** 2
        self.assertGreater(white, dot * 1.4)

    def test_a_loop_that_jumps_is_pointed_at(self):
        for fade, words in (("fade: 0", ["dot jumps when it loops"]), ("mode: 'Loop'", [])):
            with self.subTest(fade=fade):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 0, -3") + self.DOT % fade, "dot.position.x = t * 0.6 - 1"), stills=[0])
                self.draw()
                self.assertEqual([line.split(":")[0] for line in self.rows["look.flipbook"]["findings"]], words)

    def test_a_loop_that_closes_by_itself_is_left_as_it_is(self):
        """Blending its end into its start would only blur it, so that is for what does not come round on its own."""
        for moves, begins in ((self.ROUND, 0), ("dot.position.x = t * 0.6 - 1", 0.4)):
            with self.subTest(moves=moves):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 0, -3") + self.DOT % "mode: 'Loop'", moves), stills=[0])
                self.assertEqual(self.draw()["flipbooks"][0]["begins"], begins)

    def test_light_brighter_than_white_is_given_back_by_the_emitter(self):
        self.mock(scene(SUN + BOX.replace("0, 2, 0", "3, 1, -2") + FIRE % ("AdditiveBlending", "vec3(3.0, 1.5, 0.3)") + "stage.flipbook('flame', fire, { size: [2, 3], center: [0, 2, 0], columns: 4, rows: 4, seconds: 0.698, sheet: 512 })",
                        "fire.material.uniforms.t.value = t"), shots={"play": {"fov": 40, "position": [0, 2, 9], "look_at": [0, 2, 0]}}, stills=[0.3])
        self.assertAlmostEqual(self.draw()["flipbooks"][0]["peak"], 3, delta=0.2)
        box = (0.42, 0.35, 0.16, 0.3)
        for a, b in zip(self.average("stills/play-0.3-target.png", box), self.average("stills/play-0.3-carries.png", box)):
            self.assertAlmostEqual(a, b, delta=6)

    def test_a_sheet_is_lit_as_the_picture_it_belongs_to(self):
        """What only the target look has and what stands in for it never shine together, so a sheet that gets both is too bright."""
        lights = ("const glow = new THREE.AmbientLight('#ffffff', 0.5), lamp = new THREE.AmbientLight('#ffffff', 1.5); stage.targetOnly('glow', glow, { standIn: 'the lamp' }); stage.rebuilt('lamp', lamp, { as: 'Lighting', only: 'carries' });"
                  "const puff = (x) => { const m = new THREE.Mesh(new THREE.CircleGeometry(1, 48), new THREE.MeshLambertMaterial({ color: '#909090', transparent: true })); m.position.set(x, 2, 0); return m }, there = puff(1.5); there.material.transparent = false; stage.context('there', there);"
                  "stage.flipbook('smoke', puff(-1.5), { size: [3, 3], center: [-1.5, 2, 0], columns: 1, rows: 1, seconds: 1, sheet: 256, blend: 'alpha' ONLY });")
        smoke, beside = (0.367, 0.45, 0.04, 0.1), (0.593, 0.45, 0.04, 0.1)
        self.mock(scene(lights.replace("ONLY", "")), stills=[0])
        self.draw()
        for a, b in zip(self.average("stills/play-0-target.png", smoke), self.average("stills/play-0-carries.png", smoke)):
            self.assertAlmostEqual(a, b, delta=4, msg="the smoke of the target look")
        self.mock_again(scene(lights.replace("ONLY", ", only: 'carries'")), stills=[0])
        self.draw()
        for a, b in zip(self.average("stills/play-0-carries.png", beside), self.average("stills/play-0-carries.png", smoke)):
            self.assertAlmostEqual(a, b, delta=4, msg="a stand in is lit like what stands beside it in the second picture")

    def test_a_flipbook_can_stand_in_for_what_stays_behind(self):
        self.mock(scene(SUN + BOX.replace("0, 2, 0", "3, 1, -2") + FIRE % ("AdditiveBlending", "0.9, 0.35, 0.05")
                        + "stage.flipbook('flame', fire, { size: [2, 3], center: [0, 2, 0], columns: 4, rows: 4, seconds: 0.698, sheet: 512, only: 'carries' })", "fire.material.uniforms.t.value = t"),
                  shots={"play": {"fov": 40, "position": [0, 2, 9], "look_at": [0, 2, 0]}}, stills=[0.3])
        report = self.draw()
        box = (0.35, 0.2, 0.3, 0.6)
        target, carries = self.average("stills/play-0.3-target.png", box), self.average("stills/play-0.3-carries.png", box)
        self.assertGreater(carries[0], target[0] + 15, "the stand in belongs in the second picture only")
        self.assertEqual([piece.get("only") for piece in report["pieces"] if piece["name"] == "flame"], ["carries"])

    def test_a_stand_in_leaves_the_target_look_alone(self):
        own = "scene.fog = new THREE.FogExp2('#ff8800', 0.12); stage.targetOnly('mist', scene.fog, { standIn: 'an Atmosphere' }); stage.sky('day', { strength: 2 });"
        other = "stage.rebuilt('haze', new THREE.Fog('#0044ff', 1, 9), { as: 'Atmosphere', only: 'carries' });"
        looks = {}
        for name, body in (("alone", own), ("both", own + other)):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.mock(scene(BOX + body))
            self.draw()
            looks[name] = [self.average(f"stills/play-0-{view}.png", (0.46, 0.35, 0.08, 0.3)) for view in ("target", "carries")]
        self.assertEqual(looks["alone"][0], looks["both"][0], "a stand in changed the target look")
        self.assertGreater(looks["both"][1][2], looks["alone"][1][2] + 20, "and it belongs in the second picture")

    def test_points_are_as_big_in_the_sheet_as_in_the_picture(self):
        points = ("const at = Array.from({ length: 40 }, (_, i) => [(i % 8) * 0.3 - 1.05, Math.floor(i / 8) * 0.5 + 1, 0]).flat(), sparks = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(at, 3)), MATERIAL);"
                  "scene.add(sparks); stage.flipbook('sparks', sparks, { size: [3, 3], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.4, sheet: 512 })")
        look = "transparent: true, depthWrite: false, blending: THREE.AdditiveBlending"
        shader = ("new THREE.ShaderMaterial({ %s, uniforms: { wide: { value: 0.25 } }, vertexShader: 'uniform float wide; void main() { vec4 p = modelViewMatrix * vec4(position, 1.0); gl_PointSize = wide * 193.0 / -p.z; gl_Position = projectionMatrix * p; }',"
                  "fragmentShader: 'void main() { gl_FragColor = vec4(1.0, 0.5, 0.1, 1.0); }' })") % look
        for kind, material in (("falls off", f"new THREE.PointsMaterial({{ color: '#ff8020', size: 0.6, {look} }})"),
                               ("in pixels", f"new THREE.PointsMaterial({{ color: '#ff8020', size: 7, sizeAttenuation: false, {look} }})"), ("own shader", shader)):
            with self.subTest(kind=kind):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX.replace("0, 2, 0", "3, 1, -2") + points.replace("MATERIAL", material)), shots={"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}}, size=[640, 360], surroundings="#000000")
                self.draw()
                box = (0.35, 0.2, 0.3, 0.6)
                wanted, baked = self.average("stills/play-0-target.png", box)[0], self.average("stills/play-0-carries.png", box)[0]
                self.assertGreater(wanted, 8, "the points are plain to see")
                self.assertAlmostEqual(baked / wanted, 1, delta=0.15, msg=f"target {wanted} against baked {baked}")

    def test_what_turns_to_the_camera_is_baked_facing_it(self):
        flame = ("const flame = new THREE.Mesh(new THREE.PlaneGeometry(2, 3), new THREE.MeshBasicMaterial({ color: '#ff8020', transparent: true, depthWrite: false })); flame.position.y = 2; scene.add(flame);"
                 "stage.flipbook('flame', flame, { size: [3, 4], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.4, sheet: 512, blend: 'alpha', orientation: 'FacingCamera' });")
        for turn in ("flame.quaternion.copy(camera.quaternion)", "flame.lookAt(camera.position)", "camera.position.y += 0.01; flame.quaternion.copy(stage.camera.quaternion)"):
            with self.subTest(turn=turn):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX.replace("0, 2, 0", "4, 1, -2") + flame, turn), shots={"play": {"fov": 50, "position": [3, 8, 6], "look_at": [0, 2, 0]}}, surroundings="#000000")
                self.draw()
                box = (0.3, 0.05, 0.4, 0.9)
                wanted, baked = self.average("stills/play-0-target.png", box)[0], self.average("stills/play-0-carries.png", box)[0]
                self.assertAlmostEqual(baked / wanted, 1, delta=0.05, msg=f"target {wanted} against baked {baked}")

    def test_pixels_that_are_not_numbers_are_said_and_left_out(self):
        self.mock(scene(SUN + BOX + FIRE % ("AdditiveBlending", "vec3(0.9, 0.35, 0.05) * sqrt(0.5 - p.y)") + "stage.flipbook('flame', fire, { size: [2, 3], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.4 })"))
        book = self.draw()["flipbooks"][0]
        self.assertTrue(all(isinstance(book[key], (int, float)) for key in ("seam", "peak", "cropped")), book)
        self.assertRegex(" ".join(self.rows["look.flipbook"]["findings"]), "flame.*not numbers")

    def test_a_sheet_with_nothing_in_it_fails(self):
        self.mock(scene(SUN + BOX + FIRE % ("AdditiveBlending", "0.9, 0.35, 0.05") + "stage.flipbook('flame', fire, { size: [2, 3], center: [40, 2, 0], columns: 2, rows: 2, seconds: 0.4 })"))
        self.draw()
        self.assertRegex(" ".join(self.rows["roblox.flipbook"]["findings"]), "flame.*empty")

    def test_two_pieces_never_share_a_file(self):
        book = "stage.flipbook('%s', %s, { size: [2, 3], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.4, sheet: 128 });"
        self.mock(scene(SUN + BOX + FIRE % ("AdditiveBlending", "0.9, 0.35, 0.05") + "const other = fire.clone(); scene.add(other);" + book % ("火", "fire") + book % ("烟", "other")))
        files = [book["file"] for book in self.draw()["flipbooks"]]
        self.assertEqual(len(set(files)), 2, files)
        for file in files:
            self.assertTrue((self.folder / "out" / file).is_file())

    def test_an_effect_bigger_than_its_frame_is_called_cut_off(self):
        self.mock(scene(SUN + BOX + FIRE % ("AdditiveBlending", "0.9, 0.35, 0.05") + "stage.flipbook('flame', fire, { size: [1, 1], center: [0, 2, 0], columns: 2, rows: 2, seconds: 0.2 })"))
        self.draw()
        self.assertRegex(self.rows["look.flipbook"]["findings"][0], "flame.*cut off")


class Rebuilt(Page):
    """Whoever rebuilds a light, an emitter or a beam has only what is handed over."""

    def lost(self, name):
        return [line.split(": ", 1)[1] for line in self.rows["roblox.lost"]["findings"] if line.startswith(f"{name}: ")]

    def test_a_light_is_handed_over_as_the_gameplay_camera_sees_it(self):
        """Another shot may have a light of its own, and it is drawn last."""
        lamp = "const lamp = new THREE.PointLight('#ff8000', 30, 20); stage.rebuilt('lamp', lamp, { as: 'PointLight', set: { Brightness: 2 } });"
        near = {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}
        self.mock(scene(BOX + lamp, "lamp.color.set(shot === 'plain' ? '#ffffff' : '#ff8000'); lamp.position.set(shot === 'plain' ? 9 : 1, 3, 2)").replace("({ t, camera })", "({ t, camera, shot })"), shots={"play": near, "plain": near})
        told = piece(self.draw(), "lamp")
        self.assertEqual((told["color"], told["position"], told["moves"]), ([255, 128, 0], [1, 3, 2], False))
        self.assertEqual(self.lost("lamp"), [])

    def test_a_light_is_measured_by_its_strongest_moment(self):
        """A flash is dark at 0 s, and dark light has no color anybody could use."""
        lamp = "const lamp = new THREE.PointLight('#000000', 0, 20); stage.rebuilt('lamp', lamp, { as: 'PointLight', set: { Brightness: 5 } });"
        self.mock(scene(SUN + BOX + lamp, "const on = t > 0.5 ? Math.max(0, 1 - (t - 0.5) * 4) : 0; lamp.intensity = 40 * on - 1; lamp.color.set(on ? '#ff8000' : '#000000')"))
        told = piece(self.draw(), "lamp")
        self.assertAlmostEqual(told["three"]["intensity"], 40 * (1 - 4 / 12) - 1, 1)
        self.assertEqual(told["color"], [255, 128, 0])
        self.assertEqual((max(told["strength"]["values"]), min(told["strength"]["values"])), (1, 0))

    def test_a_light_that_moves_says_where_and_one_that_turns_says_what_it_points_at(self):
        lamps = ("const lamp = new THREE.PointLight('#ff8000', 30, 20); stage.rebuilt('lamp', lamp, { as: 'PointLight', set: { Brightness: 2 } });"
                 "const spot = new THREE.SpotLight('#ffffff', 30, 20, 0.5); spot.position.set(0, 6, 0); scene.add(spot.target); stage.rebuilt('spot', spot, { as: 'SpotLight', set: { Brightness: 2 } });"
                 "const still = new THREE.PointLight('#ff8000', 30, 20); stage.rebuilt('still', still, { as: 'PointLight', set: { Brightness: 2 } });")
        self.mock(scene(SUN + BOX + lamps, "lamp.position.set(-6 + 6 * t, 3, 1); spot.target.position.x = t"))
        report = self.draw()
        told = {name: piece(report, name) for name in ("lamp", "spot", "still")}
        self.assertEqual([told[name]["moves"] for name in told], [True, True, False])
        self.assertEqual((told["lamp"]["position"], told["lamp"]["motion"]["frames"][0], told["lamp"]["motion"]["frames"][-1]), ([-6, 3, 1], [-6, 3, 1], [-0.5, 3, 1]))
        self.assertEqual((told["lamp"]["motion"]["every"], len(told["lamp"]["motion"]["frames"])), (0.0833, 12))
        self.assertEqual((told["spot"]["motion"]["frames"][0], told["spot"]["motion"]["frames"][6]), ([0, 6, 0, 0, 0, 0], [0, 6, 0, 0.5, 0, 0]))
        self.assertIsNone(told["still"].get("motion"))
        self.assertEqual([self.lost(name) for name in told], [[], [], []], "a path says it all")

    def test_a_light_with_a_shape_says_which_way_it_faces(self):
        """It has no target. A panel in a ceiling would shine sideways."""
        panels = ("const panel = new THREE.RectAreaLight('#ffe0b0', 12, 4, 2), door = panel.clone(); panel.position.set(-6, 6, 0); panel.lookAt(-6, 0, 0); stage.rebuilt('panel', panel, { as: 'SurfaceLight', set: { Brightness: 3, Range: 16 } });"
                  "door.position.set(2, 2, 0); stage.rebuilt('door', door, { as: 'SurfaceLight', set: { Brightness: 3, Range: 16 } });")
        self.mock(scene(SUN + BOX + panels, "door.rotation.y = t"))
        report = self.draw()
        panel, door = piece(report, "panel"), piece(report, "door")
        self.assertEqual((panel["position"], panel.get("motion"), door["position"]), ([-6, 6, 0], None, [2, 2, 0]))
        for a, b in zip(panel["turn"], (-0.7071, 0, 0, 0.7071)):  # its front, which looks down the Z axis, looks down
            self.assertAlmostEqual(a, b, 3)
        self.assertEqual((door["turn"], door["motion"]["frames"][0]), ([0, 0, 0, 1], [2, 2, 0, 0, 0, 0, 1]))
        *at, x, y, z, w = door["motion"]["frames"][-1]
        self.assertAlmostEqual(2 * __import__("math").atan2(y, w), 11 / 12, 3)

    def test_something_to_see_in_the_group_of_a_light_is_named(self):
        """Only the light in it is handed over. The bulb is drawn in both pictures, and nobody makes it."""
        lamp = "const lamp = new THREE.Group(), bulb = new THREE.Mesh(new THREE.SphereGeometry(0.3), new THREE.MeshBasicMaterial()); bulb.name = 'bulb'; lamp.add(bulb, new THREE.PointLight('#ffee88', 30, 20)); stage.rebuilt('lamp', lamp, { as: 'PointLight', set: { Brightness: 2 } });"
        self.mock(scene(SUN + BOX + lamp))
        self.draw()
        self.assertRegex(" ".join(self.lost("lamp")), "only its light is handed over: declare bulb on its own")
        self.mock_again(scene(SUN + BOX + lamp + "stage.imports('bulb', bulb, { set: { Material: 'Neon' } });"))
        self.draw()
        self.assertEqual(self.lost("lamp"), [])

    def test_a_light_with_no_strength_of_its_own_is_said(self):
        """Studio would make it as weak as any new light, however strong it is here. How far it reaches is known when it has a distance."""
        def light(name, distance, more):
            return f"const {name} = new THREE.PointLight('#ff8000', 30, {distance}); stage.rebuilt('{name}', {name}, {{ as: 'PointLight'{more} }});"
        sky = "stage.rebuilt('sun and shade', new THREE.HemisphereLight('#ffffff', '#444444', 0.2), { as: 'Lighting' });"
        self.mock(scene(SUN + BOX + sky + light("neither", 0, "") + light("reach", 20, "") + light("bright", 0, ", set: { Brightness: 2 }") + light("both", 0, ", set: { Brightness: 2, Range: 12 }")))
        self.draw()
        said = {name: re.findall("has no (.*) in set", " ".join(self.lost(name))) for name in ("neither", "reach", "bright", "both", "sun and shade")}
        self.assertEqual(said, {"neither": ["Brightness and no Range"], "reach": ["Brightness"], "bright": ["Range"], "both": [], "sun and shade": []})

    def test_a_light_that_changes_color_or_is_never_on_is_said(self):
        lamps = "const lamp = new THREE.PointLight('#ff8000', 30, 20); stage.rebuilt('lamp', lamp, { as: 'PointLight' }); const dead = new THREE.PointLight('#ff8000', 0, 20); stage.rebuilt('dead', dead, { as: 'PointLight' });"
        self.mock(scene(SUN + BOX + lamps, "lamp.color.set(t < 0.5 ? '#ff8000' : '#0080ff')"))
        self.draw()
        self.assertRegex(" ".join(self.lost("lamp")), "changes its color")
        self.assertRegex(" ".join(self.lost("dead")), r"never on in play.*stage\.context")

    def test_the_end_of_a_long_mockup_counts_too(self):
        self.mock(scene(SUN + BOX + "const lamp = new THREE.PointLight('#ff8000', 30, 20); stage.rebuilt('lamp', lamp, { as: 'PointLight' });", "lamp.intensity = t > 28 ? 5 : 30; box.position.x = t > 28 ? 2 : 0"), seconds=30, fps=60, stills=[0])
        report = self.draw()
        self.assertEqual((min(piece(report, "lamp")["strength"]["values"]), piece(report, "block")["parts"][0]["motion"]["frames"][-1][0]), (0.167, 2))
        every, frames = (piece(report, "block")["parts"][0]["motion"][key] for key in ("every", "frames"))
        self.assertAlmostEqual(every * len(frames), 30, 1)

    def test_a_light_in_a_group_counts_as_that_light(self):
        post = "const post = new THREE.Group(); const bulb = new THREE.PointLight('#ffee88', 30, 20); bulb.position.set(0, 1, 0); post.position.set(3, 2, 0); post.add(bulb); stage.rebuilt('post', post, { as: 'PointLight' });"
        pair = "const pair = new THREE.Group(); pair.add(new THREE.PointLight('#ff0000', 9), new THREE.PointLight('#0000ff', 9)); stage.rebuilt('pair', pair, { as: 'PointLight' });"
        self.mock(scene(SUN + BOX + post + pair, "bulb.intensity = t < 0.5 ? 30 : 15"))
        report = self.draw()
        told = piece(report, "post")
        self.assertEqual((told["position"], told["color"], min(told["strength"]["values"])), ([3, 3, 0], [255, 238, 136], 0.5))
        self.assertRegex(" ".join(self.lost("pair")), "holds 2 lights, and a PointLight is one")

    def test_a_light_inside_something_else_is_named_when_the_look_needs_it(self):
        room = "const room = new THREE.Group(); room.add(new THREE.Mesh(new THREE.BoxGeometry(9, 0.1, 9), new THREE.MeshStandardMaterial()), new THREE.PointLight('#ff8800', 40), new THREE.PointLight('#ff8800', 40)); stage.context('room', room);"
        fire = "const fire = new THREE.Group(); fire.add(box.clone(), new THREE.PointLight('#ff8800', 40)); fire.children[0].name = 'coal'; stage.rebuilt('fire', fire, { as: 'ParticleEmitter', center: [0, 2, 0] });"
        dark = "const shed = new THREE.Group(), lamp = new THREE.PointLight('#ff8800', 40); shed.add(box.clone(), lamp); stage.context('shed', shed); const fill = new THREE.Group(); fill.add(new THREE.PointLight('#ff8800', 40), new THREE.PointLight('#ff8800', 40)); stage.context('fill', fill);"
        near = {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}
        self.mock(scene(SUN + BOX + room + fire + dark, "lamp.visible = shot === 'plain'").replace("({ t, camera })", "({ t, camera, shot })"), shots={"play": near, "plain": near})
        self.draw()
        self.assertRegex(" ".join(self.lost("room")), r"2 lights inside.*stage\.rebuilt, or with stage\.context")
        self.assertRegex(" ".join(self.lost("fire")), "a light inside")
        self.assertEqual((self.lost("shed"), self.lost("fill")), ([], []), "one is dark in play, and the other is nothing but lights to see by")

    def test_what_comes_and_goes_says_when(self):
        def points(name, more=""):
            return f"const {name} = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([0, 2, 0, 1, 3, 0], 3)), new THREE.PointsMaterial({{ size: 0.3 }})); stage.rebuilt('{name}', {name}, {{ as: 'ParticleEmitter', center: [0, 2, 0], set: {{ Rate: 5, Texture: 'rbxassetid://1' {more} }} }});"
        self.mock(scene(SUN + BOX + points("steady") + points("puffs") + points("burst", ", Enabled: false"), "puffs.visible = t > 0.24 && t < 0.49 || t > 0.74; burst.visible = t < 0.3"))
        report = self.draw()
        self.assertEqual([piece(report, name).get("shown") for name in ("steady", "puffs", "burst")], [None, [[0.25, 0.5], [0.75, 1]], [[0, 0.333]]])
        self.assertEqual([self.lost(name) for name in ("steady", "puffs", "burst")], [[], [], []], "when it is there says it all")

    SPARKS = "const sparks = new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([0, 2, 0, 1, 3, 0], 3)), new THREE.PointsMaterial({ size: 0.3, MORE }));"

    STRIP = "const strip = (name, more, look = {}, x = 0) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 4), new THREE.MeshBasicMaterial({ transparent: true, ...look })); m.position.set(x, 2, 0); if (more) stage.rebuilt(name, m, { as: 'Beam', from: [x, 0, 0], to: [x, 4, 0], ...more }); return m };"

    def test_an_effect_that_moves_says_where(self):
        """It goes along with whatever it hangs on, and nothing in Roblox does that by itself."""
        body = (self.STRIP + self.SPARKS.replace(", MORE", "") + "const comet = new THREE.Group(), turret = new THREE.Group(), field = (name, center, more) => { const m = sparks.clone(); stage.rebuilt(name, m, { as: 'ParticleEmitter', center, set: { Rate: 5, Texture: 'rbxassetid://1', ...more } }); return m };"
                "scene.add(comet, turret); const tail = field('tail', [0, 2, 0]); comet.add(tail); turret.position.y = 1; const ray = strip('ray'); ray.position.y = 2; turret.add(ray); stage.rebuilt('ray', ray, { as: 'Beam', from: [0, 1, 0], to: [0, 5, 0] });"
                "const shaft = strip('shaft', {}, {}, 3), blade = strip('blade', { across: [1, 0, 0] }, {}, -3), dust = field('dust', [0, 3, 0]), jet = field('jet', [0, 0, 0], { EmissionDirection: 'Front' }), late = field('late', [3.5, 2, 0]); field('still', [0, 2, 0]);")
        self.mock(scene(SUN + BOX + body, "comet.position.x = 4 * t; turret.rotation.z = t; shaft.rotation.y = t; blade.rotation.y = t; dust.rotation.y = t; jet.rotation.y = t; late.visible = t >= 0.5; late.position.x = late.visible ? 2 * (t - 0.5) : -7"))
        report = self.draw()
        told = {name: piece(report, name) for name in ("tail", "ray", "shaft", "blade", "dust", "jet", "late", "still")}
        self.assertEqual({name for name in told if told[name]["moves"]}, {"tail", "ray", "blade", "jet", "late"}, "a beam that turns to the camera, and dust that turns about the way it flies, are where they were")
        self.assertEqual({name for name in told if "motion" in told[name]}, {"tail", "ray", "blade", "jet", "late"})
        first, last = ({name: told[name]["motion"]["frames"][i] for name in ("tail", "ray", "blade", "jet", "late")} for i in (0, -1))
        self.assertEqual((first["tail"], last["tail"]), ([0, 2, 0], [3.6667, 2, 0]))
        self.assertEqual((first["ray"], last["ray"][:3]), ([0, 1, 0, 0, 0, 0, 1], [0, 1, 0]), "it turns about its lower end")
        for name, axis in (("ray", 5), ("blade", 4), ("jet", 4)):
            self.assertAlmostEqual(2 * __import__("math").atan2(last[name][axis], last[name][6]), 11 / 12, 2, name)
        self.assertEqual((first["late"], last["late"]), ([3.5, 2, 0], [4.3333, 2, 0]), "its path begins where it was declared, the first time anybody sees it, wherever it waited")
        self.assertEqual([self.lost(name) for name in told], [[]] * len(told), "a path says it all")

    def test_an_effect_that_swells_says_how_strong_it_is(self):
        body = (self.STRIP + self.SPARKS.replace("MORE", "transparent: true") + "const add = { blending: THREE.AdditiveBlending };"
                "const fades = strip('fades', {}, {}, -3), adds = strip('adds', {}, { color: '#000000', ...add }, -2), turns = strip('turns', {}, {}, -1); strip('steady', {}, { opacity: 0.4 }, 1);"
                "const two = new THREE.Group(), one = strip(), other = strip(); two.add(one, other); stage.rebuilt('two', two, { as: 'Beam', from: [0, 0, 0], to: [0, 4, 0] });"
                "stage.rebuilt('burst', sparks, { as: 'ParticleEmitter', center: [0, 2, 0], set: { Enabled: false, Texture: 'rbxassetid://1' } });")
        self.mock(scene(SUN + BOX + body, "fades.material.opacity = 0.2 + 0.6 * t; adds.material.color.setRGB(t, t / 2, 0); turns.material.color.set(t < 0.5 ? '#ff0000' : '#0000ff'); one.material.opacity = 1 - t; other.material.opacity = t; sparks.material.opacity = 1 - t"))
        report = self.draw()
        told = {name: piece(report, name) for name in ("fades", "adds", "turns", "steady", "two", "burst")}
        self.assertEqual({name for name in told if "strength" in told[name]}, {"fades", "adds"}, "each particle of a burst fades by itself, and so does each of several materials")
        self.assertEqual([(told[name]["strength"]["values"][0], told[name]["strength"]["values"][-1]) for name in ("fades", "adds")], [(0.267, 1), (0, 1)])
        self.assertEqual((told["adds"]["color"][0], told["adds"]["color"][2]), (245, 0), "the color of its strongest moment, and not the black it begins with")
        self.assertRegex(" ".join(self.lost("turns")), "changes its color")
        self.assertEqual([self.lost(name) for name in ("fades", "adds", "steady", "two", "burst")], [[]] * 5)

    def test_what_no_path_can_say_about_an_effect_is_named(self):
        body = (self.STRIP + "const tiles = { map: stage.texture(8, (u, v) => [u, v, 0]) }, coal = strip('coal', { as: 'Fire', from: undefined, to: undefined }), haze = strip('haze', { as: 'Smoke', from: undefined, to: undefined }), arc = strip('arc', {}, {}, -3), wide = strip('wide', {}, {}, -2), flow = strip('flow', {}, tiles, 1), known = strip('known', { set: { TextureSpeed: 0.5 } }, tiles, 2); strip('still', {}, tiles, 3);")
        self.mock(scene(SUN + BOX + body, "coal.material.opacity = haze.material.opacity = 1 - t; arc.geometry.attributes.position.setX(0, t).needsUpdate = true; wide.scale.x = 1 + t; flow.material.map.offset.y = known.material.map.offset.y = t"))
        self.draw()
        for name, words in (("coal", "a Fire has nothing that says how strong it is"), ("arc", "changes its shape"), ("wide", "changes size"), ("flow", "slides its picture.*TextureSpeed")):
            self.assertRegex(" ".join(self.lost(name)), words)
        self.assertEqual((self.lost("known"), self.lost("haze"), len(self.lost("still"))), ([], [], 1), "one map is shared, so the last one slides as well")

    def test_a_block_has_its_own_size_and_turn(self):
        """What else is in its group is not a part of it, and the box round a turned plank is no plank."""
        body = ("const wood = new THREE.MeshStandardMaterial({ color: '#806040' }), cart = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), wood), balloon = new THREE.Mesh(new THREE.SphereGeometry(0.5), wood); cart.position.set(0, 1, 3); balloon.position.y = 4; cart.add(balloon);"
                "stage.rebuilt('cart', cart, { as: 'Part' }); stage.imports('balloon', balloon); const plank = new THREE.Mesh(new THREE.BoxGeometry(3, 0.4, 1).translate(1.5, 0, 0), wood); plank.scale.x = 2; plank.rotation.set(0.3, 0.5, 0.6); stage.rebuilt('plank', plank, { as: 'Part' });"
                "const sign = new THREE.Mesh(new THREE.PlaneGeometry(2, 1), wood), bulb = new THREE.Mesh(new THREE.SphereGeometry(0.5), wood); sign.position.set(-4, 1, 0); bulb.position.y = 3; sign.add(bulb); stage.rebuilt('sign', sign, { as: 'Decal' }); stage.imports('bulb', bulb);")
        self.mock(scene(SUN + body))
        report = self.draw()
        cart, plank, sign = (piece(report, name) for name in ("cart", "plank", "sign"))
        self.assertEqual((sign["position"], sign["size"]), ([-4, 1, 0], [2, 1, 0]))
        self.assertEqual((cart["position"], cart["size"], cart.get("orientation")), ([0, 1, 3], [1, 1, 1], None))
        self.assertEqual(plank["size"], [6, 0.4, 1])
        # Roblox turns about Y, then X, then Z. That has to come to what Three.js did, about X, then Y, then Z.
        math = __import__("math")
        def turn(axis, angle):
            c, s, (a, b) = math.cos(angle), math.sin(angle), [(1, 2), (2, 0), (0, 1)][axis]
            return [[c if i == j != axis else 1 if i == j else -s if (i, j) == (a, b) else s if (i, j) == (b, a) else 0 for j in range(3)] for i in range(3)]
        product = lambda one, two: [[sum(one[i][k] * two[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        x, y, z = (math.radians(v) for v in plank["orientation"])
        roblox, three = product(product(turn(1, y), turn(0, x)), turn(2, z)), product(product(turn(0, 0.3), turn(1, 0.5)), turn(2, 0.6))
        for one, two in zip(sum(roblox, []), sum(three, [])):
            self.assertAlmostEqual(one, two, 2)
        for a, b in zip(plank["position"], (3 * row[0] for row in three)):
            self.assertAlmostEqual(a, b, 1)

    def test_settings_are_handed_over_in_one_form(self):
        given = ("{ Color: new THREE.Color('#ff8000'), Acceleration: new THREE.Vector3(0, 4, 0), SpreadAngle: '5, 10', Squash: [[0, 1], [1, 2]], Lifetime: [1, 2], Texture: './art/ember%20one.png', Orientation: 'VelocityParallel', LockedToPart: true }"
                 .replace("%20", " "))
        self.mock(scene(SUN + BOX + self.SPARKS.replace(", MORE", "") + f"stage.rebuilt('sparks', sparks, {{ as: 'ParticleEmitter', center: new THREE.Vector3(0, 1, 0), size: [2, 0, 2], set: {given} }});"
                        "stage.rebuilt('more', sparks.clone(), { as: 'ParticleEmitter', center: [0, 1, 0], set: { Texture: new URL('./art/ember one.png', import.meta.url).href } });"
                        "stage.rebuilt('win', sparks.clone(), { as: 'ParticleEmitter', center: [0, 1, 0], set: { Texture: 'art\\\\ember one.png' } });"
                        + "".join(f"stage.rebuilt('{name}', sparks.clone(), {{ as: 'ParticleEmitter', center: [0, 1, 0], set: {{ Texture: {value}, ZOffset: 2 }} }});" for name, value in (("number", "123456"), ("words", "' 123456 '"), ("known", "'rbxassetid://123456'")))))
        (self.folder / "art").mkdir()
        (self.folder / "art" / "ember one.png").write_bytes(fx.png(8, 8))
        report = self.draw()
        told = piece(report, "sparks")
        self.assertEqual(told["set"], {"Color": "#ff8000", "Acceleration": [0, 4, 0], "SpreadAngle": [5, 10], "Squash": [[0, 1], [1, 2]], "Lifetime": [1, 2], "Texture": "art/ember one.png", "Orientation": "VelocityParallel", "LockedToPart": True})
        self.assertEqual((told["position"], told["size"]), ([0, 1, 0], [2, 0, 2]), "where they are born, not where they are at 0 s")
        self.assertEqual([piece(report, name)["set"]["Texture"] for name in ("more", "win", "number", "words", "known")], ["art/ember one.png"] * 2 + ["rbxassetid://123456"] * 3)
        self.assertEqual(piece(report, "number")["set"]["ZOffset"], 2, "a number that is not a picture stays one")
        self.assertTrue(self.rows["roblox.rebuilt"]["ok"], self.rows["roblox.rebuilt"]["findings"])

    def test_settings_nobody_can_use_stop_the_render(self):
        for given, words in (("'Brightness 3'", "sparks: set is an object of properties"), ("3", "sparks: set is an object"), ("[1]", "sparks: set is an object"), ("null", "sparks: set is an object"),
                             ("{ Lifetime: { min: 1, max: 2 } }", "sparks: Lifetime in set"), ("{ Rate: () => 3 }", "sparks: Rate in set"), ("{ Rate: 0 / 0 }", "sparks: Rate in set.*number"),
                             ("{ Rate: 'lots' }", "sparks: Rate in set is a number"), ("{ Lifetime: 'NumberRange.new(5, 40)' }", "sparks: Lifetime in set is a number"),
                             ("{ Color: [1, 0.6, 0.2] }", "sparks: Color in set.*0 to 255"), ("{ Color: [300, 0, 0] }", "sparks: Color in set.*0 to 255")):
            with self.subTest(given=given):
                shutil.rmtree(self.folder, ignore_errors=True)
                self.mock(scene(SUN + BOX + self.SPARKS.replace(", MORE", "") + f"stage.rebuilt('sparks', sparks, {{ as: 'ParticleEmitter', center: [0, 1, 0], set: {given} }})"))
                self.assertRegex(self.stopped(), words + r"(?s:.*)scene\.js:")

    def test_the_picture_it_is_drawn_with_goes_along(self):
        """A map that only exists in the scene is of no use to an emitter in Studio."""
        soft = "map: stage.texture(16, (u, v) => { const k = Math.hypot(u - 0.5, v - 0.5) < 0.4 ? 1 : 0; return [k, k, k] }), color: '#ff8000'"
        named = "stage.rebuilt('embers', sparks.clone(), { as: 'ParticleEmitter', center: [0, 1, 0], set: { Texture: stage.texture(16, () => [1, 0, 0]) } });"
        self.mock(scene(SUN + BOX + self.SPARKS.replace("MORE", soft) + "stage.rebuilt('sparks', sparks, { as: 'ParticleEmitter', center: [0, 1, 0] });" + named + named.replace("'embers'", "'ash'")))
        report = self.draw()
        told = {name: piece(report, name) for name in ("sparks", "embers", "ash")}
        self.assertEqual((told["sparks"]["set"], told["sparks"]["color"]), ({"Texture": "textures/sparks_texture.png"}, [255, 128, 0]))
        self.assertEqual(told["embers"]["set"], told["ash"]["set"], "one file for the same picture")
        self.assertEqual([round(v) for v in self.average(told["embers"]["set"]["Texture"])], [255, 0, 0])
        self.assertTrue(self.rows["roblox.rebuilt"]["ok"], self.rows["roblox.rebuilt"]["findings"])
        self.assertEqual(self.lost("sparks"), [])

    def test_the_picture_of_an_effect_is_the_one_that_is_drawn(self):
        """The right way up, only the one out of a sheet that shows, and as light as it is drawn."""
        make = "const field = (name, map) => stage.rebuilt(name, new THREE.Points(new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([0, 2, 2], 3)), new THREE.PointsMaterial({ size: 2, map })), { as: 'ParticleEmitter', center: [0, 2, 0] }), two = () => stage.texture(16, (u, v) => v > 0.5 ? [1, 0, 0] : [0, 0, 1]);"
        pictures = ("field('leaf', two()); field('other', Object.assign(two(), { flipY: false })); stage.rebuilt('named', new THREE.Points(), { as: 'ParticleEmitter', center: [0, 2, 0], set: { Texture: two() } });"
                    "const sheet = stage.texture(16, (u, v) => [u > 0.5 ? 1 : 0, v > 0.5 ? 1 : 0, 0]); sheet.repeat.set(0.5, 0.5); sheet.offset.set(0, 0.5); field('cell', sheet);"
                    "field('pale', Object.assign(stage.texture(16, () => [200 / 255, 100 / 255, 50 / 255]), { colorSpace: THREE.NoColorSpace }));")
        self.mock(scene(SUN + make + pictures))
        report = self.draw()
        half = lambda name: [[round(v) for v in self.average(piece(report, name)["set"]["Texture"], box)] for box in ((0, 0, 1, 0.4), (0, 0.6, 1, 0.4))]
        red, blue = [255, 0, 0], [0, 0, 255]
        self.assertEqual((half("leaf"), half("named"), half("other")), ([red, blue], [red, blue], [blue, red]))
        self.assertEqual(half("cell"), [[0, 255, 0]] * 2)
        for a, b in zip(half("pale")[0], (229, 168, 122)):
            self.assertAlmostEqual(a, b, delta=1)
        self.assertEqual(self.rows["roblox.lost"]["findings"], [])

    def test_a_poster_brings_its_picture_and_a_shader_has_none(self):
        body = ("const poster = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshStandardMaterial({ map: stage.texture(16, () => [1, 0, 0]) })); poster.position.set(0, 2, 0.6); stage.rebuilt('poster', poster, { as: 'Decal' });"
                "const zigzag = new THREE.Mesh(new THREE.PlaneGeometry(1, 4), new THREE.ShaderMaterial()); stage.rebuilt('zigzag', zigzag, { as: 'Beam', from: [0, 0, 0], to: [0, 4, 0] }); stage.rebuilt('done', zigzag.clone(), { as: 'Beam', from: [0, 0, 0], to: [0, 4, 0], set: { Texture: 'rbxassetid://1' } });")
        self.mock(scene(SUN + BOX + body))
        report = self.draw()
        self.assertEqual([round(v) for v in self.average(piece(report, "poster")["set"]["Texture"])], [255, 0, 0])
        self.assertRegex(" ".join(self.lost("zigzag")), "drawn by a shader.*Texture in set")
        self.assertEqual((self.lost("poster"), self.lost("done")), ([], []))

    def test_a_decal_has_its_own_size_and_turn_and_says_when_its_glow_stays_behind(self):
        body = ("const map = stage.texture(16, () => [1, 1, 1]), sign = (name, more, set) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(2, 1), new THREE.MeshStandardMaterial({ map, ...more })); m.position.set(3, 2, 0); m.rotation.y = 0.5; stage.rebuilt(name, m, { as: 'Decal', set }) };"
                "sign('dull', {}); sign('lit', { emissive: '#00aaff', emissiveMap: map }); sign('told', { emissive: '#00aaff', emissiveMap: map }, { EmissiveMaskContent: map, EmissiveStrength: 2 });")
        self.mock(scene(SUN + BOX + body))
        report = self.draw()
        self.assertEqual((piece(report, "dull")["size"], piece(report, "dull")["orientation"]), ([2, 1, 0], [0, 28.65, 0]))
        self.assertRegex(" ".join(self.lost("lit")), "glows.*EmissiveMaskContent")
        self.assertEqual((self.lost("dull"), self.lost("told")), ([], []))
        self.assertRegex(piece(report, "told")["set"]["EmissiveMaskContent"], r"^textures/.*\.png$")

    def test_a_picture_that_is_drawn_turned_or_mirrored_is_said(self):
        poster = ("const poster = (name, change) => { const map = stage.texture(16, () => [1, 0, 0]); map.wrapS = map.wrapT = THREE.RepeatWrapping; change(map);"
                  "const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial({ map })); m.position.set(3, 2, 0); stage.rebuilt(name, m, { as: 'Decal' }) };"
                  "poster('turned', (map) => { map.rotation = 0.5 }); poster('mirrored', (map) => { map.repeat.x = -1 }); poster('overhead', (map) => { map.repeat.y = -1 }); poster('straight', () => {});")
        self.mock(scene(SUN + BOX + poster))
        self.draw()
        for name in ("turned", "mirrored", "overhead"):
            self.assertRegex(" ".join(self.lost(name)), "picture turned or mirrored", name)
        self.assertEqual(self.lost("straight"), [])

    def test_an_emitter_with_no_picture_would_throw_somebody_elses(self):
        two = "const pair = new THREE.Group(); for (const c of [0, 1]) pair.add(new THREE.Points(sparks.geometry, new THREE.PointsMaterial({ map: stage.texture(8, () => [c, 1, 1]) })));"
        self.mock(scene(SUN + BOX + self.SPARKS.replace(", MORE", "") + "stage.rebuilt('sparks', sparks, { as: 'ParticleEmitter', center: [0, 1, 0] });" + two + "stage.rebuilt('pair', pair, { as: 'ParticleEmitter', center: [0, 1, 0] });"
                        "const far = new THREE.Points(sparks.geometry, new THREE.PointsMaterial({ map: new THREE.WebGLRenderTarget(8, 8).texture })); stage.rebuilt('far', far, { as: 'ParticleEmitter', center: [0, 1, 0] });"))
        self.draw()
        for name, words in (("sparks", "no Texture.*its own sparkle"), ("pair", "drawn with 2 pictures"), ("far", "only exists on the graphics card")):
            self.assertRegex(" ".join(self.lost(name)), words)

    def test_sprites_that_share_a_picture_have_one(self):
        """Each has a material of its own, so that it can fade by itself."""
        gems = "const gem = stage.texture(16, () => [1, 0, 0]), gems = new THREE.Group(); for (let i = 0; i < 8; i++) { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: gem })); s.position.set(i - 4, 2, 0); gems.add(s) } stage.rebuilt('gems', gems, { as: 'ParticleEmitter', center: [0, 2, 0] });"
        self.mock(scene(SUN + BOX + gems))
        self.draw()
        self.assertEqual(self.lost("gems"), [])

    def test_added_light_has_its_brightness_as_its_opacity(self):
        """Black adds nothing in Three.js, and in an emitter with no LightEmission it is a black square."""
        soft = "map: stage.texture(16, (u) => { const k = u > 0.5 ? 0.5 : 0; return [k, 0, 0] }), blending: THREE.AdditiveBlending"
        self.mock(scene(SUN + BOX + self.SPARKS.replace("MORE", soft) + "stage.rebuilt('sparks', sparks, { as: 'ParticleEmitter', center: [0, 1, 0] });"))
        self.draw()
        data = (self.folder / "out" / "textures" / "sparks_texture.png").read_bytes()
        self.assertEqual(data[25], 6, "it has no clear parts")
        self.assertGreater(self.average("textures/sparks_texture.png", (0.6, 0, 0.4, 1))[0], 170, "the color is as bright as its opacity takes away")

    def test_a_beam_has_two_ends_and_an_emitter_a_place(self):
        strip = "const strip = new THREE.Mesh(new THREE.PlaneGeometry(1, 4), new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.5 }));"
        self.mock(scene(SUN + BOX + strip + self.SPARKS.replace(", MORE", "") + "stage.rebuilt('ray', strip, { as: 'Beam', from: [0, 0, 0], to: new THREE.Vector3(0, 4, 0), across: [1, 0, 0], set: { Width0: 1 } });"
                        "stage.rebuilt('other ray', strip.clone(), { as: 'Beam' }); stage.rebuilt('sparks', sparks, { as: 'ParticleEmitter' });"))
        report = self.draw()
        told = piece(report, "ray")
        self.assertEqual((told["from"], told["to"], told["across"]), ([0, 0, 0], [0, 4, 0], [1, 0, 0]))
        self.assertEqual(self.lost("ray"), [])
        self.assertRegex(" ".join(self.lost("other ray")), r"from: \[x, y, z\].*to: \[x, y, z\]")
        self.assertRegex(" ".join(self.lost("sparks")), r"born.*center: \[x, y, z\]")
        for more, words in (("as: 'Beam', from: [0, 0, 0]", "x: a Beam needs both ends, from and to"), ("as: 'PointLight', from: [0, 0, 0], to: [0, 1, 0]", "x: from, to and across are for a Beam"),
                            ("as: 'ParticleEmitter', center: [0, 1]", r"x: center is \[x, y, z\]"), ("as: 'Beam', from: [0, 0, 0], to: [0, 4, 0], across: [0, 2, 0]", "x: across is the way its width runs, so it cannot run along the beam"), ("as: 'Beam', from: [0, 1, 0], to: [0, 1, 0]", "x: from and to are the same place")):
            with self.subTest(more=more):
                self.mock_again(scene(SUN + BOX + strip + f"stage.rebuilt('x', strip, {{ {more} }})"))
                self.assertRegex(self.stopped(), words)

    def test_light_from_all_around_is_handed_over_as_numbers_lighting_has(self):
        """A Sky has six pictures and no colors."""
        self.mock(scene(SUN + BOX + "stage.sky('air', { top: '#ffffff', horizon: '#ffffff', ground: '#ffffff', strength: 0.5 }, { set: { ClockTime: 0 } })"))
        report = self.draw()
        told = piece(report, "air")
        self.assertEqual((told["as"], told["set"]), ("Lighting", {"Ambient": "#bcbcbc", "OutdoorAmbient": "#bcbcbc", "EnvironmentSpecularScale": 1, "ClockTime": 0}))
        self.assertEqual(told["sky"], {"top": "#ffffff", "horizon": "#ffffff", "ground": "#ffffff", "strength": 0.5})

    def test_a_stand_in_may_be_a_glow_or_a_sky(self):
        self.mock(scene(SUN + BOX))
        self.draw()
        plain = self.pixels("stills/play-0-target.png")
        for call in ("stage.bloom('halo', { strength: 3, radius: 1, threshold: 0 }, { only: 'carries' })", "stage.sky('air', {}, { only: 'carries' })"):
            with self.subTest(call=call):
                self.mock_again(scene(SUN + BOX + call))
                self.draw()
                self.assertTrue(plain == self.pixels("stills/play-0-target.png"), "it changed the target look")
                self.assertFalse(plain == self.pixels("stills/play-0-carries.png"), "it is not in the second picture")

    def test_a_film_look_has_a_name_of_its_own_and_a_note(self):
        film = "stage.tone('film', THREE.ACESFilmicToneMapping, { exposure: 1.2, standIn: 'nothing', note: 'ask the art lead' })"
        self.mock(scene(SUN + BOX + film))
        self.assertEqual(piece(self.draw(), "film")["note"], "ask the art lead")
        self.mock_again(scene(SUN + BOX + film.replace("'film'", "'block'")))
        self.assertRegex(self.stopped(), "block is already declared")

    def test_only_solid_things_in_the_room_cast_a_shadow(self):
        roof = ("const roof = new THREE.Mesh(new THREE.BoxGeometry(8, 0.2, 8), new THREE.MeshStandardMaterial({ color: '#888888', %s })); roof.position.y = 5; stage.context('roof', roof);"
                "const sun = new THREE.DirectionalLight('#ffffff', 3); sun.position.set(0, 9, 0.5); sun.castShadow = true; stage.rebuilt('sun', sun, { as: 'Lighting' });"
                "const m = new THREE.Mesh(new THREE.BoxGeometry(3, 1, 3), new THREE.MeshStandardMaterial({ color: '#ffffff' })); m.position.y = 1; stage.imports('crate', m)")
        seen = []
        for look in ("opacity: 1", "transparent: true, opacity: 0.05"):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.mock(scene(roof % look))
            self.draw()
            seen.append(sum(self.average("stills/play-0-carries.png", (0.45, 0.6, 0.1, 0.05))))
        self.assertGreater(seen[1], seen[0] + 100, "a glow or a pane of glass throws the shadow of a wall")


@unittest.skipUnless(mockup.ffmpeg(), "comparing clips needs ffmpeg")
class Compare(Page):
    """A mockup against a reference whose faults are known, because the reference is the same scene with them planted."""
    RISE = scene(SUN + "const dots = Array.from({ length: 14 }, (_, i) => { const m = new THREE.Mesh(new THREE.SphereGeometry(0.16), new THREE.MeshBasicMaterial({ color: '#ffb040' }));"
                 "m.position.set(stage.random() * 6 - 3, 0, 0); m.userData.y = stage.random() * 4; scene.add(m); return m });" + BOX +
                 "const all = new THREE.Group(); all.add(...dots); stage.context('dots', all)", "for (const m of stage.scene.getObjectByName('dots').children) m.position.y = (m.userData.y + t * SPEED) % 4")

    def compare(self, **options):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            result = mockup.compare(self.folder, software=SOFTWARE, three=self.three, **options)
        return result, said.getvalue()

    CLIP = {"seconds": 2, "fps": 24, "stills": [0.5, 1.5]}
    kept = None

    def reference(self, speed=1, **changes):
        """The scene drawn as it should be, once for all of these tests, then a mockup of it that differs as asked."""
        if Compare.kept is None:
            holder = tempfile.TemporaryDirectory()
            unittest.addModuleCleanup(holder.cleanup)
            self.mock(self.RISE.replace("SPEED", "1"), **self.CLIP)
            self.draw(clip=True)
            Compare.kept = Path(shutil.copytree(self.folder / "out", Path(holder.name) / "out"))
            shutil.rmtree(self.folder)
        kept = self.folder.parent / "reference.mp4"
        shutil.copyfile(self.kept / "clips" / "play-target.mp4", kept)
        shutil.copyfile(self.kept / "stills" / "play-0.5-target.png", kept.with_suffix(".png"))
        self.mock(self.RISE.replace("SPEED", str(speed)), **{**self.CLIP, **changes})
        self.draw(clip=True)
        return kept

    def test_the_same_thing_compares_as_the_same(self):
        kept = self.reference()
        result, said = self.compare(reference=kept)
        self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)
        out = self.folder / "out" / "compare"
        self.assertTrue((out / "sheet.png").is_file())
        self.assertNotIn(str(self.folder.parent), (out / "numbers.json").read_text(), "the numbers name a folder on this computer")
        labelled = self.folder.parent / "labelled.mp4"
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(kept), "-c", "copy", "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1", str(labelled)], check=True)
        bright, again = (next(row for row in each["areas"]["whole picture"] if row["what"] == "brightness") for each in (result, self.compare(reference=labelled)[0]))
        self.assertEqual(again["a"], bright["a"], "the same pixels measure differently once the clip says what colors they are")

    def test_it_says_what_it_compared(self):
        """Which shot, which picture of it and which moments: a capture from another camera is otherwise just wrong everywhere."""
        kept = self.reference(shots={"play": {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}, "near": {"fov": 50, "position": [0, 2, 7], "look_at": [0, 2, 0]}})
        longer = self.ffmpeg(kept, "tpad=stop_mode=clone:stop_duration=3")
        self.assertRegex(self.compare(reference=longer)[1], r"the target look of play with seconds 0 to 2 of made\.mp4, which goes on to 5.*seconds in mockup\.json")
        rows = {row["check"]: row for row in mockup.judge(mockup.fresh_report(self.folder), mockup.facts(self.folder))}
        self.assertIn("only seconds 0 to 2 of 5 were looked at", rows["look.compared"]["measured"])
        said = self.compare(reference=longer, start=1)[1]
        self.assertRegex(said, r"the target look of play with seconds 1 to 3 of made\.mp4")
        said = self.compare(reference=kept)[1]
        self.assertRegex(said, r"the target look of play with seconds 0 to 2 of reference\.mp4\n")
        for options, words in (({}, r"what carries over of play at 0\.5 s with reference\.png"), ({"shot": "near", "at": 1.5}, r"what carries over of near at 1\.5 s with reference\.png"),
                               ({"view": "target"}, r"the target look of play at 0\.5 s with reference\.png")):
            with self.subTest(options=options):
                self.assertRegex(self.compare(capture=kept.with_suffix(".png"), **options)[1], words)

    def test_a_long_clip_is_looked_at_to_its_end(self):
        spin = scene(SUN + BOX, "stage.scene.getObjectByName('block').rotation.y = t")
        self.mock(spin, seconds=9, fps=8, stills=[0.5])
        self.draw(clip=True)
        reddened = self.ffmpeg(self.folder / "out" / "clips" / "play-target.mp4", "drawbox=color=red:t=fill:enable='gte(t,6.5)'")
        result, said = self.compare(reference=reddened)
        self.assertEqual(result["times"], [1.5, 4.5, 7.5])
        self.assertIn("at 7.5 s", " ".join(row["says"] for row in result["areas"]["whole picture"] if row["off"]), said)
        self.assertIn("first 6 seconds", said)

    def test_a_clip_with_fewer_pictures_a_second_moves_the_same(self):
        """A GIF has 10 or 15. Read at the mockup's own rate it stands still, jumps, and stands still."""
        orbs = scene(SUN + BOX + "const all = new THREE.Group(); for (let i = 0; i < 6; i++) all.add(new THREE.Mesh(new THREE.SphereGeometry(0.3), new THREE.MeshBasicMaterial({ color: '#80e0ff' }))); stage.context('orbs', all)",
                     "stage.scene.getObjectByName('orbs').children.forEach((m, i) => m.position.set(3 * Math.cos(2 * t + i), 2 + Math.sin(3 * t + 2 * i), 2 * Math.sin(2 * t + i)))")
        for name, drawn, rates in (("rising", None, (8, 10, 15)), ("circling", orbs, (10, 12))):
            shutil.rmtree(self.folder, ignore_errors=True)
            if drawn is None:
                self.reference()
            else:
                self.mock(drawn, **self.CLIP)
                self.draw(clip=True)
            for rate in rates:
                with self.subTest(name=name, rate=rate):
                    result, said = self.compare(reference=self.ffmpeg(self.folder / "out" / "clips" / "play-target.mp4", f"fps={rate}"))
                    self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)
        slow = self.folder.parent / "slow.gif"
        shutil.rmtree(self.folder)
        kept = self.reference(speed=2.4)
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(kept), "-vf", "fps=10", str(slow)], check=True)
        self.assertRegex(self.compare(reference=slow)[1], r"mockup moves 2\.[1-7] times as fast")

    def test_running_too_fast_is_said_with_how_much(self):
        kept = self.reference(speed=2.4)
        result, said = self.compare(reference=kept)
        rows = {row["what"]: row for row in result["areas"]["whole picture"]}
        self.assertTrue(rows["speed"]["off"], said)
        self.assertRegex(rows["speed"]["a"], r"%/s up$")
        self.assertRegex(said, r"mockup moves 2\.[2-6] times as fast")

    def test_a_region_is_measured_on_its_own(self):
        """Only the dots on the right rise too fast."""
        kept = self.reference(speed="(m.position.x < 0 ? 1 : 2.4)", reference={"about": "dots", "file": "reference/clip.mp4", "regions": {"left": [0, 0, 0.4, 1], "right": [0.6, 0, 0.4, 1]}})
        (self.folder / "reference").mkdir()
        shutil.copyfile(kept, self.folder / "reference" / "clip.mp4")
        result, said = self.compare()
        self.assertEqual(set(result["areas"]), {"whole picture", "left", "right"})
        speed = {area: next(row for row in rows if row["what"] == "speed") for area, rows in result["areas"].items()}
        self.assertEqual((speed["left"]["off"], speed["right"]["off"]), (False, True), said)
        self.assertRegex(speed["right"]["says"], r"mockup moves 2\.[1-7] times as fast")
        self.assertTrue(kept.is_file())

    def test_a_region_is_given_as_shares_of_the_reference_file(self):
        """A trailer is wider than the mockup, which only ever shows the middle of it."""
        def told(**regions):
            return {"about": "a lamp", "file": "reference/wide.png", "regions": regions}
        kept = self.reference(reference=told(lamp=[0.25, 0.4, 0.1, 0.2], wall=[0, 0, 0.25, 1]))
        (self.folder / "reference").mkdir()
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-i", str(kept.with_suffix(".png")), "-vf", "pad=iw*3/2:ih:iw/4:0:color=blue,drawbox=x=iw*0.25:y=ih*0.4:w=iw*0.1:h=ih*0.2:color=0xff8000:t=fill",
                               str(self.folder / "reference" / "wide.png")], check=True)
        result, said = self.compare()
        color = {area: [int(row["a"][i:i + 2], 16) for i in (1, 3, 5)] for area, rows in result["areas"].items() for row in rows if row["what"] == "average color"}
        for a, b in zip(color["lamp"], (255, 128, 0)):
            self.assertAlmostEqual(a, b, delta=6, msg=said)
        self.assertLess(color["wall"][2], 90, "what the mockup never shows is not a part of it")
        path = self.folder / "mockup.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "reference": told(far=[0, 0, 0.1, 1])}))
        self.draw()
        with self.assertRaisesRegex(mockup.Problem, "the region far is at a side of wide.png that the mockup does not show"):
            self.compare()

    def test_one_moment_that_is_off_is_named(self):
        """On average it is close, and an average hides things."""
        kept = self.reference(speed="(stage.scene.background.set(t > 1.2 ? '#2c2e34' : stage.config.surroundings), 1)")
        result, said = self.compare(reference=kept)
        self.assertRegex(" ".join(row["says"] for row in result["areas"]["whole picture"] if row["off"]), r"at 1\.667 s the mockup is 1\.\d times as bright", said)

    def test_the_overlap_shows_what_only_one_of_them_has(self):
        kept = self.reference()
        for side, mark in (("reference", (255, 0, 0)), ("mockup", (0, 255, 255))):
            with self.subTest(side=side):
                white = self.folder.parent / "white.png"
                mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(kept.with_suffix(".png")), "-vf", f"drawbox=0:0:iw/2:40:color={'white' if side == 'reference' else 'black'}:t=fill", str(white)], check=True)
                if side == "mockup":
                    (self.folder / "scene.js").write_text((self.folder / "scene.js").read_text().replace("return (", "scene.background = new THREE.Color('#ffffff'); return (", 1))
                    self.draw(clip=False)
                self.compare(reference=white, at=0.5)
                corner = self.pixels("compare/sheet.png")[2][60][1050]  # the third picture's top left
                self.assertTrue(all(abs(a - b) < 70 for a, b in zip(corner, mark)), corner)

    def test_a_still_reference_compares_without_any_motion_claims(self):
        kept = self.reference()
        result, _ = self.compare(reference=kept.with_suffix(".png"))
        rows = {row["what"]: row for row in result["areas"]["whole picture"]}
        self.assertNotIn("speed", rows)
        self.assertFalse(rows["brightness"]["off"])
        self.assertFalse((self.folder / "out" / "compare" / "side-by-side.mp4").exists())

    def test_a_reference_that_is_half_clear_is_as_bright_as_it_looks(self):
        """A glow drawn on nothing keeps its full color under the clear part. Over black, as everything is shown here, it is dark."""
        kept, half = self.reference(), self.folder.parent / "half.png"
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(kept.with_suffix(".png")), "-vf", "format=rgba,colorchannelmixer=aa=0.5", str(half)], check=True)
        seen = {}
        for path in (kept.with_suffix(".png"), half):
            rows = {row["what"]: row for row in self.compare(reference=path)[0]["areas"]["whole picture"]}
            seen[path] = float(rows["brightness"]["a"].rstrip("%"))
        self.assertAlmostEqual(seen[half] / seen[kept.with_suffix(".png")], 0.5, delta=0.03)

    def ffmpeg(self, path, filters, *words):
        made = self.folder.parent / "made.mp4"
        colors = ("-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709")  # an older ffmpeg leaves them off
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", *words, "-i", str(path), "-vf", filters, *colors, str(made)], check=True)
        return made

    def test_where_the_reference_begins_and_ends(self):
        kept = self.reference()
        late = self.ffmpeg(kept, "tpad=start_duration=0.5:color=black")
        result, said = self.compare(reference=late, start=0.5)
        self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)
        result, said = self.compare(reference=late)
        self.assertIn("brightness", [row["what"] for row in result["areas"]["whole picture"] if row["off"]], said)
        for start in (2.1, 2.49):  # less than half a second is left, and then less than one picture
            result, said = self.compare(reference=late, start=start)
            self.assertNotIn("speed", [row["what"] for row in result["areas"]["whole picture"]], said)
            self.assertIn("only stills are compared", said)
        self.assertNotIn("plays both", said, "there is less than one picture to play")
        self.assertFalse((self.folder / "out" / "compare" / "side-by-side.mp4").exists())
        for start, words in ((3, "2.5 seconds long, so it cannot start at 3"), (-0.5, "--start is in seconds, 0 or more")):
            with self.assertRaisesRegex(mockup.Problem, words):
                self.compare(reference=late, start=start)

    def test_too_few_pictures_to_measure_movement(self):
        """Six a second for a second and more is long enough, and still too few."""
        self.mock(scene(SUN + BOX), seconds=1.2, fps=6)
        self.draw(clip=True)
        self.assertRegex(self.compare(reference=self.folder / "out" / "clips" / "play-target.mp4")[1], r"1\.\d+ seconds and 7 pictures.*half a second and 8 pictures")

    def test_both_clips_play_side_by_side(self):
        """The reference on the left from where it was told to begin, cut to the mockup's shape. The mockup on the right."""
        kept = self.reference(speed=2.4)
        _, said = self.compare(reference=self.ffmpeg(kept, "tpad=start_duration=0.5:color=black,pad=iw+80:ih:40:0:color=red"), start=0.5)
        film, own = self.folder / "out" / "compare" / "side-by-side.mp4", self.folder / "out" / "clips" / "play-target.mp4"
        self.assertIn("side-by-side.mp4", said)
        one, both = mockup.media(own), mockup.media(film)
        self.assertEqual((both["width"], both["height"]), (2 * one["width"], one["height"]))
        self.assertAlmostEqual(both["seconds"], 2, delta=0.1)

        def seen(path, t, filters="null"):
            return mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-vf", f"{filters},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout

        def apart(a, b):
            self.assertEqual(len(a), len(b))
            return sum(abs(x - y) for x, y in zip(a, b)) / len(a)

        for t in (0.5, 1.5):
            theirs, mine, left, right = seen(kept, t), seen(own, t), seen(film, t, "crop=iw/2:ih:0:0"), seen(film, t, "crop=iw/2:ih:iw/2:0")
            with self.subTest(t=t):
                self.assertLess(4 * apart(left, theirs), apart(left, mine), "the left is not the reference at this moment")
                self.assertLess(4 * apart(right, mine), apart(right, theirs), "the right is not the mockup at this moment")

    def test_a_reference_with_black_bars_says_how_to_cut_them_off(self):
        kept = self.reference()
        result, said = self.compare(reference=self.ffmpeg(kept, "pad=iw:ih+60:0:30"))
        self.assertRegex(said, r"look  black bars +yes against no +the reference has black bars, so nothing lines up")
        self.assertNotIn("black bars", self.fixed(said))

    def fixed(self, said):
        """Run the command it gives, word for word, and compare with what that makes."""
        words = shlex.split(re.search(r"ffmpeg -i .*?(?=, then)", said)[0])
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", *words[1:]], check=True, cwd="/")
        result, said = self.compare(reference=words[-1])
        self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)
        return said

    def test_an_hdr_clip_says_how_to_make_it_an_ordinary_one(self):
        kept = self.reference()
        if " zscale " not in mockup.subprocess.run([mockup.ffmpeg(), "-hide_banner", "-filters"], capture_output=True, text=True).stdout:
            self.skipTest("this ffmpeg cannot turn HDR into ordinary video")
        phone = self.folder.parent / "phone.mov"
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(kept), "-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,zscale=t=linear:npl=203,format=gbrpf32le,"
                               "zscale=p=2020:t=arib-std-b67:m=2020_ncl:r=tv:npl=203,format=yuv420p10le", "-c:v", "libx264", "-crf", "8", str(phone)], check=True)
        result, said = self.compare(reference=phone)
        self.assertRegex(said, r"look  HDR +yes against no +the reference is an HDR clip.*colors")
        self.assertNotIn("HDR", self.fixed(said))

    def test_an_ffmpeg_that_cannot_convert_hdr_is_told_apart(self):
        """The one Homebrew installs has no zscale, and the one that has it is not what `ffmpeg` starts after it is installed."""
        phone, abilities = self.folder.parent / "phone.mp4", mockup.abilities
        mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(self.reference()), "-c", "copy", "-bsf:v", "h264_metadata=transfer_characteristics=18", str(phone)], check=True)
        self.addCleanup(setattr, mockup, "abilities", abilities)
        for has, able in ((" ... zscale  V->V  Apply resizing", True), (" ... scale  V->V  Scale the input", False)):
            mockup.abilities = lambda: has
            said = self.compare(reference=phone)[1]
            with self.subTest(able=able):
                self.assertRegex(said, "ordinary clip of it first: ffmpeg -i .*, then compare with that file")
                (self.assertNotIn if able else self.assertIn)("This ffmpeg has no zscale filter, which that needs. With Homebrew, install ffmpeg-full and run $(brew --prefix ffmpeg-full)/bin/ffmpeg in its place", said)

    def test_a_shot_with_lamps_of_its_own_says_what_a_build_cannot_match(self):
        lamps, near = "const lamps = new THREE.Group(); lamps.add(new THREE.PointLight('#ffffff', 60)); stage.context('work lamps', lamps);", {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]}
        self.mock(scene(SUN + BOX + lamps, "lamps.visible = shot === 'plain'").replace("({ t, camera })", "({ t, camera, shot })"), shots={"play": near, "plain": near})
        self.draw()
        build = shutil.copyfile(self.folder / "out" / "stills" / "plain-0-carries.png", self.folder.parent / "build.png")
        self.assertRegex(self.compare(capture=build, shot="plain")[1], "The mockup lit plain with work lamps, which is not handed over: compare its shapes and colors, and not how bright it is")
        self.assertNotIn("work lamps", self.compare(capture=build)[1])

    def test_a_quick_render_says_what_is_missing_to_compare_movement(self):
        kept = self.reference()
        self.draw(clip=False)
        self.assertFalse((self.folder / "out" / "clips").exists(), "a clip of the render before is still there")
        self.assertIn("Render without --no-clip", self.compare(reference=kept)[1])
        shutil.rmtree(self.folder)
        self.reference(clips=[])
        self.assertIn("Add it to clips", self.compare(reference=kept)[1])

    def test_a_picture_and_a_clip_of_the_same_thing_have_the_same_color(self):
        """ffmpeg's quick way from video to RGB comes out two levels too dark, and a quick render compares a picture with a clip."""
        kept = self.reference()
        self.draw(clip=False)
        rows = {row["what"]: row for row in self.compare(reference=kept)[0]["areas"]["whole picture"]}
        clip, still = ([int(rows["average color"][side][i:i + 2], 16) for i in (1, 3, 5)] for side in "ab")
        self.assertLessEqual(max(abs(a - b) for a, b in zip(clip, still)), 1, rows["average color"])

    def test_a_moment_between_two_seconds(self):
        self.mock(stills=[0.125])
        self.draw()
        self.compare(reference=shutil.copyfile(self.folder / "out" / "stills" / "play-0.125-target.png", self.folder.parent / "theirs.png"))

    def test_a_capture_from_studio_is_measured_against_the_approved_look(self):
        kept = self.reference()
        wide, dark = self.folder.parent / "wide.png", self.folder.parent / "capture.png"
        for made, filters in ((wide, "pad=iw+80:ih:40:0:color=red"), (dark, "eq=brightness=-0.12,pad=iw+80:ih:40:0")):
            mockup.subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", "-i", str(kept.with_suffix(".png")), "-vf", filters, str(made)], check=True)
        result, said = self.compare(capture=wide)
        self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], f"a wider window shows more at the sides, and that is cut off: {said}")
        result, said = self.compare(capture=dark)
        rows = {row["what"]: row for row in result["areas"]["whole picture"]}
        self.assertTrue(rows["brightness"]["off"], said)
        self.assertIn("Studio", said)

    def test_a_build_is_measured_against_what_carries_over(self):
        """The rim stays behind and a dark ring stands in for it. A build that has that ring is right."""
        ring = "new THREE.Mesh(new THREE.TorusGeometry(1.6, 0.4), new THREE.MeshBasicMaterial({ color: '%s' }))"
        self.mock(scene(SUN + BOX + f"const rim = {ring % '#ff40c0'}, dark = {ring % '#304050'}; rim.position.y = dark.position.y = 2;"
                        "stage.targetOnly('rim', rim, { standIn: 'a dark ring' }); stage.imports('dark ring', dark, { only: 'carries' })"))
        self.draw()
        build = shutil.copyfile(self.folder / "out" / "stills" / "play-0-carries.png", self.folder.parent / "build.png")
        result, said = self.compare(capture=build)
        self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)
        result, said = self.compare(capture=build, view="target")
        self.assertNotEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)

    def test_the_file_it_is_given_is_never_deleted(self):
        kept = self.reference()
        for option, place in (("capture", "studio"), ("reference", "compare")):
            theirs = self.folder / "out" / place / "theirs.png"
            theirs.parent.mkdir(exist_ok=True)
            shutil.copyfile(kept.with_suffix(".png"), theirs)
            with self.subTest(option=option):
                with self.assertRaisesRegex(mockup.Problem, "theirs.png is in .*emptied"):
                    self.compare(**{option: theirs})
                self.assertTrue(theirs.is_file())

    def test_two_pictures_compare_without_ffmpeg(self):
        kept, wide, own = self.reference(), self.folder.parent / "wide.png", mockup.ffmpeg
        mockup.subprocess.run([own(), "-v", "error", "-y", "-i", str(kept.with_suffix(".png")), "-vf", "pad=iw+80:ih:40:0:color=red", str(wide)], check=True)
        mockup.ffmpeg = lambda: None
        self.addCleanup(setattr, mockup, "ffmpeg", own)
        result, said = self.compare(capture=wide)
        self.assertEqual([row for row in result["areas"]["whole picture"] if row["off"]], [], said)

    def test_a_stale_mockup_is_not_compared(self):
        kept = self.reference()
        (self.folder / "scene.js").write_text(self.RISE.replace("SPEED", "3"))
        with self.assertRaisesRegex(mockup.Problem, "changed since"):
            self.compare(reference=kept)

    def test_a_missing_reference_says_so(self):
        self.mock()
        self.draw()
        for options, words in (({}, "reference"), ({"reference": "nowhere.mp4"}, "nowhere.mp4")):
            with self.assertRaisesRegex(mockup.Problem, words):
                self.compare(**options)


if __name__ == "__main__":
    unittest.main()
