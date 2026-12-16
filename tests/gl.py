"""Helpers to run the map in a test browser on the vector engine (MapLibre, D-151).

Headless Chromium has no graphics card, so it is started with a software renderer. The basemap host is answered here
with empty tiles, fonts and icons: the map loads and draws our own layers, and nothing leaves the machine."""

import functools
import http.server
import json
import os
import re
import struct
import threading
import zlib

GL_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
HOST = "tiles.openfreemap.org"


def _png() -> bytes:
    """A real 1 x 1 transparent PNG: the map decodes its icon sheet, so the bytes must be a valid picture."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    head = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(b"\x00" * 5))
        + chunk(b"IEND", b"")
    )


PNG = _png()
TILEJSON = {
    "tilejson": "2.2.0",
    "tiles": [f"https://{HOST}/planet/t/{{z}}/{{x}}/{{y}}.pbf"],
    "minzoom": 0,
    "maxzoom": 14,
}


def offline_basemap(target) -> None:
    """Answer every request to the basemap host on a page or a browser context."""

    def answer(route):
        url = route.request.url.split("?")[0]
        if url.endswith("/planet"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps(TILEJSON))
        elif url.endswith(".json"):
            route.fulfill(status=200, content_type="application/json", body="{}")
        elif url.endswith(".png"):
            route.fulfill(status=200, content_type="image/png", body=PNG)
        else:  # vector tiles and font ranges: an empty file is a valid one with nothing in it
            route.fulfill(status=200, content_type="application/x-protobuf", body=b"")

    target.route(f"**/{HOST}/**", answer)


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Static files with byte ranges: the place tiles (PMTiles) are read a few kilobytes at a time."""

    def log_message(self, *a, **k):
        pass

    def send_head(self):
        rng, path = self.headers.get("Range"), self.translate_path(self.path)
        m = re.match(r"bytes=(\d+)-(\d*)", rng or "")
        if not m or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        a = int(m.group(1))
        b = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
        f = open(path, "rb")  # noqa: SIM115 (the server closes it after copyfile)
        f.seek(a)
        self._left = b - a + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.send_header("Content-Length", str(self._left))
        self.end_headers()
        return f

    def copyfile(self, source, outputfile):
        left, self._left = getattr(self, "_left", None), None
        if left is None:
            return super().copyfile(source, outputfile)
        outputfile.write(source.read(left))


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = (
        128  # the map asks for many tile ranges at once; the default of 5 refuses some of them
    )


def serve(root):
    """Start a server for a folder; returns (base url, stop function)."""
    server = Server(("127.0.0.1", 0), functools.partial(RangeHandler, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop():
        server.shutdown()
        server.server_close()

    return f"http://127.0.0.1:{server.server_address[1]}", stop
