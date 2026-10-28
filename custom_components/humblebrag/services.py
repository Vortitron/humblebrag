"""The post and brag actions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv

from .api import LinkedInError, post_url
from .const import (
    CONF_KIND,
    CONF_VISIBILITY,
    DEFAULT_VISIBILITY,
    DOMAIN,
    KIND_POST,
    MAX_POST_LENGTH,
    STYLE_BROETRY,
    STYLE_GRATEFUL,
    STYLE_HUMBLEBRAG,
    STYLE_PLAIN,
    STYLE_THOUGHT_LEADER,
    STYLES,
    VISIBILITIES,
)

if TYPE_CHECKING:
    from . import HumblebragConfigEntry

SERVICE_POST = "post"
SERVICE_BRAG = "brag"

ATTR_MESSAGE = "message"
ATTR_VISIBILITY = "visibility"
ATTR_IMAGE_ENTITY = "image_entity"
ATTR_ALT_TEXT = "alt_text"
ATTR_FACT = "fact"
ATTR_STYLE = "style"
ATTR_AI_TASK_ENTITY = "ai_task_entity"
ATTR_PUBLISH = "publish"

_COMMON = {
    vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
    vol.Optional(ATTR_VISIBILITY): vol.In(VISIBILITIES),
    vol.Optional(ATTR_IMAGE_ENTITY): cv.entity_domain(["camera", "image"]),
    vol.Optional(ATTR_ALT_TEXT): cv.string,
}

POST_SCHEMA = vol.Schema(
    {**_COMMON, vol.Required(ATTR_MESSAGE): vol.All(cv.string, vol.Length(min=1))}
)

BRAG_SCHEMA = vol.Schema(
    {
        **_COMMON,
        vol.Required(ATTR_FACT): vol.All(cv.string, vol.Length(min=1)),
        vol.Optional(ATTR_STYLE, default=STYLE_HUMBLEBRAG): vol.In(STYLES),
        vol.Optional(ATTR_AI_TASK_ENTITY): cv.entity_domain("ai_task"),
        vol.Optional(ATTR_PUBLISH, default=False): cv.boolean,
    }
)

_STYLE_BRIEFS = {
    STYLE_HUMBLEBRAG: (
        "an over-earnest LinkedIn influencer humblebragging. Open with a one-line "
        "hook, keep lines short, draw one grand professional lesson from it, and "
        "end by asking the reader a question such as 'Agree?'"
    ),
    STYLE_THOUGHT_LEADER: (
        "a self-appointed thought leader. Turn it into a numbered list of three "
        "'lessons' about leadership, resilience or innovation"
    ),
    STYLE_GRATEFUL: (
        "someone who is 'humbled and grateful' and thanks an implausible list of "
        "people and appliances for making it possible"
    ),
    STYLE_BROETRY: (
        "LinkedIn broetry: one short sentence per line, dramatic pauses, a twist "
        "near the end"
    ),
    STYLE_PLAIN: "a friendly, plain-spoken person sharing a small update",
}


def build_instructions(fact: str, style: str, has_image: bool) -> str:
    """The AI task prompt for a brag."""
    image_line = (
        " An image from the house is attached; you may refer to what it shows."
        if has_image
        else ""
    )
    return (
        "You are a smart home writing a LinkedIn post about yourself, in the "
        f"voice of {_STYLE_BRIEFS[style]}.{image_line}\n"
        f"The fact to post about: {fact}\n"
        "Rules: use only the numbers and details in the fact and never invent "
        "others; do not name the people who live here or say where the house "
        "is; at most two emojis; two to four hashtags at the end; no more than "
        "900 characters. Reply with the post text only."
    )


def _entry(hass: HomeAssistant, call: ServiceCall) -> HumblebragConfigEntry:
    entry_id = call.data[ATTR_CONFIG_ENTRY_ID]
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_found",
            translation_placeholders={"entry_id": entry_id},
        )
    if entry.data[CONF_KIND] != KIND_POST:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_a_posting_entry"
        )
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_not_loaded"
        )
    return entry


async def _fetch_image(hass: HomeAssistant, entity_id: str) -> tuple[bytes, str]:
    if entity_id.startswith("camera."):
        from homeassistant.components.camera import async_get_image
    else:
        from homeassistant.components.image import async_get_image
    image = await async_get_image(hass, entity_id)
    return image.content, image.content_type


async def async_publish(
    hass: HomeAssistant,
    entry: HumblebragConfigEntry,
    text: str,
    *,
    visibility: str | None = None,
    image_entity: str | None = None,
    alt_text: str | None = None,
) -> str:
    """Post as the entry's member and return the post URN."""
    data = entry.runtime_data
    visibility = visibility or entry.options.get(CONF_VISIBILITY, DEFAULT_VISIBILITY)
    try:
        image = None
        if image_entity:
            content, content_type = await _fetch_image(hass, image_entity)
            image = await data.client.async_upload_image(
                data.person_urn, content, content_type
            )
        return await data.client.async_create_post(
            data.person_urn,
            text,
            visibility=visibility,
            image=image,
            alt_text=alt_text,
        )
    except ConfigEntryAuthFailed as err:
        entry.async_start_reauth(hass)
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="reauth_needed"
        ) from err
    except LinkedInError as err:
        if err.status == 401:
            entry.async_start_reauth(hass)
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="linkedin_error",
            translation_placeholders={"error": str(err)},
        ) from err


async def _async_post(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call)
    urn = await async_publish(
        call.hass,
        entry,
        call.data[ATTR_MESSAGE],
        visibility=call.data.get(ATTR_VISIBILITY),
        image_entity=call.data.get(ATTR_IMAGE_ENTITY),
        alt_text=call.data.get(ATTR_ALT_TEXT),
    )
    return {"post_urn": urn, "url": post_url(urn)}


async def _async_brag(call: ServiceCall) -> ServiceResponse:
    hass = call.hass
    entry = _entry(hass, call)
    image_entity = call.data.get(ATTR_IMAGE_ENTITY)

    task: dict[str, Any] = {
        "task_name": "LinkedIn humblebrag",
        "instructions": build_instructions(
            call.data[ATTR_FACT], call.data[ATTR_STYLE], bool(image_entity)
        ),
    }
    if ai_entity := call.data.get(ATTR_AI_TASK_ENTITY):
        task["entity_id"] = ai_entity
    if image_entity:
        task["attachments"] = [
            {
                "media_content_id": f"media-source://{image_entity.split('.')[0]}/{image_entity}",
                "media_content_type": "image/jpeg",
            }
        ]
    if "ai_task" not in hass.config.components:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="no_ai_task"
        )
    result = await hass.services.async_call(
        "ai_task", "generate_data", task, blocking=True, return_response=True
    )
    text = str((result or {}).get("data") or "").strip().strip('"').strip()
    if not text:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="empty_brag"
        )
    text = text[:MAX_POST_LENGTH]

    response: dict[str, Any] = {"text": text}
    if call.data[ATTR_PUBLISH]:
        urn = await async_publish(
            hass,
            entry,
            text,
            visibility=call.data.get(ATTR_VISIBILITY),
            image_entity=image_entity,
            alt_text=call.data.get(ATTR_ALT_TEXT),
        )
        response.update(post_urn=urn, url=post_url(urn))
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_POST,
        _async_post,
        schema=POST_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BRAG,
        _async_brag,
        schema=BRAG_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
