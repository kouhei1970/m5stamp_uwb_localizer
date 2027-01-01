"""One or more tests for each of the 9 rules in DESIGN.md.
「守ること」の 9 項目それぞれの試験。"""
import glob
import json
import os
import threading
import unittest
import urllib.error
import urllib.request

from helpers import (BLANK1, BLANK2, FLY, OLD_ANCHOR, OLD_TAG, Case, device, images, jobs)

import manager
import registry

EIGHT_MB = 8 * 1024 * 1024
PASSWORD = 'se"cr\\et-PASS99'


class Rule1Mac(Case):
    def swap(self, a, b):
        x, y = self.fake.device(a), self.fake.device(b)
        x.port, y.port = y.port, x.port

    def after_first_read(self, fn):
        real, done = self.fake.run_esptool, []

        def run(argv, on_line, timeout):
            result = real(argv, on_line, timeout)
            if not done:
                done.append(1)
                fn()
            return result
        self.fake.run_esptool = run

    def test_port_swap_between_steps_follows_the_mac(self):
        self.reg(BLANK1)
        before = bytes(self.fake.device(BLANK2).flash)
        self.after_first_read(lambda: self.swap(BLANK1, BLANK2))
        new_port = self.fake.device(BLANK2).port
        self.ok("setup", BLANK1, flash=True)
        write = self.writes()[0]
        self.assertEqual(write[write.index("--port") + 1], new_port)
        self.assertEqual(bytes(self.fake.device(BLANK2).flash), before)

    def test_other_mac_behind_the_port_stops_before_writing(self):
        self.reg(BLANK1)
        done = []

        def hook(argv):
            if not done:
                done.append(1)
                self.swap(BLANK1, BLANK2)
        self.fake.on_esptool = hook
        job = self.bad("setup", BLANK1, flash=True)
        self.assertIn("MAC", job["error"])
        self.assertEqual(self.writes(), [])

    def test_info_mac_mismatch_fails(self):
        self.reg(OLD_ANCHOR)
        self.fake.device(OLD_ANCHOR).mac = "7C:E8:B1:00:00:99"
        ports = self.m.ports
        self.m.ports = lambda: ([{"mac": OLD_ANCHOR, "port": self.fake.device(
            "7C:E8:B1:00:00:99").port}], [])
        self.bad("setup", OLD_ANCHOR, flash=True)
        self.assertEqual(self.fake.esptool_calls, [])
        self.m.ports = ports

    def test_port_list(self):
        P = device.PortInfo
        found, warn = device.ports_from([
            P("/dev/tty.usbmodem1", "7ce8b1e3c310"), P("/dev/cu.usbmodem1", "7C-E8-B1-E3-C3-10"),
            P("/dev/cu.x", None), P("/dev/cu.y", "AA", vid=1)])
        self.assertEqual(found, [{"mac": "7C:E8:B1:E3:C3:10", "port": "/dev/cu.usbmodem1"}])
        self.assertEqual(len(warn), 1)


class Rule2Board(Case):
    def test_wrong_chip_is_never_written(self):
        # silent board registered as the wrong kind
        self.reg(BLANK1)
        self.fake.device(BLANK1).chip = device.QFN56
        self.bad("setup", BLANK1, flash=True)
        self.reg(FLY)
        self.fake.device(FLY).chip = device.PICO
        self.bad("setup", FLY, flash=True)
        self.assertEqual(self.writes(), [])

    def test_unknown_package_refused(self):
        self.reg(BLANK1)
        self.fake.device(BLANK1).chip = "Unknown ESP32-S3 (revision v0.2)"
        self.bad("setup", BLANK1, flash=True)
        self.assertEqual(self.writes(), [])

    def test_role_and_board_must_match(self):
        for role, board in (("anchor", "stampfly"), ("tag", "stamps3mini"), ("anchor", "c5")):
            with self.assertRaises(jobs.ApiError):
                self.reg(BLANK1, role=role, board=board)
        with self.assertRaises(jobs.ApiError):
            self.reg(BLANK1, confirm_board=False)
        self.assertEqual(self.m.registry.devices(), {})

    def test_manifest_board_mismatch(self):
        self.reg(BLANK1)
        self.patch_manifest("anchor-stamps3mini", lambda m: m.update(board="stampfly"))
        self.bad("setup", BLANK1, flash=True)
        self.assertEqual(self.fake.esptool_calls, [])

    def test_console_board_mismatch_at_setup(self):
        self.reg(OLD_ANCHOR)
        dev = self.fake.device(OLD_ANCHOR)
        app = images.fake_app("uwb_anchor", "v1", "M5StampS3A")
        dev.flash[0x10000:0x10000 + len(app)] = app
        self.bad("setup", OLD_ANCHOR, flash=True)
        self.assertEqual(self.fake.esptool_calls, [])


