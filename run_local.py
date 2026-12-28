"""Start a single HTTPS origin for the campus portal."""

import datetime
import ipaddress
import os
import ssl
from pathlib import Path
from urllib.parse import urlparse

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from dotenv import load_dotenv

from clausecheck.config import Settings


def verify_tls(host: str, chain: str, key: str) -> None:
    """Check the key, trust chain, dates and hostname before opening a listener."""
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(chain, key)
    c_in, s_in = ssl.MemoryBIO(), ssl.MemoryBIO()
    client = ssl.create_default_context().wrap_bio(c_in, s_in, server_hostname=host)
    peer = server.wrap_bio(s_in, c_in, server_side=True)
    for _ in range(12):
        complete = True
        for end in (client, peer):
            try:
                end.do_handshake()
            except ssl.SSLWantReadError:
                complete = False
        if complete:
            return
    raise RuntimeError("Incomplete certificate handshake")


def certificate(s: Settings) -> tuple[str, str]:
    host = urlparse(s.origin).hostname
    chain, private_key = os.getenv("CC_TLS_CERT"), os.getenv("CC_TLS_KEY")
    local = host in {"localhost", "127.0.0.1"}
    if os.getenv("CC_HOSTED") == "1" and (local or not host or s.origin != f"https://{host}"):
        raise RuntimeError("Hosted mode needs an HTTPS hostname on the standard port.")
    if chain and private_key and host:
        verify_tls(host, chain, private_key)
        return private_key, chain
    if not local or chain or private_key:
        raise RuntimeError("Provide a complete CC_TLS_CERT and CC_TLS_KEY pair.")
    key = s.data / "local.key"
    cert = s.data / "local.crt"
    now = datetime.datetime.now(datetime.timezone.utc)
    renew = not cert.exists() or not key.exists()
    if not renew:
        saved = x509.load_pem_x509_certificate(cert.read_bytes())
        renew = saved.not_valid_after_utc <= now + datetime.timedelta(days=7)
    if renew:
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
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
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
