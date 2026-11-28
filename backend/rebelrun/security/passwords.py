"""Password hashing (Argon2id) and password policy.

Policy follows NIST SP 800-63B: long passphrases are encouraged, no arbitrary
composition rules, but known-weak and context-specific passwords are rejected.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_LENGTH = 12
MAX_LENGTH = 128  # bounded to avoid hashing DoS with huge inputs

_hasher = PasswordHasher()  # argon2id, RFC 9106 low-memory profile defaults
_DUMMY_HASH = _hasher.hash("rebelrun-dummy-password-for-constant-time")

# A small blocklist of common long passwords (short ones already fail MIN_LENGTH),
# including theme-related phrases attackers would try first against this app.
_BLOCKLIST = {
    "password1234", "password12345", "password123456", "passwordpassword", "123456789012",
    "1234567890123", "12345678901234", "qwertyuiop12", "qwertyuiop123", "qwertyqwerty",
    "1q2w3e4r5t6y", "1qaz2wsx3edc", "abcdefghijkl", "abc123abc123", "iloveyou1234",
    "letmein12345", "welcome12345", "administrator", "trustno1trustno1", "changeme1234",
    "football1234", "baseball1234", "monkey123456", "dragon123456", "sunshine1234",
    "princess1234", "superman1234", "batman123456", "starwars1234", "starwars12345",
    "starwars1977", "maytheforcebewithyou", "maytheforcebewithyou1", "darthvader123",
    "skywalker123", "lukeskywalker", "millenniumfalcon", "marathon2026", "marathon2027",
    "marathon1234", "running12345", "runner123456", "parsec123456", "parsecparsec", "rebelrun1234", "rebelrun12345", "rebelrunrebelrun",
    "rebelalliance", "rebelalliance1", "rebelscum1234",
    "correcthorsebatterystaple", "passw0rd1234", "p@ssw0rd1234", "p@ssword1234",
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-ish time verification; burns a hash when no hash exists."""
    if not password_hash:
        burn_hash_time(password)
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def burn_hash_time(password: str) -> None:
    """Spend the same time as a real verification (defeats user enumeration by timing)."""
    try:
        _hasher.verify(_DUMMY_HASH, password)
    except VerifyMismatchError:
        pass


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def password_problems(password: str, email: str = "", display_name: str = "") -> list[str]:
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Use at least {MIN_LENGTH} characters — a passphrase of a few words works great.")
        return problems
    if len(password) > MAX_LENGTH:
        problems.append(f"Use at most {MAX_LENGTH} characters.")
        return problems
    lowered = password.lower()
    if lowered in _BLOCKLIST or lowered.replace(" ", "") in _BLOCKLIST:
        problems.append("That password is far too common. Choose something unique.")
    if len(set(password)) < 5:
        problems.append("Too repetitive — mix in more different characters or words.")
    local = email.split("@", 1)[0].lower()
    if len(local) >= 4 and local in lowered:
        problems.append("Don't include your email address in your password.")
    name = display_name.strip().lower()
    if len(name) >= 4 and name in lowered and len(lowered) - len(name) < 8:
        problems.append("Don't build your password around your pilot name.")
    return problems
