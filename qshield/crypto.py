"""Data-plane crypto: HKDF key derivation and AES-256-GCM message envelopes.

Wire format (secure):  [2B header_len][header JSON][12B nonce][ciphertext||tag]
The header (device, domain, seq, key_id, mode) is bound as AAD, so any change
to it, to the ciphertext or to the nonce makes decryption fail.

Wire format (plain control, for attack demos only):  [2B header_len][header JSON][body JSON]
"""

from __future__ import annotations

import json
import os
import struct

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

NONCE_BYTES = 12
TAG_BYTES = 16


class DecryptError(Exception):
    pass


def hkdf(secret: bytes, info: bytes, length: int = 32, salt: bytes | None = None) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)


def _pack(header: dict) -> tuple[bytes, bytes]:
    if not isinstance(header, dict):
        raise ValueError("header must be a JSON object")
    hb = json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if not hb or len(hb) > 4096:
        raise ValueError("header length must be between 1 and 4096 bytes")
    return struct.pack(">H", len(hb)), hb


def seal(key: bytes, header: dict, plaintext: bytes) -> bytes:
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key")
    if not isinstance(plaintext, bytes):
        raise TypeError("plaintext must be bytes")
    length, hb = _pack(header)
    nonce = os.urandom(NONCE_BYTES)
    ct = AESGCM(key).encrypt(nonce, plaintext, hb)
    return length + hb + nonce + ct


def plain_pack(header: dict, plaintext: bytes) -> bytes:
    if not isinstance(plaintext, bytes):
        raise TypeError("plaintext must be bytes")
    length, hb = _pack(header)
    return length + hb + plaintext


def split_header(wire: bytes) -> tuple[dict, bytes, bytes]:
    """Return (header, header_bytes, rest), rejecting malformed envelopes."""
    try:
        if not isinstance(wire, (bytes, bytearray)) or len(wire) < 3:
            raise ValueError("frame is too short")
        (hl,) = struct.unpack(">H", wire[:2])
        if hl < 2 or hl > 4096 or len(wire) < 2 + hl:
            raise ValueError("invalid header length")
        hb = bytes(wire[2:2 + hl])
        header = json.loads(hb.decode("utf-8"))
        if not isinstance(header, dict):
            raise ValueError("header must be a JSON object")
        return header, hb, bytes(wire[2 + hl:])
    except Exception as exc:
        raise DecryptError(f"malformed frame: {exc}") from exc


def open_sealed(key: bytes, hb: bytes, rest: bytes) -> bytes:
    if not isinstance(key, bytes) or len(key) != 32:
        raise DecryptError("AES-256-GCM requires a 32-byte key")
    if len(rest) < NONCE_BYTES + TAG_BYTES:
        raise DecryptError("encrypted frame is too short")
    nonce, ct = rest[:NONCE_BYTES], rest[NONCE_BYTES:]
    try:
        return AESGCM(key).decrypt(nonce, ct, hb)
    except InvalidTag as exc:
        raise DecryptError("authentication failed") from exc
    except Exception as exc:
        raise DecryptError(f"decrypt error: {exc}") from exc
