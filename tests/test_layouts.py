from pathlib import Path
import importlib.util
import unittest

spec = importlib.util.spec_from_file_location("layouts", Path(__file__).parents[1] / "src/layouts.py")
layouts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layouts)


class LayoutTest(unittest.TestCase):
    def test_reconstructs_asymmetric_nested_dwindle(self):
        boxes = [(12, 38, 483, 1102), (519, 38, 1645, 1102),
                 (2188, 38, 552, 539), (2188, 601, 552, 539)]
        tree = layouts.split_tree(dict(enumerate(boxes)), (10, 36, 2742, 1142))
        self.assertEqual(tree["axis"], 0)
        self.assertEqual(tree["first"], 0)
        self.assertAlmostEqual(tree["ratio"], 2 * 497 / 2732)
        right = tree["second"]
        self.assertEqual(right["first"], 1)
        self.assertAlmostEqual(right["ratio"], 2 * 1669 / 2235)
        self.assertEqual(right["second"], {"axis": 1, "ratio": 1, "first": 2, "second": 3})

    def test_rejects_overlapping_tiles(self):
        with self.assertRaises(layouts.LayoutError):
            layouts.split_tree({0: (0, 0, 60, 50), 1: (40, 0, 60, 50)}, (0, 0, 100, 50))


if __name__ == "__main__":
    unittest.main()
