"""Load and check firmware images.
ファームウェアのイメージを読み込んで検査する。
"""
import hashlib
import json
import os
import re
import struct

# variant -> (role, board, app project name)
VARIANTS = {
    "anchor-stamps3mini": ("anchor", "stamps3mini", "uwb_anchor"),
    "tag-stamps3mini": ("tag", "stamps3mini", "uwb_tag"),
    "tag-stampfly": ("tag", "stampfly", "uwb_tag"),
}
NVS_START, NVS_END = 0x9000, 0xF000
SECTOR = 0x1000
# The only three places we ever write / 書き込むのはこの 3 か所だけ
REGIONS = {0x0: 0x8000, 0x8000: 0x1000, 0x10000: 0x300000}
APP_DESC_MAGIC = 0xABCD5432
CHIP_ID_ESP32S3 = 9


class ImageError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def app_descriptor(data):
    """esp_app_desc_t at 0x20 of an app image. None if not there.
    app の記述子を読む。無ければ None。"""
    if len(data) < 0x20 + 80:
        return None
    if struct.unpack_from("<I", data, 0x20)[0] != APP_DESC_MAGIC:
        return None

    def text(off):
        return data[off:off + 32].split(b"\0")[0].decode("utf-8", "replace")

    return {"version": text(0x20 + 16), "project_name": text(0x20 + 48)}


def partition_apps(data):
    """Offsets of app partitions in a partition table / app 区画の開始位置"""
    apps = []
    for i in range(0, len(data) - 31, 32):
        magic, ptype, _sub, offset = struct.unpack_from("<HBBI", data, i)
        if magic != 0x50AA:
            break
        if ptype == 0:
            apps.append(offset)
    return apps


def overlaps_nvs(offset, size):
    # Flash is erased in 4 KB sectors / 消去は 4 KB 単位
    end = (offset + size + SECTOR - 1) // SECTOR * SECTOR
    start = offset // SECTOR * SECTOR
    return start < NVS_END and end > NVS_START


def _esp_image_ok(data):
    return (len(data) > 24 and data[0] == 0xE9
            and struct.unpack_from("<H", data, 12)[0] == CHIP_ID_ESP32S3)


def load(images_dir, variant):
    """Return (manifest, files) where files = [(offset, name, bytes)].
    Raises ImageError. 検査に通らないイメージは読み込まない。"""
    if variant not in VARIANTS:
        raise ImageError("対象外のイメージ名です")
    role, board, project = VARIANTS[variant]
    base = os.path.join(images_dir, variant)
    try:
        with open(os.path.join(base, "manifest.json"), "rb") as f:
            man = json.loads(f.read().decode("utf-8"))
    except FileNotFoundError:
        raise ImageError("イメージがまだ作られていません")
    except (OSError, ValueError):
        raise ImageError("manifest.json を読めません")
    try:
        if (man["variant"], man["role"], man["board"]) != (variant, role, board):
            raise ImageError("manifest の種類（variant / role / board）が合いません")
        entries = [(int(str(e["offset"]), 0), e["name"], e["sha256"], int(e["size"]))
                   for e in man["files"]]
        version = man["version"]
    except (KeyError, TypeError, ValueError):
        raise ImageError("manifest.json の項目が不足しているか不正です")
    names = {0x0: "bootloader.bin", 0x8000: "partition-table.bin", 0x10000: project + ".bin"}
    for offset, name, _sha, size in entries:
        if overlaps_nvs(offset, size):
            raise ImageError("書き込む範囲が設定の保存領域（NVS）と重なっています")
    if sorted(e[0] for e in entries) != sorted(REGIONS):
        raise ImageError("書き込み位置は 0x0、0x8000、0x10000 の 3 つだけです")
    files = []
    for offset, name, digest, size in sorted(entries):
        if name != names[offset]:
            raise ImageError("ファイル名が想定と違います: %s" % re.sub(r"[^\w.\-]", "?", str(name)))
        path = os.path.join(base, name)
        if os.path.islink(path):
            raise ImageError("%s がリンクになっています" % name)
        try:
            with open(path, "rb") as f:
                data = f.read(REGIONS[0x10000] + 1)
        except OSError:
            raise ImageError("%s を読めません" % name)
        if overlaps_nvs(offset, len(data)):
            raise ImageError("書き込む範囲が設定の保存領域（NVS）と重なっています")
        if len(data) != size or len(data) > REGIONS[offset] or not data:
            raise ImageError("%s の大きさが合いません" % name)
        if sha256(data) != digest:
            raise ImageError("%s の内容が manifest の記録（sha256）と違います" % name)
        files.append((offset, name, data))
    boot, table, app = files[0][2], files[1][2], files[2][2]
    if not _esp_image_ok(boot) or not _esp_image_ok(app):
        raise ImageError("ESP32-S3 用のイメージではありません")
    if partition_apps(table) != [0x10000]:
        raise ImageError("partition table の内容が想定と違います")
    desc = app_descriptor(app)
    if not desc or desc["project_name"] != project or desc["version"] != version:
        raise ImageError("app の中身が manifest と合いません")
    return man, files


def listing(images_dir):
    """For /api/state. 画面向けの一覧。"""
    out = []
    for variant, (role, board, _p) in VARIANTS.items():
        try:
            man, _files = load(images_dir, variant)
            out.append(dict(man, ok=True, error=None))
        except ImageError as e:
            out.append({"variant": variant, "role": role, "board": board,
                        "ok": False, "error": str(e)})
    return out


# ---- fake images for --fake and tests / 偽物のイメージ ----

def fake_app(project, version, board_name, size=0x2000):
    data = bytearray(size)
    data[0] = 0xE9
    struct.pack_into("<H", data, 12, CHIP_ID_ESP32S3)
    struct.pack_into("<I", data, 0x20, APP_DESC_MAGIC)
    data[0x30:0x30 + len(version)] = version.encode()
    data[0x50:0x50 + len(project)] = project.encode()
    mark = ("BOARD=" + board_name).encode()
    data[0x200:0x200 + len(mark)] = mark
    return bytes(data)


def fake_partition_table(apps=((0x10000, 0x300000),)):
    rows = [(1, 2, 0x9000, 0x6000, b"nvs")]
    rows += [(0, 0, off, size, b"app%d" % i) for i, (off, size) in enumerate(apps)]
    data = b"".join(struct.pack("<HBBII16sI", 0x50AA, t, s, o, n, name, 0)
                    for t, s, o, n, name in rows)
    return data + b"\xff" * (0xC00 - len(data))


def fake_bootloader():
    data = bytearray(0x1000)
    data[0] = 0xE9
    struct.pack_into("<H", data, 12, CHIP_ID_ESP32S3)
    return bytes(data)


def write_image_dir(out_dir, variant, files, version, git="unknown", dirty=False,
                    built_at=""):
    """Write the .bin files and manifest.json into out_dir.
    files = {offset: (name, bytes)}"""
    role, board, _p = VARIANTS[variant]
    os.makedirs(out_dir, exist_ok=True)
    entries = []
    for offset in sorted(files):
        name, data = files[offset]
        with open(os.path.join(out_dir, name), "wb") as f:
            f.write(data)
        entries.append({"offset": hex(offset), "name": name, "sha256": sha256(data),
                        "size": len(data)})
    man = {"variant": variant, "role": role, "board": board, "version": version,
           "git": git, "dirty": dirty, "built_at": built_at, "files": entries}
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1)
    return man
