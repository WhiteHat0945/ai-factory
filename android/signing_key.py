"""Makes the key that releases are signed with, always the same one from the same password.

Android only installs a new version over an old one when both are signed with the same key. The
password is a secret of the GitHub repository (SIGNING_PASSWORD), so the key is stored nowhere.

SIGNING_PASSWORD=... python3 android/signing_key.py key.pk8 certificate.pem
"""

import datetime
import hashlib
import os
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

SHORTEST = 24
ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551  # of the curve P-256


def make(password):
    """(key, certificate). Slow on purpose, because the certificate is public and shouldn't help
    anyone who tries out passwords."""
    raw = hashlib.scrypt(password.encode(), salt=b"ai-factory-release-key-v1", n=2 ** 18, r=8, p=1,
                         maxmem=2 ** 29, dklen=48)
    key = ec.derive_private_key(int.from_bytes(raw, "big") % (ORDER - 1) + 1, ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Agentic AI 102")])
    start = datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(1).not_valid_before(start).not_valid_after(start.replace(year=2066))
        .sign(key, hashes.SHA256(), ecdsa_deterministic=True))
    return key, certificate


def main(key_file, certificate_file):
    password = os.environ.get("SIGNING_PASSWORD", "").strip()
    if len(password) < SHORTEST or len(set(password)) < 10:
        raise SystemExit(f"SIGNING_PASSWORD is missing or too simple. It needs {SHORTEST} random letters and numbers or more.")
    key, certificate = make(password)
    with os.fdopen(os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(key.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with open(certificate_file, "wb") as file:
        file.write(certificate.public_bytes(serialization.Encoding.PEM))
    print("Certificate SHA-256:", certificate.fingerprint(hashes.SHA256()).hex())


if __name__ == "__main__":
    main(*sys.argv[1:])
