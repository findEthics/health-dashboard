from cryptography.fernet import Fernet

from app.config import get_settings
from app.services.encryption import decrypt, encrypt


def test_round_trip():
    plaintext = "my-secret-refresh-token-abc123"
    ciphertext = encrypt(plaintext)
    assert ciphertext != plaintext
    assert decrypt(ciphertext) == plaintext

def test_different_ciphertexts():
    """Fernet generates unique ciphertext each time (IV randomization)."""
    secret = "same-input"
    c1 = encrypt(secret)
    c2 = encrypt(secret)
    assert c1 != c2
    assert decrypt(c1) == decrypt(c2) == secret

def test_empty_string():
    assert decrypt(encrypt("")) == ""

def test_unicode():
    text = "unicode: こんにちは 🌿"
    assert decrypt(encrypt(text)) == text


def test_decrypt_with_rotated_key(monkeypatch):
    """Decrypt ciphertext encrypted under an old key after rotation.

    Simulates key rotation: primary is a new key (keyB), the old key (keyA)
    is listed in APP_ENCRYPTION_KEYS.  Ciphertext produced by the old key
    must still decrypt via MultiFernet.
    """
    key_a = Fernet.generate_key().decode()
    key_b = Fernet.generate_key().decode()

    # Encrypt under the OLD key (keyA) directly
    old_ciphertext = Fernet(key_a.encode()).encrypt(b"rotated-secret").decode()

    # Configure: primary = keyB, rotation list = keyA
    monkeypatch.setenv("APP_ENCRYPTION_KEY", key_b)
    monkeypatch.setenv("APP_ENCRYPTION_KEYS", key_a)
    get_settings.cache_clear()

    assert decrypt(old_ciphertext) == "rotated-secret"


def test_encrypts_with_primary(monkeypatch):
    """encrypt() always uses the primary key, verifiable by raw Fernet."""
    key_primary = Fernet.generate_key().decode()
    key_old = Fernet.generate_key().decode()

    monkeypatch.setenv("APP_ENCRYPTION_KEY", key_primary)
    monkeypatch.setenv("APP_ENCRYPTION_KEYS", key_old)
    get_settings.cache_clear()

    ciphertext = encrypt("primary-test")

    # Must be decryptable with the primary key alone
    raw = Fernet(key_primary.encode())
    assert raw.decrypt(ciphertext.encode()).decode() == "primary-test"


def test_single_key_no_rotation_keys(monkeypatch):
    """With only APP_ENCRYPTION_KEY set (no rotation keys), everything works."""
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("APP_ENCRYPTION_KEY", key)
    monkeypatch.delenv("APP_ENCRYPTION_KEYS", raising=False)
    get_settings.cache_clear()

    ct = encrypt("solo-key")
    assert decrypt(ct) == "solo-key"
