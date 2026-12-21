"""Fixed Australian matching and stripping metadata from eligibility."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from australia_pages import parse
from australia_select import prior, schedule, selection


def synthetic():
    seen = prior()[0]
    codes = [f"Z{i:03d}" for i in range(999) if f"Z{i:03d}" not in seen][:64]
    names = {}
    for q in schedule():
        names[q["day"]] = sorted(
            f"{s}00AUS_S_{q['day']}{q['hour']}{minute:02d}_15M_01S_MO.crx.gz"
            for s in codes
            for minute in [0, 15, 30, 45]
        )
    return names


class TestAustraliaNames(unittest.TestCase):
    def test_matching(self):
        names = synthetic()
        output = selection(names)
        self.assertEqual(len(output), 256)
        self.assertEqual(len({r["site"] for r in output}), 64)
        self.assertEqual(len({r["url"] for r in output}), 256)
        for day in names:
            names[day] = names[day][1:]
        with self.assertRaises(ValueError):
            selection(names)

    def test_duplicate(self):
        names = synthetic()
        day = min(names)
        names[day].append(names[day][-1])
        with self.assertRaises(ValueError):
            selection(names)

    def test_redacted(self):
        name = next(iter(synthetic().values()))[0]

        def page(size):
            return (
                f"<root><Prefix>X/</Prefix><Contents><Key>X/{name}</Key>"
                f"<Size>{size}</Size><LastModified>private</LastModified></Contents>"
                "<KeyCount>1</KeyCount><IsTruncated>false</IsTruncated></root>"
            ).encode()

        self.assertEqual(
            parse(page("not measured"), "X/", stamps=False), ({name: None}, None)
        )
        self.assertEqual(
            parse(page(1), "X/", stamps=False), parse(page(2), "X/", stamps=False)
        )
        self.assertEqual(parse(page(5), "X/", stamps=True)[0][name]["listed_bytes"], 5)
        with self.assertRaises(ValueError):
            parse(page(5), "Y/", stamps=False)
