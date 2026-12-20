# SPDX-License-Identifier: GPL-3.0-only AND MIT
# Xiaomi Room Audio: Python implementation and modifications, 2026-11-18.
# RTSP transport behavior follows pyatv (Pierre Ståhl, MIT) and protocol references.
# New project work is GPL-3.0-only; see ../NOTICE and ../docs/PROVENANCE.md.
"""Blocking RTSP/HTTP connection over one TCP socket, with optional HAP crypto
processors on the wire (transparent encrypt/decrypt of the byte stream).
"""

import re
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

_STATUS_RE = re.compile(r"^(RTSP|HTTP)/([0-9.]+) (\d+) (.*)")


@dataclass
class Response:
    protocol: str
    code: int
    message: str
    headers: dict
    body: bytes
    raw: bytes


class RtspConn:
    def __init__(self, host: str, port: int, timeout: float = 10.0,
                 log: Optional[list] = None) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock: Optional[socket.socket] = None
        self.send_processor: Callable[[bytes], bytes] = lambda d: d
        self.recv_processor: Callable[[bytes], bytes] = lambda d: d
        self.cseq = 0
        self.dacp_id = uuid.uuid4().hex[:16].upper()
        self.active_remote = int.from_bytes(uuid.uuid4().bytes[:4], "big")
        self._buf = b""
        self._request_lock = threading.Lock()
        self.log = log if log is not None else []

    def connect(self) -> None:
        self.sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock.settimeout(self.timeout)

    def close(self) -> None:
        sock = self.sock
        self.sock = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()

    @property
    def local_ip(self) -> str:
        return self.sock.getsockname()[0] if self.sock else "0.0.0.0"

    def _log(self, direction: str, text: str) -> None:
        self.log.append(f"[{direction}] {text}")

    @staticmethod
    def _remaining(deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("RTSP request deadline exceeded")
        return remaining

    def _read_response(self, sock: socket.socket, deadline: float) -> Response:
        while True:
            remaining = self._remaining(deadline)
            # Try to parse a complete message from the (decrypted) buffer.
            if b"\r\n\r\n" in self._buf:
                head, _, rest = self._buf.partition(b"\r\n\r\n")
                head_str = head.decode("utf-8", "ignore")
                lines = head_str.split("\r\n")
                m = _STATUS_RE.match(lines[0])
                if not m:
                    raise ValueError(f"bad status line: {lines[0]!r}")
                protocol, _ver, code, message = m.group(1), m.group(2), int(m.group(3)), m.group(4)
                headers: dict[str, str] = {}
                for line in lines[1:]:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        headers[k.lower()] = v.strip()
                clen = int(headers.get("content-length", "0"))
                if len(rest) >= clen:
                    body = rest[:clen]
                    self._buf = rest[clen:]
                    resp = Response(protocol, code, message, headers, body, head + b"\r\n\r\n" + body)
                    self._log("RX", f"{protocol} {code} {message} len={len(body)}")
                    return resp
            sock.settimeout(remaining)
            chunk = sock.recv(65536)
            if not chunk:
                raise ConnectionError("socket closed")
            self._buf += self.recv_processor(chunk)

    def request(self, method: str, uri: str,
                protocol: str = "RTSP/1.0",
                headers: Optional[dict] = None,
                body: bytes = b"",
                content_type: Optional[str] = None,
                user_agent: str = "AirPlay/550.10",
                allow_error: bool = False, *,
                timeout: Optional[float] = None,
                require_cseq: bool = False,
                cancel_event: Optional[threading.Event] = None) -> Response:
        """Serialize requests, including their replies, on the control connection."""
        timeout = self.timeout if timeout is None else timeout
        deadline = time.monotonic() + timeout
        if not self._request_lock.acquire(timeout=timeout):
            raise TimeoutError("RTSP connection is busy")
        try:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("RTSP request cancelled")
            sock = self.sock
            if sock is None:
                raise ConnectionError("RTSP connection is closed")
            previous_timeout = sock.gettimeout()
            try:
                return self._exchange(sock, deadline, method, uri, protocol, headers, body,
                                      content_type, user_agent, allow_error, require_cseq)
            finally:
                if self.sock is sock:
                    try:
                        sock.settimeout(previous_timeout)
                    except OSError:
                        pass
        finally:
            self._request_lock.release()

    def _exchange(self, sock, deadline, method, uri, protocol, headers, body,
                  content_type, user_agent, allow_error, require_cseq) -> Response:
        self.cseq += 1
        hdrs: dict[str, str] = {
            "CSeq": str(self.cseq),
            "DACP-ID": self.dacp_id,
            "Active-Remote": str(self.active_remote),
            "Client-Instance": self.dacp_id,
        }
        if headers:
            hdrs.update(headers)
        lines = [f"{method} {uri} {protocol}", f"User-Agent: {user_agent}"]
        for k, v in hdrs.items():
            lines.append(f"{k}: {v}")
        if content_type:
            lines.append(f"Content-Type: {content_type}")
        if body:
            lines.append(f"Content-Length: {len(body)}")
        msg = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body
        self._log("TX", f"{method} {uri} {protocol} body={len(body)}B")
        sock.settimeout(self._remaining(deadline))
        sock.sendall(self.send_processor(msg))
        resp = self._read_response(sock, deadline)
        if require_cseq:
            expected = hdrs["CSeq"]
            while resp.headers.get("cseq") != expected:
                cseq = resp.headers.get("cseq", "")
                if not cseq.isascii() or not cseq.isdecimal() or int(cseq) >= int(expected):
                    raise RuntimeError(f"{method} response CSeq does not match the request")
                # A feedback reply can arrive after the earlier request timed out.
                resp = self._read_response(sock, deadline)
        if not allow_error and not (200 <= resp.code < 300):
            raise RuntimeError(
                f"{method} {uri} -> {resp.code} {resp.message}: "
                f"{resp.body[:200]!r}"
            )
        return resp
