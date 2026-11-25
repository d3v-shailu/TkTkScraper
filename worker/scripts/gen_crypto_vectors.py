"""Regenerate ../test-vectors/crypto-v1.json (only needed if the token format ever changes)."""

import json
from pathlib import Path

from reelflow_worker.crypto import Cipher, connection_aad, parse_key

KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="  # bytes 0..31
PREV = "Hx4dHBsaGRgXFhUUExIREA8ODQwLCgkIBwYFBAMCAQA="  # bytes 31..0
NONCE = bytes(range(100, 112))

cases = [
    ("ascii api key", "11111111-2222-4333-8444-555555555555", "sk-or-v1-example-not-a-real-key"),
    (
        "unicode json",
        "AAAAAAAA-0000-4000-8000-BBBBBBBBBBBB",
        '{"refresh_token":"1//x","note":"नमस्ते ✓"}',
    ),
]
cipher = Cipher(parse_key(KEY), [parse_key(PREV)])
old = Cipher(parse_key(PREV))
vectors = []
for name, conn_id, plaintext in cases:
    aad = connection_aad(conn_id)
    vectors.append(
        {
            "name": name,
            "connection_id": conn_id,
            "plaintext": plaintext,
            "nonce": NONCE.hex(),
            "token": cipher._encrypt_with_nonce(plaintext, aad, NONCE),
            "token_old_key": old._encrypt_with_nonce(plaintext, aad, NONCE),
        }
    )
out = Path(__file__).resolve().parents[2] / "test-vectors" / "crypto-v1.json"
out.write_text(
    json.dumps({"key": KEY, "previous_key": PREV, "vectors": vectors}, indent=2, ensure_ascii=False)
    + "\n",
    encoding="utf-8",
)
print("wrote", out)
