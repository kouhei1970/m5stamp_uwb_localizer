"""Stamp-S3 Mini DIP as a tag, next to the StampFly.
Stamp-S3 Mini DIP をタグとして使う場合の試験。"""
import json
import os
import subprocess
import unittest
from unittest import mock

from helpers import BLANK1, BLANK2, FLY, OLD_ANCHOR, OLD_TAG, Case, device, images, jobs

import package
import registry

EIGHT_MB = 8 * 1024 * 1024


class MiniTagCase(Case):
    def mini(self, mac=BLANK1, **kw):
        body = {"role": "tag", "board": "stamps3mini", "label": "mini"}
        body.update(kw)
        return self.reg(mac, **body)

    def table(self, mac):
        return [(r["addr"], r["x"]) for r in self.fake.device(mac).nvs["table"]]

    def read_sizes(self):
        return [c[c.index("read-flash") + 2] for c in self.fake.esptool_calls if "read-flash" in c]


class Pairs(MiniTagCase):
    def test_variants_match_the_accepted_pairs(self):
        self.assertEqual(sorted((r, b) for r, b, _p in images.VARIANTS.values()),
                         sorted(registry.PAIRS))

    def test_anchor_on_stampfly_is_refused(self):
        with self.assertRaises(jobs.ApiError):
            self.reg(FLY, role="anchor", board="stampfly")
        self.assertIsNone(self.dev(FLY))
        with self.assertRaises(registry.RegistryError):
            self.m.registry.change(lambda d: d.update({FLY: {
                "mac": FLY, "role": "anchor", "board": "stampfly", "addr": "0x0002"}}))


class Board(MiniTagCase):
    def test_stampfly_image_is_not_written_to_pico(self):
        self.reg(FLY)
        self.fake.device(FLY).chip = device.PICO
        self.bad("setup", FLY, flash=True)
        self.assertEqual(self.writes(), [])

    def test_mini_tag_image_is_not_written_to_qfn56(self):
        self.mini()
        self.fake.device(BLANK1).chip = device.QFN56
        self.bad("setup", BLANK1, flash=True)
        self.assertEqual(self.writes(), [])

    def test_console_board_name_stops_a_mini_tag(self):
        self.mini(OLD_TAG)
        app = images.fake_app("uwb_tag", "v1", "M5StampS3A")
        self.fake.device(OLD_TAG).flash[0x10000:0x10000 + len(app)] = app
        self.bad("setup", OLD_TAG, flash=True)
        self.assertEqual(self.fake.esptool_calls, [])


class Setup(MiniTagCase):
    def test_setup_without_backup_or_nvs_write(self):
        dev = self.fake.device(BLANK1)
        dev.nvs["marker"] = 1
        dev.flash[0x9000:0xF000] = b"N" * 0x6000
        self.mini()
        job = self.ok("setup", BLANK1, flash=True)
        self.assertTrue(self.verified(BLANK1))
        self.assertEqual(self.steps(job)["backup"], "skipped")
        self.assertNotIn(hex(EIGHT_MB), self.read_sizes())
        self.assertEqual(dev.flash[0x9000:0xF000], b"N" * 0x6000)
        self.assertEqual(dev.nvs["marker"], 1)
        write = self.writes()[0]
        self.assertEqual(write[write.index("write-flash") + 1::2], ["0x0", "0x8000", "0x10000"])
        self.assertEqual(dev.app()[::2], ("uwb_tag", "Stamp-S3 Mini DIP"))
        self.assertEqual(self.dev(BLANK1)["firmware"]["variant"], "tag-stamps3mini")
        self.assertIsNone(self.dev(BLANK1)["backup"])
        with self.assertRaises(jobs.ApiError):
            self.m.restore({"mac": BLANK1})

    def test_old_anchor_is_registered_again_as_a_tag(self):
        self.reg(OLD_ANCHOR)
        self.ok("setup", OLD_ANCHOR, flash=True)
        self.m.remove({"mac": OLD_ANCHOR})
        self.assertEqual(self.mini(OLD_ANCHOR)["addr"], "0x0001")
        self.ok("setup", OLD_ANCHOR, flash=True)
        self.assertTrue(self.verified(OLD_ANCHOR))
        self.assertEqual(self.fake.device(OLD_ANCHOR).app()[0], "uwb_tag")


