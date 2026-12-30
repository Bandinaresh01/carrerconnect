"""Optional ClamAV INSTREAM scan. Fail closed if the configured scanner is down."""

import socket
import struct

from .config import settings


def scan(content):
    if not settings.clamd_socket:
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(10)
            sock.connect(settings.clamd_socket)
            sock.sendall(b"zINSTREAM\0")
            for start in range(0, len(content), 65536):
                chunk = content[start : start + 65536]
                sock.sendall(struct.pack(">I", len(chunk)) + chunk)
            sock.sendall(bytes(4))
            result = sock.makefile("rb").read(512)
    except OSError:
        raise ValueError("File scanner unavailable. Try again later.") from None
    if result != b"stream: OK\0":
        raise ValueError("File rejected by scanner")