class Rule3Nvs(Case):
    def test_manifest_touching_nvs_is_rejected(self):
        for offset in ("0x9000", "0xe000"):
            self.fake.make_images(["anchor-stamps3mini"])
            self.patch_manifest("anchor-stamps3mini",
                                lambda m: m["files"][2].update(offset=offset))
            with self.assertRaisesRegex(images.ImageError, "NVS"):
                images.load(self.images_dir, "anchor-stamps3mini")

    def test_oversized_file_reaching_nvs_is_rejected(self):
        d = os.path.join(self.images_dir, "anchor-stamps3mini")
        data = images.fake_bootloader() + bytes(0x9000)
        with open(os.path.join(d, "bootloader.bin"), "wb") as f:
            f.write(data)
        self.patch_manifest("anchor-stamps3mini", lambda m: m["files"][0].update(
            size=len(data), sha256=images.sha256(data)))
        self.reg(BLANK1)
        self.bad("setup", BLANK1, flash=True)
        self.assertEqual(self.fake.esptool_calls, [])

    def test_merged_image_rejected(self):
        self.patch_manifest("anchor-stamps3mini", lambda m: m.update(files=m["files"][:1]))
        with self.assertRaises(images.ImageError):
            images.load(self.images_dir, "anchor-stamps3mini")

    def test_sha256_mismatch_never_writes(self):
        self.reg(BLANK1)
        with open(os.path.join(self.images_dir, "anchor-stamps3mini", "uwb_anchor.bin"),
                  "r+b") as f:
            f.seek(0x1000)
            f.write(b"\x12")
        job = self.bad("setup", BLANK1, flash=True)
        self.assertIn("sha256", job["error"])
        self.assertEqual(self.writes(), [])

    def test_image_changed_after_check_never_writes(self):
        self.reg(BLANK1)
        self.fake.on_esptool = lambda argv: self.patch_manifest(
            "anchor-stamps3mini", lambda m: m["files"][2].update(sha256="0" * 64))
        self.bad("setup", BLANK1, flash=True)
        self.assertEqual(self.writes(), [])

    def test_only_three_regions_written_and_nvs_kept(self):
        dev = self.fake.device(OLD_ANCHOR)
        dev.nvs["marker"] = 1
        dev.flash[0x9000:0xF000] = b"N" * 0x6000
        self.reg(OLD_ANCHOR)
        self.ok("setup", OLD_ANCHOR, flash=True)
        self.assertEqual(dev.flash[0x9000:0xF000], b"N" * 0x6000)
        self.assertEqual(dev.nvs["marker"], 1)
        write = self.writes()[0]
        self.assertEqual(write[write.index("write-flash") + 1::2], ["0x0", "0x8000", "0x10000"])

    def test_no_erase_or_force(self):
        for op in (["erase-flash"], ["erase-region", "0x9000", "0x6000"],
                   ["write-flash", "--force", "0x0", "a"], ["write-flash", "-e", "0x0", "a"]):
            with self.assertRaises(device.DeviceError):
                device.esptool_argv("/dev/x", op)

    def test_hash_line_required(self):
        self.reg(BLANK1)
        self.fake.skip_hash_line = True
        self.bad("setup", BLANK1, flash=True)
        self.assertIsNone(self.dev(BLANK1)["firmware"])


class Rule4NoEsptoolUnregistered(Case):
    def test_unregistered_gets_no_esptool(self):
        self.m.state()
        self.m.probe({"mac": BLANK1})
        for name, extra in (("setup", {"flash": True}), ("verify", {}), ("restore", {}),
                            ("sync_table", {})):
            with self.assertRaises(jobs.ApiError):
                getattr(self.m, name)(dict(mac=BLANK1, **extra))
        with self.assertRaises(jobs.JobError):
            self.m._esptool(None, BLANK1, ["read-flash", "0x0", "0x10", "x"])
        self.assertEqual(self.fake.esptool_calls, [])

    def test_foreign_board_name_refuses_registration(self):
        dev = self.fake.device(OLD_ANCHOR)
        app = images.fake_app("uwb_anchor", "v1", "M5Stamp C5")
        dev.flash[0x10000:0x10000 + len(app)] = app
        with self.assertRaises(jobs.ApiError):
            self.reg(OLD_ANCHOR)
        self.assertIsNone(self.dev(OLD_ANCHOR))
        self.assertEqual(self.fake.esptool_calls, [])

    def test_always_chip_esp32s3(self):
        self.reg(FLY)
        self.ok("setup", FLY, flash=True)
        for call in self.fake.esptool_calls:
            self.assertEqual(call[call.index("--chip") + 1], "esp32s3")
            self.assertNotIn("--force", call)


