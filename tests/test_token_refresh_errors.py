import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from app.services.exceptions import TokenRefreshError
from app.services.google_fitness_client import GoogleFitnessClient


class TestTokenRefreshError:
    def test_token_refresh_error_attributes(self):
        """TokenRefreshError should store all attributes correctly."""
        error = TokenRefreshError(
            "invalid_grant: Token has been expired",
            is_permanent=True,
            user_id="u1"
        )

        assert error.error_details == "invalid_grant: Token has been expired"
        assert error.is_permanent is True
        assert error.user_id == "u1"

    def test_token_refresh_error_str_representation(self):
        """TokenRefreshError string representation should be informative."""
        error = TokenRefreshError("invalid_grant", is_permanent=True)
        error_str = str(error)

        assert "Token refresh failed" in error_str
        assert "invalid_grant" in error_str

    def test_token_refresh_error_without_user_id(self):
        """TokenRefreshError should work with optional user_id."""
        error = TokenRefreshError("some error", is_permanent=False)

        assert error.error_details == "some error"
        assert error.is_permanent is False
        assert error.user_id is None

    def test_token_refresh_error_is_exception(self):
        """TokenRefreshError should be an Exception subclass."""
        error = TokenRefreshError("test error")
        assert isinstance(error, Exception)


class TestRefreshAccessToken:
    @pytest.mark.asyncio
    async def test_refresh_access_token_raises_on_400(self):
        """400 response should raise TokenRefreshError with is_permanent=True."""
        with patch("app.services.encryption.decrypt") as mock_decrypt:
            with patch("app.config.get_settings") as mock_settings:
                mock_decrypt.return_value = "fake_refresh_token"
                settings_obj = MagicMock()
                settings_obj.google_client_id = "client_id"
                settings_obj.google_client_secret = "client_secret"
                mock_settings.return_value = settings_obj

                # Mock the response
                mock_response = MagicMock()
                mock_response.status_code = 400
                mock_response.json.return_value = {
                    "error": "invalid_grant",
                    "error_description": "Token expired"
                }
                mock_response.request = MagicMock()

                with patch("httpx.AsyncClient") as mock_client_class:
                    mock_client = MagicMock()
                    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
                    mock_client.__aexit__ = AsyncMock(return_value=None)
                    mock_client.post = AsyncMock(return_value=mock_response)
                    mock_client_class.return_value = mock_client

                    # Mock raise_for_status to raise HTTPStatusError
                    mock_response.raise_for_status = MagicMock(
                        side_effect=httpx.HTTPStatusError(
                            "400 Bad Request",
                            request=mock_response.request,
                            response=mock_response
                        )
                    )

                    with pytest.raises(TokenRefreshError) as exc_info:
                        await GoogleFitnessClient.refresh_access_token("fake_encrypted_token")

                    assert exc_info.value.is_permanent is True
                    assert "invalid_grant" in exc_info.value.error_details

    @pytest.mark.asyncio
    async def test_refresh_access_token_raises_on_401(self):
        """401 response should raise TokenRefreshError with is_permanent=True."""
        with patch("app.services.encryption.decrypt") as mock_decrypt:
            with patch("app.config.get_settings") as mock_settings:
                mock_decrypt.return_value = "fake_refresh_token"
                settings_obj = MagicMock()
                settings_obj.google_client_id = "client_id"
                settings_obj.google_client_secret = "client_secret"
                mock_settings.return_value = settings_obj

                # Mock the response
                mock_response = MagicMock()
                mock_response.status_code = 401
                mock_response.json.return_value = {
                    "error": "unauthorized",
                    "error_description": "Invalid credentials"
                }
                mock_response.request = MagicMock()

                with patch("httpx.AsyncClient") as mock_client_class:
                    mock_client = MagicMock()
                    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
                    mock_client.__aexit__ = AsyncMock(return_value=None)
                    mock_client.post = AsyncMock(return_value=mock_response)
                    mock_client_class.return_value = mock_client

                    # Mock raise_for_status to raise HTTPStatusError
                    mock_response.raise_for_status = MagicMock(
                        side_effect=httpx.HTTPStatusError(
                            "401 Unauthorized",
                            request=mock_response.request,
                            response=mock_response
                        )
                    )

                    with pytest.raises(TokenRefreshError) as exc_info:
                        await GoogleFitnessClient.refresh_access_token("fake_encrypted_token")

                    assert exc_info.value.is_permanent is True

    @pytest.mark.asyncio
    async def test_refresh_access_token_success(self):
        """Successful 200 response should return new access token."""
        with patch("app.services.encryption.decrypt") as mock_decrypt:
            with patch("app.config.get_settings") as mock_settings:
                mock_decrypt.return_value = "fake_refresh_token"
                settings_obj = MagicMock()
                settings_obj.google_client_id = "client_id"
                settings_obj.google_client_secret = "client_secret"
                mock_settings.return_value = settings_obj

                # Mock successful response
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.json.return_value = {
                    "access_token": "new_access_token_xyz",
                    "expires_in": 3600,
                    "token_type": "Bearer"
                }
                mock_response.raise_for_status = MagicMock()

                with patch("httpx.AsyncClient") as mock_client_class:
                    mock_client = MagicMock()
                    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
                    mock_client.__aexit__ = AsyncMock(return_value=None)
                    mock_client.post = AsyncMock(return_value=mock_response)
                    mock_client_class.return_value = mock_client

                    result = await GoogleFitnessClient.refresh_access_token("fake_encrypted_token")

                    assert result == "new_access_token_xyz"
                    mock_response.raise_for_status.assert_called_once()

    @pytest.mark.asyncio
    async def test_refresh_access_token_calls_decrypt(self):
        """refresh_access_token should decrypt the encrypted token."""
        with patch("app.services.encryption.decrypt") as mock_decrypt:
            with patch("app.config.get_settings") as mock_settings:
                mock_decrypt.return_value = "decrypted_refresh_token"
                settings_obj = MagicMock()
                settings_obj.google_client_id = "client_id"
                settings_obj.google_client_secret = "client_secret"
                mock_settings.return_value = settings_obj

                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.json.return_value = {"access_token": "new_token"}
                mock_response.raise_for_status = MagicMock()

                with patch("httpx.AsyncClient") as mock_client_class:
                    mock_client = MagicMock()
                    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
                    mock_client.__aexit__ = AsyncMock(return_value=None)
                    mock_client.post = AsyncMock(return_value=mock_response)
                    mock_client_class.return_value = mock_client

                    await GoogleFitnessClient.refresh_access_token("fake_encrypted_token")

                    mock_decrypt.assert_called_once_with("fake_encrypted_token")

    @pytest.mark.asyncio
    async def test_refresh_access_token_posts_to_google_token_url(self):
        """refresh_access_token should POST to Google's token endpoint."""
        with patch("app.services.encryption.decrypt") as mock_decrypt:
            with patch("app.config.get_settings") as mock_settings:
                mock_decrypt.return_value = "refresh_token_value"
                settings_obj = MagicMock()
                settings_obj.google_client_id = "my_client_id"
                settings_obj.google_client_secret = "my_client_secret"
                mock_settings.return_value = settings_obj

                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.json.return_value = {"access_token": "new_token"}
                mock_response.raise_for_status = MagicMock()

                with patch("httpx.AsyncClient") as mock_client_class:
                    mock_client = MagicMock()
                    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
                    mock_client.__aexit__ = AsyncMock(return_value=None)
                    mock_client.post = AsyncMock(return_value=mock_response)
                    mock_client_class.return_value = mock_client

                    await GoogleFitnessClient.refresh_access_token("fake_encrypted_token")

                    # Verify POST was called with correct URL and data
                    mock_client.post.assert_called_once()
                    call_args = mock_client.post.call_args
                    assert "https://oauth2.googleapis.com/token" in str(call_args)
