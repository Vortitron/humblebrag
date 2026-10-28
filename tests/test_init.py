"""Setup, the actions, and the activity poller."""

import time
from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.humblebrag.const import DOMAIN, EVENT_ACTIVITY

from .conftest import ME

POSTS = "https://api.linkedin.com/rest/posts"
CHANGELOG = "https://api.linkedin.com/rest/memberChangeLogs"


def _posted_body(aioclient_mock: AiohttpClientMocker) -> dict[str, Any]:
    calls = [c for c in aioclient_mock.mock_calls if str(c[1]) == POSTS]
    assert len(calls) == 1
    return calls[0][2]


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("credentials")
async def test_expired_token_starts_reauth(
    hass: HomeAssistant, expired_post_entry: MockConfigEntry
) -> None:
    """No refresh tokens for self-serve apps: an expired token means reauth."""
    await _setup(hass, expired_post_entry)
    assert expired_post_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]


@pytest.mark.usefixtures("credentials")
async def test_post_action(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, post_entry: MockConfigEntry
) -> None:
    """Text is escaped, defaults to connections only, and the URL comes back."""
    aioclient_mock.post(POSTS, status=201, headers={"x-restli-id": "urn:li:share:42"})
    await _setup(hass, post_entry)

    response = await hass.services.async_call(
        DOMAIN,
        "post",
        {"config_entry_id": post_entry.entry_id, "message": "Heat pump (COP 4) #energy"},
        blocking=True,
        return_response=True,
    )
    assert response == {
        "post_urn": "urn:li:share:42",
        "url": "https://www.linkedin.com/feed/update/urn:li:share:42/",
    }
    body = _posted_body(aioclient_mock)
    assert body["author"] == ME
    assert body["commentary"] == "Heat pump \\(COP 4\\) #energy"
    assert body["visibility"] == "CONNECTIONS"
    assert body["lifecycleState"] == "PUBLISHED"
    assert "content" not in body


@pytest.mark.usefixtures("credentials")
async def test_notify_entity_posts(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, post_entry: MockConfigEntry
) -> None:
    """notify.send_message publishes with the title on top."""
    aioclient_mock.post(POSTS, status=201, headers={"x-restli-id": "urn:li:share:1"})
    await _setup(hass, post_entry)

    entity_id = next(
        s.entity_id for s in hass.states.async_all("notify") if "post" in s.entity_id
    )
    await hass.services.async_call(
        "notify",
        "send_message",
        {"entity_id": entity_id, "title": "Big news", "message": "The dishwasher finished."},
        blocking=True,
    )
    assert _posted_body(aioclient_mock)["commentary"] == "Big news\n\nThe dishwasher finished."


@pytest.mark.usefixtures("credentials")
async def test_linkedin_error_surfaces(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, post_entry: MockConfigEntry
) -> None:
    """A refused post is an error the automation trace shows."""
    aioclient_mock.post(POSTS, status=403, json={"message": "ACCESS_DENIED"})
    await _setup(hass, post_entry)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN,
            "post",
            {"config_entry_id": post_entry.entry_id, "message": "hi"},
            blocking=True,
        )


def _fake_ai_task(hass: HomeAssistant, reply: str) -> list[ServiceCall]:
    calls: list[ServiceCall] = []

    async def generate(call: ServiceCall) -> dict[str, Any]:
        calls.append(call)
        return {"conversation_id": "c", "data": reply}

    hass.config.components.add("ai_task")
    hass.services.async_register(
        "ai_task", "generate_data", generate, supports_response=SupportsResponse.ONLY
    )
    return calls


@pytest.mark.usefixtures("credentials")
async def test_brag_returns_text_without_posting(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, post_entry: MockConfigEntry
) -> None:
    """publish defaults to off, so nothing reaches LinkedIn."""
    await _setup(hass, post_entry)
    calls = _fake_ai_task(hass, '"I made 42 kWh. Agree? #solar"')

    response = await hass.services.async_call(
        DOMAIN,
        "brag",
        {"config_entry_id": post_entry.entry_id, "fact": "Solar made 42 kWh"},
        blocking=True,
        return_response=True,
    )
    assert response == {"text": "I made 42 kWh. Agree? #solar"}
    assert "Solar made 42 kWh" in calls[0].data["instructions"]
    assert "never invent" in calls[0].data["instructions"]
    assert not any(str(c[1]) == POSTS for c in aioclient_mock.mock_calls)


