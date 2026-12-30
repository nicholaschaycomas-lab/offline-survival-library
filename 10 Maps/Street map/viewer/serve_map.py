"""Shows the offline street map in the web browser. Needs no internet.

Serves the 10 Maps folder to this computer only (127.0.0.1), with the byte-range
requests the map file needs, then opens the map. Close the window to stop it.
"""
import http.server, os, socket, sys, threading, webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the Maps folder


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or not os.path.isfile(path):
            return super().do_GET()
        size = os.path.getsize(path)
        try:
            start, end = rng.replace("bytes=", "").split("-")
            if start == "":
                start, end = size - int(end), size - 1
            else:
                start, end = int(start), int(end) if end else size - 1
            end = min(end, size - 1)
            if start > end or start < 0:
                raise ValueError
        except ValueError:
            self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left:
                block = f.read(min(1 << 20, left))
                if not block:
                    break
                self.wfile.write(block); left -= len(block)


Handler.extensions_map.update({".mjs": "text/javascript", ".js": "text/javascript", ".pbf": "application/x-protobuf",
                               ".pmtiles": "application/octet-stream", ".json": "application/json"})


def free_port():
    for port in range(8765, 8800):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("No free port found.")


if __name__ == "__main__":
    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/Street%20map/viewer/index.html"
    print("The map is open in your web browser. No internet is needed.")
    print(f"If it did not open, type this in the browser: {url}")
    print("Close this window when you are done with the map.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    server.serve_forever()
