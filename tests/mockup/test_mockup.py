"""The parts of mockup.py that need no browser: starting a mockup, stale renders, the local server, the Three.js download and the handoff."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from pathlib import Path

import fixtures as fx  # first: it puts the skill's scripts on the path

import mockup


class Folder(unittest.TestCase):
    """Each test gets its own mockup folder."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name).resolve()
        self.folder = self.root / "rune stone"

    def run_tool(self, *words):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = mockup.main([str(word) for word in words])
        return code, out.getvalue()

    def edit(self, **changes):
        path = self.folder / "mockup.json"
        data = json.loads(path.read_text())
        data.update(changes)
        path.write_text(json.dumps(data))

    def rendered(self, **changes):
        """A folder that looks freshly rendered, without a browser."""
        if not (self.folder / "mockup.json").is_file():
            mockup.new(self.folder, "Rune stone", "prop")
        out = self.folder / "out"
        mockup.clear(out)
        for name in ("stills", "clips", "flipbooks", "textures"):
            (out / name).mkdir(parents=True)
        (out / "model.glb").write_bytes(fx.glb([{"name": "lamp", "primitives": [fx.box()]}]))
        for view in ("target", "carries"):
            (out / "stills" / f"play-0-{view}.png").write_bytes(fx.png(16, 9))
            (out / "clips" / f"play-{view}.mp4").write_bytes(view.encode())
        (out / "sheet.png").write_bytes(fx.png(32, 9))
        report = fx.report(**{"sources": mockup.sources(self.folder), "flipbooks": [fx.flipbook()], **changes})
        for book in report["flipbooks"]:
            (out / book["file"]).write_bytes(fx.png(16, 16, (*hashlib.sha256(book["name"].encode()).digest()[:3], 255)))
        (out / "report.json").write_text(json.dumps(report))
        return report


class New(Folder):
    def test_painterly_is_an_opt_in_scene_and_never_replaces_a_draft(self):
        for style, kind in (("painterly", "prop"), ("painterly", "effect"), ("../stage", "scene")):
            with self.assertRaises(mockup.Problem):
                mockup.new(self.folder, kind=kind, style=style)
            self.assertFalse(self.folder.exists())
        code, said = self.run_tool("new", self.folder, "--style", "painterly", "--title", "Sun path")
        self.assertEqual(code, 0, said)
        config = mockup.load(self.folder)
        self.assertEqual((config["title"], config["kind"]), ("Sun path", "scene"))
        self.assertNotIn("reference", config)
        source = self.folder / "scene.js"
        source.write_text("edited")
        with self.assertRaises(mockup.Problem):
            mockup.new(self.folder, style="painterly")
        self.assertEqual(source.read_text(), "edited")
        starter = (mockup.ASSETS / "starter" / "scene.js").read_bytes()
        for kind in (None, "scene"):
            other = self.root / (kind or "default")
            mockup.new(other, kind=kind)
            self.assertEqual(mockup.load(other)["kind"], kind or "prop")
            self.assertEqual((other / "scene.js").read_bytes(), starter)

    def test_a_new_mockup_can_be_loaded_and_keeps_its_output_out_of_git(self):
        code, said = self.run_tool("new", self.folder, "--title", "Rune stone", "--kind", "prop")
        self.assertEqual(code, 0, said)
        config = mockup.load(self.folder)
        self.assertEqual((config["title"], config["kind"]), ("Rune stone", "prop"))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), [".gitignore", "mockup.json", "scene.js"])
        ignored = (self.folder / ".gitignore").read_text().split()
        self.assertEqual(ignored, ["/out/", "/handoff/", "/reference/"], "and nothing further down with the same name")

    def test_a_folder_already_in_use_keeps_its_own_ignored_files(self):
        self.folder.mkdir()
        for own, after in (("secrets.env\n/out/\n*.psd", ["secrets.env", "/out/", "*.psd", "/handoff/", "/reference/"]), ("out\nhandoff/\nreference/\n", ["out", "handoff/", "reference/"])):
            with self.subTest(own=own):
                for name in ("mockup.json", "scene.js"):
                    (self.folder / name).unlink(missing_ok=True)
                (self.folder / ".gitignore").write_text(own)
                mockup.new(self.folder)
                self.assertEqual((self.folder / ".gitignore").read_text().splitlines(), after)

    def test_the_folder_one_stands_in_has_a_name(self):
        self.folder.mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)
        code, said = self.run_tool("new", ".")
        self.assertEqual((code, mockup.load(Path("."))["title"]), (0, "Rune stone"), said)

    def test_it_never_writes_over_work(self):
        mockup.new(self.folder, "Rune stone", "prop")
        (self.folder / "scene.js").write_text("my work")
        code, said = self.run_tool("new", self.folder)
        self.assertNotEqual(code, 0)
        self.assertIn("already", said)
        self.assertEqual((self.folder / "scene.js").read_text(), "my work")


class Load(Folder):
    def assert_refused(self, words, **changes):
        self.edit(**changes)
        with self.assertRaisesRegex(mockup.Problem, words):
            mockup.load(self.folder)

    def test_what_a_mockup_file_must_say(self):
        mockup.new(self.folder, "Rune stone", "prop")
        good = json.loads((self.folder / "mockup.json").read_text())
        cases = [
            ("shots.*play", dict(shots={})),
            ("play.*position", dict(shots={"play": {"look_at": [0, 0, 0]}})),
            ("play.*look_at.*same", dict(shots={"play": {"position": [0, 1, 0], "look_at": [0, 1, 0]}})),
            ("Close Up.*name", dict(shots={**good["shots"], "Close Up": good["shots"]["play"]})),
            ("fov", dict(shots={"play": {**good["shots"]["play"], "fov": 140}})),
            ("size", dict(size=[1281, 720])),
            ("fps", dict(fps=0)),
            ("seconds", dict(seconds=90)),
            ("stills.*9", dict(stills=[9], seconds=4)),
            ("kind", dict(kind="weapon")),
            ("title", dict(title="")),
            ("title", dict(title=5)),
            ("seed", dict(seed="lucky")),
            ("the region flame is .left, top", dict(reference={"file": "reference/a.mp4", "regions": {"flame": [0.5, 0.5, 0.8, 0.2]}})),
            ("the region 'Light pool' needs a name in lower case", dict(reference={"file": "reference/a.mp4", "regions": {"Light pool": [0.1, 0.1, 0.2, 0.2]}})),
            ("under reference/", dict(reference={"file": "theirs.mp4"})),
            ("under reference/", dict(reference={"file": "/home/someone/theirs.mp4"})),
            ("under reference/", dict(reference={"file": "reference/../theirs.mp4"})),
            ("under reference/", dict(reference={"file": 5})),
            ("no setting called background.*surroundings", dict(background="#000000")),
            ("shot play has no setting called lookAt.*look_at", dict(shots={"play": {**good["shots"]["play"], "lookAt": [0, 0, 0]}})),
            ("reference has no setting called path.*file", dict(reference={"path": "reference/a.mp4"})),
        ]
        for words, change in cases:
            with self.subTest(change=change):
                (self.folder / "mockup.json").write_text(json.dumps(good))
                self.assert_refused(words, **change)

    def test_an_odd_value_anywhere_is_an_answer_and_never_a_crash(self):
        mockup.new(self.folder, "Rune stone", "prop")
        path = self.folder / "mockup.json"
        good = {**json.loads(path.read_text()), "clips": ["play"], "seed": 1, "reference": {"file": "reference/a.mp4", "start": 0, "at": 0, "shot": "play", "regions": {"flame": [0, 0, 1, 1]}}}
        places = [(), *((key,) for key in good), *(("shots", "play", key) for key in good["shots"]["play"]), ("shots", "play"), *(("reference", key) for key in good["reference"]),
                  ("reference", "regions", "flame"), ("stills", 0), ("clips", 0), ("size", 0)]
        for place in places:
            for odd in (None, True, 5, "", "words", [], {}, [[]], [{}], {"play": 5}):
                data = json.loads(json.dumps(good)) if place else odd
                if place:
                    at = data
                    for key in place[:-1]:
                        at = at[key]
                    at[place[-1]] = odd
                path.write_text(json.dumps(data))
                with self.subTest(place=place, odd=odd):
                    try:
                        mockup.load(self.folder)
                    except mockup.Problem:
                        pass

    def test_a_folder_without_a_mockup_says_how_to_start_one(self):
        self.root.joinpath("empty").mkdir()
        with self.assertRaisesRegex(mockup.Problem, "new"):
            mockup.load(self.root / "empty")

    def test_the_defaults_match_roblox(self):
        mockup.new(self.folder, "Rune stone", "prop")
        self.edit(shots={"play": {"position": [0, 5, 12], "look_at": [0, 3, 0]}})
        self.assertEqual(mockup.load(self.folder)["shots"]["play"]["fov"], 70)