class TwoTags(MiniTagCase):
    def test_both_get_positions_and_records_stay_apart(self):
        self.reg(BLANK2)
        self.place(BLANK2, 1.0, 2.0, 2.4)
        self.reg(FLY)
        self.mini()
        self.ok("setup", FLY, flash=True)
        self.ok("setup", BLANK1, flash=True)
        for mac in (FLY, BLANK1):
            self.assertEqual(self.dev(mac)["addr"], "0x0001")
            self.assertEqual(self.table(mac), [(2, 1.0)])
        state = self.m.state()
        tags = [d for d in state["devices"] if d["role"] == "tag"]
        self.assertEqual([(d["update_available"], d["table_stale"]) for d in tags],
                         [(False, False)] * 2)
        self.assertEqual(state["next_addr"], "0x0003")
        # writing one leaves the other record alone / 片方への書き込みは他方を変えない
        self.place(BLANK2, 5.0, 2.0, 2.4)
        fly = self.dev(FLY)
        self.ok("sync_table", BLANK1)
        self.assertEqual(self.dev(FLY), fly)
        mini = self.dev(BLANK1)
        self.ok("sync_table", FLY)
        self.assertEqual(self.dev(BLANK1), mini)
        self.assertEqual((self.table(FLY), self.table(BLANK1)), ([(2, 5.0)], [(2, 5.0)]))
        # both survive a reload / 読み直しても残る
        again = jobs.Manager(self.home, self.fake, self.images_dir)
        self.assertIsNone(again.registry.error)
        self.assertEqual(len(again.registry.devices()), 3)

    def test_anchor_ids_still_never_collide(self):
        self.mini()
        self.reg(FLY)
        self.reg(BLANK2)
        with self.assertRaises(registry.RegistryError):
            self.reg(OLD_ANCHOR, addr="0x0002")
        with self.assertRaises(registry.RegistryError):
            self.reg(OLD_ANCHOR, addr="0x0001")
        self.assertEqual(self.reg(OLD_ANCHOR)["addr"], "0x0003")
        with self.assertRaises(registry.RegistryError):
            self.m.update({"mac": OLD_ANCHOR, "addr": "0x0002"})
        with self.assertRaises(registry.RegistryError):
            self.m.update({"mac": BLANK1, "addr": "0x0007"})


class OldLedger(MiniTagCase):
    def test_schema_1_with_one_tag_is_read_as_is(self):
        def entry(mac, role, board, addr):
            return {"mac": mac, "role": role, "board": board, "label": addr, "addr": addr,
                    "x": None, "y": None, "z": None, "delay_m": 0.0, "enabled": True,
                    "wifi_ssid": None, "firmware": None, "verified": None,
                    "table_hash": None, "backup": None}
        data = {"schema": 1, "devices": {
            BLANK1: entry(BLANK1, "anchor", "stamps3mini", "0x0002"),
            FLY: entry(FLY, "tag", "stampfly", "0x0001")}}
        with open(os.path.join(self.home, "registry.json"), "w") as f:
            json.dump(data, f)
        m = jobs.Manager(self.home, self.fake, self.images_dir)
        self.assertIsNone(m.registry.error)
        self.assertEqual(m.registry.devices(), data["devices"])


class Package(MiniTagCase):
    def test_collect_mini_tag(self):
        d = os.path.join(self.home, "build")
        files = {"0x0": ("bootloader.bin", images.fake_bootloader()),
                 "0x8000": ("partition-table.bin", images.fake_partition_table()),
                 "0x10000": ("uwb_tag.bin",
                             images.fake_app("uwb_tag", "v9.9", "Stamp-S3 Mini DIP"))}
        os.makedirs(d)
        for name, data in files.values():
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
        with open(os.path.join(d, "flasher_args.json"), "w") as f:
            json.dump({"flash_files": {k: v[0] for k, v in files.items()}}, f)
        with open(os.path.join(d, "sdkconfig"), "w") as f:
            f.write('CONFIG_IDF_TARGET="esp32s3"\nCONFIG_UWB_TAG_BOARD_STAMPS3MINI=y\n'
                    "CONFIG_UWB_TAG_METHOD_DS=y\n")
        out = os.path.join(self.home, "out")
        with self.assertRaises(package.PackageError):
            package.collect(d, "tag-stampfly", out)
        package.collect(d, "tag-stamps3mini", out)
        man, _files = images.load(out, "tag-stamps3mini")
        self.assertEqual((man["role"], man["board"]), ("tag", "stamps3mini"))

    def test_build_command(self):
        with mock.patch.object(package, "idf_command", side_effect=lambda a: a), \
                mock.patch.object(subprocess, "call", return_value=0) as call:
            path = package.build("tag-stamps3mini", repo="/repo")
        self.assertEqual(call.call_args[0][0],
                         [os.path.join("/repo", "tools", "build_stamps3mini.sh"), "tag", "build"])
        self.assertEqual(path, os.path.join("/repo", "firmware", "tag", "build_stamps3mini"))


if __name__ == "__main__":
    unittest.main()
