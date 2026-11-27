"""Attack scenarios against the data plane (replay, modification, sniffing) and
helpers for the quantum-plane attacks (intercept-resend, channel degradation),
which are parameters of QuantumChannel / run_bb84."""

from __future__ import annotations

import json

import numpy as np

from .devices import Device
from .gateway import Gateway
from .keymanager import KeyManager, QuantumChannel
from .transport import InProcessBroker


def _frame_body_is_readable(wire: bytes) -> bool:
    """Return True only when the post-header payload is a sensor JSON object.

    The protocol header is intentionally plaintext metadata. It must not be
    mistaken for disclosure of the encrypted sensor reading.
    """
    if not isinstance(wire, (bytes, bytearray)) or len(wire) < 3:
        return False
    header_len = int.from_bytes(wire[:2], "big")
    if header_len < 2 or header_len > 4096 or len(wire) < 2 + header_len:
        return False
    body = bytes(wire[2 + header_len:])
    try:
        obj = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(obj, dict) and len(obj) >= 2


def data_plane_attacks(domain: str, secure: bool, mode: str = "hybrid", n_msgs: int = 40,
                       n_attacks: int = 10, seed: int = 0) -> dict:
    """Send n_msgs, then replay n_attacks captured frames and inject n_attacks
    frames whose body was altered in transit. Return how many each attack got through."""
    if domain not in ("traffic", "energy", "emergency"):
        raise ValueError(f"unsupported domain: {domain}")
    for name, value in (("n_msgs", n_msgs), ("n_attacks", n_attacks)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    rng = np.random.default_rng(seed)
    broker = InProcessBroker()
    gw = Gateway(broker, KeyManager(rng=rng), mode=mode, secure=secure)
    dev = Device(f"{domain}-01", domain, gw, QuantumChannel(), rng=rng)

    for _ in range(n_msgs):
        dev.send_reading()
    captured = list(broker.sniffed)
    leaked = sum(_frame_body_is_readable(w) for _, w in captured)
    base_accepted = gw.counters["accepted"]

    replay_frames = captured[:max(0, min(n_attacks, len(captured)))]
    modify_frames = captured[-max(0, min(n_attacks, len(captured))):] if n_attacks > 0 else []

    # replay: re-inject old captured frames verbatim
    for topic, wire in replay_frames:
        broker.inject(topic, wire)
    replay_accepted = gw.counters["accepted"] - base_accepted

    # modification: flip one bit near the end of each captured frame. On a plaintext
    # frame prefer a bit inside a value (keeps the JSON valid, so the tampering is
    # silent); on an encrypted frame any bit in the ciphertext/tag will do.
    before = gw.counters["accepted"]
    for topic, wire in modify_frames:
        tampered = bytearray(wire)
        pos = len(tampered) - 2
        for i in range(len(tampered) - 2, len(tampered) - 12, -1):
            b = tampered[i]
            if chr(b).isalnum() and chr(b ^ 1).isalnum():
                pos = i
                break
        tampered[pos] ^= 0x01
        broker.inject(topic, bytes(tampered))
    modified_accepted = gw.counters["accepted"] - before

    return {
        "domain": domain, "protection": "AES-256-GCM" if secure else "none (control)",
        "frames_sniffed": len(captured), "readable_by_sniffer": leaked,
        "replays_attempted": len(replay_frames), "replays_accepted": replay_accepted,
        "modifications_attempted": len(modify_frames), "modifications_accepted": modified_accepted,
    }
