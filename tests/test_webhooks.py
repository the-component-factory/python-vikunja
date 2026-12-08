"""Asynchronous Python client for Vikunja."""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import hmac

from aiohttp.hdrs import METH_DELETE, METH_PUT
from aiointercept import aiointercept

from aiovikunja import VikunjaClient, WebhookEvent, verify_webhook_signature

from . import load_fixture
from .const import API, HEADERS, PAGE

BODY = b'{"event_name":"task.updated","time":"2026-12-08T12:00:00Z","data":{"task":{"id":2}}}'


async def test_get_project_webhooks(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test retrieving the webhooks of a project."""
    responses.get(
        f"{API}/projects/1/webhooks?page=1&per_page=50",
        body=load_fixture("webhooks.json"),
        headers={"x-pagination-total-pages": "1"},
    )
    webhooks = await client.get_project_webhooks(1)
    assert [
        (webhook.id, webhook.target_url, webhook.events) for webhook in webhooks
    ] == [
        (
            2,
            "http://homeassistant.local:8123/api/webhook/abc",
            ["task.created", "task.updated"],
        )
    ]
    responses.assert_called_once_with(
        f"{API}/projects/1/webhooks", "GET", params=PAGE, headers=HEADERS
    )


async def test_create_project_webhook(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test creating a signed webhook."""
    responses.put(
        f"{API}/projects/1/webhooks", body=load_fixture("webhooks.json")[1:-2]
    )
    webhook = await client.create_project_webhook(
        1,
        "http://homeassistant.local:8123/api/webhook/abc",
        ["task.created", "task.updated"],
        secret="s3cret",
    )
    assert webhook.id == 2
    responses.assert_called_once_with(
        f"{API}/projects/1/webhooks",
        METH_PUT,
        json={
            "target_url": "http://homeassistant.local:8123/api/webhook/abc",
            "events": ["task.created", "task.updated"],
            "secret": "s3cret",
        },
        headers=HEADERS,
    )


async def test_create_project_webhook_without_secret(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test creating a webhook without a secret."""
    responses.put(
        f"{API}/projects/1/webhooks", body=load_fixture("webhooks.json")[1:-2]
    )
    await client.create_project_webhook(1, "http://ha.local/hook", ["task.created"])
    responses.assert_called_once_with(
        f"{API}/projects/1/webhooks",
        METH_PUT,
        json={"target_url": "http://ha.local/hook", "events": ["task.created"]},
        headers=HEADERS,
    )


async def test_delete_project_webhook(
    responses: aiointercept, client: VikunjaClient
) -> None:
    """Test deleting a webhook."""
    responses.delete(
        f"{API}/projects/1/webhooks/2", json={"message": "Successfully deleted."}
    )
    await client.delete_project_webhook(1, 2)
    responses.assert_called_once_with(
        f"{API}/projects/1/webhooks/2", METH_DELETE, headers=HEADERS
    )


def test_verify_webhook_signature() -> None:
    """Test checking the signature of a webhook request."""
    signature = hmac.new(b"s3cret", BODY, hashlib.sha256).hexdigest()
    assert verify_webhook_signature("s3cret", BODY, signature)
    assert not verify_webhook_signature("other", BODY, signature)
    assert not verify_webhook_signature("s3cret", BODY + b" ", signature)


def test_webhook_event() -> None:
    """Test reading the body of a webhook request."""
    event = WebhookEvent.from_json(BODY)
    assert event.event_name == "task.updated"
    assert event.time == datetime(2026, 12, 8, 12, tzinfo=UTC)
    assert event.data == {"task": {"id": 2}}
