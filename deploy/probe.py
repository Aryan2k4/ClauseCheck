"""Verify the local endpoint with the public certificate's server name."""

import os
import socket
import ssl
from urllib.parse import urlparse

host = urlparse(os.environ["CC_ORIGIN"]).hostname
if not host:
    raise ValueError("Missing hostname")
with socket.create_connection(("127.0.0.1", 8000), timeout=5) as sock:
    with ssl.create_default_context().wrap_socket(sock, server_hostname=host) as secure:
        secure.sendall(
            f"GET /api/health HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode("ascii")
        )
        if not secure.recv(128).startswith(b"HTTP/1.1 200 "):
            raise RuntimeError("Service unavailable")
