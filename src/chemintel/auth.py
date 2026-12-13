"""Local reviewer accounts. Passwords are stored only as salted PBKDF2 hashes."""

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

ROUNDS = 600_000
MAX_FAILURES, LOCK_SECONDS = 5, 300
ROLES = ("entry", "reviewer")  # entry adds data; only a reviewer approves or exports


def _hash(password: str, salt: bytes, rounds: int = ROUNDS) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds).hex()


class Users:
    def __init__(self, path):
        self.path = Path(path)
        self.failures: dict[str, list[float]] = {}

    def _load(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def any(self) -> bool:
        return bool(self._load())

    def add(self, name: str, password: str, rounds: int = ROUNDS,
            role: str = "reviewer") -> None:
        name = " ".join(name.split())
        if not name or len(password) < 10:
            raise ValueError("a name and a password of at least 10 characters are required")
        if role not in ROLES:
            raise ValueError(f"role must be one of: {', '.join(ROLES)}")
        users = self._load()
        if name.casefold() in {n.casefold() for n in users}:
            raise ValueError(f"{name} already exists")
        salt = secrets.token_bytes(16)
        users[name] = {"salt": salt.hex(), "rounds": rounds, "hash": _hash(password, salt, rounds),
                       "role": role}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(users, indent=2), encoding="utf-8")

    def role(self, name: str) -> str:
        """Accounts made before roles existed are reviewers; unknown names get the least."""
        record = self._load().get(name)
        return record.get("role", "reviewer") if record else "entry"

    def check(self, name: str, password: str, now: float | None = None) -> str | None:
        """The stored name when the login is right, else None. Repeated failures lock the name."""
        now = time.time() if now is None else now
        key = name.strip().casefold()
        recent = [t for t in self.failures.get(key, []) if now - t < LOCK_SECONDS]
        if len(recent) >= MAX_FAILURES:
            raise PermissionError("too many failed attempts: wait a few minutes")
        for stored, record in self._load().items():
            if stored.casefold() == key:
                expected = _hash(password, bytes.fromhex(record["salt"]), record["rounds"])
                if hmac.compare_digest(expected, record["hash"]):
                    self.failures.pop(key, None)
                    return stored
        self.failures[key] = [*recent, now]
        return None


def default_path() -> Path:
    return Path(os.environ.get("CHEMINTEL_USERS", Path(__file__).resolve().parents[2] / "data/users.json"))
