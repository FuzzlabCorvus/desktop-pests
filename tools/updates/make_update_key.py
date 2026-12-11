"""Make FUZZLAB's update-signing key pair (run this once, on your own PC).

    pip install cryptography
    python tools/updates/make_update_key.py

Prints two things:
  - the PUBLIC key: paste it into godot/src/Shell/Updater.cs as PublicKey (it's meant to be public);
  - the PRIVATE key: add it as the repository secret UPDATE_SIGNING_KEY (GitHub > Settings > Secrets and
    variables > Actions), then delete it from your screen/clipboard. Anyone with it could sign an update, so it
    never goes in the repo, in chat, or anywhere else.
Nothing is written to disk."""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

key = ec.generate_private_key(ec.SECP256R1())
pub = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
priv = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
print("PUBLIC key (Updater.PublicKey):\n" + base64.b64encode(pub).decode() + "\n")
print("PRIVATE key (secret UPDATE_SIGNING_KEY - keep it secret):\n" + base64.b64encode(priv).decode())
