from cryptography.fernet import Fernet, MultiFernet

from app.config import get_settings


def _get_multifernet() -> MultiFernet:
    """Build a MultiFernet from settings.

    The primary key (``app_encryption_key``) is always first and is used for
    encryption.  Any additional comma-separated keys in ``app_encryption_keys``
    are appended so that ciphertext encrypted under previous keys can still be
    decrypted during a rotation window.
    """
    settings = get_settings()
    fernets: list[Fernet] = [Fernet(settings.app_encryption_key.encode())]
    if settings.app_encryption_keys:
        for key in settings.app_encryption_keys.split(","):
            stripped = key.strip()
            if stripped:
                fernets.append(Fernet(stripped.encode()))
    return MultiFernet(fernets)


def encrypt(plaintext: str) -> str:
    """Encrypt a string and return base64-encoded ciphertext."""
    f = _get_multifernet()
    return f.encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    """Decrypt a base64-encoded ciphertext and return plaintext."""
    f = _get_multifernet()
    return f.decrypt(ciphertext.encode()).decode()


def rotate(token: str) -> str:
    """Re-encrypt *token* under the current primary key.

    Uses ``MultiFernet.rotate()`` which decrypts with any known key and
    re-encrypts with the first (primary) key.  Useful for lazy re-encryption
    jobs after a key rotation.
    """
    f = _get_multifernet()
    return f.rotate(token.encode()).decode()
