"""Checks that the manual names buttons and places as the app does, and that the sign is the same everywhere."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = (ROOT / "frontend/manual.md").read_text()
PAGE = "\n".join(path.read_text() for path in [
    ROOT / "frontend/index.html", *sorted((ROOT / "frontend/js").glob("*.js")),
    ROOT / "android/app/src/main/res/values/strings.xml"])
# What Android, the Play Store and GitHub call their own things.
ELSEWHERE = {"Releases", ".apk", ".txt", ".md", "Install", "Android System WebView", "+"}


class Manual(unittest.TestCase):
    def test_buttons_have_their_real_names(self):
        named = set(re.findall(r"(?:press|open|under|in|then|or|and) (?:the )?\*\*([^*]+)\*\*", MANUAL, re.I))
        self.assertGreater(len(named), 25)
        for name in sorted(named - ELSEWHERE):
            shown = re.search(rf'(?:>|"|`|: ){re.escape(name)}(?:<|"|`| \$)', PAGE)
            self.assertTrue(shown, f"The app has no button or place called {name}")

    def test_it_names_the_models_the_app_suggests(self):
        for name in re.findall(r"\b(?:qwen|gemma|llama)[\w.]*:[\w.-]*\w", MANUAL):
            self.assertIn(f'"{name}"', PAGE)

    def test_it_can_be_shown_in_the_app(self):
        parts = MANUAL.split("\n## ")
        self.assertTrue(MANUAL.startswith("# "))
        self.assertGreater(len(parts), 10)
        self.assertNotIn("](", MANUAL)  # links to files on GitHub would lead nowhere in the app
        self.assertNotIn("\n### ", MANUAL)


class Sign(unittest.TestCase):
    def test_the_same_shapes_everywhere(self):
        """Each picture of the sign has ten shapes, at whatever size."""
        folder = ROOT / "android/app/src/main/res/drawable"
        for path in [ROOT / "frontend/favicon.svg", ROOT / "frontend/sign.svg", folder / "icon_front.xml",
                     folder / "icon_small.xml", folder / "splash_art.xml", folder / "splash_icon.xml"]:
            text = path.read_text()
            white = re.findall(r'(?:#FFFFFF" android:fillType="evenOdd" android:pathData|fill-rule="evenodd" d)="([^"]+)"', text)
            self.assertEqual(sum(d.count("M") for d in white), 10, path.name)

    def test_no_shape_of_icon_cuts_it(self):
        """Android always shows the middle circle of 66 of the 108 parts."""
        text = (ROOT / "android/app/src/main/res/drawable/icon_front.xml").read_text()
        numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", re.search(r'pathData="([^"]+)"', text)[1])]
        far = max(((x - 54) ** 2 + (y - 54) ** 2) ** 0.5 for x, y in zip(numbers[::2], numbers[1::2]))
        self.assertLess(far, 33)


if __name__ == "__main__":
    unittest.main()
