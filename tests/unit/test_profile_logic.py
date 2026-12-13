# tests/unit/test_profile_logic.py
"""
Unit tests for the profile / password-change logic.

These tests exercise the schemas and the User model methods in isolation:
no HTTP requests and no real database rows are involved.
"""
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.user import User
from app.schemas.user import PasswordUpdate, UserUpdate, check_password_strength

OLD_PASSWORD = "OldPass123!"
NEW_PASSWORD = "NewPass456@"


@pytest.fixture
def user() -> User:
    """An in-memory user (never added to a session) with a hashed password."""
    return User(
        id=uuid4(),
        first_name="Pat",
        last_name="Smith",
        email="pat@example.com",
        username="patsmith",
        password=User.hash_password(OLD_PASSWORD),
    )


# ---------------------------------------------------------------------------
# User.change_password
# ---------------------------------------------------------------------------
def test_change_password_hashes_and_stores_new_password(user: User):
    old_hash = user.password
    user.change_password(OLD_PASSWORD, NEW_PASSWORD)

    assert user.password != old_hash
    assert user.password != NEW_PASSWORD, "password must be stored hashed, not in plain text"
    assert user.verify_password(NEW_PASSWORD) is True
    assert user.verify_password(OLD_PASSWORD) is False


def test_change_password_rejects_wrong_current_password(user: User):
    old_hash = user.password
    with pytest.raises(ValueError, match="Current password is incorrect"):
        user.change_password("WrongPass123!", NEW_PASSWORD)
    assert user.password == old_hash


def test_change_password_rejects_same_password(user: User):
    with pytest.raises(ValueError, match="different"):
        user.change_password(OLD_PASSWORD, OLD_PASSWORD)
    assert user.verify_password(OLD_PASSWORD) is True


def test_change_password_rejects_short_new_password(user: User):
    with pytest.raises(ValueError, match="at least 8"):
        user.change_password(OLD_PASSWORD, "Ab1!")
    assert user.verify_password(OLD_PASSWORD) is True


def test_change_password_refreshes_updated_at(user: User):
    user.updated_at = None
    user.change_password(OLD_PASSWORD, NEW_PASSWORD)
    assert user.updated_at is not None


# ---------------------------------------------------------------------------
# User.update_profile (database session mocked)
# ---------------------------------------------------------------------------
def _db_with_conflict(conflict):
    """Mock session whose uniqueness lookup returns `conflict` (None = no clash)."""
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = conflict
    return db


def test_update_profile_applies_changes(user: User):
    db = _db_with_conflict(None)
    result = user.update_profile(db, {"username": "newname", "email": "new@example.com"})

    assert result is user
    assert user.username == "newname"
    assert user.email == "new@example.com"
    assert user.first_name == "Pat", "untouched fields must stay the same"


def test_update_profile_ignores_none_and_unknown_fields(user: User):
    db = _db_with_conflict(None)
    user.update_profile(db, {"first_name": "Patricia", "last_name": None, "is_active": False})

    assert user.first_name == "Patricia"
    assert user.last_name == "Smith"
    assert user.is_active is not False, "fields outside the allow-list must be ignored"


def test_update_profile_rejects_empty_changes(user: User):
    with pytest.raises(ValueError, match="No profile changes"):
        user.update_profile(_db_with_conflict(None), {})


def test_update_profile_rejects_taken_username(user: User):
    with pytest.raises(ValueError, match="Username already taken"):
        user.update_profile(_db_with_conflict(object()), {"username": "someone_else"})
    assert user.username == "patsmith"


def test_update_profile_rejects_taken_email(user: User):
    with pytest.raises(ValueError, match="Email already in use"):
        user.update_profile(_db_with_conflict(object()), {"email": "taken@example.com"})
    assert user.email == "pat@example.com"


def test_update_profile_same_username_skips_uniqueness_check(user: User):
    db = _db_with_conflict(object())  # would raise if a lookup happened
    user.update_profile(db, {"username": "patsmith", "first_name": "Pat"})
    db.query.assert_not_called()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
def test_password_update_accepts_valid_payload():
    schema = PasswordUpdate(
        current_password=OLD_PASSWORD,
        new_password=NEW_PASSWORD,
        confirm_new_password=NEW_PASSWORD,
    )
    assert schema.new_password == NEW_PASSWORD


@pytest.mark.parametrize(
    "new_password, confirm, message",
    [
        (NEW_PASSWORD, "Different789#", "do not match"),
        (OLD_PASSWORD, OLD_PASSWORD, "different from current"),
        ("alllowercase1!", "alllowercase1!", "uppercase"),
        ("ALLUPPERCASE1!", "ALLUPPERCASE1!", "lowercase"),
        ("NoDigitsHere!", "NoDigitsHere!", "digit"),
        ("NoSpecial1234", "NoSpecial1234", "special"),
        ("Sh0rt!a", "Sh0rt!a", "8 characters"),
    ],
)
def test_password_update_rejects_invalid_payloads(new_password, confirm, message):
    with pytest.raises(ValidationError) as exc:
        PasswordUpdate(
            current_password=OLD_PASSWORD,
            new_password=new_password,
            confirm_new_password=confirm,
        )
    assert message in str(exc.value)


def test_user_update_fields_are_optional():
    assert UserUpdate().model_dump(exclude_unset=True) == {}
    assert UserUpdate(username="abc").model_dump(exclude_unset=True) == {"username": "abc"}


@pytest.mark.parametrize(
    "payload",
    [{"username": "ab"}, {"email": "not-an-email"}, {"first_name": ""}],
)
def test_user_update_rejects_invalid_values(payload):
    with pytest.raises(ValidationError):
        UserUpdate(**payload)


def test_check_password_strength_returns_valid_password():
    assert check_password_strength(NEW_PASSWORD) == NEW_PASSWORD
