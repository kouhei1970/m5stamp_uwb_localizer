"""First use: 4 Mini DIP + 1 StampFly, end to end.
最初の利用場面を通しで確かめる。"""
import subprocess
import unittest
from unittest import mock

import serial

from helpers import BLANK1, FLY, MINIS, OLD_ANCHOR, OLD_TAG, Case


class EndToEnd(Case):
    def test_first_use_five_devices(self):
        boom = AssertionError("touched the real world")
        with mock.patch.object(subprocess, "Popen", side_effect=boom), \
                mock.patch.object(serial, "Serial", side_effect=boom):
            self.flow()

    def flow(self):
        state = self.m.state()
        self.assertEqual(len(state["ports"]), 5)
        self.assertFalse(any(p["registered"] for p in state["ports"]))
        for mac in MINIS:
            self.reg(mac)
            self.ok("setup", mac, flash=True)
            self.assertTrue(self.verified(mac))
        self.assertEqual([self.dev(m)["addr"] for m in MINIS],
                         ["0x0002", "0x0003", "0x0004", "0x0005"])
        for i, mac in enumerate(MINIS):
            self.place(mac, float(i % 2) * 3, float(i // 2) * 3, 2.4)
        self.reg(FLY)
        job = self.ok("setup", FLY, flash=True)
        self.assertEqual(self.steps(job)["backup"], "done")
        job = self.ok("sync_table", FLY)
        state = self.m.state()
        self.assertTrue(all(d["verified"]["ok"] for d in state["devices"]))
        self.assertEqual(len(state["devices"]), 5)
        addrs = [d["addr"] for d in state["devices"]]
        self.assertEqual(len(set(addrs)), 5)
        tag = next(d for d in state["devices"] if d["role"] == "tag")
        self.assertFalse(tag["table_stale"])
        self.assertFalse(any(d["update_available"] for d in state["devices"]))
        fly = self.fake.device(FLY)
        self.assertEqual([r["addr"] for r in fly.nvs["table"]], [2, 3, 4, 5])
        self.assertTrue(fly.ram["json"])
        # the devices really run with these IDs / 機器側も同じ ID
        self.assertEqual([self.fake.device(m).nvs["addr"] for m in MINIS], [2, 3, 4, 5])

    def test_old_tag_firmware_becomes_anchor(self):
        self.assertEqual(self.m.probe({"mac": OLD_TAG})["app"], "uwb_tag")
        self.reg(OLD_TAG)
        self.bad("verify", OLD_TAG)          # role comes from the registry
        self.ok("setup", OLD_TAG, flash=True)
        self.assertEqual(self.fake.device(OLD_TAG).app()[0], "uwb_anchor")

    def test_probe(self):
        self.assertFalse(self.m.probe({"mac": BLANK1})["responding"])
        got = self.m.probe({"mac": OLD_ANCHOR})
        self.assertEqual((got["app"], got["addr"], got["board"]),
                         ("uwb_anchor", "0x0002", "Stamp-S3 Mini DIP"))
        self.assertFalse(self.m.probe({"mac": FLY})["responding"])
        self.assertEqual(self.fake.esptool_calls, [])

    def test_configure_only(self):
        self.reg(OLD_ANCHOR, addr="0x0007")
        job = self.ok("setup", OLD_ANCHOR, flash=False, wifi={"ssid": "lab", "password": "abcdefgh"})
        steps = self.steps(job)
        self.assertEqual([steps[k] for k in ("identify", "backup", "flash", "replug")],
                         ["skipped"] * 4)
        self.assertEqual(self.fake.esptool_calls, [])
        self.assertEqual(self.dev(OLD_ANCHOR)["wifi_ssid"], "lab")


if __name__ == "__main__":
    unittest.main()
