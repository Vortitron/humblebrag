"""Application credentials for Humblebrag."""

from homeassistant.components.application_credentials import (
    AuthImplementation,
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import config_entry_oauth2_flow

from .const import OAUTH2_AUTHORIZE, OAUTH2_TOKEN


class LinkedInImplementation(AuthImplementation):
    """LinkedIn only issues refresh tokens to approved partners.

    Self-serve tokens live 60 days (posting) or a year (activity), then the
    member signs in again, so a missing refresh token means reauth rather
    than a KeyError.
    """

    async def _async_refresh_token(self, token: dict) -> dict:
        if not token.get("refresh_token"):
            raise ConfigEntryAuthFailed("LinkedIn token expired; sign in again")
        return await super()._async_refresh_token(token)


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> config_entry_oauth2_flow.AbstractOAuth2Implementation:
    """Return the LinkedIn auth implementation."""
    return LinkedInImplementation(
        hass,
        auth_domain,
        credential,
        AuthorizationServer(authorize_url=OAUTH2_AUTHORIZE, token_url=OAUTH2_TOKEN),
    )


async def async_get_description_placeholders(hass: HomeAssistant) -> dict[str, str]:
    """Placeholders for the credentials dialog."""
    return {
        "developer_url": "https://www.linkedin.com/developers/apps",
        "redirect_url": "https://my.home-assistant.io/redirect/oauth",
    }