class Rule5Backup(Case):
    def setup_fly(self):
        self.reg(FLY)
        original = bytes(self.fake.device(FLY).flash)
        self.ok("setup", FLY, flash=True)
        return original

    def test_backup_before_first_write(self):
        original = self.setup_fly()
        sizes = [c[c.index("read-flash") + 2] if "read-flash" in c else "write"
                 for c in self.fake.esptool_calls]
        self.assertLess(sizes.index(hex(EIGHT_MB)), sizes.index("write"))
        rec = self.dev(FLY)["backup"]
        with open(rec["path"], "rb") as f:
            self.assertEqual(f.read(), original)
        self.assertEqual((rec["size"], rec["sha256"]), (EIGHT_MB, images.sha256(original)))

    def test_backup_failure_blocks_flashing(self):
        self.reg(FLY)
        self.fake.fail_op = ("read-flash", EIGHT_MB)
        job = self.bad("setup", FLY, flash=True)
        self.assertEqual(self.steps(job)["backup"], "failed")
        self.assertEqual(self.writes(), [])
        self.assertEqual(glob.glob(os.path.join(self.home, "flash", "*")), [])

    def test_own_uwb_tag_needs_no_backup_but_other_layout_does(self):
        self.setup_fly()
        first = self.dev(FLY)["backup"]
        job = self.ok("setup", FLY, flash=True)
        self.assertEqual(self.steps(job)["backup"], "skipped")
        # uwb_tag left at 0x10000 under another partition layout
        table = images.fake_partition_table(((0x20000, 0x200000),))
        self.fake.device(FLY).flash[0x8000:0x8000 + len(table)] = table
        job = self.ok("setup", FLY, flash=True)
        self.assertEqual(self.steps(job)["backup"], "done")
        # never overwritten; the first one stays in the ledger
        self.assertEqual(len(glob.glob(os.path.join(self.home, "flash", "*.bin"))), 2)
        self.assertEqual(self.dev(FLY)["backup"], first)

    def test_restore(self):
        original = self.setup_fly()
        job = self.ok("restore", FLY)
        self.assertEqual(bytes(self.fake.device(FLY).flash), original)
        dev = self.dev(FLY)
        self.assertIsNone(dev["verified"])
        self.assertIsNone(dev["firmware"])

    def test_restore_refuses_changed_or_foreign_data(self):
        self.setup_fly()
        n = len(self.writes())
        rec = self.dev(FLY)["backup"]
        foreign = os.path.join(os.path.dirname(rec["path"]), "7CE8B1000001-x.bin")
        os.link(rec["path"], foreign)
        self.m.registry.update(FLY, backup=dict(rec, path=foreign))
        self.bad("restore", FLY)
        self.m.registry.update(FLY, backup=rec)
        with open(rec["path"], "r+b") as f:
            f.write(b"x")
        self.bad("restore", FLY)
        self.assertEqual(len(self.writes()), n)

    def test_restore_checks_chip(self):
        self.setup_fly()
        n = len(self.writes())
        self.fake.device(FLY).chip = device.PICO
        self.bad("restore", FLY)
        self.assertEqual(len(self.writes()), n)


class Rule6Ids(Case):
    def test_duplicates_and_reserved(self):
        self.reg(BLANK1)
        for addr in ("0x0002", "0x0001", "0x0000", "0xFFFF", "2", "0x10000"):
            with self.assertRaises((registry.RegistryError, jobs.ApiError), msg=addr):
                self.reg(BLANK2, addr=addr)
        self.assertEqual(self.reg(BLANK2)["addr"], "0x0003")
        with self.assertRaises(registry.RegistryError):
            self.m.update({"mac": BLANK2, "addr": "0x0002"})
        self.assertEqual(self.dev(BLANK2)["addr"], "0x0003")

    def test_tag_is_fixed_and_single(self):
        with self.assertRaises(registry.RegistryError):
            self.reg(FLY, addr="0x0002")
        self.reg(FLY)
        with self.assertRaises(registry.RegistryError):
            self.m.update({"mac": FLY, "addr": "0x0009"})
        other = self.fake.add_device("34:85:18:00:00:10", device.QFN56)
        with self.assertRaises(registry.RegistryError):
            self.reg(other.mac, role="tag", board="stampfly")


