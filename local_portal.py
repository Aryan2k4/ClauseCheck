"""Optional development entry point for Chromium on a single-user computer.

The browser connects over loopback. The application still accepts only HTTPS.
This utility is deliberately excluded from the deployed container.
"""

import argparse
import hashlib
import http.client
import os
import socket
import ssl
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HOME = Path(__file__).resolve().parent
LOOPBACK = "127.0.0.1"
MAX_BODY = 3_065_536
CONTAINER = os.getenv("CC_LOCAL_VIEWER") == "compose"


def local_config() -> tuple[str, str]:
    """Only an exact loopback HTTPS URL and a local Docker or SQLite certificate."""
    entries = {}
    if (HOME / ".env").is_file():
        for line in (HOME / ".env").read_text(encoding="utf8").splitlines():
            key, _, value = line.partition("=")
            if key == "CC_ORIGIN":
                entries[key] = value.strip()
    origin = os.getenv("CC_ORIGIN", entries.get("CC_ORIGIN", "https://localhost:8771"))
    checked_origin(origin)
    if CONTAINER:
        cert = Path("/trust/local.crt").read_text()
    else:
        cert = (Path(os.getenv("CC_DATA", str(HOME / "runtime"))) / "local.crt").read_text()
    return origin, cert


def checked_origin(origin: str) -> None:
    target = urlsplit(origin)
    if (
        target.hostname not in {"localhost", LOOPBACK}
        or not target.port
        or origin != f"https://{target.hostname}:{target.port}"
    ):
        raise ValueError("This helper is restricted to local HTTPS development servers.")


class LocalPortal(ThreadingHTTPServer):
    allow_reuse_address = False
    request_queue_size = 32

    def __init__(self, port: int, origin: str, pem: str):
        checked_origin(origin)
        self.upstream = origin
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.ctx.load_verify_locations(cadata=pem)
        self.pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).digest()
        super().__init__((("0.0.0.0" if CONTAINER else LOOPBACK), port), Forward)
        self.expected_host = f"{LOOPBACK}:{self.server_port}"

    def connect(self) -> http.client.HTTPSConnection:
        target = urlsplit(self.upstream)
        conn = http.client.HTTPSConnection(
            target.hostname or "", target.port, timeout=65, context=self.ctx
        )
        if CONTAINER:
            # The Compose peer is "app", while its server certificate is for localhost.
            raw = socket.create_connection(("app", 8000), timeout=65)
            conn.sock = self.ctx.wrap_socket(raw, server_hostname=target.hostname)
        else:
            conn.connect()
        if not conn.sock or hashlib.sha256(conn.sock.getpeercert(True)).digest() != self.pin:
            conn.close()
            raise ssl.SSLError("Certificate differs from the local application.")
        return conn

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Forward(BaseHTTPRequestHandler):
    server: LocalPortal
    timeout = 20

    def log_message(self, *args: object) -> None:
        pass

    def send_problem(self, status: int, message: str) -> None:
        import json

        data = json.dumps({"detail": message, "status": status}).encode("ascii")
        self.send_response_only(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def forward(self) -> None:
        h = self.headers
        same = "http://" + self.server.expected_host
        if (
            h.get_all("Host") != [self.server.expected_host]
            or h.get("Sec-Fetch-Site", "none") not in ("same-origin", "none")
            or h.get_all("Origin", []) not in ([], [same])
            or (self.command == "POST" and h.get("Origin") != same)
        ):
            return self.send_problem(403, "Use the local ClauseCheck address.")
        if (
            not self.path.startswith("/")
            or self.path.startswith("//")
            or "\\" in self.path
            or not (self.path in {"/", "/openapi.json"} or self.path.startswith(("/api/", "/assets/")))
        ):
            return self.send_problem(404, "Unknown local path.")
        sizes = h.get_all("Content-Length", [])
        size = h.get("Content-Length", "0")
        if (
            h.get_all("Transfer-Encoding")
            or len(sizes) > 1
            or not (size.isascii() and size.isdigit() and len(size) < 9)
            or int(size) > MAX_BODY
            or (self.command == "GET" and sizes)
            or (self.command == "POST" and not sizes)
        ):
            return self.send_problem(413, "Invalid request size.")
        outgoing = {name: h[name] for name in ("X-CSRF-Token", "Content-Type", "Accept") if name in h}
        if "Cookie" in h:
            outgoing["Cookie"] = "; ".join(
                piece.strip()
                for piece in h["Cookie"].split(";")
                if piece.strip().startswith(("__Host-cc-session=", "__Host-cc-csrf="))
            )
        if "Origin" in h:
            outgoing["Origin"] = self.server.upstream
        data = self.rfile.read(int(size)) if sizes else None
        if data is not None and len(data) != int(size):
            return self.send_problem(400, "Incomplete request.")
        try:
            conn = self.server.connect()
            try:
                conn.request(self.command, self.path, body=data, headers=outgoing)
                result = conn.getresponse()
                content = result.read()
            finally:
                conn.close()
        except (OSError, http.client.HTTPException):
            return self.send_problem(502, "Local HTTPS service unavailable. Restart ClauseCheck.")
        self.send_response_only(result.status)
        for name, value in result.getheaders():
            if name.lower() not in {
                "connection",
                "transfer-encoding",
                "content-length",
                "server",
                "strict-transport-security",
            }:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    do_GET = forward
    do_POST = forward


def main() -> None:
    flags = argparse.ArgumentParser()
    flags.add_argument("--open", action="store_true")
    args = flags.parse_args()
    port = int(os.getenv("CC_PREVIEW_PORT", "8772"))
    origin, pem = local_config()
    with LocalPortal(port, origin, pem) as server:
        conn = server.connect()
        try:
            conn.request("GET", "/api/health")
            if conn.getresponse().status != 200:
                raise RuntimeError("Wait for the application to become ready.")
        finally:
            conn.close()
        url = "http://" + server.expected_host + "/"
        print(f"Local ClauseCheck at {url}  |  Ctrl+C stops this viewer.", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
