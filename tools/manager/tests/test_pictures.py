"""Device pictures: three fixed paths only.
機器の絵は固定の 3 つだけを返す。"""
import http.client
import os
import threading
import unittest

from helpers import Case, images

import manager

PNG = b"\x89PNG\r\n\x1a\nfake"
FILES = {"anchor-stamps3mini": "anchor.png", "tag-stamps3mini": "tag-stamps3mini.png",
         "tag-stampfly": "tag-stampfly.png"}


class Pictures(Case):
    def setUp(self):
        super().setUp()
        self.server = manager.make_server(self.m, 0)
        self.server.pictures = os.path.join(self.home, "pictures")
        os.makedirs(self.server.pictures)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def get(self, path, host=None):
        con = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        try:
            con.request("GET", path, headers={"Host": host} if host else {})
            r = con.getresponse()
            return r.status, r.getheader("Content-Type"), r.read()
        finally:
            con.close()

    def put(self, name, data=PNG):
        with open(os.path.join(self.server.pictures, name), "wb") as f:
            f.write(data)

    def test_table_covers_every_variant(self):
        self.assertEqual(manager.PICTURES,
                         {"/devices/%s.png" % v: n for v, n in FILES.items()})
        self.assertEqual(sorted(FILES), sorted(images.VARIANTS))

    def test_serves_the_three_pictures(self):
        for variant, name in FILES.items():
            self.put(name, PNG + variant.encode())
            self.assertEqual(self.get("/devices/%s.png" % variant),
                             (200, "image/png", PNG + variant.encode()))

    def test_missing_is_404(self):
        for variant in FILES:
            self.assertEqual(self.get("/devices/%s.png" % variant)[0], 404)

    def test_other_names_and_tricks_are_404(self):
        for name in list(FILES.values()) + ["other.png"]:
            self.put(name)
        with open(os.path.join(self.home, "secret.png"), "wb") as f:
            f.write(b"secret")
        for path in ("/devices/anchor.png", "/devices/other.png", "/devices/", "/devices",
                     "/devices/../secret.png", "/devices/%2e%2e/secret.png",
                     "/devices/..%2fsecret.png", "/devices/%2e%2e%2fsecret.png",
                     "/devices//anchor-stamps3mini.png", "/devices/anchor-stamps3mini.PNG",
                     "/assets/devices/anchor.png"):
            status, _type, body = self.get(path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"secret", body)

    def test_host_is_checked(self):
        self.put("anchor.png")
        self.assertEqual(self.get("/devices/anchor-stamps3mini.png", host="evil.example")[0], 403)


if __name__ == "__main__":
    unittest.main()