class Rule7Verify(Case):
    def test_dropped_save_is_not_verified_even_at_default_address(self):
        self.reg(BLANK1)                       # 0x0002 = firmware default
        self.fake.device(BLANK1).drop_save = True
        job = self.bad("setup", BLANK1, flash=True)
        self.assertEqual(self.steps(job)["verify"], "failed")
        self.assertEqual(self.dev(BLANK1)["verified"]["detail"]["step"], "verify")

    def test_read_back_mismatch_after_success(self):
        self.reg(OLD_ANCHOR)
        self.ok("setup", OLD_ANCHOR, flash=True)
        self.fake.device(OLD_ANCHOR).nvs["addr"] = 9
        self.fake.device(OLD_ANCHOR).boot()
        job = self.bad("verify", OLD_ANCHOR)
        self.assertIn("ID が違います", job["error"])

    def test_unsaved_value_does_not_pass_verify(self):
        self.reg(OLD_ANCHOR, addr="0x0005")
        self.fake.device(OLD_ANCHOR).ram.update(addr=5, saved=False)
        self.bad("verify", OLD_ANCHOR)

    def test_changing_id_clears_verified(self):
        self.reg(OLD_ANCHOR)
        self.ok("verify", OLD_ANCHOR)
        self.m.update({"mac": OLD_ANCHOR, "addr": "0x0008"})
        self.assertFalse(self.verified(OLD_ANCHOR))

    def test_wifi_saved_but_network_is_off(self):
        """Anchors are set up before the tag is on / タグの電源が入る前に設定する"""
        self.reg(OLD_ANCHOR)
        self.fake.device(OLD_ANCHOR).wifi_unreachable = True
        self.ok("setup", OLD_ANCHOR, flash=False,
                wifi={"ssid": "uwb-tag", "password": "abcdefgh"})
        self.assertIn("未接続", self.dev(OLD_ANCHOR)["verified"]["detail"]["wifi"])

    def test_wifi_not_saved_fails(self):
        self.reg(OLD_ANCHOR)
        self.fake.device(OLD_ANCHOR).drop_wifi_save = True
        job = self.bad("setup", OLD_ANCHOR, flash=False,
                       wifi={"ssid": "lab", "password": "abcdefgh"})
        self.assertIn("Wi-Fi", job["error"])

    def test_plain_stamps3a_is_not_a_stampfly(self):
        """Same chip package, so the board name must stop it"""
        for project in ("uwb_tag", "uwb_anchor"):
            with self.subTest(project):
                self.setUp()
                self.fake._install(self.fake.device(FLY), project, "M5StampS3A", "v0.2.4")
                self.reg(FLY)
                self.bad("setup", FLY, flash=True)
                self.assertEqual(self.writes(), [])

    def test_stampfly_already_running_our_tag(self):
        self.fake._install(self.fake.device(FLY), "uwb_tag", "StampFly", "v0.2.4")
        self.reg(FLY)
        self.ok("setup", FLY, flash=True)

    def test_flight_firmware_gets_no_input(self):
        """Nothing is typed before our own firmware is written"""
        self.reg(FLY)
        self.bad("verify", FLY)
        self.bad("setup", FLY, flash=False)
        self.assertEqual([w for w in self.fake.written if w[0] == FLY], [])
        seen = []
        self.fake.on_esptool = lambda argv: seen.append(
            ("write-flash" in argv, sum(1 for w in self.fake.written if w[0] == FLY)))
        self.ok("setup", FLY, flash=True)
        self.assertEqual([n for _w, n in seen], [0] * len(seen))
        self.assertTrue(seen[-1][0])

    def test_unreachable_wifi_fails(self):
        self.reg(OLD_ANCHOR)
        self.fake.device(OLD_ANCHOR).old_wifi_format = True
        self.fake.device(OLD_ANCHOR).wifi_unreachable = True
        job = self.bad("setup", OLD_ANCHOR, flash=False,
                       wifi={"ssid": "lab", "password": "abcdefgh"})
        self.assertIn("Wi-Fi", job["error"])
        self.assertIsNone(self.dev(OLD_ANCHOR)["wifi_ssid"])


