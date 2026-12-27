import sys
import unittest
import fixtures as fx

sys.path.insert(0, str(fx.REPO / "bloxed/assets/threejs-mockup/gameplay"))
import surfaces


def counts(*pieces):
    return surfaces.inspect(fx.glb([{"name": "part", "primitives": [piece], "translation": pos} for piece, pos in pieces]))["counts"]


class Surfaces(unittest.TestCase):
    def test_shared_edges_separated_sheets_and_partial_overlay(self):
        a = (fx.sheet(2), [0, 0, 0])
        self.assertFalse(counts(a, (fx.sheet(1), [1, 0, 0])))
        self.assertFalse(counts(a, (fx.sheet(1), [0, 0, 0.01])))
        self.assertGreater(counts(a, (fx.sheet(1), [0.75, 0.25, 0.00001]))["depth conflict"], 0)

    def test_normals_winding_and_uv(self):
        box = fx.box()
        box.pop("uvs")
        self.assertFalse(counts((box, [0, 0, 0])))
        box["indices"] = [face[::-1] for face in box["indices"]]
        self.assertEqual(counts((box, [0, 0, 0]))["inside out shell"], 1)
        box["indices"][0] = box["indices"][0][::-1]
        self.assertTrue(counts((box, [0, 0, 0]))["inconsistent winding"])
        sheet = fx.sheet(1)
        sheet["uvs"] = [(x, y / 50) for x, y in sheet["uvs"]]
        self.assertEqual(counts((sheet, [0, 0, 0]))["uv stretch"], 2)
        sheet["normals"] = [(0, 0, -1)] * 4
        self.assertEqual(counts((sheet, [0, 0, 0]))["reversed normal"], 2)
