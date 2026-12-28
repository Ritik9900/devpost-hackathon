"""Field encryption and phone hashing (AGENTS.md 9 and 10)."""

import hashlib
import hmac

from cryptography.fernet import Fernet


class FieldCipher:
    """Encrypts phone numbers and reference numbers at rest."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        return self._fernet.decrypt(token.encode()).decode()


class PhoneHasher:
    """An HMAC with a secret key, because plain hashes of phone numbers are easy to reverse."""

    def __init__(self, key: str) -> None:
        self._key = key.encode()

    def hash(self, phone: str) -> str:
        return hmac.new(self._key, phone.encode(), hashlib.sha256).hexdigest()


def token_hash(token: str) -> str:
    """Session tokens are random, so a plain SHA-256 is enough to avoid storing them."""
    return hashlib.sha256(token.encode()).hexdigest()


def tokens_match(token: str, stored_hash: str) -> bool:
    return hmac.compare_digest(token_hash(token), stored_hash)
