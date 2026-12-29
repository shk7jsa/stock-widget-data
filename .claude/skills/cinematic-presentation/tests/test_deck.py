"""Run from the skill root with python3 -m unittest discover -s tests."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from audit_deck import audit
from build_cover import build
from build_talk import create


class DeckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.deck = Path(folder.name) / "talk"
        self.index = self.deck / "index.html"
        self.image = ROOT / "assets/starter/media/cover.jpg"
        base = dict(label="Test", speech="Notes", source="Fixture", seconds=15)
        self.plan = dict(title="Sample", topics=["a", "b", "c"], limit=30,
                         takeaway="Demo", basis="Fixture", visual="Text",
                         slides=[base, dict(base, heading="Results", layout="metrics",
                                 points=[dict(label="A", value=0, unit="%"),
                                         dict(label="B & C", value=12, unit="%")],
                                 qualification="Illustration <only>")])

    def test_rebuild_metrics(self):
        create(self.plan, self.deck, None)
        html = self.index.read_text(encoding="utf-8")
        self.assertIn('data-count aria-hidden="true">0</b>', html)
        self.assertIn('aria-label="12%"', html)
        self.assertIn('B &amp; C', html)
        self.assertIn('Illustration &lt;only&gt;', html)
        self.assertEqual(audit(self.index), dict(slides=2, planned_seconds=30, errors=[]))

    def test_add_and_replace_cover_on_text_deck(self):
        self.plan["slides"][1].update(layout="flow", points=[dict(label="A", text="B")])
        create(self.plan, self.deck, None)
        self.assertFalse((self.deck / "media").exists())
        for _ in range(2):
            build(self.deck, self.image, poster_only=True)
            html = self.index.read_text(encoding="utf-8")
            self.assertEqual(html.count('id="cover-toggle"'), 1)
            self.assertEqual(html.count('data-cover-poster'), 1)
            self.assertEqual(html.count('data-notes hidden'), 2)
            self.assertFalse(audit(self.index)["errors"])

    def test_refuse_broken_markers(self):
        self.deck.mkdir()
        broken = '<section id="intro" data-slide><!-- cover-media:start --></section>'
        self.index.write_text(broken, encoding="utf-8")
        with self.assertRaises(ValueError):
            build(self.deck, self.image, poster_only=True)
        self.assertEqual(self.index.read_text(encoding="utf-8"), broken)

    def test_refuse_lossy_counter(self):
        self.plan["slides"][1]["points"][0]["value"] = 2.5
        with self.assertRaises(ValueError):
            create(self.plan, self.deck, None)
        self.assertFalse(self.deck.exists())
