"""Operations and job flows of the fleet manager.
機器管理の操作と処理の流れ。
"""
import contextlib
import hashlib
import json
import os
import re
import tempfile
import threading
import time
import unicodedata
import uuid

import device
import images
import registry as reg

FLASH_SIZE = 8 * 1024 * 1024
DESC_SIZE = 0x300
APP_OF_ROLE = {"anchor": "uwb_anchor", "tag": "uwb_tag"}
TABLE_MAX = 8
STEP_TITLES = {
    "check": "機器とイメージの確認", "identify": "チップの確認",
    "backup": "今の内容の保存", "flash": "ファームの書き込み",
    "replug": "USB の抜き差し", "configure": "設定の書き込み",
    "reboot": "再起動", "verify": "読み戻して照合", "build": "ビルド",
}
REPLUG_PROMPT = ("USB ケーブルを抜いて、もう一度差してください。"
                 "電池を付けている場合は電池も外してください。")


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class JobError(Exception):
    pass


class Cancelled(Exception):
    pass


def now_text():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def table_rows(devices):
    """Anchor table for the tag: max 8, sorted by address.
    タグに書くアンカー表。座標の無い enabled アンカーがあれば断る。"""
    anchors = sorted((d for d in devices.values() if d["role"] == "anchor"),
                     key=lambda d: reg.parse_addr(d["addr"]))
    complete = [d for d in anchors if all(d.get(k) is not None for k in "xyz")]
    missing = [d for d in anchors if d.get("enabled", True) and d not in complete]
    if missing:
        raise JobError("座標が入っていないアンカーがあります: %s"
                       % ", ".join(reg.label_of(d) or d["addr"] for d in missing))
    on = [d for d in complete if d.get("enabled", True)]
    off = [d for d in complete if not d.get("enabled", True)]
    if len(on) > TABLE_MAX:
        raise JobError("使うアンカーは %d 台までです" % TABLE_MAX)
    picked = sorted(on + off[:TABLE_MAX - len(on)], key=lambda d: reg.parse_addr(d["addr"]))
    if not picked:
        raise JobError("座標の入ったアンカーがありません")
    return [{"addr": reg.parse_addr(d["addr"]), "x": float(d["x"]), "y": float(d["y"]),
             "z": float(d["z"]), "delay_m": float(d.get("delay_m", 0.0)),
             "enabled": bool(d.get("enabled", True))} for d in picked]


def table_hash(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def same_value(a, b, step):
    # float32 on the device, printed with fixed decimals / 機器側は float32
    return abs(a - b) <= step * 0.6 + abs(b) * 1.2e-7


def check_wifi(wifi, role):
    """Validate SSID / password. Messages never contain the values."""
    if wifi is None:
        return None
    if not isinstance(wifi, dict) or not isinstance(wifi.get("ssid"), str) \
            or not isinstance(wifi.get("password", ""), str):
        raise ApiError(400, "Wi-Fi の指定が不正です")
    ssid, password = wifi["ssid"], wifi.get("password", "")
    for text in (ssid, password):
        if any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in text):
            raise ApiError(400, "Wi-Fi の名前とパスワードに制御文字は使えません")
    if not 1 <= len(ssid.encode()) <= 32:
        raise ApiError(400, "Wi-Fi の名前は 1〜32 バイトです")
    if password and not 8 <= len(password.encode()) <= 64:
        raise ApiError(400, "Wi-Fi のパスワードは 8〜64 バイトです（無しの場合は空欄）")
    cmd = "wifi set " + device.quote_arg(ssid)
    if password:
        cmd += " " + device.quote_arg(password)
    if len(cmd.encode()) > device.MAX_CMDLINE[role] - 2:
        raise ApiError(400, "Wi-Fi の名前とパスワードが長すぎて機器に送れません")
    return {"ssid": ssid, "password": password, "command": cmd}