class Sources(Folder):
    def test_still_only_reports_can_be_checked_without_a_model(self):
        self.rendered()
        path = self.folder / "out" / "report.json"
        report = json.loads(path.read_text())
        del report["pieces"]
        path.write_text(json.dumps(report))
        self.assertEqual(mockup.fresh_report(self.folder)["sources"], report["sources"])

    def test_a_change_to_any_source_makes_the_render_stale(self):
        self.rendered()
        mockup.fresh_report(self.folder)
        for change in (lambda: (self.folder / "scene.js").write_text("// changed"), lambda: (self.folder / "stone.js").write_text("// new file"),
                       lambda: self.edit(seconds=2)):
            self.rendered_again()
            change()
            with self.assertRaisesRegex(mockup.Problem, "changed since"):
                mockup.fresh_report(self.folder)

    def rendered_again(self):
        path = self.folder / "out" / "report.json"
        path.write_text(json.dumps(fx.report(sources=mockup.sources(self.folder), flipbooks=[fx.flipbook()])))

    def test_output_reference_and_hidden_files_are_not_sources(self):
        self.rendered()
        (self.folder / "reference").mkdir()
        (self.folder / "reference" / "clip.mp4").write_bytes(b"theirs")
        (self.folder / ".DS_Store").write_bytes(b"x")
        self.assertEqual(sorted(mockup.sources(self.folder)), ["mockup.json", "scene.js"])
        mockup.fresh_report(self.folder)

    def test_a_link_is_refused_by_its_name(self):
        (self.root / "theirs").mkdir()
        (self.root / "theirs" / "skin.png").write_bytes(b"theirs")
        for name, target in (("skin.png", self.root / "theirs" / "skin.png"), ("pictures", self.root / "theirs")):
            with self.subTest(name=name):
                mockup.shutil.rmtree(self.folder, ignore_errors=True)
                self.rendered()
                (self.folder / name).symlink_to(target)
                with self.assertRaisesRegex(mockup.Problem, f"{name} is a link"):
                    mockup.sources(self.folder)

    def test_numbers_from_another_reference_do_not_count(self):
        self.rendered()
        self.edit(reference={"file": "reference/clip.mp4"})
        self.rendered_again()
        (self.folder / "reference").mkdir()
        clip = self.folder / "reference" / "clip.mp4"
        clip.write_bytes(b"first")
        (self.folder / "out" / "compare").mkdir()
        (self.folder / "out" / "compare" / "numbers.json").write_text(json.dumps({"against": "clip.mp4", "sha256": hashlib.sha256(b"first").hexdigest(), "areas": {}}))
        self.assertIsNotNone(mockup.fresh_report(self.folder)["compared"])
        clip.write_bytes(b"second")
        self.assertIsNone(mockup.fresh_report(self.folder)["compared"], "another file has its place now")
        numbers = self.folder / "out" / "compare" / "numbers.json"
        numbers.write_text(json.dumps({"against": "other.mp4", "sha256": hashlib.sha256(b"first").hexdigest(), "areas": {}}))
        self.assertIsNone(mockup.fresh_report(self.folder)["compared"], "it was compared with something else")
        clip.unlink()
        self.assertIsNone(mockup.fresh_report(self.folder)["compared"], "it was compared with something else, and theirs is gone")
        numbers.write_text(json.dumps({"against": "clip.mp4", "sha256": hashlib.sha256(b"first").hexdigest(), "areas": {}}))
        self.assertIsNotNone(mockup.fresh_report(self.folder)["compared"], "a copy without the reference still knows it was compared")

    def test_a_comparison_counts_when_no_file_is_named(self):
        """The reference may only ever be passed on the command line, because it is somebody else's."""
        self.rendered()
        self.edit(reference={"about": "the clip from the art lead"})
        self.rendered_again()
        (self.folder / "out" / "compare").mkdir()
        (self.folder / "out" / "compare" / "numbers.json").write_text(json.dumps({"against": "clip.mp4", "sha256": "0" * 64, "areas": {}}))
        self.assertIsNotNone(mockup.fresh_report(self.folder)["compared"])

    def test_no_render_yet(self):
        mockup.new(self.folder, "Rune stone", "prop")
        with self.assertRaisesRegex(mockup.Problem, "render"):
            mockup.fresh_report(self.folder)


