"""Single-purpose local encoder. The only transport is an inherited anonymous socket."""

import json
import math
import os
import signal
import socket
import struct
import sys
import time
from pathlib import Path
from uuid import UUID

from infrastructure.bge import LocalBGE, VERSION, digest
from infrastructure.embedding_format import MAX_BYTES, serialize

MAX_REQUEST = 512 * 1024


def remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if not math.isfinite(left) or left <= 0:
        raise TimeoutError("Compute window expired")
    return left


def send(channel, payload: bytes, deadline: float, limit: int):
    if not 0 < len(payload) <= limit:
        raise ValueError("Payload outside the supported profile")
    channel.settimeout(remaining(deadline))
    channel.sendall(struct.pack("!I", len(payload)) + payload)


def receive(channel, deadline: float, limit: int) -> bytes:
    def exactly(n):
        result = bytearray()
        while len(result) < n:
            channel.settimeout(remaining(deadline))
            data = channel.recv(min(n - len(result), 65536))
            if not data:
                raise EOFError("Local compute process disconnected")
            result.extend(data)
        return bytes(result)
    size, = struct.unpack("!I", exactly(4))
    if not 0 < size <= limit:
        raise ValueError("Unexpected frame length")
    return exactly(size)


def request(data, version):
    packet = json.loads(data)
    if (not isinstance(packet, dict) or set(packet) != {"ticket", "version", "texts", "until"}
            or packet["version"] != version or not isinstance(packet["ticket"], str)
            or str(UUID(packet["ticket"])) != packet["ticket"]
            or type(packet["until"]) not in (int, float) or not math.isfinite(packet["until"])
            or not isinstance(packet["texts"], list) or not 1 <= len(packet["texts"]) <= 16
            or not all(isinstance(t, str) and t.strip() for t in packet["texts"])):
        raise ValueError("Invalid embedding packet")
    return packet


def serve(channel, factory, version: str, idle: int, end: float):
    """Linux worker. An idle or disconnected parent leaves no persistent listener."""
    model = None
    while True:
        signal.setitimer(signal.ITIMER_REAL, remaining(end))
        try:
            raw = receive(channel, min(end, time.monotonic() + idle), MAX_REQUEST)
        except (EOFError, TimeoutError):
            return
        packet = request(raw, version)
        deadline = min(end, packet["until"])
        signal.setitimer(signal.ITIMER_REAL, remaining(deadline))
        if model is None:
            model = factory()
        if model.version != version:
            raise ValueError("Unexpected model profile")
        remaining(deadline)
        vectors = model.encode(packet["texts"])
        event = model.executions.pop()
        payload = serialize(packet["ticket"], vectors, version, event)
        send(channel, payload, deadline, MAX_BYTES)
        del packet, raw, event, payload, vectors


def main():
    root, device, idle, end = sys.argv[1:]
    if device not in ("cpu", "cuda") or not 1 <= int(idle) <= 3600:
        raise ValueError("Invalid local worker configuration")
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    with socket.socket(fileno=os.dup(0)) as channel:
        if channel.family != socket.AF_UNIX:
            raise ValueError("Only a local socket pair is supported")
        serve(channel, lambda: LocalBGE(Path(root), device, encoder_only=True), digest([VERSION, device]),
              int(idle), float(end))


if __name__ == "__main__":
    main()
