"""Separate local viewer and hosted TLS contracts. No OS trust changes."""

import ssl

import pytest

from clausecheck.config import Settings
from local_portal import checked_origin
from run_local import certificate, verify_tls


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:8771",
        "https://outside.example:8771",
        "https://localhost:8771/a",
        "https://user@localhost:8771",
    ],
)
def test_viewer_rejects_nonlocal_or_malformed_origins(origin):
    with pytest.raises(ValueError):
        checked_origin(origin)


def test_hosted_rejects_demo_and_missing_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DATA", str(tmp_path))
    monkeypatch.setenv("CC_HOSTED", "1")
    monkeypatch.delenv("CC_TLS_KEY", raising=False)
    monkeypatch.delenv("CC_TLS_CERT", raising=False)
    for origin in ("https://localhost:8771", "https://portal.example.org"):
        monkeypatch.setenv("CC_ORIGIN", origin)
        with pytest.raises(RuntimeError):
            certificate(Settings.read())
    assert not list(tmp_path.iterdir())


def test_tls_preflight_checks_identity_and_issuer(monkeypatch, tmp_path):
    for key in ("CC_HOSTED", "CC_TLS_KEY", "CC_TLS_CERT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CC_ORIGIN", "https://localhost:8771")
    monkeypatch.setenv("CC_DATA", str(tmp_path))
    key, chain = certificate(Settings.read())
    with pytest.raises(ssl.SSLCertVerificationError):
        verify_tls("localhost", chain, key)
    # A temporary test trust file only for this Python process.
    monkeypatch.setenv("SSL_CERT_FILE", chain)
    verify_tls("localhost", chain, key)
    with pytest.raises(ssl.SSLCertVerificationError):
        verify_tls("other.example.org", chain, key)
    monkeypatch.setenv("CC_DATA", str(tmp_path / "other"))
    another_key, _ = certificate(Settings.read())
    with pytest.raises(ssl.SSLError):
        verify_tls("localhost", chain, another_key)