class Server(Folder):
    def setUp(self):
        super().setUp()
        mockup.new(self.folder, "Rune stone", "prop")
        self.three = self.root / "three"
        (self.three / "build").mkdir(parents=True)
        (self.three / "build" / "three.module.js").write_text("export const REVISION = '188'")
        (self.root / "secret.txt").write_text("private")
        self.saved = {}
        self.server = mockup.Server(self.folder, self.three, job={"mode": "render"}, save=lambda name, body: self.saved.__setitem__(name, body))
        self.server.start()
        self.addCleanup(self.server.close)

    def ask(self, method, path, body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        try:
            link.putrequest(method, path, skip_host="Host" in headers)
            for key, value in headers.items():
                link.putheader(key.replace("_", "-"), value)
            if body is not None:
                link.putheader("Content-Length", str(len(body)))
            link.endheaders(body)
            reply = link.getresponse()
            return reply.status, reply.read(), dict(reply.getheaders())
        finally:
            link.close()

    def test_it_serves_the_page_three_and_the_mockup_and_nothing_else(self):
        self.assertEqual(self.ask("GET", "/")[0], 200)
        self.assertEqual(self.ask("GET", "/three/build/three.module.js")[0], 200)
        self.assertEqual(self.ask("GET", "/mockup/scene.js")[0], 200)
        for path in ("/mockup/../secret.txt", "/mockup/%2e%2e/secret.txt", "/three/../secret.txt", "/mockup//etc/hosts", "/secret.txt", "/mockup/.gitignore", "/mockup/"):
            with self.subTest(path=path):
                self.assertEqual(self.ask("GET", path)[0], 404)

    def test_a_link_is_not_followed(self):
        (self.folder / "escape.txt").symlink_to(self.root / "secret.txt")
        (self.folder / "inside.txt").symlink_to(self.folder / "scene.js")
        for name in ("escape.txt", "inside.txt"):
            self.assertEqual(self.ask("GET", f"/mockup/{name}")[0], 404)

    def test_a_scene_only_gets_the_files_that_are_its_sources(self):
        """Anything else could change without anybody noticing that the picture is no longer the one that was approved."""
        for name in ("reference/theirs.png", "out/sheet.png", "handoff/model.glb", "node_modules/look/index.js", "pictures/mine.png"):
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_bytes(b"x")
        for name in ("reference/theirs.png", "Reference/theirs.png", "out/sheet.png", "handoff/model.glb", "node_modules/look/index.js"):
            with self.subTest(name=name):
                self.assertEqual(self.ask("GET", f"/mockup/{name}")[0], 404)
        self.assertEqual(self.ask("GET", "/mockup/pictures/mine.png")[0], 200)

    def test_only_this_computer_can_reach_it(self):
        self.assertEqual(self.server.http.server_address[0], "127.0.0.1")

    def test_the_secret_of_this_run_is_given_out_once(self):
        first, second = self.ask("GET", "/"), self.ask("GET", "/")
        self.assertIn(self.server.token.encode(), first[1])
        self.assertEqual(second[0], 403)
        self.assertNotIn(self.server.token.encode(), second[1])
        self.assertNotIn(self.server.token, self.server.address)

    def test_the_live_view_reads_the_settings_again_each_time(self):
        live = mockup.Server(self.folder, self.three, job=lambda: {"config": mockup.load(self.folder)})
        live.start()
        self.addCleanup(live.close)
        self.server = live
        self.edit(title="Lantern")
        self.assertEqual(json.loads(self.ask("GET", "/job")[1])["config"]["title"], "Lantern")
        self.edit(fps=0)
        self.assertIn("fps is from 1 to 60", json.loads(self.ask("GET", "/job")[1])["problem"])
        self.assertEqual([self.ask("GET", "/")[0] for _ in range(2)], [200, 200])

    def test_another_host_name_is_refused(self):
        self.assertEqual(self.ask("GET", "/", Host="evil.example")[0], 403)

    def test_the_page_may_only_load_local_files(self):
        policy = self.ask("GET", "/")[2]["Content-Security-Policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("http", policy)
        self.assertNotIn("*", policy)

    def test_saving_needs_the_token_of_this_run(self):
        self.assertEqual(self.ask("POST", "/save/stills/play-0-target.png", b"x")[0], 403)
        self.assertEqual(self.ask("POST", "/save/stills/play-0-target.png", b"x", X_Mockup="wrong")[0], 403)
        self.assertEqual(self.ask("POST", "/save/stills/play-0-target.png", b"x", X_Mockup=self.server.token)[0], 204)
        self.assertEqual(self.saved, {"stills/play-0-target.png": b"x"})

    def test_only_names_the_tool_writes_can_be_saved(self):
        self.assertEqual(self.ask("POST", f"/save/stills/{'a' * 41}-0.125-carries.png", b"x", X_Mockup=self.server.token)[0], 204)
        self.saved.clear()
        for name in ("../scene.js", "scene.js", "stills/../../x.png", "stills/.png", "report.json/x", "clips/a.sh", "stills/a%2f..%2fb.png"):
            with self.subTest(name=name):
                self.assertIn(self.ask("POST", "/save/" + name, b"x", X_Mockup=self.server.token)[0], (400, 404))
        self.assertEqual(self.saved, {})

    def test_a_clip_can_be_read_in_parts_and_only_the_named_reference_is_served(self):
        self.assertEqual(self.ask("GET", "/reference")[0], 404)
        self.server.reference = self.root / "secret.txt"
        status, body, headers = self.ask("GET", "/reference", Range="bytes=1-3")
        self.assertEqual((status, body, headers["Content-Range"]), (206, b"riv", "bytes 1-3/7"))
        self.assertEqual(self.ask("GET", "/reference", Range="bytes=2-")[1], b"ivate")
        self.assertEqual(self.ask("GET", "/reference", Range="bytes=99-")[0], 200)

    def test_the_live_view_cannot_be_written_to_at_all(self):
        live = mockup.Server(self.folder, self.three, job={"mode": "live"})
        live.start()
        self.addCleanup(live.close)
        self.server = live
        self.assertEqual(self.ask("POST", "/save/stills/play-0-target.png", b"x", X_Mockup=live.token)[0], 404)


class Three(Folder):
    def tarball(self, files):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            for name, text in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(text)
                tar.addfile(info, io.BytesIO(text))
        return data.getvalue()

    def test_the_projects_own_copy_is_used_first(self):
        mockup.new(self.folder, "Rune stone", "prop")
        own = self.root / "node_modules" / "three"
        (own / "build").mkdir(parents=True)
        (own / "build" / "three.module.js").write_text("")
        (own / "examples" / "jsm").mkdir(parents=True)
        (own / "package.json").write_text('{"name": "three", "version": "0.185.0"}')
        self.assertEqual(mockup.find_three(self.folder, cache=self.root / "cache"), own)

    def test_a_download_that_does_not_match_its_hash_is_refused_and_not_kept(self):
        with self.assertRaisesRegex(mockup.Problem, "does not match"):
            mockup.unpack_three(self.tarball({"package/build/three.module.js": b"evil"}), self.root / "cache")
        self.assertFalse((self.root / "cache").exists())

    def test_a_download_only_unpacks_what_is_needed_and_never_outside(self):
        data = self.tarball({"package/build/three.module.js": b"ok", "package/examples/jsm/a.js": b"ok", "package/package.json": b"{}", "package/LICENSE": b"MIT",
                             "package/examples/fonts/big.json": b"no", "package/../../escape.js": b"no", "../escape.js": b"no"})
        digest = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
        mockup.unpack_three(data, self.root / "cache", integrity=digest)
        found = sorted(str(p.relative_to(self.root / "cache")) for p in (self.root / "cache").rglob("*") if p.is_file())
        self.assertEqual(found, ["LICENSE", "build/three.module.js", "examples/jsm/a.js", "package.json"])
        self.assertFalse((self.root / "escape.js").exists())

    def test_two_first_runs_at_once_and_a_damaged_copy(self):
        data = self.tarball({"package/build/three.module.js": b"ok", "package/examples/jsm/a.js": b"ok"})
        digest = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
        cache, went = self.root / "cache", []
        together = [threading.Thread(target=lambda: went.append(mockup.unpack_three(data, cache, integrity=digest))) for _ in range(6)]
        for each in together:
            each.start()
        for each in together:
            each.join()
        self.assertEqual(went, [cache] * 6)
        (cache / "build" / "three.module.js").unlink()
        mockup.unpack_three(data, cache, integrity=digest)
        self.assertTrue((cache / "build" / "three.module.js").is_file())
        self.assertEqual([path.name for path in self.root.iterdir()], ["cache"], "nothing is left lying beside it")


@unittest.skipIf(os.name == "nt", "the stand in browsers are scripts")
class Browser(Folder):
    """What the tool does with browsers that misbehave. Each one here is a short script."""

    def setUp(self):
        super().setUp()
        mockup.new(self.folder)
        self.three = self.root / "three"
        self.three.mkdir()

    def browser(self, name, body):
        path = self.root / name
        path.write_text(f"#!{sys.executable}\nimport re, sys, time, urllib.request\naddress = sys.argv[-1]\n{body}")
        path.chmod(0o755)
        return str(path)

    GOOD = """
page = urllib.request.urlopen(address).read().decode()
token = re.search('name="mockup" content="([^"]+)"', page)[1]
urllib.request.urlopen(urllib.request.Request(address + 'done', b'{"by": "%s"}', {'X-Mockup': token}))
time.sleep(30)
"""

    def run_page(self, *paths, patience=5):
        was, mockup.PATIENCE = mockup.PATIENCE, patience
        self.addCleanup(setattr, mockup, "PATIENCE", was)
        find, mockup.find_browsers = mockup.find_browsers, lambda given=None: [[path, []] for path in paths]
        self.addCleanup(setattr, mockup, "find_browsers", find)
        return mockup.run_page(mockup.Server(self.folder, self.three, {"mode": "render"}, save=lambda *_: None))

    def test_a_browser_that_will_not_start_makes_way_for_the_next_one(self):
        bad = self.browser("shell", "print('No usable sandbox!'); sys.exit(1)")
        self.assertEqual(self.run_page(bad, self.browser("chrome", self.GOOD % "chrome")), {"by": "chrome"})
        with self.assertRaisesRegex(mockup.Problem, "(?s)closed by itself.*No usable sandbox.*Google Chrome"):
            self.run_page(bad)

    def test_a_browser_that_stops_after_it_began_is_not_tried_again(self):
        with self.assertRaisesRegex(mockup.Problem, "(?s)closed by itself.*out of memory"):
            self.run_page(self.browser("one", "urllib.request.urlopen(address).read(); print('out of memory', flush=True)"), self.browser("two", self.GOOD % "two"))

    def test_a_browser_that_never_loads_the_page_is_given_up_on(self):
        began = time.monotonic()
        with self.assertRaisesRegex(mockup.Problem, "did not open the page"):
            self.run_page(self.browser("asleep", "time.sleep(30)"), patience=0.5)
        self.assertLess(time.monotonic() - began, 10)

    def test_a_page_that_goes_quiet_is_told_where_it_was(self):
        """Most of the time it is a map that the scene paints pixel by pixel, and only the step gives that away."""
        for step, wanted in (("Building the scene", "(?s)built the scene.*maps.*pixel by pixel"), ("Drawing the stills", "(?s)Drawing the stills.*too heavy")):
            talk = self.GOOD.split("urllib.request.urlopen(urllib")[0] + f"urllib.request.urlopen(urllib.request.Request(address + 'say', b'{step}', {{'X-Mockup': token}}))\ntime.sleep(30)\n"
            with self.subTest(step=step), self.assertRaisesRegex(mockup.Problem, wanted):
                self.run_page(self.browser(step.split()[0], talk), patience=1.5)

    def test_a_page_that_is_still_measuring_is_not_given_up_on(self):
        alive = "urllib.request.urlopen(urllib.request.Request(address + 'say', b'', {'X-Mockup': token}))"
        begin, end = self.GOOD.split("urllib.request.urlopen(urllib")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            result = self.run_page(self.browser("busy", begin + f"for _ in range(5): time.sleep(0.5); {alive}\n" + "urllib.request.urlopen(urllib" + end % "busy"), patience=1.5)
        self.assertEqual((result, said.getvalue()), ({"by": "busy"}, ""), "a sign of life is not worth a line")

    def test_the_secret_is_not_on_its_command_line(self):
        seen = self.root / "arguments.txt"
        self.run_page(self.browser("chrome", f"open({str(seen)!r}, 'w').write(' '.join(sys.argv))\n" + self.GOOD % "it"))
        self.assertRegex(seen.read_text(), r"http://127\.0\.0\.1:\d+/$")

    def test_being_stopped_from_outside_leaves_nothing_behind(self):
        note = self.root / "browser.txt"
        path = self.browser("slow", f"""import os
profile = next(word.split('=', 1)[1] for word in sys.argv if word.startswith('--user-data-dir='))
page = urllib.request.urlopen(address).read().decode()
token = re.search('name="mockup" content="([^"]+)"', page)[1]
urllib.request.urlopen(urllib.request.Request(address + 'save/stills/play-0-target.png', b'x', {{'X-Mockup': token}}))
open({str(note)!r}, 'w').write(f'{{os.getpid()}} {{profile}}')
time.sleep(60)
""")
        (self.three / "build").mkdir()
        (self.three / "build" / "three.module.js").write_text("")
        (self.three / "examples" / "jsm").mkdir(parents=True)
        for number in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(number=number):
                note.unlink(missing_ok=True)
                tool = subprocess.Popen([sys.executable, str(fx.REPO / "bloxed" / "scripts" / "mockup.py"), "render", str(self.folder), "--no-clip", "--browser", path, "--three", str(self.three)],
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # a shell's & turns it off
                while not note.is_file():
                    self.assertIsNone(tool.poll(), "the render ended before the browser began")
                    time.sleep(0.05)
                tool.send_signal(number)
                said = tool.communicate(timeout=20)[0]
                process, profile = note.read_text().split(" ", 1)
                self.assertNotEqual(tool.returncode, 0)
                self.assertNotIn("Traceback", said)
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(process), 0)
                self.assertFalse(Path(profile).parent.exists(), "its profile is still there")
                self.assertEqual([str(p) for p in (self.folder / "out").rglob("*") if p.is_file()], [], "half a render is still there")

    def test_a_source_that_changes_while_it_is_drawn_stops_it(self):
        path = self.browser("chrome", f"open({str(self.folder / 'scene.js')!r}, 'a').write('// more')\n" + self.GOOD % "it")
        (self.three / "build").mkdir()
        (self.three / "build" / "three.module.js").write_text("")
        (self.three / "examples" / "jsm").mkdir(parents=True)
        with self.assertRaisesRegex(mockup.Problem, "changed while"):
            mockup.render(self.folder, clip=False, browser=path, three=self.three)

    def test_an_ffmpeg_that_cannot_write_clips_says_why(self):
        tool = self.browser("ffmpeg", "print('Unknown encoder libx264', file=sys.stderr); sys.exit(1)")
        find, mockup.ffmpeg = mockup.ffmpeg, lambda: tool
        self.addCleanup(setattr, mockup, "ffmpeg", find)
        clips = mockup.Clips(self.root / "out", 24)
        with self.assertRaisesRegex(mockup.Problem, "(?s)Unknown encoder libx264.*--no-clip"):
            for _ in range(50):
                clips.add("play-target", b"x" * 1_000_000)
            clips.close()

    def test_words_the_screen_cannot_show_do_not_stop_it(self):
        self.edit(title="灯笼")
        code = "import sys; sys.argv[0] = 'mockup.py'; sys.path.insert(0, %r); import mockup; mockup.tidily(lambda: print('Baking 灯笼'))" % str(fx.REPO / "bloxed" / "scripts")
        done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("Baking", done.stdout)


@unittest.skipUnless(mockup.ffmpeg() and mockup.shutil.which("ffprobe"), "ffmpeg is not installed")
class Media(Folder):
    """The files people have: from phones, from a browser's recorder, from a chat."""
    def ffmpeg(self, *words):
        done = subprocess.run([mockup.ffmpeg(), "-v", "error", "-y", *map(str, words)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stderr)

    def clip(self, name, fps=2, pictures=4, words=()):
        """A red, a green, a blue and a white picture, so each one says which moment it is from."""
        path, colors = self.root / name, ":".join(f"{part}='255*(eq(N,{i})+eq(N,3))'" for i, part in enumerate("rgb"))
        self.ffmpeg("-f", "lavfi", "-i", f"color=black:s=64x36:r={fps}:d={pictures / fps},format=rgb24,geq={colors}", *words, path)
        return path

    def color(self, item, at=None):
        """Which color a picture is, and how large."""
        item = item if isinstance(item, dict) else mockup.media(item)
        mockup.take(item, "null", str(self.root / "seen.png"), **({} if at is None else {"start": at}))
        raw = subprocess.run([mockup.ffmpeg(), "-v", "error", "-i", str(self.root / "seen.png"), "-vf", "scale=1:1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
        return ({(1, 0, 0): "red", (0, 1, 0): "green", (0, 0, 1): "blue", (1, 1, 1): "white"}.get(tuple(round(v / 255) for v in raw)), *mockup.image_size((self.root / "seen.png").read_bytes()))

    def test_a_moment_is_the_picture_that_is_on_the_screen_then(self):
        for name in ("slow.gif", "slow.mp4", "slow.mkv"):
            item = mockup.media(self.clip(name))
            with self.subTest(name=name):
                self.assertTrue(item["clip"])
                self.assertAlmostEqual(item["seconds"], 2, 1)
                self.assertEqual([self.color(item, at)[0] for at in (0, 0.3, 0.5, 1.2, 7)], ["red", "red", "green", "blue", "white"])

    def test_a_clip_that_does_not_say_how_long_it_is(self):
        path = self.root / "recorded.mkv"
        with open(path, "wb") as out:  # written through a pipe, so nothing could go back and fill it in
            subprocess.run([mockup.ffmpeg(), "-v", "error", "-i", str(self.clip("plain.mp4", 24)), "-c", "copy", "-f", "matroska", "-"], stdout=out, check=True)
        self.assertAlmostEqual(mockup.media(path)["seconds"], 4 / 24, 2)

    def test_a_picture_that_stands_still_in_a_clip_is_a_picture(self):
        self.assertFalse(mockup.media(self.clip("one.gif", pictures=1))["clip"])

    def test_what_a_phone_stores_on_its_side_stands_up(self):
        plain = self.clip("plain.mp4", 24)
        turned = self.root / "phone.mov"
        self.ffmpeg("-display_rotation", "90", "-i", plain, "-c", "copy", turned)
        item = mockup.media(turned)
        self.assertEqual((item["width"], item["height"]), (36, 64))
        self.assertEqual(self.color(item, 0), ("red", 36, 64))
        photo = self.root / "photo.jpg"
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=64x36", "-frames:v", "1", photo)
        note = b"Exif\0\0MM\0*\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01\0\x06\0\0\0\0\0\0"  # orientation 6: turn it a quarter to look at it
        plain = photo.read_bytes()
        photo.write_bytes(plain[:2] + b"\xff\xe1" + (len(note) + 2).to_bytes(2, "big") + note + plain[2:])
        item = mockup.media(photo)
        self.assertEqual(self.color(item), ("red", item["width"], item["height"]), "it is cut by the size it is shown at")

    def test_pixels_that_are_not_square(self):
        path = self.clip("wide.mp4", 24, words=("-aspect", "32:9"))
        item = mockup.media(path)
        self.assertEqual((item["width"], item["height"]), (128, 36))

    def test_names_that_look_like_something_else(self):
        for name in ("-dash.mp4", "take%02d.mp4"):
            with self.subTest(name=name):
                (self.root / "plain.mp4").exists() or self.clip("plain.mp4", 24)
                mockup.shutil.copyfile(self.root / "plain.mp4", self.root / name)
                self.assertEqual(self.color(self.root / name, 0)[0], "red")
        deep = self.root / "my%20designs"
        deep.mkdir()
        for name in ("shot%d.png", "level%20design.png"):
            with self.subTest(name=name):
                (deep / name).write_bytes(fx.png(16, 9, (255, 0, 0, 255)))
                mockup.take(mockup.media(deep / name), "null", str(deep / "seen.png"))
                self.assertEqual(mockup.image_size((deep / "seen.png").read_bytes()), [16, 9])
                (deep / "seen.png").unlink()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        self.assertEqual(self.color("-dash.mp4", 0)[0], "red")

    def test_what_cannot_be_read_says_why(self):
        (self.root / "torn.mp4").write_bytes(b"not a clip")
        (self.root / "torn.png").write_bytes(b"not a picture")
        for name in ("torn.mp4", "torn.png", "nowhere.mp4", "notes.txt"):
            (self.root / "notes.txt").write_text("x")
            with self.subTest(name=name), self.assertRaisesRegex(mockup.Problem, name):
                mockup.media(self.root / name)

    def told(self, path):
        """(matrix, transfer, primaries) that a clip says it has."""
        found = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_space,color_transfer,color_primaries", "-of", "json", str(path)], capture_output=True, text=True, check=True)
        return tuple(json.loads(found.stdout)["streams"][0].get(key, "unknown") for key in ("color_space", "color_transfer", "color_primaries"))

    def rgb(self, path, *words):
        """Every pixel of every picture in a file, one after the other."""
        return subprocess.run([mockup.ffmpeg(), "-v", "error", "-i", str(path), *words, "-sws_flags", "accurate_rnd+full_chroma_int+full_chroma_inp", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout

    def test_a_label_on_a_clip_does_not_change_its_pictures(self):
        """Most clips say bt709. ffmpeg writes that into a PNG, and a browser then shows the same pixels darker."""
        plain, labelled, seen = self.clip("plain.mp4", 24, words=("-pix_fmt", "yuv420p")), self.root / "labelled.mp4", {}
        self.ffmpeg("-i", plain, "-c", "copy", "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1", labelled)
        self.assertEqual(self.told(labelled)[1:], ("bt709", "bt709"), "the label this test is about is not there")
        for path in (plain, labelled):
            mockup.take(mockup.media(path), "null", str(self.root / "seen.png"), start=0)
            seen[path.name] = (self.root / "seen.png").read_bytes()
        self.assertTrue(seen["plain.mp4"] == seen["labelled.mp4"], "the label went into the picture")

    def test_the_films_it_makes_look_the_same_as_the_stills(self):
        """A Mac shows a clip a tenth brighter than its own pixels, unless it says that it is sRGB."""
        clips = mockup.Clips(self.root, 12)
        for _ in range(12):
            clips.add("play-target", fx.png(32, 18, (90, 60, 40, 255)))
        clips.close()
        own = mockup.media(self.root / "clips" / "play-target.mp4")
        mockup.beside([(own, 0, "a"), (own, 0, "b")], 32 / 18, 12, 1, self.root / "both.mp4")
        for path in (own["path"], self.root / "both.mp4"):
            with self.subTest(path=path.name):
                self.assertEqual(self.told(path), ("bt709", "iec61966-2-1", "bt709"))
                self.assertLessEqual(max(abs(a - b) for a, b in zip(self.rgb(path)[:3], (90, 60, 40))), 2)

    def test_a_picture_with_a_palette_keeps_its_colors(self):
        photo, small, seen = self.root / "photo.png", self.root / "small.png", self.root / "seen.png"
        self.ffmpeg("-f", "lavfi", "-i", "gradients=s=160x90:c0=0x301008:c1=0xffb040:x0=0:y0=0:x1=160:y1=90:d=1", "-frames:v", "1", photo)
        self.ffmpeg("-i", photo, "-vf", "split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none", small)
        self.assertEqual(small.read_bytes()[25], 3, "this picture has no palette")
        mockup.take(mockup.media(small), "null", str(seen))
        self.assertTrue(self.rgb(seen) == self.rgb(small), "its colors changed on the way in")

    def test_what_is_clear_is_black_everywhere(self):
        """A red square on nothing, which is white underneath, as usual. The page draws stills over black, so the film and the pictures that movement is measured on have to do the same."""
        film, raw = self.root / "both.mp4", self.root / "seen.raw"
        for name, words in (("clear.gif", ("-vf", "split[a][b];[a]palettegen[p];[b][p]paletteuse")), ("vp9.webm", ("-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p")), ("vp8.webm", ("-c:v", "libvpx", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0"))):
            self.ffmpeg("-f", "lavfi", "-i", "color=white@0:s=64x36:r=10:d=1,format=rgba,drawbox=24:10:16:16:red@1:t=fill:replace=1", *words, self.root / name)
            item = mockup.media(self.root / name)
            with self.subTest(name=name):
                mockup.beside([(item, 0, "a"), (item, 0, "b")], 64 / 36, 10, 1, film)
                self.assertLess(max(self.rgb(film)[:3]), 8, "the corner of the film")
                mockup.grays(item, mockup.cut(item, 64 / 36), 10, 64, 36, raw, 0, 1)
                data = raw.read_bytes()
                self.assertLess(data[0], 8, "the corner of what movement is measured on")
                self.assertGreater(data[18 * 64 + 32], 40, "the square is gone")

    def test_a_clip_that_does_not_say_how_its_colors_are_stored(self):
        """There are two ways, and most clips do not say which. A browser takes the new one from 720 lines up. ffmpeg always takes the old one, and orange comes out as another orange."""
        seen, film = self.root / "seen.png", self.root / "both.mp4"
        for tall, way in ((720, "bt709"), (360, "smpte170m")):
            said, silent = self.root / f"said {tall}.mp4", self.root / f"silent {tall}.mp4"
            self.ffmpeg("-f", "lavfi", "-i", f"color=0xff6010:s={tall * 16 // 9}x{tall}:r=4:d=1", "-vf", f"scale=out_color_matrix={way}:flags=accurate_rnd,format=yuv420p,setparams=colorspace={way}", said)
            self.ffmpeg("-i", said, "-c", "copy", "-bsf:v", "h264_metadata=matrix_coefficients=2", silent)
            self.assertEqual((self.told(said)[0], self.told(silent)[0]), (way, "unknown"), "the labels this test is about")
            for path in (said, silent):
                item = mockup.media(path)
                mockup.take(item, f"scale=iw:ih:{mockup.EXACT}", str(seen), start=0)
                mockup.beside([(item, 0, "a"), (item, 0, "b")], 16 / 9, 4, 1, film)
                for name, pixel in (("the still", self.rgb(seen)[:3]), ("the film", self.rgb(film, "-frames:v", "1")[:3])):
                    with self.subTest(path=path.name, name=name):
                        self.assertLessEqual(max(abs(a - b) for a, b in zip(pixel, (255, 96, 16))), 4, tuple(pixel))

    def test_a_last_picture_that_rests_counts_for_as_long_as_it_rests(self):
        """A gate that opens in one second and then stays open."""
        first, film, raw = self.root / "rests.gif", self.root / "both.mp4", self.root / "seen.raw"
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=64x36:r=10:d=1", "-final_delay", "200", first)
        for name in ("rests.gif", "rests.mkv", "rests.mp4"):
            path = self.root / name
            path.exists() or self.ffmpeg("-i", first, "-fps_mode", "vfr", "-pix_fmt", "yuv420p", path)
            item = mockup.media(path)
            with self.subTest(name=name):
                self.assertAlmostEqual(item["seconds"], 2.9, delta=0.01)
                mockup.beside([(item, 0, "a"), (item, 0, "b")], 64 / 36, 24, item["seconds"], film)
                self.assertAlmostEqual(mockup.media(film)["seconds"], item["seconds"], delta=0.05)
                mockup.grays(item, mockup.cut(item, 64 / 36), 24, 64, 36, raw, 0, item["seconds"])
                self.assertAlmostEqual(raw.stat().st_size / (64 * 36) / 24, item["seconds"], delta=0.05)

    def test_a_stretch_can_begin_while_a_picture_rests(self):
        """That picture was there for a while already, so the next one comes sooner. Sound may also begin before the first picture does."""
        slow, late, film, raw = self.clip("slow.gif"), self.root / "late.mkv", self.root / "both.mp4", self.root / "seen.raw"
        self.ffmpeg("-itsoffset", "0.4", "-i", self.clip("slow.mp4", words=("-pix_fmt", "yuv420p")), "-f", "lavfi", "-i", "sine=d=3", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", late)
        rest = self.root / "rest.mp4"  # white is the last picture, and stays for 2.5 s
        self.ffmpeg("-i", self.clip("rest.gif", words=("-final_delay", "250")), "-fps_mode", "vfr", "-pix_fmt", "yuv420p", rest)
        for path, start, expected in ((slow, 0.3, "rr" + 5 * "g" + "bbb"), (slow, 0.5, 5 * "g" + 5 * "b"), (late, 0, 9 * "r" + "g"), (late, 1.2, "gg" + 5 * "b" + "www"),
                                      (rest, 1.2, "bbb" + 7 * "w"), (rest, 2.7, 10 * "w")):
            item = mockup.media(path)
            with self.subTest(path=path.name, start=start):
                mockup.grays(item, mockup.cut(item, 64 / 36), 10, 64, 36, raw, start, 1)
                self.assertEqual("".join("w" if v > 200 else "g" if v > 120 else "r" if v > 45 else "b" for v in raw.read_bytes()[::64 * 36]), expected, "what movement is measured on")
                mockup.beside([(item, start, "a"), (item, start, "b")], 64 / 36, 10, 1, film)
                shown = self.rgb(film)
                names = {(1, 0, 0): "r", (0, 1, 0): "g", (0, 0, 1): "b", (1, 1, 1): "w"}
                self.assertEqual("".join(names[tuple(round(v / 255) for v in shown[at:at + 3])] for at in range(0, len(shown), 2 * 64 * 36 * 3)), expected, "the film")

    def test_the_rate_a_clip_moves_at(self):
        for name, fps, pictures, expected in (("slow.gif", 10, 12, 10), ("film.mp4", 24, 12, 24), ("very slow.mp4", 2, 4, 8)):
            with self.subTest(name=name):
                self.assertAlmostEqual(mockup.rate(mockup.media(self.clip(name, fps, pictures))), expected, delta=0.5)
        self.assertAlmostEqual(mockup.rate({"times": [0, 0.1, 0.2, 0.3, 5]}), 10, delta=0.5, msg="it rested for a while")

    def test_a_clip_in_hdr_is_known(self):
        plain = self.clip("plain.mp4", 24, words=("-pix_fmt", "yuv420p"))
        for transfer, hdr in ((18, True), (16, True), (1, False), (13, False)):
            path = self.root / f"{transfer}.mp4"
            self.ffmpeg("-i", plain, "-c", "copy", "-bsf:v", f"h264_metadata=transfer_characteristics={transfer}", path)
            with self.subTest(transfer=transfer):
                self.assertEqual(mockup.media(path)["hdr"], hdr)
        self.assertFalse(mockup.media(plain)["hdr"])

    def test_sound_and_other_tracks_do_not_get_in_the_way(self):
        """Sound that ffmpeg cannot read, and a second film marked as the one to play."""
        plain, sound, odd, two, film = self.clip("plain.mp4", 24, 24), self.root / "sound.mkv", self.root / "odd.mkv", self.root / "two.mkv", self.root / "both.mp4"
        self.ffmpeg("-i", plain, "-f", "lavfi", "-i", "sine=d=1", "-c:v", "copy", "-c:a", "libopus", sound)
        odd.write_bytes(sound.read_bytes().replace(b"A_OPUS", b"A_XPUS"))
        self.ffmpeg("-i", plain, "-f", "lavfi", "-i", "color=blue:s=64x36:r=24:d=1", "-map", "0:v", "-map", "1:v", "-c:v", "libx264", "-disposition:v:0", "0", "-disposition:v:1", "default", two)
        for path in (odd, two):
            item = mockup.media(path)
            with self.subTest(path=path.name):
                self.assertEqual(self.color(item, 0)[0], "red")
                self.assertIsNone(mockup.bars(item, 0, 1))
                mockup.beside([(item, 0, "a"), (item, 0, "b")], 64 / 36, 24, 1, film)
                self.assertGreater(self.rgb(film)[0], 200, "the film shows the other track")
                self.assertNotIn("audio", subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv", str(film)], capture_output=True, text=True).stdout)

    def test_black_bars_are_found_when_they_are_even_and_only_then(self):
        lit = "testsrc2=s=128x72:r=12:d=1"
        for name, drawn, expected in (("above and below", f"{lit},pad=128:96:0:12", "crop=128:72:0:12"), ("at both sides", f"{lit},pad=160:72:16:0", "crop=128:72:16:0"),
                                      ("none", lit, None), ("only below, like a dark floor", f"{lit},pad=128:96:0:0", None), ("thin", f"{lit},pad=128:74:0:1", None), ("all black", "color=black:s=128x72:r=12:d=1", None)):
            path = self.root / "bars.mp4"
            self.ffmpeg("-f", "lavfi", "-i", drawn, "-pix_fmt", "yuv420p", path)
            with self.subTest(name=name):
                self.assertEqual(mockup.bars(mockup.media(path), 0, 1), expected)


class Check(Folder):
    def test_it_fails_when_a_limit_is_broken_and_says_which(self):
        self.rendered(repeatable=False)
        code, said = self.run_tool("check", self.folder)
        self.assertEqual(code, 1)
        self.assertIn("same moment", said)

    def test_it_passes_a_clean_render(self):
        self.rendered()
        code, said = self.run_tool("check", self.folder)
        self.assertEqual(code, 0, said)

    def test_json_is_only_json(self):
        self.rendered()
        code, said = self.run_tool("check", self.folder, "--json")
        self.assertEqual(code, 0)
        self.assertTrue(all(row["ok"] for row in json.loads(said)["checks"]))


class Packing(Folder):
    def pack(self, words="go", files=(), on=None, **changes):
        """Render and hand over. `files` are pictures that the render made, or made in some other way than usual."""
        self.rendered(**changes)
        for name, data in dict(files).items():
            (self.folder / "out" / name).write_bytes(data)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            target = mockup.pack(self.folder, words, on)
        self.assertIsNotNone(target, said.getvalue())
        self.said = said.getvalue()
        return target

    def text(self, words="go", **changes):
        return (self.pack(words, **changes) / "HANDOFF.md").read_text(encoding="utf-8")


class Pack(Packing):
    def test_nothing_is_handed_over_before_a_person_approves(self):
        self.rendered()
        for words in ((), ("--approved", ""), ("--approved", "   ")):
            code, said = self.run_tool("pack", self.folder, *words)
            self.assertNotEqual(code, 0)
            self.assertIn("person", said)
            self.assertFalse((self.folder / "handoff").exists())

    def test_the_approval_is_asked_for_before_another_render_is(self):
        mockup.new(self.folder)
        code, said = self.run_tool("pack", self.folder)
        self.assertEqual(code, 1)
        self.assertIn("a person has to like the look first", said)

    def test_a_broken_limit_or_a_stale_render_stops_it(self):
        self.rendered(undeclared=["haze (Points)"])
        code, said = self.run_tool("pack", self.folder, "--approved", "looks great, go")
        self.assertEqual(code, 1)
        self.assertIn("haze", said)
        self.assertFalse((self.folder / "handoff").exists())
        (self.folder / "scene.js").write_text("// changed")
        code, said = self.run_tool("pack", self.folder, "--approved", "looks great, go")
        self.assertIn("changed since", said)

    def test_the_handoff_carries_the_files_the_words_and_the_numbers(self):
        pieces = [
            {"name": "lamp", "fate": "imports", "lost": ["roughness 0.3 has no map"], "blocked": [], "moves": False, "set": {},
             "parts": [{"name": "lamp", "color": [180, 90, 20], "properties": {"Material": "Metal", "DoubleSided": True}}]},
            {"name": "flame", "fate": "flipbook", "lost": [], "blocked": [], "moves": False, "set": {}},
            {"name": "fire light", "fate": "rebuilt", "as": "PointLight", "set": {"Brightness": 3, "Range": 24}, "position": [0, 5.4, 0.3], "color": [255, 122, 42],
             "lost": [], "blocked": [], "moves": False},
            {"name": "haze", "fate": "target_only", "stand_in": "two soft Beams", "lost": [], "blocked": [], "moves": False, "set": {}},
        ]
        self.rendered(pieces=pieces)
        code, said = self.run_tool("pack", self.folder, "--approved", "yea move to roblox")
        self.assertEqual(code, 0, said)
        handoff = self.folder / "handoff"
        self.assertIn("HANDOFF.md", said)
        self.assertEqual(sorted(p.name for p in handoff.iterdir()), ["HANDOFF.md", "build.luau", "flipbooks", "handoff.json", "model.glb", "pictures"], "and no motion.luau, because nothing moves")
        self.assertEqual(sorted(p.name for p in (handoff / "pictures").iterdir()), ["play-0-carries.png", "play-carries.mp4", "play-target.mp4", "sheet.png"])
        data = json.loads((handoff / "handoff.json").read_text())
        self.assertEqual((data["approved"]["words"], data["rebuild"][0]["set"], data["seconds"]), ("yea move to roblox", {"Brightness": 3, "Range": 24}, 2))
        text, script = (handoff / "HANDOFF.md").read_text(), (handoff / "build.luau").read_text()
        for words in ("yea move to roblox", "Scale Unit", "`lamp` in `model.glb`", "| flame | a ParticleEmitter that plays `flipbooks/flame.png` | 0, 5, 0 |", "| fire light | PointLight | 0, 5.4, 0.3 |",
                      "| haze | nothing. Instead: two soft Beams |", "roughness 0.3", "play-target.mp4", "build.luau"):
            with self.subTest(words=words):
                self.assertIn(words, text)
        for words in ('"Metal"', '"#b45a14"', '"Grid8x8"', "Brightness = 3", 'as = "PointLight"', '["flipbooks/flame.png"] = 0,'):
            with self.subTest(words=words):
                self.assertIn(words, script)

    def test_an_approval_from_another_day_and_without_a_comment(self):
        self.rendered()
        with contextlib.redirect_stdout(io.StringIO()):
            text = (mockup.pack(self.folder, "", on="2026-12-01") / "HANDOFF.md").read_text()
        self.assertIn("Approved on 2026-12-01, without a comment.", text)
        self.assertEqual(json.loads((self.folder / "handoff" / "handoff.json").read_text())["approved"], {"words": "", "on": "2026-12-01"})

    def test_a_render_without_clips(self):
        self.rendered(filmed=[], clips=[])
        mockup.shutil.rmtree(self.folder / "out" / "clips")
        with contextlib.redirect_stdout(io.StringIO()):
            text = (mockup.pack(self.folder, "go") / "HANDOFF.md").read_text()
        self.assertIn("`pictures/sheet.png`", text)
        self.assertNotIn(".mp4", text)

    def test_only_the_steps_that_apply_and_in_order(self):
        def steps(**changes):
            return re.findall(r"^## (?:(\d)\. )?(.+)$", self.text(**changes), re.M)
        shot = fx.report()["shots"]["play"]
        self.assertEqual(steps(), [("1", "Upload the pictures of the effects"), ("2", "Import the model"), ("3", "Run `build.luau`"), ("4", "Light the place"), ("5", "Compare it with the mockup")])
        self.assertEqual(steps(flipbooks=[], shots={"play": {**shot, "lamps": ["work light"]}}), [("1", "Import the model"), ("2", "Run `build.luau`"), ("3", "Compare it with the mockup")])
        lost = {**fx.report()["pieces"][0], "lost": ["roughness 0.3 has no map"]}
        full = steps(pieces=[lost, fx.rebuilt("sun", "Lighting", [0, 50, 50], look_at=[0, 0, 0], set={"ClockTime": 15}), fx.rebuilt("lamplight", "PointLight", [0, 1, 0], strength={"every": 0.1, "values": [1, 0.5]})])
        self.assertEqual([name for _, name in full], ["Upload the pictures of the effects", "Import the model", "Run `build.luau`", "Light the place", "Set it in motion", "Compare it with the mockup", "Known differences"])
        self.assertEqual([number for number, _ in full], ["1", "2", "3", "4", "5", "6", ""])

    def test_a_looping_effect_stands_still_and_never_leaves_a_gap(self):
        """Two particles are alive at any moment, on the same frame, one fading in while the other fades out."""
        for mode, frames, once in (("Loop", 64, 64 / 24), ("PingPong", 64, 126 / 24), ("Random", 64, 64 / 24)):
            values = mockup.emitter(fx.flipbook(mode=mode, frames=frames))
            self.assertEqual((values["Speed"], values["Transparency"], values["FlipbookStartRandom"]), (0, [[0, 1], [0.5, 0], [1, 1]], False))
            self.assertAlmostEqual(values["Lifetime"], 2 * once, 2)
            self.assertAlmostEqual(values["Rate"] * values["Lifetime"], 2, 2)
        slow = mockup.emitter(fx.flipbook(fps=5, seconds=12.8))
        self.assertEqual((slow["Lifetime"], slow["Transparency"]), (20, [[0, 1], [0.36, 0], [0.64, 0], [1, 1]]), "a particle lives 20 seconds at most, so it is whole for a while and fades only where the next one is there")
        self.assertAlmostEqual(slow["Rate"], 1 / 12.8, 3, "the next one begins when the pictures come round, or the two would show different frames")
        burst = mockup.emitter(fx.flipbook(mode="OneShot", seconds=0.8, fps=78.75))
        self.assertEqual((burst["Enabled"], burst["Lifetime"], burst["Speed"]), (False, 0.8, 0))
        self.assertNotIn("Rate", burst)

    def test_a_single_picture_is_not_a_flipbook_and_its_own_settings_come_last(self):
        for seconds in (1, 0.04, 30):
            still = mockup.emitter(fx.flipbook(columns=1, rows=1, frames=1, fps=1 / seconds, seconds=seconds))
            self.assertEqual([key for key in still if key.startswith("Flipbook")], [])
            self.assertEqual((still["Lifetime"], still["Rate"]), (2, 1), "one picture has no speed, and 25 of them a second would be a waste")
        own = mockup.emitter(fx.flipbook(set={"ZOffset": 1.5, "Size": 6}))
        self.assertEqual((own["ZOffset"], own["Size"], own["FlipbookLayout"]), (1.5, 6, "Grid8x8"))

    def test_the_pictures_it_names_go_with_it(self):
        """A sprite for an emitter is a file beside scene.js, and Studio needs it as much as it needs the model."""
        def sparks(name, texture):
            return fx.rebuilt(name, "ParticleEmitter", [0, 1, 0], set={"Texture": texture, "Rate": 20})
        (self.folder / "pictures").mkdir(parents=True)
        (self.folder / "pictures" / "spark.png").write_bytes(fx.png(8, 8))
        lamp = {**fx.report()["pieces"][0], "set": {"TextureID": "pictures/spark.png"}, "parts": [{"name": "lamp", "color": None, "properties": {"TextureID": "pictures/spark.png"}}]}
        handoff = self.pack(pieces=[lamp, sparks("sparks", "pictures/spark.png"), sparks("flares", "flipbooks/flame.png"), sparks("glints", "textures/glints_texture.png"), sparks("smoke", "rbxassetid://123")],
                            flipbooks=[fx.flipbook(set={"NormalMap": "pictures/spark.png"})], files={"textures/glints_texture.png": fx.png(8, 4)})
        self.assertEqual((handoff / "images" / "pictures" / "spark.png").read_bytes(), fx.png(8, 8))
        data, script = json.loads((handoff / "handoff.json").read_text()), (handoff / "build.luau").read_text()
        self.assertEqual([piece["set"]["Texture"] for piece in data["rebuild"]], ["images/pictures/spark.png", "flipbooks/flame.png", "textures/glints_texture.png", "rbxassetid://123"])
        self.assertEqual((data["import"]["pieces"][0]["parts"][0]["properties"], data["flipbooks"][0]["emitter"]["NormalMap"]), ({"TextureID": "images/pictures/spark.png"}, "images/pictures/spark.png"))
        block = script[script.index("local PICTURES"):script.index("--[[PICTURES]]")]
        self.assertEqual(sorted(re.findall(r'\["(.+?)"\] = 0,', block)), ["flipbooks/flame.png", "images/pictures/spark.png", "textures/glints_texture.png"])
        self.assertIn("Upload these as images: `flipbooks/flame.png`, `images/pictures/spark.png`, `textures/glints_texture.png`.", (handoff / "HANDOFF.md").read_text())

    def test_every_note_reaches_the_page(self):
        def piece(name, fate, **more):
            return {"name": name, "fate": fate, "note": f"about the {name}", "lost": [], "blocked": [], "moves": False, "set": {}, **more}
        text = self.text(pieces=[piece("lamp", "imports", parts=[]), piece("flame", "flipbook"), piece("lamplight", "rebuilt", **{"as": "PointLight"}), piece("haze", "target_only", stand_in="nothing")])
        for name in ("lamp", "flame", "lamplight", "haze"):
            self.assertEqual(text.count(f" | about the {name} |"), 1, name)
        self.assertEqual(json.loads((self.folder / "handoff" / "handoff.json").read_text())["flipbooks"][0]["note"], "about the flame")

    def test_words_that_would_break_the_table(self):
        text = self.text(pieces=[*fx.report()["pieces"], fx.rebuilt("glow | wide", "PointLight", [0, 1, 0], note="soft|warm\nand low")])
        self.assertIn("| glow \\| wide | PointLight | 0, 1, 0 | soft\\|warm and low |", text)

    def moves(self, **changes):
        """The step about what changes over time, or nothing."""
        text = self.text(**changes)
        return text[text.index("Set it in motion"):text.index("Compare it with")] if "Set it in motion" in text else ""

    def test_what_changes_over_time_is_said_and_a_script_does_it(self):
        def part(name, **more):
            return {"name": name, "color": None, "properties": {}, **more}
        still = [0, 1, 0, 0, 0, 0, 1]
        chest = {**fx.report()["pieces"][0], "parts": [part("lamp", motion={"every": 0.04, "frames": [still, still]}), part("base"), part("bolt", shown=[[0.4, 1.2], [2, 3]])]}
        light = fx.rebuilt("firelight", "PointLight", [0, 1, 0], set={"Brightness": 3}, strength={"every": 0.0417, "values": [0.85, 0.7, 1, 0.9]})
        report = {"pieces": [chest, light, {**light, "name": "steady light", "strength": None}, {**light, "name": "lantern", "strength": None, "motion": {"every": 0.04, "frames": [[0, 1, 0]]}},
                             {"name": "flare", "fate": "flipbook", "lost": [], "blocked": [], "shown": [[1, 1.5]]}],
                  "flipbooks": [fx.flipbook(mode="OneShot", seconds=0.8, fps=78.75, begins=0.4), fx.flipbook(name="flare", file="flipbooks/flare.png")]}
        text = self.moves(**report)
        for words in ("- `lamp` and lantern move.", "- `bolt` is there from 0.4 to 1.2 s and from 2 to 3 s.", "- firelight goes between 0.7 and 1 times the strength it has in `build.luau`.",
                      "- flame plays once, at 0.4 s.", "- flare is there from 1 to 1.5 s.", "`motion.luau`", "starts over every 2 seconds", "GetServerTimeNow",
                      "a ModuleScript called `Rune stone motion`", 'WaitForChild("Rune stone motion")'):  # a game has more than one thing that moves
            with self.subTest(words=words):
                self.assertIn(words, text)
        for words in ("`base`", "steady light ", "left to you"):
            self.assertNotIn(words, text)
        handoff = self.folder / "handoff"
        self.assertIn('lamp = { motion = {', (handoff / "motion.luau").read_text())
        self.assertEqual({book["name"]: book.get("shown") for book in json.loads((handoff / "handoff.json").read_text())["flipbooks"]}, {"flame": None, "flare": [[1, 1.5]]})
        (handoff / "motion.luau").write_text("-- mine")
        self.pack(**report)
        self.assertEqual((handoff / "edited" / "motion.luau").read_text(), "-- mine")
        self.assertEqual(self.moves(), "")
        self.assertFalse((handoff / "motion.luau").exists(), "nothing moves any more")

    def test_what_no_script_can_know_is_left_to_them(self):
        sun = fx.rebuilt("sun", "Lighting", [0, 30, 40], look_at=[0, 0, 0], motion={"every": 0.5, "frames": [[0, 30, 40, 0, 0, 0], [0, 40, 30, 0, 0, 0]]}, strength={"every": 0.5, "values": [1, 0.2]})
        burst = fx.rebuilt("sparks", "ParticleEmitter", [0, 1, 0], set={"Enabled": False}, shown=[[0.4, 1.2]])
        text = self.moves(pieces=[*fx.report()["pieces"], sun, burst, fx.rebuilt("swoosh", "Trail", shown=[[0, 1]]),
                                  fx.rebuilt("halo", "Decal", [0, 1, 0], strength={"every": 0.5, "values": [1, 0.5]})], flipbooks=[])
        self.assertNotIn("motion.luau", text)
        for words in ("left to you", "- sun moves.", "- sun goes between 0.2 and 1 times the strength it has in `build.luau`.", "- sparks waits for a script to call `Emit`.", "- swoosh is there from 0 to 1 s.",
                      "- halo goes between 0.5 and 1 times its full strength."):  # nothing in build.luau says how strong that is
            self.assertIn(words, text)
        self.assertFalse((self.folder / "handoff" / "motion.luau").exists())

    def test_what_does_the_same_shares_a_line(self):
        def part(name):
            return {"name": name, "color": None, "properties": {}, "motion": {"every": 0.04, "frames": [[0, 1, 0, 0, 0, 0, 1]]}}
        def light(name, *values):
            return fx.rebuilt(name, "PointLight", [0, 1, 0], strength={"every": 0.04, "values": values})
        burst = fx.rebuilt("sparks", "ParticleEmitter", [0, 1, 0], set={"Enabled": False})
        text = self.moves(pieces=[{**fx.report()["pieces"][0], "parts": [part("lid"), part("hinge"), part("ring")]}, light("one", 1, 0.8), light("two", 0.8, 1), light("three", 0, 1), burst, {**burst, "name": "smoke"},
                                 fx.rebuilt("embers", "ParticleEmitter", [0, 1, 0])], flipbooks=[])
        for words in ("- `lid`, `hinge` and `ring` move.", "- one and two go between 0.8 and 1 times the strength they have in `build.luau`.", "- three goes between 0 and 1 times the strength it has in `build.luau`.",
                      "- sparks and smoke wait for a script to call `Emit`."):
            self.assertIn(words, text)
        self.assertLess(text.index("`motion.luau`"), text.index("left to you"), "what is done for them comes first")
        self.assertNotIn("embers", text)

    def test_more_than_one_film(self):
        def look(**changes):
            text = self.text(**changes)
            return text[text.index("What was approved"):text.index("| What |")]
        self.assertNotIn("other shots", look())
        many = look(filmed=["run", "close"], clips=["run", "close"])
        self.assertIn("`pictures/run-target.mp4`", many)
        self.assertNotIn("close", many, "they are easy to find, and a list of them is not")
        self.assertIn("The other shots are beside", many)

    def test_what_the_whole_place_shares_and_what_nothing_makes(self):
        text = self.text(pieces=[*fx.report()["pieces"], fx.rebuilt("sun", "Lighting", [0, 30, 40], look_at=[0, 0, 0], set={"ClockTime": 15}), fx.rebuilt("glare", "BloomEffect", set={"Intensity": 1}), fx.rebuilt("swoosh", "Trail")])
        self.assertRegex(text, r"WHOLE_PLACE.*true")
        self.assertRegex(text, r"Lighting and BloomEffect")
        self.assertRegex(text, r"by hand: swoosh, a Trail")

    def test_a_block_made_by_hand_says_how_it_is_turned(self):
        text = self.text(pieces=[*fx.report()["pieces"], fx.rebuilt("plank", "Part", [1, 2, 3], size=[6, 0.4, 1], orientation=[0, 45, 12.5]), fx.rebuilt("crate", "Part", [4, 1, 0], size=[2, 2, 2])])
        self.assertIn("| plank | Part | 1, 2, 3, turned 0, 45, 12.5 | |", text.replace("  ", " "))
        self.assertIn("| crate | Part | 4, 1, 0 | |", text.replace("  ", " "))

    def test_where_the_light_of_the_place_comes_from(self):
        def light(*pieces):
            text = mockup.handoff_text(fx.handoff(rebuild=list(pieces)))
            return text[text.index("Light the place"):text.index("Compare it with")]
        def sun(**more):
            return light(fx.rebuilt("key", "Lighting", [0, 30, 40], look_at=[0, 0, 0], set=more))
        for clock in (None, 6, 12, 17.9, 30):
            text = sun(**({} if clock is None else {"ClockTime": clock}))
            self.assertRegex(text, r"about 0, 0\.6, 0\.8, which is where the mockup's sun is")
            self.assertIn('print(workspace:FindFirstChild("Ember lantern origin", true).CFrame:VectorToObjectSpace(game.Lighting:GetSunDirection()))', text, "the model may stand turned")
            self.assertNotIn("Moon", text)
        for clock in (0, 5.9, 18, 24, 23.5):
            self.assertRegex(sun(ClockTime=clock), r"where the mockup's moon is(.|\n)*GetMoonDirection\(\)", "the clock would make it day")
        self.assertRegex(light(), r"no sun.*`Brightness` of `Lighting`.*0")
        around = light(fx.rebuilt("dusk", "Lighting", set={"Ambient": "#293148"}, sky={"top": "#33466b", "horizon": "#2c3a55", "ground": "#2a1f16", "strength": 0.8}))
        self.assertRegex(around, r"no sun")
        self.assertRegex(around, r"#33466b from above, #2c3a55 at the horizon and #2a1f16 from below.*Metal")
        self.assertIn("The first time, the Output says what everything was before.", around)

    def test_where_the_model_stands(self):
        self.assertIn("In the mockup it reaches from -1.5, 0, -0.5 to 2.5, 6, 1, so its lowest point is at height 0.", mockup.handoff_text(fx.handoff()))

    def test_what_is_only_in_the_pictures_is_named(self):
        room = [{"name": name, "fate": "context", "lost": [], "blocked": [], "moves": False} for name in ("crypt", "player", "work light")]
        self.assertIn("Also in the pictures, and only there to look at or to see by: crypt, player and work light.", self.text(pieces=[*fx.report()["pieces"], *room]))
        self.assertEqual(json.loads((self.folder / "handoff" / "handoff.json").read_text())["context"], ["crypt", "player", "work light"])
        self.assertNotIn("Also in the pictures", self.text())

    def test_which_id_of_a_picture_counts(self):
        """Only a Decal makes two of them: https://create.roblox.com/docs/cloud/guides/usage-assets"""
        handoff = self.pack()
        for name in ("HANDOFF.md", "build.luau"):
            self.assertIn("A picture that was uploaded as a Decal has two: the one of its Image counts.", (handoff / name).read_text(), name)

    def test_a_camera_that_moves_gets_a_line_for_each_still(self):
        moving = {"fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0], "moves": True, "path": [], "stills": [{"t": 0, "fov": 50, "position": [0, 2, 8], "look_at": [0, 2, 0]},
                                                                                                             {"t": 1.5, "fov": 40, "position": [3, 2, 8], "look_at": [0, 2, 0], "up": [0.3, 0.954, 0]}]}
        text = self.text(shots={"play": moving, "above": {"fov": 70, "position": [0, 20, 0], "look_at": [0, 0, 0], "up": [0, 0, -1]}})
        self.assertIn("-- python3 <skill-dir>/scripts/mockup.py compare . --capture handoff/play-0.png --shot play --at 0\n", text)
        self.assertRegex(text, "`<skill-dir>` is the folder of the bloxed skill")
        self.assertRegex(text, "1280 x 720, or wider")
        self.assertRegex(text, r"--capture handoff/play-1\.5\.png --shot play --at 1\.5\n.*FieldOfView = 40; .*Vector3\.new\(3, 2, 8\), Vector3\.new\(0, 2, 0\), Vector3\.new\(0\.3, 0\.954, 0\)\)")
        self.assertRegex(text, r"--capture handoff/above\.png --shot above\n.*\"Rune stone origin\", true.*Vector3\.new\(0, 0, 0\), Vector3\.new\(0, 0, -1\)\)")
        self.assertIn("CameraType.Fixed", text, "and the way back")


    def test_a_shot_that_was_lit_by_lamps_of_its_own(self):
        shot = fx.report()["shots"]["play"]
        text = self.text(shots={"play": shot, "plain": {**shot, "lamps": ["work light", "fill"]}})
        self.assertIn("-- The mockup lit this one with work light and fill, which are not handed over: compare its shapes and colors, and not how bright it is.\n-- python3 <skill-dir>/scripts/mockup.py compare . --capture handoff/plain.png --shot plain\n", text)
        self.assertEqual(text.count("The mockup lit this one"), 1)


class PackAgain(Packing):
    """What people did in the last handoff's folder is theirs: the asset IDs they filled in, the scripts they added, the numbers they changed."""

    def test_the_files_it_wrote_are_replaced_and_what_is_theirs_stays(self):
        handoff = self.pack()
        (handoff / "scripts").mkdir()
        (handoff / "scripts" / "Flicker.client.luau").write_text("-- mine")
        (handoff / "HANDOFF.md").write_text("my notes")
        (handoff / "build.luau").write_text((handoff / "build.luau").read_text().replace("Lifetime = 5.333", "Lifetime = 6"))
        (handoff / "flipbooks" / "flame.png").write_bytes(b"painted over")
        self.assertEqual(self.said.count("edited"), 0)
        handoff = self.pack("go again", flipbooks=[])
        self.assertFalse((handoff / "flipbooks").exists(), "nothing plays it any more")
        self.assertEqual((handoff / "edited" / "flipbooks" / "flame.png").read_bytes(), b"painted over")
        self.assertEqual((handoff / "scripts" / "Flicker.client.luau").read_text(), "-- mine")
        self.assertEqual((handoff / "edited" / "HANDOFF.md").read_text(), "my notes")
        self.assertIn("Lifetime = 6", (handoff / "edited" / "build.luau").read_text())
        self.assertIn("go again", (handoff / "HANDOFF.md").read_text())
        self.assertRegex(self.said, r"HANDOFF\.md, build\.luau.*edited")
        (handoff / "HANDOFF.md").write_text("more notes")
        handoff = self.pack("and again")
        self.assertEqual(sorted((path.name, path.read_text()) for path in (handoff / "edited").glob("*.md")), [("HANDOFF-2.md", "more notes"), ("HANDOFF.md", "my notes")])

    def test_an_id_stays_with_its_picture(self):
        handoff = self.pack(flipbooks=[fx.flipbook(), fx.flipbook(name="smoke", file="flipbooks/smoke.png")])
        script = handoff / "build.luau"
        script.write_text(script.read_text().replace('["flipbooks/flame.png"] = 0,', '["flipbooks/flame.png"] = "rbxassetid://123456789012345",').replace('["flipbooks/smoke.png"] = 0,', '["flipbooks/smoke.png"] = 77,\n\t["theirs.png"] = 88'))
        fire, flame = fx.flipbook(name="fire", file="flipbooks/fire.png"), (handoff / "flipbooks" / "flame.png").read_bytes()
        again = (self.pack(flipbooks=[fire, fx.flipbook(name="smoke", file="flipbooks/smoke.png")], files={"flipbooks/fire.png": flame, "flipbooks/smoke.png": fx.png(16, 16, (1, 2, 3, 255))}) / "build.luau").read_text()
        self.assertIn('["flipbooks/fire.png"] = 123456789012345,', again, "the same picture under another name")
        self.assertIn('["flipbooks/smoke.png"] = 0,', again, "another picture under the same name")
        self.assertFalse((self.folder / "handoff" / "edited").exists(), "filling in the IDs is what it is for")
        self.assertRegex(self.said, "1 asset ID kept")
        self.assertIn('["flipbooks/fire.png"] = 123456789012345,', (self.pack(flipbooks=[fire], files={"flipbooks/fire.png": flame}) / "build.luau").read_text(), "and the time after that")

    def test_an_id_in_any_quotes_is_kept(self):
        books = [fx.flipbook(name=name, file=f"flipbooks/{name}.png") for name in ("a", "b", "c", "d")]
        script = self.pack(flipbooks=books) / "build.luau"
        text = script.read_text()
        for name, value in (("a", "11"), ("b", '"rbxassetid://22"'), ("c", "'rbxassetid://33'"), ("d", "`rbxassetid://44`")):
            text = text.replace(f'["flipbooks/{name}.png"] = 0,', f'["flipbooks/{name}.png"] = {value},')
        script.write_text(text)
        again = (self.pack(flipbooks=books) / "build.luau").read_text()
        self.assertEqual(re.findall(r'\["flipbooks/(.)\.png"\] = (\d+),', again), [("a", "11"), ("b", "22"), ("c", "33"), ("d", "44")])

    def test_the_day_stays_with_the_words_and_the_pictures(self):
        """The guide asks for the same words again after a change to a note, and nobody said anything on that day."""
        def day():
            return json.loads((self.folder / "handoff" / "handoff.json").read_text())["approved"]["on"]
        self.pack("yes, love it", on="2026-01-02")
        self.pack("yes, love it")
        self.assertEqual(day(), "2026-01-02")
        self.pack("yes, and this one too")
        self.assertEqual(day(), mockup.date.today().isoformat())
        self.pack("yes, and this one too", on="2026-02-03")
        self.assertEqual(day(), "2026-02-03")
        self.pack("yes, and this one too", files={"stills/play-0-carries.png": fx.png(16, 9, (9, 9, 9, 255))})
        self.assertEqual(day(), mockup.date.today().isoformat(), "nobody can have said it about these before they were there")
        self.assertRegex(self.said, "not the pictures.*on 2026-02-03")

    def test_it_can_be_run_from_inside_the_handoff(self):
        (self.pack() / "mine.txt").write_text("mine")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder / "handoff")
        with contextlib.redirect_stdout(io.StringIO()):
            mockup.pack("..", "go")
        self.assertEqual((self.folder / "handoff" / "mine.txt").read_text(), "mine")
        self.assertFalse((self.folder / "out" / "handoff-before").exists())

    def test_an_id_that_nobody_filled_in_is_not_kept(self):
        for _ in range(2):
            self.pack()
            self.assertNotIn("asset ID", self.said)

    def test_old_words_for_new_pictures_are_pointed_at(self):
        still, about = "stills/play-0-carries.png", r"not the pictures.*yes, love it.*: play-0-carries\.png"
        self.pack("yes, love it")
        self.assertNotIn("not the pictures", self.said)
        self.pack("yes, love it")
        self.assertNotIn("not the pictures", self.said, "only a number changed, or nothing did")
        self.pack("yes, love it", files={still: fx.png(16, 9, (9, 9, 9, 255))})
        self.assertRegex(self.said, about)
        self.pack("yes, this one too", files={still: fx.png(16, 9, (90, 9, 9, 255))})
        self.assertNotIn("not the pictures", self.said, "new words are about the new pictures")
        self.pack("yes, this one too", files={still: fx.png(16, 9, (9, 90, 9, 255))}, on="2026-01-02")
        self.assertNotIn("not the pictures", self.said, "whoever gives the day keeps track of what was approved")

    def test_what_the_script_asks_for_is_kept_too(self):
        script = self.pack() / "build.luau"
        script.write_text(script.read_text().replace("local WHOLE_PLACE = false", "local WHOLE_PLACE = true").replace("local TURN: number? = nil", "local TURN: number? = -90"))
        again = (self.pack("go again") / "build.luau").read_text()
        self.assertIn("local WHOLE_PLACE = true\n", again)
        self.assertIn("local TURN: number? = -90\n", again)
        self.assertFalse((self.folder / "handoff" / "edited").exists())

    def test_a_handoff_from_somewhere_else_is_all_theirs(self):
        (self.folder / "handoff" / "flipbooks").mkdir(parents=True)
        for name in ("HANDOFF.md", "handoff.json", "flipbooks/flame.png", ".notes"):
            (self.folder / "handoff" / name).write_text("[]")
        handoff = self.pack()
        self.assertEqual(sorted(path.relative_to(handoff / "edited").as_posix() for path in (handoff / "edited").rglob("*") if path.is_file()), ["HANDOFF.md", "flipbooks/flame.png", "handoff.json"])
        self.assertEqual((handoff / ".notes").read_text(), "[]")
        (handoff / "handoff.json").unlink()
        shutil.rmtree(handoff / "edited")
        self.assertFalse((self.pack() / "edited").exists(), "what is the same as the new one is nothing to keep")

    def test_a_folder_of_theirs_in_the_way_of_a_file_and_a_link(self):
        handoff = self.pack(flipbooks=[])
        (handoff / "flipbooks").write_text("a file with the name of a folder")
        (handoff / "elsewhere").symlink_to(self.root, target_is_directory=True)
        handoff = self.pack()
        self.assertEqual((handoff / "edited" / "flipbooks").read_text(), "a file with the name of a folder")
        self.assertTrue((handoff / "elsewhere").is_symlink(), "and what it leads to is not copied")

    def test_stopping_half_way_leaves_the_last_one_alone(self):
        handoff = self.pack()
        before = {path.name: path.read_bytes() for path in handoff.rglob("*") if path.is_file()}
        write, mockup.handoff_text = mockup.handoff_text, lambda data: 1 / 0
        self.addCleanup(setattr, mockup, "handoff_text", write)
        with self.assertRaises(ZeroDivisionError):
            self.pack("go again")
        self.assertEqual({path.name: path.read_bytes() for path in handoff.rglob("*") if path.is_file()}, before)
        aside = lambda: [path.name for path in (self.folder / "out").glob("handoff*")]
        self.assertEqual(aside(), [])
        mockup.handoff_text = write
        handoff.rename(self.folder / "out" / "handoff-before")  # the last time stopped between its two last steps
        (self.folder / "out" / "handoff-before" / "mine.txt").write_text("mine")
        self.assertEqual((self.pack("go again") / "mine.txt").read_text(), "mine")
        self.assertEqual(aside(), [])
        shutil.copytree(handoff, self.folder / "out" / "handoff-before")  # and here just after them
        (handoff / "mine.txt").write_text("mine, and newer")
        self.assertEqual((self.pack("go again") / "mine.txt").read_text(), "mine, and newer")
        self.assertEqual(aside(), [])


class Alone(Folder):
    def test_one_command_at_a_time_on_one_mockup(self):
        self.rendered()
        link = self.root / "link"
        link.symlink_to(self.folder)
        mockup.new(self.root / "other")
        def inside(folder):
            for same in (folder, link):
                for work in (lambda: mockup.render(same), lambda: mockup.compare(same), lambda: mockup.pack(same, "go")):
                    with self.assertRaisesRegex(mockup.Problem, "another command is at work on this mockup"):
                        work()
            with self.assertRaisesRegex(mockup.Problem, "there is no render yet"):
                mockup.pack(self.root / "other", "go")
        mockup.alone(inside)(self.folder)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNotNone(mockup.pack(self.folder, "go"), "and it lets go")

    def test_a_command_that_was_killed_does_not_leave_it_locked(self):
        self.rendered()
        code = f"import os, sys; sys.path.insert(0, {str(fx.REPO / 'bloxed' / 'scripts')!r}); import mockup; mockup.alone(lambda folder: os._exit(9))({str(self.folder)!r})"
        self.assertEqual(subprocess.run([sys.executable, "-B", "-c", code]).returncode, 9)
        with contextlib.redirect_stdout(io.StringIO()):
            mockup.pack(self.folder, "go")

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "needs a file that cannot be deleted")
    def test_what_cannot_be_removed_is_named(self):
        self.rendered()
        clips = self.folder / "out" / "clips"
        clips.chmod(0o500)
        self.addCleanup(clips.chmod, 0o700)
        with self.assertRaisesRegex(mockup.Problem, r"play-\w+\.mp4 cannot be removed"):
            mockup.clear(self.folder / "out")

    def test_the_pictures_a_piece_can_ask_for(self):
        self.rendered()
        (self.folder / "textures").mkdir()
        for name, size in (("textures/ember.png", (8, 4)), ("textures/twice.png", (8, 8)), ("out/textures/twice.png", (4, 4)), ("out/textures/embers_texture.png", (16, 2))):
            (self.folder / name).write_bytes(fx.png(*size))
        (self.folder / "torn.png").write_bytes(b"not a picture")
        found = mockup.facts(self.folder)
        self.assertEqual(found["pictures"], {"textures/ember.png": [8, 4], "textures/embers_texture.png": [16, 2], "textures/twice.png": [4, 4], "torn.png": None})
        self.assertEqual(found["twice"], ["textures/twice.png"])


if __name__ == "__main__":
    unittest.main()
