"""Fixtures."""

import time

import pytest
from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.humblebrag.const import (
    CONF_KIND,
    CONF_PERSON_URN,
    DOMAIN,
    KIND_ACTIVITY,
    KIND_POST,
)

ME = "urn:li:person:me123"
AUTH_DOMAIN = "linkedin-app"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield


@pytest.fixture
async def credentials(hass: HomeAssistant) -> None:
    """A LinkedIn app's client id and secret."""
    assert await async_setup_component(hass, "application_credentials", {})
    await async_import_client_credential(
        hass, DOMAIN, ClientCredential("client-id", "client-secret"), AUTH_DOMAIN
    )


def _token(expires_in: int = 5184000) -> dict:
    return {
        "access_token": "token-abc",
        "token_type": "Bearer",
        "expires_in": expires_in,
        "expires_at": time.time() + expires_in,
        "scope": "openid profile w_member_social",
    }


@pytest.fixture
def post_entry() -> MockConfigEntry:
    """A posting entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Test Person (posting)",
        unique_id=f"{KIND_POST}_{ME}",
        data={
            "auth_implementation": AUTH_DOMAIN,
            "token": _token(),
            CONF_KIND: KIND_POST,
            CONF_PERSON_URN: ME,
        },
    )


@pytest.fixture
def activity_entry() -> MockConfigEntry:
    """An activity entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="LinkedIn activity",
        unique_id=f"{KIND_ACTIVITY}_{ME}",
        data={
            "auth_implementation": AUTH_DOMAIN,
            "token": _token(),
            CONF_KIND: KIND_ACTIVITY,
            CONF_PERSON_URN: ME,
        },
    )


@pytest.fixture
def expired_post_entry(post_entry: MockConfigEntry) -> MockConfigEntry:
    """A posting entry whose 60 days are up."""
    data = dict(post_entry.data)
    data["token"] = {**_token(), "expires_at": time.time() - 60}
    return MockConfigEntry(
        domain=DOMAIN,
        title=post_entry.title,
        unique_id=post_entry.unique_id,
        data=data,
    )