class Job:
    def __init__(self, kind, mac, step_keys, secrets=()):
        self.id = uuid.uuid4().hex[:12]
        self.kind, self.mac = kind, mac
        self.state, self.progress, self.prompt, self.error = "running", None, None, None
        self.steps = [{"key": k, "title": STEP_TITLES[k], "state": "pending", "detail": ""}
                      for k in step_keys]
        self.log_lines = []
        self.lock = threading.RLock()
        self.cancel_requested = False
        self.current = None
        # Hide the raw and escaped forms of secrets / 秘密は伏せる
        self.secrets = sorted({s for x in secrets if x for s in (x, device.quote_arg(x)[1:-1])},
                              key=len, reverse=True)

    def redact(self, text):
        text = re.sub(r"wifi\s+set\b.*", "wifi set （伏せています）", text)
        for s in self.secrets:
            text = text.replace(s, "****")
        return text

    def log(self, text):
        with self.lock:
            self.log_lines.append(self.redact(text))
            del self.log_lines[:-200]

    def step(self, key, state, detail=""):
        with self.lock:
            self.current = key if state == "running" else self.current
            for s in self.steps:
                if s["key"] == key:
                    s["state"] = state
                    if detail:
                        s["detail"] = self.redact(detail)

    def snapshot(self):
        with self.lock:
            return {"id": self.id, "kind": self.kind, "mac": self.mac, "state": self.state,
                    "steps": [dict(s) for s in self.steps], "progress": self.progress,
                    "prompt": self.prompt, "error": self.error, "log": list(self.log_lines)}


