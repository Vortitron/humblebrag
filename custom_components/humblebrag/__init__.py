"""Humblebrag: LinkedIn for your house."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ACCESS_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import LinkedInClient
from .const import CONF_KIND, CONF_PERSON_URN, DOMAIN, KIND_ACTIVITY
from .coordinator import ActivityCoordinator
from .services import async_setup_services

POST_PLATFORMS = [Platform.NOTIFY, Platform.SENSOR]
ACTIVITY_PLATFORMS = [Platform.EVENT, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class HumblebragData:
    """Per-entry runtime data."""

    kind: str
    person_urn: str
    client: LinkedInClient
    oauth: config_entry_oauth2_flow.OAuth2Session
    coordinator: ActivityCoordinator | None = None


type HumblebragConfigEntry = ConfigEntry[HumblebragData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions once, whatever entries exist."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HumblebragConfigEntry) -> bool:
    """Set up one LinkedIn sign-in."""
    try:
        implementation = (
            await config_entry_oauth2_flow.async_get_config_entry_implementation(
                hass, entry
            )
        )
    except ValueError as err:
        # The application credential was deleted.
        raise ConfigEntryNotReady(str(err)) from err
    oauth = config_entry_oauth2_flow.OAuth2Session(hass, entry, implementation)

    async def get_token() -> str:
        # Raises ConfigEntryAuthFailed once the token has run out.
        await oauth.async_ensure_token_valid()
        return oauth.token[CONF_ACCESS_TOKEN]

    if not oauth.valid_token:
        raise ConfigEntryAuthFailed("LinkedIn token expired; sign in again")

    client = LinkedInClient(async_get_clientsession(hass), get_token)
    kind = entry.data[CONF_KIND]
    entry.runtime_data = HumblebragData(
        kind=kind,
        person_urn=entry.data[CONF_PERSON_URN],
        client=client,
        oauth=oauth,
    )

    if kind == KIND_ACTIVITY:
        coordinator = ActivityCoordinator(hass, entry, client)
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data.coordinator = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, ACTIVITY_PLATFORMS)
    else:
        await hass.config_entries.async_forward_entry_setups(entry, POST_PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HumblebragConfigEntry) -> bool:
    """Unload."""
    platforms = (
        ACTIVITY_PLATFORMS if entry.data[CONF_KIND] == KIND_ACTIVITY else POST_PLATFORMS
    )
    return await hass.config_entries.async_unload_platforms(entry, platforms)
