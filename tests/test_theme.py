"""Checks that text stays readable after a change to the colors in styles/tailwind.css.

WCAG AA asks for a contrast of 4.5 to 1 for text, and 3 to 1 for the outline of a field.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "styles/tailwind.css").read_text()
BOTH = re.findall(r"--color-([\w-]+): light-dark\((#[0-9a-f]{6}), (#[0-9a-f]{6})\);", CSS)
THEMES = {
    "day": {name: day for name, day, _ in BOTH},
    "night": {name: night for name, _, night in BOTH},
}

# Text color, the surfaces it appears on, and the contrast it needs.
PAIRS = [
    ("ink", ["sky", "found", "page", "side", "card", "mist", "notice", "added", "removed"], 4.5),
    ("soft", ["sky", "page", "side", "card", "mist"], 4.5),
    ("brand-deep", ["sky", "page", "card", "mist", "notice"], 4.5),
    ("fault", ["sky", "page", "side", "card", "mist"], 4.5),
    ("on-brand", ["brand", "brand-deep", "fault"], 4.5),
    ("card", ["ink", "soft"], 4.5),
    *((f"code-{part}", ["side"], 4.5) for part in ("word", "text", "number", "name")),
    ("warn-text", ["side", "mist"], 4.5),
    ("edge", ["page", "card"], 3),
    ("brand", ["page", "card"], 3),
    ("warn", ["page", "card"], 3),
]


def light(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(colors, one, other):
    high, low = sorted((light(colors[one]), light(colors[other])), reverse=True)
    return (high + 0.05) / (low + 0.05)


class TestTheme(unittest.TestCase):
    def test_contrast(self):
        self.assertEqual(len(BOTH), CSS.count("  --color-"), "every color needs a day and a night")
        for theme, colors in THEMES.items():
            for text, surfaces, needed in PAIRS:
                for surface in surfaces:
                    with self.subTest(f"{text} on {surface} by {theme}"):
                        self.assertGreaterEqual(contrast(colors, text, surface), needed)

    def test_built_css_is_current(self):
        built = (ROOT / "frontend/css/app.css").read_text()
        for name, day, night in BOTH:
            with self.subTest(name):
                self.assertIn(f"--color-{name}:light-dark(", built)

    def test_motion_only_for_those_who_want_it(self):
        still = CSS[:CSS.index("@media (prefers-reduced-motion: no-preference)")]
        self.assertNotIn("animation:", still)
        self.assertNotIn("transition", still)

    def test_page_brings_nothing_from_outside(self):
        for path in [*(ROOT / "frontend").rglob("*.css"), ROOT / "frontend/index.html"]:
            loads = re.findall(r"""(?:url\(|src=)["']?(https?:[^"')]+)""", path.read_text())
            self.assertEqual(loads, [], path.name)


if __name__ == "__main__":
    unittest.main()
