"""Start a single HTTPS origin for the campus portal."""

import datetime
import ipaddress
import os
from pathlib import Path
from urllib.parse import urlparse

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from dotenv import load_dotenv

from clausecheck.config import Settings


def certificate(s: Settings) -> tuple[str, str]:
    if os.getenv("CC_TLS_CERT") and os.getenv("CC_TLS_KEY"):
        return os.environ["CC_TLS_CERT"], os.environ["CC_TLS_KEY"]
    if urlparse(s.origin).hostname not in {"localhost", "127.0.0.1"}:
        raise RuntimeError("Provide CC_TLS_CERT and CC_TLS_KEY for a hosted origin.")
    key = s.data / "local.key"
    cert = s.data / "local.crt"
    if not cert.exists() or not key.exists():
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
        start = datetime.datetime.now(datetime.timezone.utc)
        crt = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(private.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(start - datetime.timedelta(minutes=5))
            .not_valid_after(start + datetime.timedelta(days=90))
            .add_extension(
                x509.SubjectAlternativeName(
                    [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
                ),
                critical=False,
            )
            .sign(private, hashes.SHA256())
        )
        key.write_bytes(
            private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        key.chmod(0o600)
        cert.write_bytes(crt.public_bytes(serialization.Encoding.PEM))
    return str(key), str(cert)


if __name__ == "__main__":
    load_dotenv(Path(__file__).with_name(".env"))
    settings = Settings.read()
    key, cert = certificate(settings)
    uvicorn.run(
        "clausecheck.api:app",
        host=os.getenv("CC_HOST", "127.0.0.1"),
        port=int(os.getenv("CC_PORT", "8771")),
        ssl_keyfile=key,
        ssl_certfile=cert,
        proxy_headers=False,
        access_log=False,
        server_header=False,
    )
