"""Tests for Google API retry logic in google_fitness_client._with_retry."""
import asyncio
import pytest
import httpx
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.google_fitness_client import _with_retry, _MAX_RETRIES, _RETRYABLE_STATUSES


def _make_response(status_code: int, json_body: dict | None = None) -> httpx.Response:
    """Build a minimal httpx.Response with a real Request attached."""
    request = httpx.Request("GET", "https://example.com")
    response = httpx.Response(status_code, json=json_body or {}, request=request)
    return response


# ---------------------------------------------------------------------------
# Success cases
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_success_on_first_attempt():
    fn = AsyncMock(return_value=_make_response(200, {"ok": True}))
    resp = await _with_retry(fn)
    assert resp.status_code == 200
    fn.assert_awaited_once()


@pytest.mark.asyncio
async def test_success_after_one_transient_error():
    responses = [_make_response(503), _make_response(200, {"ok": True})]
    fn = AsyncMock(side_effect=responses)
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        resp = await _with_retry(fn)
    assert resp.status_code == 200
    assert fn.await_count == 2


@pytest.mark.asyncio
async def test_success_on_third_attempt():
    responses = [_make_response(429), _make_response(502), _make_response(200)]
    fn = AsyncMock(side_effect=responses)
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        resp = await _with_retry(fn)
    assert resp.status_code == 200
    assert fn.await_count == 3


# ---------------------------------------------------------------------------
# Exhausted retries
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_raises_after_max_retries_on_503():
    fn = AsyncMock(return_value=_make_response(503))
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(httpx.HTTPStatusError):
            await _with_retry(fn)
    assert fn.await_count == _MAX_RETRIES + 1


@pytest.mark.asyncio
async def test_raises_after_max_retries_on_429():
    fn = AsyncMock(return_value=_make_response(429))
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(httpx.HTTPStatusError):
            await _with_retry(fn)
    assert fn.await_count == _MAX_RETRIES + 1


# ---------------------------------------------------------------------------
# Non-retryable status codes — should raise immediately, no sleep
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("status", [400, 401, 403, 404])
async def test_non_retryable_status_raises_immediately(status):
    fn = AsyncMock(return_value=_make_response(status))
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        with pytest.raises(httpx.HTTPStatusError):
            await _with_retry(fn)
    fn.assert_awaited_once()
    mock_sleep.assert_not_awaited()


# ---------------------------------------------------------------------------
# Network / timeout errors
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_retries_on_timeout():
    request = httpx.Request("GET", "https://example.com")
    # Need _MAX_RETRIES + 1 entries — one per attempt including the final raise
    errors = [httpx.TimeoutException("timed out", request=request)] * (_MAX_RETRIES + 1)
    fn = AsyncMock(side_effect=errors)
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(httpx.TimeoutException):
            await _with_retry(fn)
    assert fn.await_count == _MAX_RETRIES + 1


@pytest.mark.asyncio
async def test_retries_on_network_error_then_succeeds():
    request = httpx.Request("GET", "https://example.com")
    responses = [
        httpx.NetworkError("connection reset", request=request),
        _make_response(200),
    ]
    fn = AsyncMock(side_effect=responses)
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock):
        resp = await _with_retry(fn)
    assert resp.status_code == 200
    assert fn.await_count == 2


# ---------------------------------------------------------------------------
# Backoff sleep is called with positive delay
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sleep_called_between_retries():
    responses = [_make_response(503), _make_response(503), _make_response(200)]
    fn = AsyncMock(side_effect=responses)
    with patch("app.services.google_fitness_client.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        await _with_retry(fn)
    assert mock_sleep.await_count == 2
    for call_args in mock_sleep.call_args_list:
        delay = call_args.args[0]
        assert delay > 0


# ---------------------------------------------------------------------------
# All retryable status codes are in the set
# ---------------------------------------------------------------------------

def test_retryable_statuses_set():
    assert _RETRYABLE_STATUSES == {429, 500, 502, 503, 504}