@pytest.mark.usefixtures("credentials")
async def test_brag_publish(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, post_entry: MockConfigEntry
) -> None:
    """With publish on, the generated text is posted."""
    aioclient_mock.post(POSTS, status=201, headers={"x-restli-id": "urn:li:share:7"})
    await _setup(hass, post_entry)
    _fake_ai_task(hass, "Grateful. #home")

    response = await hass.services.async_call(
        DOMAIN,
        "brag",
        {
            "config_entry_id": post_entry.entry_id,
            "fact": "The fridge door was closed all day",
            "style": "grateful",
            "publish": True,
            "visibility": "PUBLIC",
        },
        blocking=True,
        return_response=True,
    )
    assert response["post_urn"] == "urn:li:share:7"
    body = _posted_body(aioclient_mock)
    assert body["commentary"] == "Grateful. #home"
    assert body["visibility"] == "PUBLIC"


@pytest.mark.usefixtures("credentials")
async def test_actions_refuse_activity_entries(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    activity_entry: MockConfigEntry,
) -> None:
    """An activity sign-in has no posting scope."""
    aioclient_mock.get(CHANGELOG, json={"elements": []})
    await _setup(hass, activity_entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "post",
            {"config_entry_id": activity_entry.entry_id, "message": "hi"},
            blocking=True,
        )


def _message(activity_id: str, processed_at: int, text: str = "Exciting opportunity") -> dict:
    return {
        "owner": ME,
        "actor": "urn:li:person:recruiter",
        "resourceName": "messages",
        "method": "CREATE",
        "activityId": activity_id,
        "processedAt": processed_at,
        "capturedAt": processed_at,
        "activity": {"content": {"content": {"string": text}}},
        "processedActivity": {
            "author~": {"localizedFirstName": "Jo", "localizedLastName": "Recruiter"}
        },
    }


@pytest.mark.usefixtures("credentials")
async def test_activity_fires_new_events_once(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    activity_entry: MockConfigEntry,
) -> None:
    """Old events count but do not fire; new ones fire exactly once."""
    now = int(time.time() * 1000)
    aioclient_mock.get(CHANGELOG, json={"elements": [_message("old", now - 3600_000)]})
    events = async_capture_events(hass, EVENT_ACTIVITY)
    await _setup(hass, activity_entry)

    assert events == []
    counts = {
        s.entity_id: s.state
        for s in hass.states.async_all("sensor")
        if "messages_received" in s.entity_id
    }
    assert list(counts.values()) == ["1"]

    coordinator = activity_entry.runtime_data.coordinator
    aioclient_mock.clear_requests()
    page = {"elements": [_message("old", now - 3600_000), _message("new", now + 5000)]}
    aioclient_mock.get(CHANGELOG, json=page)
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["kind"] == "message_received"
    assert events[0].data["actor_name"] == "Jo Recruiter"
    assert events[0].data["text"] == "Exciting opportunity"

    event_state = next(
        s for s in hass.states.async_all("event") if s.entity_id.endswith("activity")
    )
    assert event_state.attributes["event_type"] == "message_received"
    # Message text must not reach the recorder through entity attributes.
    assert "Exciting opportunity" not in str(event_state.attributes)

    # The same activity replayed by LinkedIn later does not fire again.
    aioclient_mock.clear_requests()
    page["elements"].append({**_message("new", now + 9000)})
    aioclient_mock.get(CHANGELOG, json=page)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert len(events) == 1


@pytest.mark.usefixtures("credentials")
async def test_activity_auth_failure_starts_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    activity_entry: MockConfigEntry,
) -> None:
    """A revoked token on poll asks the user to sign in again."""
    aioclient_mock.get(CHANGELOG, status=401, json={"message": "Revoked"})
    await _setup(hass, activity_entry)
    assert activity_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]
