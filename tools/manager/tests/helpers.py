"""Shared set-up for the tests (no hardware, scaled time).
テスト共通の準備（実機なし、時間は縮める）。"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import device    # noqa: E402
import images    # noqa: E402
import jobs      # noqa: E402

SCALE = 0.05
BLANK1, BLANK2, OLD_ANCHOR, OLD_TAG = ("7C:E8:B1:00:00:0%d" % i for i in range(1, 5))
FLY = "34:85:18:00:00:0F"
MINIS = (BLANK1, BLANK2, OLD_ANCHOR, OLD_TAG)


class Case(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="uwb-test-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.images_dir = os.path.join(self.home, "images")
        self.fake = device.FakeBackend(self.images_dir, scale=SCALE)
        self.m = jobs.Manager(self.home, self.fake, self.images_dir)

    def reg(self, mac, **kw):
        tag = mac == FLY
        body = {"mac": mac, "role": "tag" if tag else "anchor",
                "board": "stampfly" if tag else "stamps3mini",
                "label": "fly" if tag else "A%s" % mac[-1], "confirm_board": True}
        body.update(kw)
        return self.m.register(body)["device"]

    def run_job(self, name, mac=None, **body):
        if mac:
            body["mac"] = mac
        getattr(self.m, name)(body)
        job = self.m.wait(60)
        self.assertNotIn(job["state"], ("running", "waiting_user"), job)
        return job

    def ok(self, name, mac=None, **body):
        job = self.run_job(name, mac, **body)
        self.assertEqual(job["state"], "done", (job["error"], job["log"][-20:]))
        return job

    def bad(self, name, mac=None, **body):
        job = self.run_job(name, mac, **body)
        self.assertEqual(job["state"], "failed", job)
        self.assertFalse(self.verified(job["mac"]))
        return job

    def dev(self, mac):
        return self.m.registry.get(mac)

    def verified(self, mac):
        return bool((self.dev(mac).get("verified") or {}).get("ok"))

    def writes(self):
        return [c for c in self.fake.esptool_calls if "write-flash" in c]

    def place(self, mac, x, y, z=0.0, **kw):
        self.m.update(dict(mac=mac, x=x, y=y, z=z, **kw))

    def steps(self, job):
        return {s["key"]: s["state"] for s in job["steps"]}

    def patch_manifest(self, variant, fn):
        path = os.path.join(self.images_dir, variant, "manifest.json")
        with open(path) as f:
            man = json.load(f)
        fn(man)
        with open(path, "w") as f:
            json.dump(man, f)

    def all_text(self):
        """Every file under home except the flash images / 保存された全文書"""
        out = []
        for root, _d, names in os.walk(self.home):
            for n in names:
                if not n.endswith(".bin"):
                    with open(os.path.join(root, n), "rb") as f:
                        out.append(f.read().decode("utf-8", "replace"))
        return "\n".join(out)
