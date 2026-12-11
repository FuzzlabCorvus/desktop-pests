"""Write and sign the update file for a direct-download build (the release workflow runs this).

    python tools/updates/sign_update.py ZIP VERSION BUILD URL OUT_DIR [NOTES]

Reads the private key (base64 PKCS#8, as make_update_key.py prints it) from the UPDATE_SIGNING_KEY environment
variable. Writes OUT_DIR/latest.json (version, build, url, size, sha256, notes) and OUT_DIR/latest.json.sig (an
ECDSA P-256 / SHA-256 signature of exactly those bytes, DER, base64) - what Updater.cs checks."""
import base64
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


def main():
    zip_path, version, build, url, out = sys.argv[1:6]
    notes = sys.argv[6] if len(sys.argv) > 6 else ""
    raw = os.environ.get("UPDATE_SIGNING_KEY", "")
    if not raw:
        sys.exit("UPDATE_SIGNING_KEY isn't set")
    key = serialization.load_der_private_key(base64.b64decode(raw), password=None)
    h = hashlib.sha256()
    with open(zip_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    manifest = {"version": version, "build": int(build), "url": url, "size": os.path.getsize(zip_path),
                "sha256": h.hexdigest(), "notes": notes}
    data = json.dumps(manifest, indent=1).encode()
    sig = key.sign(data, ec.ECDSA(hashes.SHA256()))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "latest.json"), "wb") as f:
        f.write(data)
    with open(os.path.join(out, "latest.json.sig"), "w") as f:
        f.write(base64.b64encode(sig).decode())
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
