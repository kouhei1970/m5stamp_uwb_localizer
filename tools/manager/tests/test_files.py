"""Registry file handling and package.py collection.
台帳ファイルと、ビルド結果の取り込み。"""
import json
import os
import unittest

from helpers import BLANK1, Case, images, jobs

import device
import package
import registry

SDK = ('CONFIG_IDF_TARGET="esp32s3"\nCONFIG_UWB_TAG_BOARD_STAMPFLY=y\n'
       "# CONFIG_UWB_TAG_BOARD_STAMPS3 is not set\nCONFIG_UWB_TAG_METHOD_DS=y\n")


class RegistryFile(Case):
    def test_corrupt_file_is_kept(self):
        path = os.path.join(self.home, "registry.json")
        with open(path, "w") as f:
            f.write("{broken")
        m = jobs.Manager(self.home, self.fake, self.images_dir)
        self.assertTrue(any("壊れて" in w for w in m.state()["warnings"]))
        with self.assertRaises((registry.RegistryError, jobs.ApiError)):
            m.register({"mac": BLANK1, "role": "anchor", "board": "stamps3mini",
                        "confirm_board": True})
        with self.assertRaises(jobs.ApiError):
            m.build({"variants": ["tag-stampfly"]})
        with open(path) as f:
            self.assertEqual(f.read(), "{broken")

    def test_previous_version_is_backed_up(self):
        self.reg(BLANK1)
        self.m.update({"mac": BLANK1, "label": "second"})
        names = os.listdir(os.path.join(self.home, "backups"))
        self.assertTrue(names)
        self.m.remove({"mac": BLANK1})
        self.assertEqual(self.m.registry.devices(), {})
        self.assertEqual(jobs.Manager(self.home, self.fake, self.images_dir)
                         .registry.devices(), {})

    def test_build_job_uses_the_backend(self):
        job = self.ok("build", variants=["tag-stampfly"])
        self.assertIsNone(job["mac"])


class Collect(Case):
    def build_dir(self, sdk=SDK, extra=None, project="uwb_tag"):
        d = os.path.join(self.home, "build")
        os.makedirs(os.path.join(d, "bootloader"), exist_ok=True)
        os.makedirs(os.path.join(d, "partition_table"), exist_ok=True)
        files = {"0x0": "bootloader/bootloader.bin",
                 "0x8000": "partition_table/partition-table.bin",
                 "0x10000": "uwb_tag.bin"}
        files.update(extra or {})
        data = {"bootloader/bootloader.bin": images.fake_bootloader(),
                "partition_table/partition-table.bin": images.fake_partition_table(),
                "uwb_tag.bin": images.fake_app(project, "v9.9", "StampFly")}
        for rel, content in data.items():
            with open(os.path.join(d, rel), "wb") as f:
                f.write(content)
        with open(os.path.join(d, "sdkconfig"), "w") as f:
            f.write(sdk)
        with open(os.path.join(d, "flasher_args.json"), "w") as f:
            json.dump({"flash_files": files}, f)
        return d

    def test_collect(self):
        out = os.path.join(self.home, "out")
        for _ in range(2):  # second time replaces atomically
            package.collect(self.build_dir(), "tag-stampfly", out, "abc", True)
        man, _files = images.load(out, "tag-stampfly")
        self.assertEqual((man["version"], man["board"], man["git"], man["dirty"]),
                         ("v9.9", "stampfly", "abc", True))
        self.assertEqual(os.listdir(out), ["tag-stampfly"])

    def test_collect_refuses(self):
        out = os.path.join(self.home, "out")
        cases = [
            {"sdk": SDK.replace("BOARD_STAMPFLY=y", "BOARD_STAMPS3MINI=y")},
            {"sdk": SDK.replace("BOARD_STAMPFLY=y", "BOARD_STAMPS3=y")},
            {"sdk": SDK.replace("METHOD_DS=y", "METHOD_SS=y")},
            {"extra": {"0xe000": "uwb_tag.bin"}},
            {"project": "uwb_anchor"},
        ]
        for kw in cases:
            with self.assertRaises(package.PackageError, msg=kw):
                package.collect(self.build_dir(**kw), "tag-stampfly", out)
        self.assertFalse(os.path.exists(os.path.join(out, "tag-stampfly")))


class EsptoolPython(unittest.TestCase):
    """An ESP-IDF terminal offers esptool v4 first / IDF 用の端末では 4 系が先に来る"""

    def test_old_and_missing_versions_are_passed_over(self):
        here = os.path.dirname(os.path.abspath(__file__))
        paths = [os.path.join(here, n) for n in ("helpers.py", "test_rules.py", "test_files.py")]
        answers = dict(zip(paths, [("/idf/python", 4), None, ("/good/python", 5)]))
        self.assertEqual(device.find_esptool_python(paths, answers.get), "/good/python")
        with self.assertRaises(device.DeviceError) as c:
            device.find_esptool_python(paths[:2], answers.get)
        self.assertIn("pip install", str(c.exception))


if __name__ == "__main__":
    unittest.main()
