"""Ports, esptool, serial console, and the fake hardware.
ポート一覧、esptool の実行、コンソール通信、偽物の機器。

Both backends offer the same five things / 実機と偽物で同じ形:
  clock, list_ports(), open_serial(port), run_esptool(argv, on_line, timeout),
  run_package(variants, on_line)
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

from registry import normalize_mac

HERE = os.path.dirname(os.path.abspath(__file__))
USB_VID, USB_PID = 0x303A, 0x1001
# board -> name printed by `info` / info に出る基板名
BOARD_NAMES = {"stamps3mini": "Stamp-S3 Mini DIP", "stampfly": "StampFly"}
# board -> chip package prefix in esptool's "Chip type:" line
CHIP_PACKAGES = {"stamps3mini": "ESP32-S3-PICO-1 (", "stampfly": "ESP32-S3 (QFN56)"}
MAX_CMDLINE = {"anchor": 128, "tag": 160}
ESPTOOL_OPS = ("read-flash", "write-flash")


class DeviceError(Exception):
    pass


class Clock:
    """scale < 1 makes tests fast / テストは時間を縮める"""

    def __init__(self, scale=1.0):
        self.scale = scale

    def now(self):
        return time.monotonic() / self.scale

    def sleep(self, seconds):
        time.sleep(seconds * self.scale)


# ------------------------------------------------------------- ports

def ports_from(infos):
    """Turn list_ports entries into [{mac, port}] plus warnings."""
    found, warnings = {}, []
    for p in infos:
        if (p.vid, p.pid) != (USB_VID, USB_PID):
            continue
        mac = normalize_mac(p.serial_number or "")
        if not mac:
            warnings.append("MAC アドレスを読めないポートは使いません: %s" % p.device)
            continue
        old = found.get(mac)
        # Prefer /dev/cu.* on macOS
        if old is None or (p.device.startswith("/dev/cu.") and not old.startswith("/dev/cu.")):
            found[mac] = p.device
    return [{"mac": m, "port": d} for m, d in sorted(found.items())], warnings


# ------------------------------------------------------------- esptool

esptool_python = sys.executable     # replaced by RealBackend / 実機用では探した結果に替える


def probe_esptool(python):
    """(real interpreter path, esptool major version), or None if unusable."""
    code = ("import sys, serial, esptool;"
            "print('ESPTOOL', esptool.__version__.split('.')[0], sys.executable)")
    try:
        r = subprocess.run([python, "-c", code], capture_output=True, text=True, timeout=30,
                           cwd=HERE)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"^ESPTOOL (\d+) (.+)$", r.stdout, re.M)
    return (m.group(2), int(m.group(1))) if r.returncode == 0 and m else None


def find_esptool_python(candidates=None, probe=probe_esptool):
    """First Python that has esptool v5. An ESP-IDF terminal puts one with v4 first.
    esptool 5 系が入った Python を探す。ESP-IDF 用のターミナルでは 4 系のものが先に来る。"""
    if candidates is None:
        dirs = os.environ.get("PATH", "").split(os.pathsep) + [os.path.expanduser("~/.pyenv/shims")]
        candidates = [sys.executable] + [os.path.join(d, "python3") for d in dirs if d]
    for python in dict.fromkeys(candidates):
        if os.path.exists(python):
            found = probe(python)
            if found and found[1] == 5:
                return found[0]
    raise DeviceError("書き込みに使う esptool の 5 系が見つかりません。次を実行してから、起動し直してください:\n"
                      "  python3 -m pip install pyserial 'esptool>=5,<6'")


def esptool_argv(port, op):
    """Only read-flash and write-flash. No --force, no erase.
    読み出しと書き込みだけ。消去と --force は作らない。"""
    if op[0] not in ESPTOOL_OPS or any(str(a).startswith("-") for a in op[1:]):
        raise DeviceError("許可していない esptool の操作です")
    return [esptool_python, "-m", "esptool", "--chip", "esp32s3", "--port", port,
            "--baud", "921600"] + [str(a) for a in op]


def parse_esptool(output):
    """(chip description, MAC) from esptool v5 output."""
    chip = re.search(r"^Chip type:\s+(.+?)\s*$", output, re.M)
    mac = (re.search(r"^BASE MAC:\s+([0-9a-fA-F:]{17})\s*$", output, re.M)
           or re.search(r"^MAC:\s+([0-9a-fA-F:]{17})\s*$", output, re.M))
    return (chip.group(1) if chip else None), (normalize_mac(mac.group(1)) if mac else None)


# ------------------------------------------------------------- console

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b.")
PROMPT = re.compile(r"uwb-(?:anchor|tag)> ?")
NOISE = re.compile(r"^\s*(\{|[IWEDV] \(\d+\) )")


def clean_line(raw, sent=""):
    """Strip ANSI, prompt/echo, ESP_LOG and JSON lines. None = ignore."""
    line = ANSI.sub("", raw).replace("\x00", "")
    m = None
    for m in PROMPT.finditer(line):
        pass
    if m:
        line = line[m.end():]
        if sent and line.startswith(sent):
            line = line[len(sent):]
        elif sent and sent.startswith(line):
            return None
    if not line.strip() or NOISE.match(line):
        return None
    return line.rstrip()


class Console:
    """One open serial session / 1 回分のコンソール接続"""

    def __init__(self, ser, clock):
        self.ser, self.clock = ser, clock
        self.quieted = False
        self.saw_json = False
        self.saw_any = False
        self._tail = ""

    def _write(self, data):
        self.ser.write(data)

    def _read(self):
        data = self.ser.read(4096)
        if not data:
            self.clock.sleep(0.02)
            return ""
        self.saw_any = True
        text = data.decode("utf-8", "replace")
        probe = self._tail + text
        # Answer linenoise's cursor query so it does not eat our input
        # カーソル位置の問い合わせに答える（答えないと入力を取られる）
        for _ in range(probe.count("\x1b[6n")):
            self._write(b"\x1b[1;80R")
        self._tail = probe[-3:]
        return text

    def sync(self):
        """Wait for a prompt. A trailing 'R' frees a pending cursor query."""
        buf = ""
        for nudge in (b"\r", b"R\r"):
            self._write(nudge)
            end = self.clock.now() + 0.7
            while self.clock.now() < end:
                buf += self._read()
                if PROMPT.search(ANSI.sub("", buf)):
                    return

    def command(self, cmd, until, timeout=3.0):
        """Send cmd; collect cleaned lines until one matches `until`.
        Returns (matched, lines). Echo lines never match."""
        self._read()
        self._write(cmd.encode("utf-8") + b"\r")
        buf, lines, matched = "", [], False
        end = self.clock.now() + timeout
        while self.clock.now() < end:
            buf += self._read()
            parts = re.split(r"\r\n|\n|\r", buf)
            buf = parts.pop()
            for raw in parts:
                if raw.lstrip().startswith("{"):
                    self.saw_json = True
                line = clean_line(raw, cmd)
                if line is None:
                    continue
                lines.append(line)
                if re.search(until, line):
                    matched = True
            if matched:
                break
        return matched, lines

    def quiet(self):
        """Tag only: stop JSON output while we talk."""
        if not self.quieted:
            self.quieted = True  # restore even if the reply is lost
            self.command("output off", r"json output = off", 1.5)

    def close(self):
        if self.quieted:
            try:
                self.command("output on", r"json output = on", 1.5)
            except OSError:
                pass
        try:
            self.ser.close()
        except OSError:
            pass


# ------------------------------------------------------------- parsers

def parse_info(lines):
    """Parse `info`. app is None if there is no uwb header."""
    out = {"app": None, "board": None, "addr": None, "saved": None,
           "mac": None, "fw": None, "raw": ""}
    block = []
    for line in lines:
        m = re.match(r"^=== (uwb_tag|uwb_anchor) ===", line)
        if m:
            out["app"], block = m.group(1), [line]
        elif block:
            block.append(line)
    for line in block:
        m = re.match(r"^\s*board\s*:\s*(.+?)\s*$", line)
        if m:
            out["board"] = m.group(1)
        m = re.match(r"^\s*mac\s*:\s*([0-9A-Fa-f:]{17})\s*$", line)
        if m:
            out["mac"] = normalize_mac(m.group(1))
        m = re.match(r"^\s*fw\s*:\s*(\S+)\s*$", line)
        if m:
            out["fw"] = m.group(1)
        # anchor: short_addr, tag: "tag addr"
        pat = r"^\s*short_addr\s*:\s*0x([0-9A-Fa-f]{4})" if out["app"] == "uwb_anchor" \
            else r"^\s*tag addr\s*:\s*0x([0-9A-Fa-f]{4})"
        m = re.match(pat, line)
        if m:
            out["addr"] = "0x%04X" % int(m.group(1), 16)
            if out["app"] == "uwb_anchor":
                out["saved"] = "NVS: 保存済み" in line
    out["raw"] = "\n".join(block)
    return out


def parse_anchor_list(lines):
    """(rows, count, saved)"""
    rows, count, saved = [], None, False
    for line in lines:
        m = re.match(r"^\s*(\d+)\s+0x([0-9A-Fa-f]{4})\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)"
                     r"\s+(-?[\d.]+)\s+(yes|no)\s*$", line)
        if m:
            rows.append({"idx": int(m.group(1)), "addr": int(m.group(2), 16),
                         "x": float(m.group(3)), "y": float(m.group(4)), "z": float(m.group(5)),
                         "delay_m": float(m.group(6)), "enabled": m.group(7) == "yes"})
        m = re.match(r"^\s*件数 (\d+) / .*NVS:\s*(\S+)", line)
        if m:
            count, saved = int(m.group(1)), m.group(2).startswith("保存済み")
    return rows, count, saved


def parse_wifi(lines):
    out = {"mode": None, "ssid": None, "saved_ssid": None, "connected": False}
    for line in lines:
        m = re.match(r"^mode\s*: (\S+)", line)
        if m:
            out["mode"] = m.group(1)
        m = re.match(r"^ssid\s*: (.*)$", line)
        if m:
            out["ssid"] = m.group(1)
        m = re.match(r"^saved ssid\s*: (.*)$", line)
        if m:
            out["saved_ssid"] = m.group(1)
        if re.match(r"^state\s*: connected$", line):
            out["connected"] = True
    return out


def quote_arg(text):
    """Quote for esp_console_split_argv: escape only backslash and quote."""
    return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')


# ------------------------------------------------------------- real backend

def run_streaming(argv, on_line, timeout, cwd=None, env=None):
    """Run without a shell; split output on CR and LF.
    シェルを使わずに実行し、出力を行ごとに渡す。"""
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, cwd=cwd, env=env,
                            start_new_session=True)

    def kill():
        try:
            os.killpg(proc.pid, 9)
        except OSError:
            pass

    timer = threading.Timer(timeout, kill)
    timer.daemon = True
    timer.start()
    chunks, pending = [], b""
    try:
        while True:
            data = os.read(proc.stdout.fileno(), 4096)
            if not data:
                break
            chunks.append(data)
            parts = re.split(rb"[\r\n]+", pending + data)
            pending = parts.pop()
            for part in parts:
                on_line(part.decode("utf-8", "replace"))
        if pending:
            on_line(pending.decode("utf-8", "replace"))
        rc = proc.wait()
    finally:
        timer.cancel()
        if proc.poll() is None:
            kill()
        proc.stdout.close()
    text = b"".join(chunks).decode("utf-8", "replace")
    return rc, re.sub(r"\r\n|\r", "\n", text)


class RealBackend:
    fake = False

    def __init__(self):
        global esptool_python
        self.clock = Clock()
        esptool_python = find_esptool_python()

    def list_ports(self):
        from serial.tools import list_ports
        return ports_from(list_ports.comports())

    def open_serial(self, port):
        # DTR/RTS low before opening so the board is not reset
        # 開く前に DTR/RTS を下げる（基板をリセットさせない）
        import serial
        s = serial.Serial()
        s.port, s.baudrate, s.timeout, s.write_timeout = port, 115200, 0.05, 2
        s.dtr = False
        s.rts = False
        s.open()
        return s

    def run_esptool(self, argv, on_line, timeout):
        with tempfile.TemporaryDirectory() as cwd:
            return run_streaming(argv, on_line, timeout, cwd=cwd,
                                 env=dict(os.environ, PYTHONUNBUFFERED="1"))

    def run_package(self, variants, on_line):
        argv = [sys.executable, os.path.join(HERE, "package.py")] + list(variants)
        return run_streaming(argv, on_line, 3600,
                             env=dict(os.environ, PYTHONUNBUFFERED="1"))[0]


# ------------------------------------------------------------- fake hardware
# Used by --fake and the tests. Fakes only the ports, the serial bytes and
# esptool; the parsing and job code run unchanged against it.
# 偽るのはポート・シリアルのバイト列・esptool だけ。処理側のコードは本物。

FLASH_SIZE = 8 * 1024 * 1024
PICO = "ESP32-S3-PICO-1 (LGA56) (revision v0.2)"
QFN56 = "ESP32-S3 (QFN56) (revision v0.2)"
FAKE_VERSION = "fake-1.0"


class PortInfo:
    def __init__(self, device, serial_number, vid=USB_VID, pid=USB_PID):
        self.device, self.serial_number, self.vid, self.pid = device, serial_number, vid, pid


class FakeDevice:
    def __init__(self, mac, chip, port):
        self.mac, self.chip, self.port = mac, chip, port
        self.flash = bytearray(b"\xff") * FLASH_SIZE
        self.nvs = {}
        self.ram = {}
        self.hung = False
        self.unplug_at = self.replug_at = self.absent_since = None
        self.absence_seen = False
        self.present = True
        # fault injection / 故障の模擬
        self.drop_save = False
        self.reject = []            # command prefixes that answer an error
        self.wifi_unreachable = False
        self.old_wifi_format = False    # firmware without "saved ssid"
        self.drop_wifi_save = False

    def app(self):
        """(project, version, board name) of what is at 0x10000."""
        from images import app_descriptor
        head = bytes(self.flash[0x10000:0x10300])
        d = app_descriptor(head)
        if not d:
            return None, None, None
        m = re.search(rb"BOARD=([^\0\xff]+)", head[0x200:])
        return d["project_name"], d["version"], m.group(1).decode() if m else "?"

    def boot(self):
        """Reload RAM from NVS / 再起動"""
        self.ram = {
            "addr": self.nvs.get("addr", 0x0002), "saved": "addr" in self.nvs,
            "table": [dict(r) for r in self.nvs.get("table", [])],
            "table_saved": "table" in self.nvs,
            "wifi": self.nvs.get("wifi"), "json": True,
        }
        if not self.ram["table"]:
            self.ram["table"] = [{"addr": 0x0002 + i, "x": float(i), "y": 0.0, "z": 0.0,
                                  "delay_m": 0.0, "enabled": True} for i in range(4)]


def fake_execute(dev, line):
    """One console command -> output text, mimicking the firmware."""
    project, version, board = dev.app()
    if project not in ("uwb_anchor", "uwb_tag"):
        return None
    argv = [a[0].replace('\\"', '"').replace("\\\\", "\\") if a[0] or not a[1] else a[1]
            for a in re.findall(r'"((?:\\.|[^"\\])*)"|(\S+)', line)]
    if not argv:
        return ""
    if any(line.startswith(p) for p in dev.reject):
        return "テーブルの更新に失敗しました\n"
    ram, tag = dev.ram, project == "uwb_tag"
    cmd, a = argv[0], argv[1:]
    if cmd == "info":
        out = "=== %s ===\n  board        : %s\n  mac          : %s\n  fw           : %s\n" % (
            project, board, dev.mac, version)
        out += "  method       : DS-TWR\n  device id    : 0xDECA0314  chip: QM33120W\n"
        if tag:
            out += "  tag addr     : 0x0001   pan id: 0xDECA\n"
            out += "  json output  : %s\n" % ("on" if ram["json"] else "off")
        else:
            out += ("  short_addr   : 0x%04X  (起動時の設定元: NVS, Kconfig 既定値: 0x0002, NVS: %s)\n"
                    % (ram["addr"], "保存済み" if ram["saved"] else "未保存（save が必要）"))
            out += "  tag addr     : 0x0001   pan id: 0xDECA\n"
        return out + "  free heap    : 200000 bytes\n"
    if cmd == "reboot":
        dev.boot()
        return "再起動します\n\x1b[0;32mI (312) %s: firmware, board=%s\x1b[0m\n" % (project, board)
    if cmd == "wifi":
        if a[:1] == ["set"] and len(a) in (2, 3):
            ssid, pw = a[1], a[2] if len(a) == 3 else ""
            if pw and len(pw) < 8:
                return "password は 8 文字以上にしてください（オープンAPにするなら省略）\n"
            if not dev.drop_wifi_save:
                dev.nvs["wifi"] = ram["wifi"] = (ssid, pw)
            return "ssid=%s を保存し、STA で接続を試みています\n" % ssid
        if a:
            return "不明なサブコマンド: %s\n" % a[0]
        wifi = ram["wifi"]
        ap = wifi is None or dev.wifi_unreachable
        name = "uwb-tag" if tag else "uwb-anchor-%04X" % ram["addr"]
        saved = "" if dev.old_wifi_format else "saved ssid   : %s\n" % (wifi[0] if wifi else "(none)")
        return ("mode         : %s (NVS 設定: auto)\nssid         : %s\n%spassword     : %s\n"
                "state        : %s\nip           : 192.168.4.1\nline drops   : 0\n"
                % ("ap" if ap else "sta", name if ap else wifi[0], saved,
                   "(set)" if wifi and wifi[1] else "(none)",
                   "connected" if not ap else "connecting/disconnected"))
    if cmd == "save":
        if not dev.drop_save:
            if tag:
                dev.nvs["table"] = [dict(r) for r in ram["table"]]
                ram["table_saved"] = True
            else:
                dev.nvs["addr"] = ram["addr"]
                ram["saved"] = True
        if tag:
            return "NVS へ保存しました: アンカー %d 件, mode=auto\n" % len(ram["table"])
        return "NVS へ保存しました: short_addr = 0x%04X（reboot すると…）\n" % ram["addr"]
    if not tag:
        if cmd == "addr" and a[:1] == ["set"] and len(a) == 2:
            v = int(a[1], 0)
            if v == 0x0001:
                return "タグと同じアドレス 0x0001 は使えません\n"
            ram["addr"], ram["saved"] = v, False
            return "short_addr = 0x%04X に変更しました（…）\n" % v
        return "Unrecognized command\n"
    if cmd == "output" and a[:1] in (["on"], ["off"]):
        ram["json"] = a[0] == "on"
        return "json output = %s\n" % a[0]
    if cmd != "anchor" or not a:
        return "Unrecognized command\n"
    t, sub, a = ram["table"], a[0], a[1:]
    if sub == "list":
        out = "idx  addr       x[m]      y[m]      z[m]   delay[m]  enabled\n"
        for i, r in enumerate(t):
            out += "%3u  0x%04X  %8.3f  %8.3f  %8.3f  %9.4f  %s\n" % (
                i, r["addr"], r["x"], r["y"], r["z"], r["delay_m"], "yes" if r["enabled"] else "no")
        return out + "件数 %d / 上限 8（うち enabled %d）  NVS: %s\n測位モード: 2D（auto）\n" % (
            len(t), sum(r["enabled"] for r in t),
            "保存済み" if ram["table_saved"] else "未保存（save が必要）")
    blank = {"addr": 0, "x": 0.0, "y": 0.0, "z": 0.0, "delay_m": 0.0, "enabled": False}
    if sub == "count" and len(a) == 1:
        n = int(a[0])
        if not 1 <= n <= 8:
            return "件数が範囲外です（1〜8）: %s\n" % a[0]
        ram["table"] = (t + [dict(blank) for _ in range(n)])[:n]
        ram["table_saved"] = False
        return "件数を %d 件にしました（次の測位周期から反映）。\n" % n
    if sub == "set" and len(a) == 5:
        idx, addr = int(a[0]), int(a[1], 0)
        if not 0 <= idx < 8:
            return "idx が範囲外です（0〜7）: %s\n" % a[0]
        if addr == 0x0001:
            return "タグ自身のアドレス 0x0001 は使えません\n"
        for i, r in enumerate(t):
            if i != idx and r["addr"] == addr:
                return "アドレス 0x%04X は既に anchor[%d] で使われています\n" % (addr, i)
        while len(t) <= idx:
            t.append(dict(blank))
        # delay is kept across set / delay は残る
        t[idx].update(addr=addr, x=float(a[2]), y=float(a[3]), z=float(a[4]), enabled=True)
        ram["table_saved"] = False
        return "anchor[%d] = 0x%04X (%.3f, %.3f, %.3f) enabled=yes\n" % (
            idx, addr, t[idx]["x"], t[idx]["y"], t[idx]["z"])
    if sub in ("delay", "enable", "disable") and a:
        idx = int(a[0])
        if not 0 <= idx < len(t):
            return "idx が範囲外です: %s\n" % a[0]
        ram["table_saved"] = False
        if sub == "delay":
            t[idx]["delay_m"] = float(a[1])
            return "anchor[%d].antenna_delay_m = %.4f m（次の測位周期から反映）\n" % (idx, float(a[1]))
        t[idx]["enabled"] = sub == "enable"
        return "anchor[%d].enabled = %s（次の測位周期から反映）\n" % (idx, "yes" if sub == "enable" else "no")
    return "不明なサブコマンド: %s\n" % sub


class FakeSerial:
    def __init__(self, backend, port):
        self.backend, self.port = backend, port
        self.dev = backend.by_port(port)
        self.out, self.line = bytearray(), bytearray()

    def _alive(self):
        if self.backend.by_port(self.port) is not self.dev:
            raise OSError("device disconnected")

    def write(self, data):
        self._alive()
        self.backend.written.append((self.dev.mac, bytes(data)))
        for b in data:
            if b != 0x0D:
                self.line.append(b)
                continue
            text = self.line.decode("utf-8", "replace")
            self.line = bytearray()
            if self.dev.hung:
                continue
            reply = fake_execute(self.dev, text)
            if reply is None:
                continue
            project = self.dev.app()[0]
            prompt = "uwb-tag> " if project == "uwb_tag" else "uwb-anchor> "
            stream = prompt + text + "\n"
            stream += "\x1b[0;33mW (1234) uwb_net: retry\x1b[0m\n"
            if project == "uwb_tag" and self.dev.ram["json"]:
                stream += '{"type":"range","seq":1}\n'
            stream += reply + prompt
            self.out += stream.replace("\n", "\r\n").encode("utf-8")

    def read(self, n):
        self._alive()
        chunk, self.out = bytes(self.out[:n]), self.out[n:]
        return chunk

    def close(self):
        pass


class FakeBackend:
    fake = True

    def __init__(self, images_dir, scale=1.0, build_images=True):
        self.clock = Clock(scale)
        self.images_dir = images_dir
        self.lock = threading.RLock()
        self.esptool_calls = []     # full argv of every call
        self.written = []           # (mac, bytes) sent to consoles
        self.on_esptool = None      # test hook(argv)
        self.fail_op = None         # "read-flash" / "write-flash" / ("read-flash", size)
        self.skip_hash_line = False
        self.auto_replug = True
        self._port_no = 100
        self.devices = []
        self._populate()
        if build_images:
            self.make_images(("anchor-stamps3mini", "tag-stamps3mini", "tag-stampfly"))

    def _new_port(self):
        self._port_no += 1
        return "/dev/cu.usbmodem%d" % self._port_no

    def add_device(self, mac, chip):
        d = FakeDevice(mac, chip, self._new_port())
        self.devices.append(d)
        return d

    def _install(self, dev, project, board_name, version, apps=((0x10000, 0x300000),)):
        from images import fake_app, fake_bootloader, fake_partition_table
        for off, data in ((0, fake_bootloader()), (0x8000, fake_partition_table(apps)),
                          (0x10000, fake_app(project, version, board_name))):
            dev.flash[off:off + len(data)] = data
        dev.boot()

    def _populate(self):
        """4 Mini DIP (2 blank, old anchor, old tag) and 1 StampFly."""
        for i in range(1, 5):
            self.add_device("7C:E8:B1:00:00:0%d" % i, PICO)
        self.devices[2].nvs["addr"] = 0x0002
        self._install(self.devices[2], "uwb_anchor", "Stamp-S3 Mini DIP", "v0.1-old")
        self._install(self.devices[3], "uwb_tag", "Stamp-S3 Mini DIP", "v0.1-old")
        fly = self.add_device("34:85:18:00:00:0F", QFN56)
        fly.flash[0x200000:0x200010] = b"flight-log-data!"
        self._install(fly, "stampfly_flight", "StampFly", "1.0",
                      apps=((0x20000, 0x200000), (0x220000, 0x200000)))

    def device(self, mac):
        return next(d for d in self.devices if d.mac == mac)

    def _tick(self):
        now = self.clock.now()
        for d in self.devices:
            if d.unplug_at is not None and now >= d.unplug_at:
                d.unplug_at, d.present = None, False
            if d.unplug_at is None and d.replug_at is not None and now >= d.replug_at \
                    and d.absence_seen:
                d.replug_at, d.present, d.hung = None, True, False
                d.port = self._new_port()
                d.boot()

    def replug(self, mac, after=2.0, gone=1.6):
        """Simulate the user pulling and reinserting USB / 抜き差しの模擬"""
        with self.lock:
            d = self.device(mac)
            d.unplug_at = self.clock.now() + after
            d.replug_at = d.unplug_at + gone
            d.absent_since, d.absence_seen = None, False

    def by_port(self, port):
        with self.lock:
            self._tick()
            for d in self.devices:
                if d.present and d.port == port:
                    return d
        return None

    def list_ports(self):
        with self.lock:
            self._tick()
            infos = [PortInfo(d.port, d.mac) for d in self.devices if d.present]
            # Come back only after the absence was really observed for over 1 s,
            # so a busy PC cannot miss it / 抜けたことが 1 秒以上観測されてから戻る
            for d in self.devices:
                if not d.present:
                    now = self.clock.now()
                    d.absent_since = d.absent_since or now
                    d.absence_seen = now - d.absent_since >= 1.2
        return ports_from(infos)

    def open_serial(self, port):
        if self.by_port(port) is None:
            raise OSError("no such port")
        return FakeSerial(self, port)

    def run_esptool(self, argv, on_line, timeout):
        self.esptool_calls.append(list(argv))
        if self.on_esptool:
            self.on_esptool(argv)
        out = []

        def say(text):
            out.append(text)
            on_line(text)

        def opt(name):
            return argv[argv.index(name) + 1]

        dev = self.by_port(opt("--port"))
        if argv[1:3] != ["-m", "esptool"] or opt("--chip") != "esp32s3" or dev is None:
            say("A fatal error occurred: Could not open the port")
            return 2, "\n".join(out)
        rest = argv[argv.index("--baud") + 2:]
        op, args = rest[0], rest[1:]
        say("esptool v5.2.0")
        say("Connected to ESP32-S3 on %s:" % dev.port)
        say("%-20s%s" % ("Chip type:", dev.chip))
        say("%-20s%s" % ("MAC:", dev.mac.lower()))
        size = int(args[1], 0) if op == "read-flash" else None
        if self.fail_op == op or self.fail_op == (op, size):
            say("A fatal error occurred: simulated failure")
            return 2, "\n".join(out) + "\n"
        if op == "read-flash":
            start = int(args[0], 0)
            with open(args[2], "wb") as f:
                f.write(dev.flash[start:start + size])
        else:
            for i in range(0, len(args), 2):
                off = int(args[i], 0)
                with open(args[i + 1], "rb") as f:
                    data = f.read()
                end = (off + len(data) + 0xFFF) // 0x1000 * 0x1000
                dev.flash[off:end] = data + b"\xff" * (end - off - len(data))
                if off < 0xF000 and end > 0x9000:
                    dev.nvs = {}
                say("Writing at 0x%08x [==============================] 100.0%% %d/%d bytes..."
                    % (off, len(data), len(data)))
                say("Wrote %d bytes at 0x%08x" % (len(data), off))
                if not self.skip_hash_line:
                    say("Hash of data verified.")
            dev.hung = True  # USB may stop answering after a write
            dev.boot()
            if self.auto_replug:
                self.replug(dev.mac)
        say("Hard resetting via RTS pin...")
        return 0, "\n".join(out) + "\n"

    def make_images(self, variants):
        from images import (VARIANTS, fake_app, fake_bootloader, fake_partition_table,
                            write_image_dir)
        for v in variants:
            role, board, project = VARIANTS[v]
            write_image_dir(os.path.join(self.images_dir, v), v, {
                0x0: ("bootloader.bin", fake_bootloader()),
                0x8000: ("partition-table.bin", fake_partition_table()),
                0x10000: (project + ".bin", fake_app(project, FAKE_VERSION, BOARD_NAMES[board])),
            }, FAKE_VERSION, git="fake", built_at="fake")

    def run_package(self, variants, on_line):
        for v in variants:
            on_line("(fake) %s を作りました" % v)
        self.make_images(variants)
        return 0
