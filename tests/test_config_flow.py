"""Config flow: both kinds of sign-in, and reauth."""

from urllib.parse import parse_qs, urlparse

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.humblebrag.const import DOMAIN, OAUTH2_TOKEN

from .conftest import ME

REDIRECT = "https://example.com/auth/external/callback"
TOKEN_RESPONSE = {
    "access_token": "new-token",
    "expires_in": 5184000,
    "scope": "openid,profile,w_member_social",
    "token_type": "Bearer",
}


async def _sign_in(hass, hass_client_no_auth, result) -> tuple[dict, list[str]]:
    """Follow the external step; return the result and the requested scopes."""
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    state = config_entry_oauth2_flow._encode_jwt(
        hass, {"flow_id": result["flow_id"], "redirect_uri": REDIRECT}
    )
    scopes = parse_qs(urlparse(result["url"]).query)["scope"][0].split(" ")
    client = await hass_client_no_auth()
    resp = await client.get(f"/auth/external/callback?code=abcd&state={state}")
    assert resp.status == 200
    return await hass.config_entries.flow.async_configure(result["flow_id"]), scopes


@pytest.mark.usefixtures("current_request_with_host", "credentials")
async def test_post_flow(
    hass: HomeAssistant, hass_client_no_auth, aioclient_mock: AiohttpClientMocker
) -> None:
    """Posting asks for w_member_social and names the entry after the member."""
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(
        "https://api.linkedin.com/v2/userinfo",
        json={"sub": "me123", "name": "Test Person"},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "post"}
    )
    result, scopes = await _sign_in(hass, hass_client_no_auth, result)

    assert scopes == ["openid", "profile", "w_member_social"]
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Person (posting)"
    assert result["data"]["person_urn"] == ME
    assert result["data"]["kind"] == "post"
    assert result["result"].unique_id == f"post_{ME}"


@pytest.mark.usefixtures("current_request_with_host", "credentials")
async def test_activity_flow_enables_changelog(
    hass: HomeAssistant, hass_client_no_auth, aioclient_mock: AiohttpClientMocker
) -> None:
    """Activity asks only for the DMA scope and turns the changelog on."""
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(
        "https://api.linkedin.com/rest/memberAuthorizations",
        json={
            "elements": [
                {
                    "memberComplianceAuthorizationKey": {
                        "developerApplication": "urn:li:developerApplication:1",
                        "member": ME,
                    },
                    "memberComplianceScopes": ["DMA"],
                }
            ]
        },
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "activity"}
    )
    result, scopes = await _sign_in(hass, hass_client_no_auth, result)

    assert scopes == ["r_dma_portability_self_serve"]
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["kind"] == "activity"
    assert result["result"].unique_id == f"activity_{ME}"


@pytest.mark.usefixtures("current_request_with_host", "credentials")
async def test_linkedin_refuses_token(
    hass: HomeAssistant, hass_client_no_auth, aioclient_mock: AiohttpClientMocker
) -> None:
    """A token without the product's scope aborts with LinkedIn's reason."""
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(
        "https://api.linkedin.com/v2/userinfo",
        status=403,
        json={"message": "Not enough permissions"},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "post"}
    )
    result, _ = await _sign_in(hass, hass_client_no_auth, result)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "linkedin_error"
    assert "Not enough permissions" in result["description_placeholders"]["error"]


@pytest.mark.usefixtures("current_request_with_host", "credentials")
async def test_reauth_updates_token(
    hass: HomeAssistant,
    hass_client_no_auth,
    aioclient_mock: AiohttpClientMocker,
    post_entry: MockConfigEntry,
) -> None:
    """After 60 days the same member signs in again; the token is replaced."""
    post_entry.add_to_hass(hass)
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(
        "https://api.linkedin.com/v2/userinfo",
        json={"sub": "me123", "name": "Test Person"},
    )
    result = await post_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result, scopes = await _sign_in(hass, hass_client_no_auth, result)

    assert scopes == ["openid", "profile", "w_member_social"]
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert post_entry.data["token"]["access_token"] == "new-token"


@pytest.mark.usefixtures("current_request_with_host", "credentials")
async def test_reauth_wrong_account(
    hass: HomeAssistant,
    hass_client_no_auth,
    aioclient_mock: AiohttpClientMocker,
    post_entry: MockConfigEntry,
) -> None:
    """Signing in as someone else does not hijack the entry."""
    post_entry.add_to_hass(hass)
    aioclient_mock.post(OAUTH2_TOKEN, json=TOKEN_RESPONSE)
    aioclient_mock.get(
        "https://api.linkedin.com/v2/userinfo",
        json={"sub": "someone-else", "name": "Other"},
    )
    result = await post_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result, _ = await _sign_in(hass, hass_client_no_auth, result)
    assert result["reason"] == "wrong_account"
    assert post_entry.data["token"]["access_token"] == "token-abc"
