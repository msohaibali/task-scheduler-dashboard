"""Application password: hashing, checking and first-time creation."""

import hashlib
import hmac
import json
import secrets

ITERATIONS = 600000
MIN_LENGTH, MAX_LENGTH = 14, 256


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS).hex()


def new_auth(password):
    salt = secrets.token_bytes(32)
    return {"salt": salt.hex(), "hash": hash_password(password, salt)}


def verify(auth, password):
    if not auth:
        return False
    actual = hash_password(password, bytes.fromhex(auth["salt"]))
    return hmac.compare_digest(actual, auth["hash"])


def create_auth_file(path, auth):
    """Writes auth.json only if it does not exist yet; raises FileExistsError otherwise."""
    with open(path, "x", encoding="utf-8") as f:
        json.dump(auth, f)
