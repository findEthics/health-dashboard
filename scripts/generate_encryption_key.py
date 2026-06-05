#!/usr/bin/env python3
"""Generates a Fernet encryption key for APP_ENCRYPTION_KEY environment variable."""
from cryptography.fernet import Fernet

key = Fernet.generate_key()
print(key.decode())
