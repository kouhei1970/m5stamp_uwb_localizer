#!/usr/bin/env python3
"""USB fleet manager: entry point and HTTP server (127.0.0.1 only).
機器管理ダッシュボードの入口と HTTP サーバ。

  python3 tools/manager/manager.py [--port 8765] [--fake] [--no-open]
"""
import argparse
import fcntl
import json
import os
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import device  # noqa: E402
import jobs    # noqa: E402
import registry  # noqa: E402

MAX_BODY = 64 * 1024
# Device pictures: variant -> file. Only these fixed paths are served.
# 機器の絵: 種類 -> ファイル名。この固定の 3 つだけを返す。
PICTURE_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "assets", "devices")
PICTURES = {"/devices/%s.png" % v: name for v, name in (
    ("anchor-stamps3mini", "anchor.png"),
    ("tag-stamps3mini", "tag-stamps3mini.png"),
    ("tag-stampfly", "tag-stampfly.png"))}
POSTS = {
    "/api/device/probe": "probe", "/api/device/register": "register",
    "/api/device/update": "update", "/api/device/remove": "remove",
    "/api/job/setup": "setup", "/api/job/verify": "verify",
    "/api/job/sync_table": "sync_table", "/api/job/restore": "restore",
    "/api/job/build": "build", "/api/job/cancel": "cancel",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "uwb-manager"
    timeout = 30

    def log_message(self, fmt, *args):
        pass  # keep requests out of the terminal / 記録しない

    def _send(self, status, body, ctype="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _host_ok(self):
        port = self.server.server_address[1]
        hosts = self.headers.get_all("Host") or []
        return len(hosts) == 1 and hosts[0] in ("127.0.0.1:%d" % port, "localhost:%d" % port,
                                                "127.0.0.1", "localhost")

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "この宛先では使えません"})
        path = self.path.split("?", 1)[0]
        try:
            if path in ("/", "/index.html"):
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if path in PICTURES:
                try:
                    with open(os.path.join(self.server.pictures, PICTURES[path]), "rb") as f:
                        return self._send(200, f.read(), "image/png")
                except OSError:
                    return self._send(404, {"error": "ありません"})
            if path == "/api/state":
                return self._send(200, self.server.manager.state())
            if path == "/api/job":
                return self._send(200, self.server.manager.job_snapshot())
            self._send(404, {"error": "ありません"})
        except FileNotFoundError:
            self._send(404, {"error": "画面のファイル（index.html）がありません"})
        except Exception as e:
            self._send(500, {"error": "内部エラー（%s）" % type(e).__name__})

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {"error": "この宛先では使えません"})
        # Browsers always send Origin on POST. A missing one is accepted only
        # as a non-browser client; any other origin is refused.
        # 自分以外の Origin は拒否（ブラウザは POST に必ず Origin を付ける）
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + self.headers.get("Host", ""):
            return self._send(403, {"error": "ほかのページからの操作は受け付けません"})
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return self._send(403, {"error": "Content-Type は application/json にしてください"})
        name = POSTS.get(self.path.split("?", 1)[0])
        if not name:
            return self._send(404, {"error": "ありません"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= MAX_BODY:
                return self._send(413, {"error": "要求が大きすぎます"})
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self._send(400, {"error": "要求の形式が不正です"})
        try:
            self._send(200, getattr(self.server.manager, name)(body))
        except jobs.ApiError as e:
            self._send(e.status, {"error": str(e)})
        except (registry.RegistryError, jobs.JobError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:  # never echo request contents / 内容は返さない
            self._send(500, {"error": "内部エラー（%s）" % type(e).__name__})


def make_server(manager, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.manager = manager
    server.pictures = PICTURE_DIR
    return server


def make_manager(fake):
    """--fake always uses a fresh temp dir and never touches real data.
    偽物は毎回一時フォルダを使い、実データには触れない。"""
    if fake:
        home = tempfile.mkdtemp(prefix="uwb-manager-fake-")
        images_dir = os.path.join(home, "images")
        backend = device.FakeBackend(images_dir)
    else:
        home = os.path.expanduser(os.environ.get("UWB_MANAGER_HOME") or "~/.m5stamp_uwb")
        images_dir = os.path.join(HERE, "images")
        backend = device.RealBackend()
    return jobs.Manager(home, backend, images_dir)


def main(argv=None):
    ap = argparse.ArgumentParser(description="UWB 機器管理ダッシュボード")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--fake", action="store_true", help="実機を使わずに試す")
    ap.add_argument("--no-open", action="store_true", help="ブラウザを開かない")
    args = ap.parse_args(argv)
    try:
        manager = make_manager(args.fake)
    except device.DeviceError as e:
        sys.exit(str(e))
    # One server per ledger / 同じ台帳を使うサーバは 1 つ
    lock = open(os.path.join(manager.home, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("すでに別の機器管理サーバが動いています")
    server = make_server(manager, args.port)
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("%s を開いてください%s（終了は Ctrl-C）" % (url, "（偽物の機器）" if args.fake else ""),
          flush=True)
    if not args.no_open:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        job = manager.job_snapshot()
        if job and job["state"] == "running":
            print("処理の終了を待っています…", flush=True)
            manager.wait(900)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
