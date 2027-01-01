"""Device registry (ledger) stored as JSON.
機器の台帳（JSON ファイル）。
"""
import copy
import json
import math
import os
import re
import tempfile
import threading
import time
import uuid

SCHEMA = 1
TAG_ADDR = 0x0001
# The only accepted (role, board) pairs / 認める (役割, 基板) の組
PAIRS = (("anchor", "stamps3mini"), ("tag", "stampfly"), ("tag", "stamps3mini"))
MAX_COORD_M = 10000.0
MAX_DELAY_M = 100.0
KEEP_BACKUPS = 30


class RegistryError(Exception):
    pass


def normalize_mac(text):
    """'7c-e8-..' / '7CE8...' -> '7C:E8:..'. None if not a MAC."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    if not re.fullmatch(r"[0-9A-Fa-f]{12}|([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", t):
        return None
    h = re.sub(r"[:-]", "", t).upper()
    return ":".join(h[i:i + 2] for i in range(0, 12, 2))


def parse_addr(text):
    if isinstance(text, str) and re.fullmatch(r"0[xX][0-9A-Fa-f]{1,4}", text.strip()):
        return int(text.strip(), 16)
    raise RegistryError("ID は 0x0002 のような 16 進数で指定してください")


def fmt_addr(v):
    return "0x%04X" % v


def auto_label(addr):
    """Same spelling as the positioning dashboard: 0x0002 -> A0002.
    測位の画面と同じ呼び名にする。"""
    return "A%04X" % parse_addr(addr)


def has_auto_label(d):
    """True if the anchor's name is made from its ID, not typed by the user.
    Records without "auto_label" come from versions that named anchors A1, A2, ...
    in order of registration; those names are treated as automatic too.
    アンカーの名前が ID から作ったものか。以前の版が登録順に付けた A1、A2… も自動の名前とみなす。"""
    if d.get("role") != "anchor":
        return False
    if "auto_label" in d:
        return bool(d["auto_label"])
    return not d.get("label") or bool(re.fullmatch(r"A[1-9][0-9]?", d["label"]))


def label_of(d):
    """Name to show / 画面に出す名前"""
    return auto_label(d["addr"]) if has_auto_label(d) else d.get("label") or ""


def set_label(d, text, old_addr=None):
    """Store a typed name. An empty one, or the one made from the ID, stays automatic
    and follows the ID. A name that reads as another ID is refused.
    空か、ID どおりの名前なら自動のまま。別の ID に読める名前は断る。"""
    text = text.strip()
    if d["role"] != "anchor":
        d["label"] = text
        return
    autos = [auto_label(a) for a in (d["addr"], old_addr) if a]
    d["auto_label"] = not text or text.upper() in autos
    if d["auto_label"]:
        d["label"] = autos[0]
    elif re.fullmatch(r"A[0-9A-F]{4}", text.upper()):
        raise RegistryError("名前 %s は、ID 0x%s のアンカーの呼び名です。この機器は %s です"
                            % (text, text[1:].upper(), autos[0]))
    else:
        d["label"] = text


def check_number(v, limit, name, allow_none):
    if v is None and allow_none:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise RegistryError("%s は数値で指定してください" % name)
    try:
        f = float(v)
    except OverflowError:
        raise RegistryError("%s が大きすぎます" % name)
    if not math.isfinite(f) or abs(f) > limit:
        raise RegistryError("%s は ±%g の範囲で指定してください" % (name, limit))
    return f


def check_addr(devices, mac, role, addr):
    """Anchor IDs never collide; every tag is 0x0001.
    アンカーの ID は重複させない。タグは全台 0x0001。"""
    v = parse_addr(addr)
    if role == "tag":
        if v != TAG_ADDR:
            raise RegistryError("タグの ID は 0x0001 に固定です")
        return fmt_addr(v)  # the firmware fixes it / ファームに固定で書かれている
    elif not 0x0002 <= v <= 0xFFFE:
        raise RegistryError("アンカーの ID は 0x0002〜0xFFFE です（0x0001 はタグ用）")
    for other, d in devices.items():
        if other != mac and parse_addr(d["addr"]) == v:
            raise RegistryError("ID %s は %s（%s）が使っています" % (fmt_addr(v), label_of(d), other))
    return fmt_addr(v)


def next_addr(devices):
    used = {parse_addr(d["addr"]) for d in devices.values()}
    v = 0x0002
    while v in used:
        v += 1
    return fmt_addr(v)


def _validate(data):
    if not isinstance(data, dict) or data.get("schema") != SCHEMA \
            or not isinstance(data.get("devices"), dict):
        raise RegistryError("形式が違います")
    seen = set()
    for mac, d in data["devices"].items():
        if normalize_mac(mac) != mac or d.get("mac") != mac:
            raise RegistryError("MAC アドレスの記録が不正です")
        if (d.get("role"), d.get("board")) not in PAIRS:
            raise RegistryError("基板と役割の組み合わせが不正です")
        v = parse_addr(d.get("addr"))
        # Tags share 0x0001 / タグ同士は同じ ID
        if (d["role"] == "anchor" and v in seen) or (d["role"] == "tag") != (v == TAG_ADDR) \
                or not 1 <= v <= 0xFFFE:
            raise RegistryError("ID が重複しているか不正です")
        seen.add(v)
        for k in ("x", "y", "z"):
            check_number(d.get(k), MAX_COORD_M, k, True)
        check_number(d.get("delay_m"), MAX_DELAY_M, "delay_m", False)


class Registry:
    def __init__(self, home):
        self.home = home
        self.path = os.path.join(home, "registry.json")
        self.lock = threading.RLock()
        self.error = None
        self._data = {"schema": SCHEMA, "devices": {}}
        os.makedirs(home, mode=0o700, exist_ok=True)
        self._load()

    def _load(self):
        try:
            with open(self.path, "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            return
        except OSError:
            self.error = "台帳を読めません: %s" % self.path
            return
        try:
            data = json.loads(raw.decode("utf-8"))
            _validate(data)
        except (ValueError, TypeError, KeyError, AttributeError, RegistryError) as e:
            # Keep the file, refuse to start over / 上書きせず残す
            self.error = ("台帳が壊れています。ファイルは変更していません。%s を確認してください"
                          "（直前の版は backups フォルダにあります）: %s" % (self.path, e))
            return
        self._data = data

    def devices(self):
        with self.lock:
            return copy.deepcopy(self._data["devices"])

    def get(self, mac):
        with self.lock:
            d = self._data["devices"].get(mac)
            return copy.deepcopy(d) if d else None

    def change(self, fn):
        """Apply fn(devices) and save atomically / 変更して一括で保存"""
        with self.lock:
            if self.error:
                raise RegistryError(self.error)
            data = copy.deepcopy(self._data)
            result = fn(data["devices"])
            _validate(data)
            self._save(data)
            self._data = data
            return result

    def update(self, mac, **fields):
        def fn(devs):
            if mac not in devs:
                raise RegistryError("台帳にない機器です")
            devs[mac].update(fields)
        self.change(fn)

    def _save(self, data):
        bdir = os.path.join(self.home, "backups")
        os.makedirs(bdir, mode=0o700, exist_ok=True)
        if os.path.exists(self.path):
            name = "registry-%s-%d-%s.json" % (
                time.strftime("%Y%m%d-%H%M%S"), time.time_ns() % 10**9, uuid.uuid4().hex[:4])
            with open(self.path, "rb") as src, open(os.path.join(bdir, name), "xb") as dst:
                dst.write(src.read())
            old = sorted(n for n in os.listdir(bdir) if n.startswith("registry-"))
            for n in old[:-KEEP_BACKUPS]:
                os.unlink(os.path.join(bdir, n))
        fd, tmp = tempfile.mkstemp(dir=self.home, prefix=".registry-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