class TableCases(Case):
    def anchors(self, *addrs):
        for i, (mac, addr) in enumerate(zip((BLANK1, BLANK2, OLD_ANCHOR), addrs)):
            self.reg(mac, addr=addr)
            self.place(mac, 1.0 + i, -2.5, 2.4, delay_m=0.01 * i)

    def test_reorder_and_delay(self):
        self.anchors("0x0004", "0x0002", "0x0003")
        self.reg(FLY)
        self.ok("setup", FLY, flash=True)
        dev = self.fake.device(FLY)
        self.assertEqual([r["addr"] for r in dev.nvs["table"]], [2, 3, 4])
        # reverse the order of the addresses, then write again
        self.m.update({"mac": BLANK1, "addr": "0x0009"})
        self.m.update({"mac": BLANK2, "addr": "0x0004"})
        self.m.update({"mac": BLANK1, "addr": "0x0002"})
        self.m.update({"mac": OLD_ANCHOR, "enabled": False})
        self.assertTrue(self.m.state()["devices"][0]["table_stale"])
        self.ok("sync_table", FLY)
        got = [(r["addr"], r["x"], r["delay_m"], r["enabled"]) for r in dev.nvs["table"]]
        self.assertEqual(got, [(2, 1.0, 0.0, True), (3, 3.0, 0.02, False), (4, 2.0, 0.01, True)])

    def test_null_coordinates_block_the_table(self):
        self.anchors("0x0002", "0x0003")
        self.m.update({"mac": BLANK2, "z": None})
        self.reg(FLY)
        job = self.ok("setup", FLY, flash=True)
        self.assertEqual(self.steps(job)["configure"], "skipped")
        self.assertIsNone(self.dev(FLY)["table_hash"])
        with self.assertRaises(jobs.ApiError):
            self.m.sync_table({"mac": FLY})
        self.assertNotIn(b"anchor set", b"".join(d for _m, d in self.fake.written))

    def test_bad_numbers(self):
        self.reg(BLANK1)
        for v in (float("nan"), float("inf"), True, "1", 20000):
            with self.assertRaises(registry.RegistryError):
                self.m.update({"mac": BLANK1, "x": v})

    def test_output_restored_after_failure(self):
        self.anchors("0x0002", "0x0003")
        self.reg(FLY)
        self.ok("setup", FLY, flash=True)
        dev = self.fake.device(FLY)
        dev.reject = ["anchor set"]
        del self.fake.written[:]
        self.bad("sync_table", FLY)
        sent = [d for m, d in self.fake.written if m == FLY]
        self.assertIn(b"output off\r", sent)
        self.assertEqual(sent[-1], b"output on\r")
        self.assertTrue(dev.ram["json"])


class Rule8OneAtATime(Case):
    def start_and_wait_for_user(self):
        self.reg(BLANK1)
        self.fake.auto_replug = False
        self.m.setup({"mac": BLANK1, "flash": True})
        for _ in range(2000):
            if self.m.job_snapshot()["state"] != "running":
                break
            threading.Event().wait(0.005)
        self.assertEqual(self.m.job_snapshot()["state"], "waiting_user")

    def test_409_and_cancel(self):
        self.start_and_wait_for_user()
        calls = [lambda: self.m.verify({"mac": BLANK1}),
                 lambda: self.m.build({"variants": ["tag-stampfly"]}),
                 lambda: self.m.update({"mac": BLANK1, "label": "x"}),
                 lambda: self.m.remove({"mac": BLANK1}),
                 lambda: self.m.probe({"mac": BLANK2}),
                 lambda: self.reg(BLANK2)]
        for call in calls:
            with self.assertRaises(jobs.ApiError) as ctx:
                call()
            self.assertEqual(ctx.exception.status, 409)
        self.m.cancel()
        self.assertEqual(self.m.wait(30)["state"], "cancelled")
        self.assertFalse(self.verified(BLANK1))
        self.m.update({"mac": BLANK1, "label": "x"})  # lock released

    def test_cancel_refused_while_writing(self):
        self.reg(BLANK1)
        seen = []

        def hook(argv):
            if "write-flash" in argv:
                try:
                    self.m.cancel()
                except jobs.ApiError as e:
                    seen.append(e.status)
        self.fake.on_esptool = hook
        self.ok("setup", BLANK1, flash=True)
        self.assertEqual(seen, [409])


