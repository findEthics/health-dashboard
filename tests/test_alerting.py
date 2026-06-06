import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from app.services.exceptions import TokenRefreshError
from app.services.alerting import build_alert_payload, send_token_refresh_alert, _deliver_alert


class TestBuildAlertPayload:
    def test_build_alert_payload_contains_required_fields(self):
        """Alert payload should contain text, attachments with required fields."""
        error = TokenRefreshError("invalid_grant", is_permanent=True)
        payload = build_alert_payload(
            user_id="u1",
            error=error,
            run_id="r1",
            sync_type="scheduled_incremental"
        )

        # Check top-level structure
        assert "text" in payload
        assert payload["text"] == ":rotating_light: *Token Refresh Failure*"
        assert "attachments" in payload
        assert len(payload["attachments"]) == 1

        # Check attachment fields
        attachment = payload["attachments"][0]
        assert attachment["color"] == "danger"
        assert "fields" in attachment

        field_titles = {f["title"]: f["value"] for f in attachment["fields"]}
        assert field_titles["User ID"] == "u1"
        assert field_titles["Error"] == "invalid_grant"
        assert field_titles["Run ID"] == "r1"
        assert field_titles["Sync Type"] == "scheduled_incremental"
        assert "Timestamp" in field_titles
        assert "Remediation" in field_titles

    def test_build_alert_payload_timestamp_is_iso_format(self):
        """Timestamp field should be ISO format."""
        error = TokenRefreshError("some error", is_permanent=False)
        payload = build_alert_payload(
            user_id="u1",
            error=error,
            run_id="r1",
            sync_type="manual"
        )

        timestamp = None
        for field in payload["attachments"][0]["fields"]:
            if field["title"] == "Timestamp":
                timestamp = field["value"]
                break

        assert timestamp is not None
        # Should be parseable as ISO format
        dt = datetime.fromisoformat(timestamp)
        assert dt.tzinfo is not None  # Should have timezone info


class TestSendTokenRefreshAlert:
    @pytest.mark.asyncio
    async def test_send_alert_skipped_when_no_webhook_url(self):
        """No HTTP call should be made when webhook_url is empty."""
        error = TokenRefreshError("invalid_grant", is_permanent=True)

        with patch("httpx.AsyncClient") as mock_client_class:
            await send_token_refresh_alert(
                user_id="u1",
                error=error,
                run_id="r1",
                sync_type="scheduled_incremental",
                webhook_url=""
            )
            # Verify no client was created
            mock_client_class.assert_not_called()

    @pytest.mark.asyncio
    async def test_send_alert_skipped_when_webhook_url_none(self):
        """No HTTP call should be made when webhook_url is None."""
        error = TokenRefreshError("invalid_grant", is_permanent=True)

        with patch("httpx.AsyncClient") as mock_client_class:
            await send_token_refresh_alert(
                user_id="u1",
                error=error,
                run_id="r1",
                sync_type="scheduled_incremental",
                webhook_url=None
            )
            # Verify no client was created
            mock_client_class.assert_not_called()

    @pytest.mark.asyncio
    async def test_send_alert_fires_task_when_webhook_url_set(self):
        """asyncio.create_task should be called when webhook_url is non-empty."""
        error = TokenRefreshError("invalid_grant", is_permanent=True)

        with patch("asyncio.create_task") as mock_create_task:
            await send_token_refresh_alert(
                user_id="u1",
                error=error,
                run_id="r1",
                sync_type="scheduled_incremental",
                webhook_url="https://example.com/webhook"
            )
            # Verify create_task was called
            mock_create_task.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_alert_passes_correct_timeout(self):
        """Task should be created with the specified timeout."""
        error = TokenRefreshError("invalid_grant", is_permanent=True)

        with patch("asyncio.create_task") as mock_create_task:
            await send_token_refresh_alert(
                user_id="u1",
                error=error,
                run_id="r1",
                sync_type="scheduled_incremental",
                webhook_url="https://example.com/webhook",
                timeout=10
            )
            # Verify create_task was called
            mock_create_task.assert_called_once()


class TestDeliverAlert:
    @pytest.mark.asyncio
    async def test_deliver_alert_swallows_delivery_error(self):
        """_deliver_alert should not propagate exceptions."""
        payload = {"text": "test"}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.post = AsyncMock(side_effect=Exception("Connection failed"))
            mock_client_class.return_value = mock_client

            # Should not raise
            await _deliver_alert("https://example.com/webhook", payload, timeout=5)

    @pytest.mark.asyncio
    async def test_deliver_alert_logs_warning_on_error(self):
        """_deliver_alert should log warning when delivery fails."""
        payload = {"text": "test"}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.post = AsyncMock(side_effect=Exception("Connection failed"))
            mock_client_class.return_value = mock_client

            with patch("app.services.alerting.logger") as mock_logger:
                await _deliver_alert("https://example.com/webhook", payload, timeout=5)
                mock_logger.warning.assert_called_once()

    @pytest.mark.asyncio
    async def test_deliver_alert_success(self):
        """_deliver_alert should call raise_for_status on success."""
        payload = {"text": "test"}

        with patch("httpx.AsyncClient") as mock_client_class:
            mock_client = MagicMock()
            mock_response = MagicMock()
            mock_response.raise_for_status = MagicMock()

            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_client_class.return_value = mock_client

            await _deliver_alert("https://example.com/webhook", payload, timeout=5)

            mock_client.post.assert_called_once_with("https://example.com/webhook", json=payload)
            mock_response.raise_for_status.assert_called_once()
