import pytest
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)


class TestPasswordHashing:
    """Tests for Argon2 password hashing."""

    def test_hash_password_returns_string(self):
        """Hash should return a string."""
        hashed = hash_password("testpassword123")
        assert isinstance(hashed, str)
        assert len(hashed) > 0

    def test_hash_password_deterministic_different_salts(self):
        """Same password should produce different hashes due to salt."""
        hash1 = hash_password("testpassword123")
        hash2 = hash_password("testpassword123")
        assert hash1 != hash2

    def test_verify_password_correct(self):
        """Correct password should verify successfully."""
        password = "testpassword123"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True

    def test_verify_password_incorrect(self):
        """Incorrect password should fail verification."""
        hashed = hash_password("correctpassword")
        assert verify_password("wrongpassword", hashed) is False

    def test_verify_password_empty_string(self):
        """Empty password should fail verification."""
        hashed = hash_password("somepassword")
        assert verify_password("", hashed) is False

    def test_verify_password_special_characters(self):
        """Passwords with special characters should work."""
        password = "p@$$w0rd!#$%^&*()"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True

    def test_verify_password_unicode(self):
        """Unicode passwords should work."""
        password = "パスワード123🔐"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True


class TestJWTTokens:
    """Tests for JWT access and refresh token creation and verification."""

    def test_create_access_token(self):
        """Access token should be created with correct payload."""
        token = create_access_token(
            subject="user-123",
            tenant_id="tenant-456",
            role="director",
        )
        assert isinstance(token, str)
        assert len(token) > 0

    def test_create_refresh_token(self):
        """Refresh token should be created with correct payload."""
        token = create_refresh_token(
            subject="user-123",
            tenant_id="tenant-456",
            role="director",
        )
        assert isinstance(token, str)
        assert len(token) > 0

    def test_decode_access_token(self):
        """Access token should decode correctly."""
        original_token = create_access_token(
            subject="user-123",
            tenant_id="tenant-456",
            role="director",
        )
        decoded = decode_token(original_token)
        assert decoded.sub == "user-123"
        assert decoded.tenant_id == "tenant-456"
        assert decoded.role == "director"
        assert decoded.type == "access"

    def test_decode_refresh_token(self):
        """Refresh token should decode correctly."""
        original_token = create_refresh_token(
            subject="user-123",
            tenant_id="tenant-456",
            role="director",
        )
        decoded = decode_token(original_token)
        assert decoded.sub == "user-123"
        assert decoded.tenant_id == "tenant-456"
        assert decoded.role == "director"
        assert decoded.type == "refresh"

    def test_decode_invalid_token_raises(self):
        """Invalid token should raise HTTPException."""
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            decode_token("invalid.token.here")
        assert exc_info.value.status_code == 401

    def test_decode_expired_token_raises(self):
        """Expired token should raise HTTPException."""
        from datetime import timedelta
        from fastapi import HTTPException
        expired_token = create_access_token(
            subject="user-123",
            tenant_id="tenant-456",
            role="director",
            expires_delta=timedelta(seconds=-1),
        )
        with pytest.raises(HTTPException) as exc_info:
            decode_token(expired_token)
        assert exc_info.value.status_code == 401

    def test_access_vs_refresh_token_type(self):
        """Access and refresh tokens should have different types."""
        access = create_access_token("user-1", "tenant-1", "director")
        refresh = create_refresh_token("user-1", "tenant-1", "director")
        assert decode_token(access).type == "access"
        assert decode_token(refresh).type == "refresh"

    def test_token_contains_expiration(self):
        """Tokens should contain expiration claim."""
        token = create_access_token("user-1", "tenant-1", "director")
        decoded = decode_token(token)
        assert decoded.exp is not None


class TestTokenPayloadStructure:
    """Tests for token payload structure."""

    def test_token_has_required_claims(self):
        """Token should have all required claims."""
        token = create_access_token("user-123", "tenant-456", "director")
        decoded = decode_token(token)
        assert hasattr(decoded, "sub")
        assert hasattr(decoded, "tenant_id")
        assert hasattr(decoded, "role")
        assert hasattr(decoded, "exp")
        assert hasattr(decoded, "type")

    def test_token_subject_is_string(self):
        """Token subject should be string."""
        token = create_access_token("user-123", "tenant-456", "director")
        decoded = decode_token(token)
        assert isinstance(decoded.sub, str)

    def test_token_tenant_id_is_string(self):
        """Token tenant_id should be string."""
        token = create_access_token("user-123", "tenant-456", "director")
        decoded = decode_token(token)
        assert isinstance(decoded.tenant_id, str)