class Rule9Http(Case):
    def setUp(self):
        super().setUp()
        self.server = manager.make_server(self.m, 0)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]
        self.responses = []

    def http(self, path, body=None, headers=None, raw=None):
        h = {"Content-Type": "application/json",
             "Origin": "http://127.0.0.1:%d" % self.port}
        h.update(headers or {})
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data,
                                     headers=h if data is not None else (headers or {}))
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                status, text = r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode()
        self.responses.append(text)
        return status, text

    def test_local_only_and_headers(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.http("/api/state")[0], 200)
        self.assertEqual(self.http("/api/state", headers={"Host": "evil.example"})[0], 403)
        body = {"mac": BLANK1}
        for headers in ({"Host": "evil.example:%d" % self.port},
                        {"Origin": "http://evil.example"}, {"Origin": "null"},
                        {"Content-Type": "text/plain"},
                        {"Content-Type": "application/x-www-form-urlencoded"}):
            self.assertEqual(self.http("/api/device/probe", body, headers)[0], 403, headers)
        self.assertEqual(self.fake.written, [])
        self.assertEqual(self.http("/api/device/probe", body)[0], 200)
        self.assertEqual(self.http("/api/device/probe", raw=b"[1")[0], 400)
        self.assertEqual(self.http("/../registry.py")[0], 404)

    def test_path_traversal_in_variants(self):
        for bad in (["../x"], ["tag-stampfly/../.."], [1], [], "tag-stampfly"):
            self.assertEqual(self.http("/api/job/build", {"variants": bad})[0], 400, bad)
        self.assertIsNone(self.m.job)
        with self.assertRaises(images.ImageError):
            images.load(self.images_dir, "../images/tag-stampfly")
        self.patch_manifest("tag-stampfly",
                            lambda m: m["files"][0].update(name="../../bootloader.bin"))
        with self.assertRaises(images.ImageError):
            images.load(self.images_dir, "tag-stampfly")

    def test_password_is_not_kept(self):
        self.reg(OLD_ANCHOR)
        wifi = {"ssid": "lab net", "password": PASSWORD}
        jobs_seen = []
        for reject in ([], ["wifi set"]):
            self.fake.device(OLD_ANCHOR).reject = reject
            self.assertEqual(self.http("/api/job/setup", {
                "mac": OLD_ANCHOR, "flash": False, "wifi": wifi})[0], 200)
            jobs_seen.append(self.m.wait(30)["state"])
            self.http("/api/job")
            self.http("/api/state")
        self.assertEqual(jobs_seen, ["done", "failed"])
        self.assertEqual(self.fake.device(OLD_ANCHOR).nvs["wifi"], ("lab net", PASSWORD))
        self.http("/api/device/probe", {"mac": OLD_ANCHOR})
        self.http("/api/job/setup", {"mac": OLD_ANCHOR, "flash": False,
                                     "wifi": {"ssid": "a\n", "password": PASSWORD}})
        self.http("/api/job/setup", raw=('{"password": "%s' % "se-PASS99").encode())
        everything = self.all_text() + "".join(self.responses)
        self.assertNotIn("PASS99", everything)

    def test_password_is_redacted_from_any_failure_text(self):
        self.reg(OLD_ANCHOR)
        real = self.fake.open_serial
        calls = []

        def broken(port):
            calls.append(1)
            if len(calls) > 2:
                raise OSError("device said %s / %s" % (PASSWORD, device.quote_arg(PASSWORD)))
            return real(port)
        self.fake.open_serial = broken
        self.http("/api/job/setup", {"mac": OLD_ANCHOR, "flash": False,
                                     "wifi": {"ssid": "lab", "password": PASSWORD}})
        self.assertEqual(self.m.wait(60)["state"], "failed")
        self.http("/api/job")
        self.http("/api/state")
        self.assertNotIn("PASS99", self.all_text() + "".join(self.responses))
        job = jobs.Job("setup", None, [], secrets=[PASSWORD])
        job.log("x %s y" % PASSWORD)
        job.log('uwb-anchor> wifi set "lab" "other-secret"')
        self.assertNotIn("PASS99", "".join(job.log_lines))
        self.assertNotIn("other-secret", "".join(job.log_lines))

    def test_too_long_wifi_line_refused(self):
        self.reg(OLD_ANCHOR)
        self.assertEqual(self.http("/api/job/setup", {
            "mac": OLD_ANCHOR, "flash": False,
            "wifi": {"ssid": '"' * 32, "password": '\\' * 60}})[0], 400)

    def test_no_shell_in_sources(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for path in glob.glob(os.path.join(here, "*.py")):
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("shell=True", text, path)
            self.assertNotIn("os.system", text, path)


if __name__ == "__main__":
    unittest.main()
