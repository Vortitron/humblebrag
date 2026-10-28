"""Config flow for Humblebrag."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_TOKEN
from homeassistant.core import callback
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
)

from .api import LinkedInClient, LinkedInError
from .const import (
    CONF_KIND,
    CONF_PERSON_URN,
    CONF_SCAN_MINUTES,
    CONF_VISIBILITY,
    DEFAULT_SCAN_MINUTES,
    DEFAULT_VISIBILITY,
    DOMAIN,
    KIND_ACTIVITY,
    KIND_POST,
    MIN_SCAN_MINUTES,
    SCOPES,
    VISIBILITIES,
)


class OAuth2FlowHandler(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN
):
    """Sign in to LinkedIn for posting, or for reading your own activity."""

    DOMAIN = DOMAIN
    VERSION = 1

    _kind: str = KIND_POST

    @property
    def logger(self) -> logging.Logger:
        """Return logger."""
        return logging.getLogger(__name__)

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        """Ask only for the scopes this kind of entry's app was granted."""
        return {"scope": " ".join(SCOPES[self._kind])}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what this LinkedIn app is for."""
        return self.async_show_menu(step_id="user", menu_options=[KIND_POST, KIND_ACTIVITY])

    async def async_step_post(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Post as me (Share on LinkedIn app)."""
        self._kind = KIND_POST
        return await self.async_step_pick_implementation()

    async def async_step_activity(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Read my own activity (Member Data Portability app)."""
        self._kind = KIND_ACTIVITY
        return await self.async_step_pick_implementation()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """LinkedIn tokens expire (60 days for posting, a year for activity)."""
        self._kind = entry_data[CONF_KIND]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm signing in again."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_pick_implementation()

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Find out whose token this is, then create or update the entry."""
        token = data[CONF_TOKEN][CONF_ACCESS_TOKEN]

        async def get_token() -> str:
            return token

        client = LinkedInClient(async_get_clientsession(self.hass), get_token)
        try:
            if self._kind == KIND_POST:
                info = await client.async_userinfo()
                person_urn = f"urn:li:person:{info['sub']}"
                title = info.get("name") or "LinkedIn"
            else:
                person_urn = await client.async_enable_changelog()
                title = "LinkedIn activity"
        except LinkedInError as err:
            self.logger.warning("LinkedIn refused the new token: %s", err)
            return self.async_abort(
                reason="linkedin_error", description_placeholders={"error": str(err)}
            )

        await self.async_set_unique_id(f"{self._kind}_{person_urn}")
        data = {**data, CONF_KIND: self._kind, CONF_PERSON_URN: person_urn}

        if self.source == SOURCE_REAUTH:
            self._abort_if_unique_id_mismatch(reason="wrong_account")
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data=data
            )
        self._abort_if_unique_id_configured()
        if self._kind == KIND_POST:
            title = f"{title} (posting)"
        return self.async_create_entry(title=title, data=data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> HumblebragOptionsFlow:
        """Options."""
        return HumblebragOptionsFlow()


class HumblebragOptionsFlow(OptionsFlowWithReload):
    """Default visibility for posts, poll interval for activity."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        options = self.config_entry.options
        if self.config_entry.data[CONF_KIND] == KIND_POST:
            schema = vol.Schema(
                {
                    vol.Required(
                        CONF_VISIBILITY,
                        default=options.get(CONF_VISIBILITY, DEFAULT_VISIBILITY),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=VISIBILITIES, translation_key=CONF_VISIBILITY
                        )
                    )
                }
            )
        else:
            schema = vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_MINUTES,
                        default=options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_MINUTES,
                            max=240,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="min",
                        )
                    )
                }
            )
        return self.async_show_form(step_id="init", data_schema=schema)