class Manager:
    def __init__(self, home, backend, images_dir):
        self.home, self.backend, self.images_dir = home, backend, images_dir
        self.clock = backend.clock
        self.registry = reg.Registry(home)
        self.op_lock = threading.Lock()  # one operation at a time / 同時に 1 つ
        self.job = None
        self.thread = None

    # ================================================ queries

    def ports(self):
        return self.backend.list_ports()

    def state(self):
        ports, warnings = self.ports()
        bymac = {p["mac"]: p["port"] for p in ports}
        devs = self.registry.devices()
        if self.registry.error:
            warnings.append(self.registry.error)
        listing = images.listing(self.images_dir)
        try:
            current_hash = table_hash(table_rows(devs))
        except JobError:
            current_hash = None
        out = []
        for mac, d in sorted(devs.items(), key=lambda kv: kv[1]["addr"]):
            img = next((i for i in listing if i["ok"] and i["role"] == d["role"]
                        and i["board"] == d["board"]), None)
            update = False
            if img:
                app = next(f["sha256"] for f in img["files"] if int(f["offset"], 0) == 0x10000)
                update = (d.get("firmware") or {}).get("sha256") != app
            item = dict(d, label=reg.label_of(d), connected=mac in bymac, port=bymac.get(mac), update_available=update)
            if d["role"] == "tag":
                item["table_stale"] = current_hash is None or d.get("table_hash") != current_hash
            out.append(item)
        job = self.job
        return {"ports": [dict(p, registered=p["mac"] in devs) for p in ports],
                "devices": out, "images": listing, "next_addr": reg.next_addr(devs),
                "job": job.snapshot() if job else None, "warnings": warnings,
                "fake": self.backend.fake}

    def job_snapshot(self):
        job = self.job
        return job.snapshot() if job else None

    # ================================================ short operations

    @contextlib.contextmanager
    def _exclusive(self):
        if not self.op_lock.acquire(blocking=False):
            raise ApiError(409, "別の処理を実行中です。終わってから操作してください")
        try:
            yield
        finally:
            self.op_lock.release()

    def _mac(self, body):
        mac = reg.normalize_mac(body.get("mac"))
        if not mac:
            raise ApiError(400, "MAC アドレスの指定が不正です")
        return mac

    def _registered(self, mac):
        d = self.registry.get(mac)
        if not d:
            raise ApiError(404, "台帳にない機器です。先に登録してください")
        return d

    def probe(self, body):
        """Reads `info` only; never runs esptool / esptool は使わない"""
        mac = self._mac(body)
        with self._exclusive():
            if mac not in {p["mac"] for p in self.ports()[0]}:
                raise ApiError(404, "機器が接続されていません")
            info = self._probe_info(mac)
        return {"responding": info["app"] is not None, "board": info["board"],
                "app": info["app"], "addr": info["addr"], "fw": info["fw"],
                "raw": info["raw"]}

    def _probe_info(self, mac):
        try:
            with self._console(mac) as con:
                return self._read_info(con)
        except (OSError, JobError) as e:
            raise ApiError(502, "機器と通信できません: %s" % e)

    def register(self, body):
        mac = self._mac(body)
        role, board = body.get("role"), body.get("board")
        label = self._label(body.get("label", ""))
        if (role, board) not in reg.PAIRS:
            raise ApiError(400, "アンカーは Stamp-S3 Mini DIP、タグは Stamp-S3 Mini DIP か "
                                "StampFly だけを登録できます")
        if body.get("confirm_board") is not True:
            raise ApiError(400, "基板の種類を確認してから登録してください")
        with self._exclusive():
            if self.registry.get(mac):
                raise ApiError(409, "この機器は登録済みです")
            if mac not in {p["mac"] for p in self.ports()[0]}:
                raise ApiError(404, "機器が接続されていません")
            # Never type into flight firmware / 飛行用ファームには文字を送らない
            info = device.parse_info([]) if board == "stampfly" else self._probe_info(mac)
            # Only the board name can block; the old role may differ
            # 拒否の根拠は基板名だけ（古いファームの役割は問わない）
            if info["board"] is not None and info["board"] != device.BOARD_NAMES[board]:
                raise ApiError(400, "機器の info は別の基板（%s）と答えています。登録しません"
                               % info["board"][:40])
            if info["mac"] and info["mac"] != mac:
                raise ApiError(400, "機器の info の MAC アドレスが一致しません")

            def add(devs):
                addr = body.get("addr") or ("0x0001" if role == "tag" else reg.next_addr(devs))
                devs[mac] = {"mac": mac, "role": role, "board": board, "label": label,
                             "addr": reg.check_addr(devs, mac, role, addr),
                             "x": None, "y": None, "z": None, "delay_m": 0.0,
                             "enabled": True, "wifi_ssid": None, "firmware": None,
                             "verified": None, "table_hash": None, "backup": None}
                reg.set_label(devs[mac], label)
                return devs[mac]
            return {"ok": True, "device": self.registry.change(add)}

    @staticmethod
    def _label(label):
        if not isinstance(label, str) or len(label) > 32 \
                or any(unicodedata.category(c).startswith("C") for c in label):
            raise ApiError(400, "名前は 32 文字までです")
        return label

    def update(self, body):
        mac = self._mac(body)
        with self._exclusive():
            self._registered(mac)

            def edit(devs):
                d, old_addr = devs[mac], devs[mac]["addr"]
                # Settle the kind of name before the ID changes / ID を変える前に決める
                label = self._label(body["label"]) if "label" in body else \
                    "" if reg.has_auto_label(d) else None
                if "addr" in body:
                    addr = reg.check_addr(devs, mac, d["role"], body["addr"])
                    if addr != d["addr"]:
                        d["addr"], d["verified"] = addr, None
                if label is not None:  # an automatic name follows the ID / 自動の名前は ID に合わせる
                    reg.set_label(d, label, old_addr)
                for k in ("x", "y", "z"):
                    if k in body:
                        d[k] = reg.check_number(body[k], reg.MAX_COORD_M, k, True)
                if "delay_m" in body:
                    d["delay_m"] = reg.check_number(body["delay_m"], reg.MAX_DELAY_M,
                                                    "delay_m", False)
                if "enabled" in body:
                    if not isinstance(body["enabled"], bool):
                        raise ApiError(400, "enabled は true か false です")
                    d["enabled"] = body["enabled"]
                return d
            return {"ok": True, "device": self.registry.change(edit)}

    def remove(self, body):
        mac = self._mac(body)
        with self._exclusive():
            self._registered(mac)
            self.registry.change(lambda devs: devs.pop(mac) and None)
        return {"ok": True}

    # ================================================ job control

    def _start(self, job, fn):
        """Caller holds op_lock; the job thread releases it."""
        def run():
            try:
                fn(job)
                with job.lock:
                    job.state = "done"
            except Cancelled:
                self._finish_bad(job, "cancelled", "中止しました")
            except (JobError, device.DeviceError, images.ImageError, reg.RegistryError) as e:
                self._finish_bad(job, "failed", str(e))
            except OSError as e:
                self._finish_bad(job, "failed", "機器またはファイルの読み書きに失敗しました: %s" % e)
            except Exception as e:  # never leave a job hanging
                self._finish_bad(job, "failed", "内部エラー（%s）: %s" % (type(e).__name__, e))
            finally:
                with job.lock:
                    job.prompt, job.progress = None, None
                self.op_lock.release()

        self.job = job
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return job.snapshot()

    def _finish_bad(self, job, state, reason):
        reason = job.redact(reason)
        title = STEP_TITLES.get(job.current, "準備")
        job.step(job.current, "failed", reason)
        job.log("失敗した段: %s / %s" % (title, reason))
        if job.mac:
            try:
                self.registry.update(job.mac, verified={
                    "ok": False, "at": now_text(),
                    # "error" is what the page shows / 画面が表示する項目
                    "detail": {"step": job.current, "error": reason}})
            except reg.RegistryError as e:
                job.log(str(e))
        with job.lock:
            job.state, job.error = state, "%s: %s" % (title, reason)

    def _begin(self, factory):
        """Take the lock, validate, start. 失敗したらロックを返す。"""
        if not self.op_lock.acquire(blocking=False):
            raise ApiError(409, "別の処理を実行中です。終わってから操作してください")
        try:
            if self.registry.error:
                raise ApiError(409, self.registry.error)
            job, fn = factory()
            return self._start(job, fn)
        except BaseException:
            self.op_lock.release()
            raise

    def cancel(self, body=None):
        job = self.job
        if not job:
            raise ApiError(409, "中止できる処理がありません")
        with job.lock:
            if job.state != "waiting_user":
                raise ApiError(409, "中止できるのは操作を待っている間だけです")
            job.cancel_requested = True
        return job.snapshot()

    def wait(self, timeout=30):
        if self.thread:
            self.thread.join(timeout)
        return self.job_snapshot()

    # ================================================ job entry points

    def setup(self, body):
        mac = self._mac(body)
        flash = body.get("flash")
        if not isinstance(flash, bool):
            raise ApiError(400, "flash は true か false です")

        def make():
            dev = self._registered(mac)
            wifi = check_wifi(body.get("wifi"), dev["role"])
            job = Job("setup", mac, ["check", "identify", "backup", "flash", "replug",
                                     "configure", "reboot", "verify"],
                      secrets=[wifi["password"]] if wifi else [])
            return job, lambda j: self._run_setup(j, flash, wifi)
        return self._begin(make)

    def verify(self, body):
        mac = self._mac(body)

        def make():
            self._registered(mac)
            return Job("verify", mac, ["check", "reboot", "verify"]), self._run_verify
        return self._begin(make)

    def sync_table(self, body):
        mac = self._mac(body)

        def make():
            if self._registered(mac)["role"] != "tag":
                raise ApiError(400, "アンカー表を書けるのはタグだけです")
            try:
                table_rows(self.registry.devices())
            except JobError as e:
                raise ApiError(400, str(e))
            job = Job("sync_table", mac, ["check", "configure", "reboot", "verify"])
            return job, self._run_sync
        return self._begin(make)

    def restore(self, body):
        mac = self._mac(body)

        def make():
            dev = self._registered(mac)
            if dev["board"] != "stampfly" or not dev.get("backup"):
                raise ApiError(400, "書き戻せる保存データがありません")
            return Job("restore", mac, ["check", "identify", "flash", "replug"]), self._run_restore
        return self._begin(make)

    def build(self, body):
        variants = body.get("variants")
        if not isinstance(variants, list) or not variants \
                or not all(isinstance(v, str) and v in images.VARIANTS for v in variants):
            raise ApiError(400, "ビルドするイメージの指定が不正です")

        def make():
            def run(job):
                job.step("build", "running")
                if self.backend.run_package(list(dict.fromkeys(variants)), job.log) != 0:
                    raise JobError("ビルドに失敗しました。ログを確認してください")
                job.step("build", "done")
            return Job("build", None, ["build"]), run
        return self._begin(make)

    # ================================================ building blocks

    def _resolve(self, mac, wait=10.0):
        """MAC -> port, looked up again before every use / 毎回引き直す"""
        end = self.clock.now() + wait
        while True:
            found = [p["port"] for p in self.ports()[0] if p["mac"] == mac]
            if len(found) == 1:
                return found[0]
            if self.clock.now() >= end:
                raise JobError("機器（%s）が見つかりません。USB の接続を確認してください" % mac)
            self.clock.sleep(0.2)

    @contextlib.contextmanager
    def _console(self, mac, wait=10.0):
        con = device.Console(self.backend.open_serial(self._resolve(mac, wait)), self.clock)
        try:
            con.sync()
            yield con
        finally:
            con.close()

    def _read_info(self, con):
        _ok, lines = con.command("info", r"free heap", 3.0 if con.saw_any else 1.0)
        info = device.parse_info(lines)
        if info["app"] == "uwb_tag" or con.saw_json:
            # Tag streams JSON; silence it and read again / 出力を止めて読み直す
            con.quiet()
            _ok, lines = con.command("info", r"free heap")
            info = device.parse_info(lines)
        return info

    def _gate(self, mac):
        """Conditions that must hold before esptool runs at all."""
        dev = self.registry.get(mac)
        if not dev:
            raise JobError("未登録の機器には esptool を使いません")
        if (dev["role"], dev["board"]) not in reg.PAIRS:
            raise JobError("基板と役割の組み合わせが不正です")
        return dev

    def _esptool(self, job, mac, op, timeout=120):
        dev = self._gate(mac)
        argv = device.esptool_argv(self._resolve(mac), op)

        def on_line(line):
            if not line.strip():
                return
            m = re.search(r"(\d+(?:\.\d+)?)%", line)
            if m:
                job.progress = int(float(m.group(1)))
            else:
                job.log(line)

        rc, out = self.backend.run_esptool(argv, on_line, timeout)
        job.progress = None
        chip, chip_mac = device.parse_esptool(out)
        # Every output is checked for the right chip / 毎回チップを確かめる
        if chip is not None and not chip.startswith(device.CHIP_PACKAGES[dev["board"]]):
            raise JobError("チップの種類が登録した基板と合いません（%s）。書き込みを中止します" % chip)
        if chip_mac is not None and chip_mac != mac:
            raise JobError("接続されている機器の MAC アドレスが違います（%s）" % chip_mac)
        if rc != 0:
            raise JobError("esptool が失敗しました（終了コード %d）。ログを確認してください" % rc)
        if chip is None or chip_mac is None:
            raise JobError("esptool の出力からチップと MAC を読み取れません")
        return out

    def _read_flash(self, job, mac, addr, size, timeout=120):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "read.bin")
            self._esptool(job, mac, ["read-flash", hex(addr), hex(size), path], timeout)
            with open(path, "rb") as f:
                data = f.read()
        if len(data) != size:
            raise JobError("読み出した大きさが合いません")
        return data

    def _write_flash(self, job, mac, parts):
        """parts = [(offset, name, bytes)]; written from a private copy."""
        with tempfile.TemporaryDirectory() as tmp:
            op = ["write-flash"]
            for offset, name, data in parts:
                path = os.path.join(tmp, name)
                with open(path, "wb") as f:
                    f.write(data)
                op += [hex(offset), path]
            out = self._esptool(job, mac, op, 900)
        if out.count("Hash of data verified.") != len(parts):
            raise JobError("書き込んだ内容の照合を確認できませんでした")

    def _wait_replug(self, job, mac, prompt=REPLUG_PROMPT):
        """Wait for the port to vanish and come back (10 minutes)."""
        with job.lock:
            job.state, job.prompt = "waiting_user", prompt
        end = self.clock.now() + 600
        gone_since, seen_gone = None, False
        while True:
            present = mac in {p["mac"] for p in self.ports()[0]}
            with job.lock:
                if job.cancel_requested:
                    raise Cancelled()
                if not present:
                    gone_since = gone_since or self.clock.now()
                    seen_gone = seen_gone or self.clock.now() - gone_since >= 1.0
                elif seen_gone:
                    job.state, job.prompt = "running", None
                    return
                else:
                    gone_since = None
            if self.clock.now() > end:
                raise JobError("10 分以内に抜き差しを確認できませんでした")
            self.clock.sleep(0.2)

    def _check_console_board(self, info, dev):
        if info["board"] is not None and info["board"] != device.BOARD_NAMES[dev["board"]]:
            raise JobError("機器の info は別の基板（%s）と答えています" % info["board"][:40])
        if info["mac"] and info["mac"] != dev["mac"]:
            raise JobError("info の MAC アドレスが台帳と違います")

    def _check_device(self, job, dev, need_app):
        job.step("check", "running")
        if dev["board"] == "stampfly" and not dev.get("firmware"):
            # Our firmware was never confirmed here, so send nothing
            # 本ツールで書いた記録が無い StampFly には何も送らない
            if need_app:
                raise JobError("このタグにはまだファームを書き込んでいません。"
                               "ファームの書き込みから行ってください")
            self._resolve(dev["mac"])
            return device.parse_info([])
        with self._console(dev["mac"]) as con:
            info = self._read_info(con)
        self._check_console_board(info, dev)
        if need_app and info["app"] != APP_OF_ROLE[dev["role"]]:
            raise JobError("機器が応答しないか、役割の違うファームが入っています。"
                           "ファームの書き込みから行ってください")
        return info

    def _identify_app(self, job, dev):
        """True only if the flash positively holds this repo's uwb_tag."""
        desc = images.app_descriptor(self._read_flash(job, dev["mac"], 0x10000, DESC_SIZE))
        is_tag = bool(desc) and desc["project_name"] == "uwb_tag"
        if is_tag:
            # Another partition layout may leave old data at 0x10000
            # 区画の構成が違えば、0x10000 は古い残りかもしれない
            table = self._read_flash(job, dev["mac"], 0x8000, 0x1000)
            is_tag = images.partition_apps(table) == [0x10000]
        return is_tag, desc

    # ================================================ backup / restore

    def _backup_dir(self):
        return os.path.join(self.home, "flash")

    def _backup_valid(self, mac, rec):
        """Return the data if the recorded backup is intact, else None."""
        try:
            path = os.path.realpath(rec["path"])
            if os.path.dirname(path) != os.path.realpath(self._backup_dir()) \
                    or not os.path.basename(path).startswith(mac.replace(":", "") + "-"):
                return None
            with open(path, "rb") as f:
                data = f.read(FLASH_SIZE + 1)
            if len(data) != FLASH_SIZE or rec["size"] != FLASH_SIZE \
                    or images.sha256(data) != rec["sha256"]:
                return None
            return data
        except (OSError, KeyError, TypeError):
            return None

    def _backup(self, job, dev):
        mac = dev["mac"]
        os.makedirs(self._backup_dir(), mode=0o700, exist_ok=True)
        name = "%s-%s-%s.bin" % (mac.replace(":", ""), time.strftime("%Y%m%d-%H%M%S"),
                                 uuid.uuid4().hex[:6])
        final = os.path.join(self._backup_dir(), name)
        part = final + ".part"
        try:
            self._esptool(job, mac, ["read-flash", "0x0", hex(FLASH_SIZE), part], 900)
            with open(part, "rb") as f:
                data = f.read()
            if len(data) != FLASH_SIZE:
                raise JobError("保存データの大きさが 8 MB ではありません")
            os.chmod(part, 0o600)
            os.link(part, final)  # never overwrites / 上書きしない
        finally:
            if os.path.exists(part):
                os.unlink(part)
        record = {"path": final, "sha256": images.sha256(data), "size": len(data),
                  "at": now_text()}
        # Keep the first good backup in the ledger / 最初の保存を残す
        old = self.registry.get(mac).get("backup")
        if not old or self._backup_valid(mac, old) is None:
            self.registry.update(mac, backup=record)
        return final

    # ================================================ setup / verify / sync

    def _run_setup(self, job, flash, wifi):
        mac = job.mac
        dev = self.registry.get(mac)
        self.registry.update(mac, verified=None)  # cleared first / 先に外す
        job.step("check", "running")
        parts = manifest = None
        if flash:
            variant = next(v for v, (r, b, _p) in images.VARIANTS.items()
                           if (r, b) == (dev["role"], dev["board"]))
            manifest, parts = images.load(self.images_dir, variant)
        self._check_device(job, dev, need_app=not flash)
        job.step("check", "done")

        if not flash:
            for key in ("identify", "backup", "flash", "replug"):
                job.step(key, "skipped")
        else:
            job.step("identify", "running")
            is_tag, desc = self._identify_app(job, dev)
            if dev["board"] == "stampfly" and not dev.get("firmware") \
                    and desc and desc["project_name"] in APP_OF_ROLE.values():
                # Our own firmware can tell its board name; the chip package
                # alone cannot tell a StampFly from a plain M5StampS3A
                # チップの種類だけでは素の M5StampS3A と区別できないので基板名を確かめる
                if not self._wait_info(mac, 30):
                    raise JobError("基板の名前を確認できません。USB を抜き差ししてやり直してください")
                with self._console(mac) as con:
                    info = self._read_info(con)
                if info["board"] is None:
                    raise JobError("基板の名前を確認できません。USB を抜き差ししてやり直してください")
                self._check_console_board(info, dev)
            job.step("identify", "done", "今の中身: %s"
                     % (desc["project_name"] if desc else "判別できません"))
            # Only a StampFly holds flight firmware / 飛行用ファームがあるのは StampFly だけ
            if dev["board"] == "stampfly" and not is_tag:
                job.step("backup", "running")
                path = self._backup(job, dev)
                job.step("backup", "done", "保存先: %s" % path)
            else:
                job.step("backup", "skipped")
            job.step("flash", "running")
            # Hash again right before writing / 書く直前にもう一度照合
            manifest2, parts = images.load(self.images_dir, manifest["variant"])
            if manifest2 != manifest or manifest2["board"] != dev["board"] \
                    or manifest2["role"] != dev["role"]:
                raise JobError("途中でイメージが変わりました。やり直してください")
            self.registry.update(mac, firmware=None, table_hash=None)
            self._write_flash(job, mac, parts)
            self.registry.update(mac, firmware={
                "variant": manifest["variant"], "version": manifest["version"],
                "sha256": images.sha256(parts[-1][2]), "flashed_at": now_text()})
            job.step("flash", "done", "バージョン %s" % manifest["version"])
            job.step("replug", "running")
            self._wait_replug(job, mac)
            job.step("replug", "done")

        dev = self.registry.get(mac)
        rows, note = self._configure(job, dev, wifi)
        self._reboot(job, dev)
        self._verify_step(job, dev, wifi, rows, note, manifest["version"] if flash else None)

    def _configure(self, job, dev, wifi):
        job.step("configure", "running")
        rows, note = None, None
        if dev["role"] == "tag":
            try:
                rows = table_rows(self.registry.devices())
            except JobError as e:
                note = str(e)
            self.registry.update(dev["mac"], table_hash=None)
        # The app may still be booting after a replug / 起動を待つ
        if not self._wait_info(dev["mac"], 30):
            raise JobError("ファームの応答がありません。USB を抜き差ししてやり直してください")
        with self._console(dev["mac"]) as con:
            info = self._read_info(con)
            self._check_console_board(info, dev)
            if info["app"] != APP_OF_ROLE[dev["role"]]:
                raise JobError("ファームの応答がありません。USB を抜き差ししてやり直してください")

            def send(cmd, until, show=None):
                job.log("> " + (show or cmd))
                ok, lines = con.command(cmd, until)
                if not ok:
                    reason = lines[-1] if lines and not show else "応答がありません"
                    raise JobError("「%s」が成功しませんでした: %s" % (show or cmd, reason))

            if dev["role"] == "anchor":
                send("addr set %s" % dev["addr"], r"short_addr = %s に変更しました" % dev["addr"])
                send("save", r"^NVS へ保存しました")
            elif rows:
                self._write_table(send, rows)
            if wifi:
                send(wifi["command"], r"を保存し、STA で接続を試みています", "wifi set （伏せています）")
        if dev["role"] == "tag" and not rows and not wifi:
            job.step("configure", "skipped", note)
        else:
            job.step("configure", "done", "アンカー表は書いていません: %s" % note if note else "")
        return rows, note

    @staticmethod
    def _write_table(send, rows):
        # count 1 first so that reordering never hits the duplicate check
        # 先に 1 件にして、並べ替えで重複扱いにならないようにする
        send("anchor count 1", r"件数を 1 件にしました")
        for i, r in enumerate(rows):
            send("anchor set %d 0x%04X %.4f %.4f %.4f" % (i, r["addr"], r["x"], r["y"], r["z"]),
                 r"^anchor\[%d\] = 0x%04X" % (i, r["addr"]))
            send("anchor delay %d %.4f" % (i, r["delay_m"]), r"^anchor\[%d\]\.antenna_delay_m" % i)
            word = "enable" if r["enabled"] else "disable"
            send("anchor %s %d" % (word, i), r"^anchor\[%d\]\.enabled" % i)
        send("save", r"^NVS へ保存しました")

    def _wait_info(self, mac, seconds):
        end = self.clock.now() + seconds
        while self.clock.now() < end:
            try:
                with self._console(mac, wait=0) as con:
                    if self._read_info(con)["app"]:
                        return True
            except (OSError, JobError):
                pass
            self.clock.sleep(1.0)
        return False

    def _reboot(self, job, dev):
        job.step("reboot", "running")
        mac = dev["mac"]
        con = device.Console(self.backend.open_serial(self._resolve(mac)), self.clock)
        try:
            con.sync()
            self._read_info(con)
            ok, _lines = con.command("reboot", r"再起動します")
            if not ok:
                raise JobError("再起動の指示が機器に届きませんでした")
            con.quieted = False  # output is on again after boot
        finally:
            con.close()
        self.clock.sleep(2.0)
        if not self._wait_info(mac, 30):
            self._wait_replug(job, mac)
            if not self._wait_info(mac, 30):
                raise JobError("再起動のあと機器が応答しません")
        job.step("reboot", "done")

    def _verify_step(self, job, dev, wifi, rows, note, flashed_version):
        """The only place that sets verified=true / 照合の成功はここだけ"""
        job.step("verify", "running")
        mac = dev["mac"]
        detail, problems = {}, []
        with self._console(mac) as con:
            info = self._read_info(con)
            self._check_console_board(info, dev)
            if info["app"] != APP_OF_ROLE[dev["role"]]:
                raise JobError("info の応答がないか、役割の違うファームです")
            if info["board"] != device.BOARD_NAMES[dev["board"]]:
                raise JobError("info から基板の名前を読めません")
            if flashed_version and info["fw"] and info["fw"] != flashed_version:
                raise JobError("動いているファームのバージョンが書き込んだものと違います")
            if info["addr"] != dev["addr"]:
                problems.append("ID が違います（機器 %s / 台帳 %s）" % (info["addr"], dev["addr"]))
            detail.update(board=info["board"], addr=info["addr"], fw=info["fw"])
            if dev["role"] == "anchor" and not info["saved"]:
                problems.append("ID が保存されていません")
            if dev["role"] == "tag":
                if rows:
                    _ok, lines = con.command("anchor list", r"^測位モード")
                    problems += self._compare_table(rows, lines)
                    detail["table"] = "%d 件を照合しました" % len(rows)
                else:
                    detail["table"] = "照合していません: %s" % note
            if wifi:
                _ok, lines = con.command("wifi", r"^line drops")
                got = device.parse_wifi(lines)
                if got["saved_ssid"] is not None:
                    # Judge what is stored: the network (often the tag) may be off
                    # 保存した内容で判定する（接続先のタグが電源オフのことがある）
                    if got["saved_ssid"] != wifi["ssid"]:
                        problems.append("保存された Wi-Fi の名前が一致しません")
                    linked = got["mode"] == "sta" and got["connected"]
                    detail["wifi"] = ("Wi-Fi: 保存済み・接続済み" if linked else
                                      "Wi-Fi: 保存済み・未接続（接続先の電源が入ると接続します。"
                                      "つながらないときはパスワードを確認してください）")
                elif got["mode"] != "sta":
                    problems.append("Wi-Fi に接続できず、機器が親機の状態になっています。"
                                    "名前とパスワードを確認してください")
                elif got["ssid"] != wifi["ssid"]:
                    problems.append("Wi-Fi の名前が一致しません")
                detail["wifi_ssid"] = wifi["ssid"]
            else:
                detail["wifi"] = "今回は確認していません"
        if problems:
            raise JobError("、".join(problems))
        fields = {"verified": {"ok": True, "at": now_text(), "detail": detail}}
        if dev["role"] == "tag":
            fields["table_hash"] = table_hash(rows) if rows else None
        if wifi:
            fields["wifi_ssid"] = wifi["ssid"]
        firmware = self.registry.get(mac).get("firmware")
        if firmware and info["fw"] and info["fw"] != firmware.get("version"):
            fields["firmware"] = None  # the ledger no longer matches
        self.registry.update(mac, **fields)
        job.step("verify", "done", "。".join(
            t for t in (detail.get("table"), detail["wifi"] if wifi and "wifi" in detail else None)
            if t))

    @staticmethod
    def _compare_table(rows, lines):
        got, count, saved = device.parse_anchor_list(lines)
        if count != len(rows) or len(got) != len(rows):
            return ["アンカー表の件数が違います"]
        out = [] if saved else ["アンカー表が保存されていません"]
        for i, (r, g) in enumerate(zip(rows, got)):
            if g["idx"] != i or g["addr"] != r["addr"] or g["enabled"] != r["enabled"] \
                    or not all(same_value(g[k], r[k], 0.001) for k in "xyz") \
                    or not same_value(g["delay_m"], r["delay_m"], 0.0001):
                out.append("アンカー表の %d 行目が一致しません" % (i + 1))
        return out

    def _run_verify(self, job):
        mac = job.mac
        dev = self.registry.get(mac)
        self.registry.update(mac, verified=None)
        self._check_device(job, dev, need_app=True)
        job.step("check", "done")
        rows = note = None
        if dev["role"] == "tag":
            self.registry.update(mac, table_hash=None)
            try:
                rows = table_rows(self.registry.devices())
            except JobError as e:
                note = str(e)
        self._reboot(job, dev)
        self._verify_step(job, dev, None, rows, note, None)

    def _run_sync(self, job):
        mac = job.mac
        dev = self.registry.get(mac)
        self.registry.update(mac, verified=None, table_hash=None)
        self._check_device(job, dev, need_app=True)
        job.step("check", "done")
        rows, note = self._configure(job, dev, None)
        if not rows:
            raise JobError(note)
        self._reboot(job, dev)
        self._verify_step(job, dev, None, rows, None, None)

    def _run_restore(self, job):
        mac = job.mac
        dev = self.registry.get(mac)
        self.registry.update(mac, verified=None)
        job.step("check", "running")
        data = self._backup_valid(mac, dev.get("backup") or {})
        if data is None:
            raise JobError("保存データがこの機器のものでないか、内容が変わっています")
        job.step("check", "done")
        job.step("identify", "running")
        self._read_flash(job, mac, 0x10000, DESC_SIZE)
        job.step("identify", "done")
        job.step("flash", "running")
        self.registry.update(mac, firmware=None, table_hash=None)
        # The only operation that may overwrite NVS / NVS を書いてよい唯一の操作
        self._write_flash(job, mac, [(0, "restore.bin", data)])
        job.step("flash", "done")
        job.step("replug", "running")
        self._wait_replug(job, mac)
        job.step("replug", "done")
