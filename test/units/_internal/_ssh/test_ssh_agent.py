from __future__ import annotations

import importlib
import warnings

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import dsa, ec, ed25519, rsa

from ansible._internal._ssh import _ssh_agent


def test_import_no_dsa_deprecation_warning() -> None:
    """Importing _ssh_agent must not emit a DSA CryptographyDeprecationWarning."""
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter('always')
        importlib.reload(_ssh_agent)

    dsa_warnings = [w for w in recorded if 'DSA' in str(w.message)]
    assert not dsa_warnings


@pytest.mark.parametrize(
    'generate_key',
    [
        lambda: rsa.generate_private_key(65537, 2048),
        lambda: ec.generate_private_key(ec.SECP256R1()),
        ed25519.Ed25519PrivateKey.generate,
    ],
    ids=['rsa', 'ecdsa', 'ed25519'],
)
def test_non_dsa_keys_roundtrip_without_warning(generate_key) -> None:
    """RSA, ECDSA, and Ed25519 keys must roundtrip without importing DSA or emitting DSA warnings."""
    private_key = generate_key()
    public_key = private_key.public_key()
    pem_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.OpenSSH,
        encryption_algorithm=serialization.NoEncryption(),
    )

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter('always')
        priv_msg = _ssh_agent.PrivateKeyMsg.from_private_key(private_key)
        assert priv_msg.to_blob()

        pub_msg = _ssh_agent.PublicKeyMsg.from_public_key(public_key)
        pub_blob = pub_msg.to_blob()
        pub_cls = _ssh_agent.PublicKeyMsg.get_dataclass(pub_msg.type)
        decoded_pub_msg = pub_cls.from_blob(pub_blob)
        assert decoded_pub_msg.public_key is not None

        loaded_priv, loaded_pub, fingerprint = _ssh_agent.key_data_into_crypto_objects(pem_bytes, None)
        assert loaded_priv is not None
        assert loaded_pub is not None
        assert fingerprint == pub_msg.fingerprint

    dsa_warnings = [w for w in recorded if 'DSA' in str(w.message)]
    assert not dsa_warnings


def test_dsa_key_roundtrip_supported() -> None:
    """DSA keys must remain supported when explicitly used."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        private_key = dsa.generate_private_key(1024)
        public_key = private_key.public_key()
        pem_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.OpenSSH,
            encryption_algorithm=serialization.NoEncryption(),
        )

        priv_msg = _ssh_agent.PrivateKeyMsg.from_private_key(private_key)
        assert isinstance(priv_msg, _ssh_agent.DSAPrivateKeyMsg)
        assert priv_msg.to_blob()

        pub_msg = _ssh_agent.PublicKeyMsg.from_public_key(public_key)
        assert isinstance(pub_msg, _ssh_agent.DSAPublicKeyMsg)
        decoded_pub_msg = _ssh_agent.PublicKeyMsg.get_dataclass(_ssh_agent.KeyAlgo.DSA).from_blob(pub_msg.to_blob())
        decoded_pub_key = decoded_pub_msg.public_key
        assert isinstance(decoded_pub_key, dsa.DSAPublicKey)
        assert decoded_pub_key.public_numbers() == public_key.public_numbers()

        loaded_priv, loaded_pub, fingerprint = _ssh_agent.key_data_into_crypto_objects(pem_bytes, None)
        assert loaded_priv is not None
        assert loaded_pub is not None
        assert fingerprint == pub_msg.fingerprint


def test_unsupported_keys_raise_not_implemented() -> None:
    """Unsupported key objects raise NotImplementedError."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with pytest.raises(NotImplementedError):
            _ssh_agent.PrivateKeyMsg.from_private_key(object())  # type: ignore[arg-type]

        with pytest.raises(NotImplementedError):
            _ssh_agent.PublicKeyMsg.from_public_key(object())  # type: ignore[arg-type]
