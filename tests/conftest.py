"""Asynchronous Python client for Vikunja."""

from collections.abc import AsyncGenerator

import aiohttp
from aiointercept import aiointercept
import pytest

from aiovikunja import VikunjaClient
from syrupy import SnapshotAssertion

from .const import TOKEN, URL
from .syrupy import VikunjaSnapshotExtension


@pytest.fixture(name="snapshot")
def snapshot_assertion(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Return snapshot assertion fixture with the Vikunja extension."""
    return snapshot.use_extension(VikunjaSnapshotExtension)


@pytest.fixture
async def client() -> AsyncGenerator[VikunjaClient]:
    """Return a Vikunja client."""
    async with (
        aiohttp.ClientSession() as session,
        VikunjaClient(URL, TOKEN, session=session) as vikunja_client,
    ):
        yield vikunja_client


@pytest.fixture(name="responses")
async def aiointercept_fixture() -> AsyncGenerator[aiointercept]:
    """Return aiointercept fixture."""
    async with aiointercept(mock_external_urls=True) as mocked_responses:
        yield mocked_responses
