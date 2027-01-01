"""Anchor names: same spelling as the positioning dashboard (0x0002 -> A0002).
アンカーの呼び名。測位の画面と同じ書き方にする。"""
import json
import os
import re
import unittest

from helpers import BLANK1, BLANK2, FLY, OLD_ANCHOR, Case, jobs

import registry

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class Names(Case):
    def shown(self, mac):
        return next(d["label"] for d in self.m.state()["devices"] if d["mac"] == mac)

    def write_old_ledger(self, **labels):
        """A ledger from a version without "auto_label" / 以前の版の台帳"""
        for mac in (BLANK1, BLANK2, OLD_ANCHOR):
            self.reg(mac)
        with open(self.m.registry.path, encoding="utf-8") as f:
            data = json.load(f)
        for n, mac in enumerate((BLANK1, BLANK2, OLD_ANCHOR), 1):
            d = data["devices"][mac]
            del d["auto_label"]
            d.update(label=labels.get("n%d" % n, "A%d" % n), x=float(n), y=0.0, z=1.0)
        with open(self.m.registry.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.m.registry = registry.Registry(self.home)
        return data["devices"]

    def test_automatic_name_is_made_from_the_id(self):
        self.reg(BLANK1, label="")
        self.reg(BLANK2, label="a0003")
        self.assertEqual((self.shown(BLANK1), self.shown(BLANK2)), ("A0002", "A0003"))

    def test_same_spelling_as_the_positioning_side(self):
        with open(os.path.join(ROOT, "components", "uwb_ranging", "src",
                               "uwb_ranging_anchor_table.cpp"), encoding="utf-8") as f:
            self.assertIn('"A%04X"', f.read())
        self.assertEqual(registry.auto_label("0x00AB"), "A00AB")
        with open(os.path.join(ROOT, "tools", "manager", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("'A' + hex4(n).slice(2)", page)
        self.assertIsNone(re.search(r"dev\('[^']*', 'anchor', 'A\d'", page))

    def test_old_automatic_names_are_shown_by_id_and_nothing_is_rewritten(self):
        self.write_old_ledger(n3="窓ぎわ")
        with open(self.m.registry.path, "rb") as f:
            before = f.read()
        self.assertEqual([self.shown(m) for m in (BLANK1, BLANK2, OLD_ANCHOR)],
                         ["A0002", "A0003", "窓ぎわ"])
        with open(self.m.registry.path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_editing_an_old_entry_keeps_id_and_position(self):
        old = self.write_old_ledger()
        self.m.update({"mac": BLANK2, "z": 2.0})
        d = self.dev(BLANK2)
        self.assertEqual((d["label"], d["addr"], d["x"], d["y"], d["z"]),
                         ("A0003", old[BLANK2]["addr"], 2.0, 0.0, 2.0))

    def test_automatic_name_follows_the_id(self):
        self.reg(BLANK1, label="")
        self.m.update({"mac": BLANK1, "addr": "0x0010"})
        self.assertEqual(self.shown(BLANK1), "A0010")

    def test_typed_name_stays_when_the_id_changes(self):
        self.reg(BLANK1, label="")
        self.m.update({"mac": BLANK1, "label": "A1"})  # typed on purpose / 自分で付けた名前
        self.m.update({"mac": BLANK1, "addr": "0x0010"})
        self.assertEqual(self.shown(BLANK1), "A1")
        self.m.update({"mac": BLANK1, "label": "A0010"})  # back to automatic / 自動に戻る
        self.m.update({"mac": BLANK1, "addr": "0x0011"})
        self.assertEqual(self.shown(BLANK1), "A0011")

    def test_name_of_another_id_is_refused(self):
        with self.assertRaises(registry.RegistryError):
            self.reg(BLANK1, label="A0003")
        self.assertIsNone(self.dev(BLANK1))
        self.reg(BLANK1, label="")
        with self.assertRaises(registry.RegistryError):
            self.m.update({"mac": BLANK1, "label": "A0003"})
        self.assertEqual(self.shown(BLANK1), "A0002")

    def test_messages_use_the_shown_name(self):
        self.write_old_ledger()
        self.m.update({"mac": BLANK2, "x": None})
        with self.assertRaisesRegex(jobs.JobError, "A0003"):
            jobs.table_rows(self.m.registry.devices())
        with self.assertRaisesRegex(registry.RegistryError, "A0002"):
            self.m.update({"mac": BLANK2, "addr": "0x0002"})

    def test_tag_names_are_untouched(self):
        self.reg(FLY, label="A1")
        self.assertEqual(self.shown(FLY), "A1")


if __name__ == "__main__":
    unittest.main()
