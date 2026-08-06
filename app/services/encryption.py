from cryptography.fernet import Fernet

from app.config import get_settings


def _get_fernet() -> Fernet:
    """Get Fernet cipher instance from settings."""
    settings = get_settings()
    return Fernet(settings.app_encryption_key.encode())


def encrypt(plaintext: str) -> str:
    """Encrypt a string and return base64-encoded ciphertext."""
    f = _get_fernet()
    return f.encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    """Decrypt a base64-encoded ciphertext and return plaintext."""
    f = _get_fernet()
    return f.decrypt(ciphertext.encode()).decode()
