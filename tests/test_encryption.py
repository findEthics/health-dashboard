import pytest
from app.services.encryption import encrypt, decrypt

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
