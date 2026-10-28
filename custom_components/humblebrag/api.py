"""Small LinkedIn REST client.

Kept free of Home Assistant imports so it can be tested on its own.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import (
    KIND_COMMENT,
    KIND_INVITATION_RECEIVED,
    KIND_INVITATION_SENT,
    KIND_MESSAGE_RECEIVED,
    KIND_MESSAGE_SENT,
    KIND_OTHER,
    KIND_POST_CREATED,
    KIND_REACTION,
    MAX_POST_LENGTH,
)

API_BASE = "https://api.linkedin.com"
# Versioned ("rest/") endpoints need a YYYYMM version, supported for a year.
POSTS_VERSION = "202609"
# The member changelog docs pin this older version.
CHANGELOG_VERSION = "202312"

CHANGELOG_PAGE_SIZE = 50
CHANGELOG_MAX_PAGES = 10
TEXT_SNIPPET_LENGTH = 500


class LinkedInError(Exception):
    """LinkedIn returned an error."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"LinkedIn {status}: {message}")
        self.status = status
        self.message = message


class LinkedInAuthError(LinkedInError):
    """The token is missing, expired or revoked."""


# little text format: these characters mean markup unless escaped, and an
# unescaped "(" is notorious for silently cutting a post short.
_RESERVED = set("\\|{}@[]()<>#*_~")
_HASHTAG = re.compile(r"(?:^|(?<=\s))#(?=\w)")


def escape_little_text(text: str) -> str:
    """Escape text for the commentary field, keeping #hashtags as hashtags."""
    keep = {m.start() for m in _HASHTAG.finditer(text)}
    out = []
    for i, char in enumerate(text):
        if char in _RESERVED and i not in keep:
            out.append("\\")
        out.append(char)
    return "".join(out)


def post_url(urn: str) -> str:
    """Public link for a post URN."""
    return f"https://www.linkedin.com/feed/update/{urn}/"


@dataclass
class Activity:
    """One changelog event, reduced to what automations care about."""

    activity_id: str
    kind: str
    resource: str
    method: str
    processed_at: int
    captured_at: int
    actor: str | None
    actor_name: str | None
    text: str | None
    thread: str | None
    raw: dict[str, Any] = field(repr=False, default_factory=dict)

    def as_event_data(self) -> dict[str, Any]:
        """Data for the Home Assistant bus event."""
        return {
            "kind": self.kind,
            "resource": self.resource,
            "method": self.method,
            "actor": self.actor,
            "actor_name": self.actor_name,
            "text": self.text,
            "thread": self.thread,
            "captured_at": self.captured_at,
            "activity_id": self.activity_id,
        }


def _first_str(obj: Any, *paths: tuple[str, ...]) -> str | None:
    for path in paths:
        cur = obj
        for key in path:
            if not isinstance(cur, dict):
                cur = None
                break
            cur = cur.get(key)
        if isinstance(cur, str) and cur:
            return cur
    return None


def _person_name(obj: Any) -> str | None:
    """Name from a decorated (~) person, in any of LinkedIn's shapes."""
    if not isinstance(obj, dict):
        return None
    if isinstance(obj.get("member~"), dict):
        return _person_name(obj["member~"])
    first = obj.get("localizedFirstName") or _first_str(
        obj, ("firstName", "localized", "en_US")
    )
    last = obj.get("localizedLastName") or _first_str(
        obj, ("lastName", "localized", "en_US")
    )
    if not first and isinstance(obj.get("firstName"), dict):
        localized = obj["firstName"].get("localized") or {}
        first = next(iter(localized.values()), None)
    if not last and isinstance(obj.get("lastName"), dict):
        localized = obj["lastName"].get("localized") or {}
        last = next(iter(localized.values()), None)
    name = " ".join(part for part in (first, last) if part)
    return name or None


def _classify(resource: str, mine: bool) -> str:
    name = resource.lower()
    if "message" in name:
        return KIND_MESSAGE_SENT if mine else KIND_MESSAGE_RECEIVED
    if "invitation" in name:
        return KIND_INVITATION_SENT if mine else KIND_INVITATION_RECEIVED
    if "reaction" in name or "like" in name:
        return KIND_REACTION
    if "comment" in name:
        return KIND_COMMENT
    if name in ("ugcposts", "posts", "shares") or name.endswith("share"):
        return KIND_POST_CREATED
    return KIND_OTHER


def parse_activity(element: dict[str, Any]) -> Activity:
    """Turn a memberChangeLogs element into an Activity."""
    resource = str(element.get("resourceName") or "")
    owner = element.get("owner")
    actor = element.get("actor")
    activity = element.get("activity") or {}
    processed = element.get("processedActivity") or {}
    mine = actor is not None and actor == owner

    text = _first_str(
        activity,
        ("content", "content", "string"),
        ("content", "fallback"),
        ("message", "text"),
        ("commentary",),
        ("text",),
        (
            "specificContent",
            "com.linkedin.ugc.ShareContent",
            "shareCommentary",
            "text",
        ),
    )
    if text and len(text) > TEXT_SNIPPET_LENGTH:
        text = text[: TEXT_SNIPPET_LENGTH - 1] + "…"

    actor_name = None
    for key in ("actor~", "author~", "inviter~", "from~"):
        if actor_name := _person_name(processed.get(key)):
            break

    return Activity(
        activity_id=str(element.get("activityId") or element.get("id")),
        kind=_classify(resource, mine),
        resource=resource,
        method=str(element.get("method") or ""),
        processed_at=int(element.get("processedAt") or 0),
        captured_at=int(element.get("capturedAt") or 0),
        actor=actor,
        actor_name=actor_name,
        text=text,
        thread=activity.get("thread") if isinstance(activity, dict) else None,
        raw=element,
    )


class LinkedInClient:
    """Calls LinkedIn with a token fetched fresh for every request."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        get_token: Callable[[], Awaitable[str]],
    ) -> None:
        self._session = session
        self._get_token = get_token

    async def _request(
        self,
        method: str,
        path: str,
        *,
        version: str | None = POSTS_VERSION,
        params: dict[str, Any] | None = None,
        json: Any = None,
    ) -> aiohttp.ClientResponse:
        headers = {
            "Authorization": f"Bearer {await self._get_token()}",
            "X-Restli-Protocol-Version": "2.0.0",
        }
        if version:
            headers["LinkedIn-Version"] = version
        resp = await self._session.request(
            method, f"{API_BASE}{path}", headers=headers, params=params, json=json
        )
        if resp.status >= 400:
            try:
                body = await resp.json(content_type=None)
                message = body.get("message") or str(body)
            except (ValueError, aiohttp.ClientError, AttributeError):
                message = await resp.text()
            error = LinkedInAuthError if resp.status == 401 else LinkedInError
            raise error(resp.status, message)
        return resp

    async def async_userinfo(self) -> dict[str, Any]:
        """OpenID Connect userinfo: sub, name, picture, locale."""
        resp = await self._request("GET", "/v2/userinfo", version=None)
        return await resp.json()

    async def async_upload_image(
        self, owner: str, data: bytes, content_type: str = "image/jpeg"
    ) -> str:
        """Upload an image owned by owner and return its urn:li:image."""
        resp = await self._request(
            "POST",
            "/rest/images",
            params={"action": "initializeUpload"},
            json={"initializeUploadRequest": {"owner": owner}},
        )
        value = (await resp.json())["value"]
        put = await self._session.put(
            value["uploadUrl"],
            data=data,
            headers={
                "Authorization": f"Bearer {await self._get_token()}",
                "Content-Type": content_type,
            },
        )
        if put.status >= 400:
            raise LinkedInError(put.status, await put.text())
        return value["image"]

    async def async_create_post(
        self,
        author: str,
        text: str,
        *,
        visibility: str,
        image: str | None = None,
        alt_text: str | None = None,
    ) -> str:
        """Publish a post and return its URN."""
        commentary = escape_little_text(text.strip())
        if len(commentary) > MAX_POST_LENGTH:
            raise LinkedInError(400, f"Post is longer than {MAX_POST_LENGTH} characters")
        body: dict[str, Any] = {
            "author": author,
            "commentary": commentary,
            "visibility": visibility,
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }
        if image:
            media: dict[str, Any] = {"id": image}
            if alt_text:
                media["altText"] = alt_text
            body["content"] = {"media": media}
        resp = await self._request("POST", "/rest/posts", json=body)
        return resp.headers.get("x-restli-id", "")

    async def async_delete_post(self, urn: str) -> None:
        """Delete a post this member authored."""
        await self._request("DELETE", f"/rest/posts/{quote(urn, safe='')}")

    async def async_enable_changelog(self) -> str:
        """Make sure LinkedIn is archiving this member's activity.

        Returns the member URN the token belongs to.
        """
        resp = await self._request(
            "GET",
            "/rest/memberAuthorizations",
            version=CHANGELOG_VERSION,
            params={"q": "memberAndApplication"},
        )
        elements = (await resp.json()).get("elements") or []
        if not elements:
            await self._request(
                "POST",
                "/rest/memberAuthorizations",
                version=CHANGELOG_VERSION,
                json={},
            )
            resp = await self._request(
                "GET",
                "/rest/memberAuthorizations",
                version=CHANGELOG_VERSION,
                params={"q": "memberAndApplication"},
            )
            elements = (await resp.json()).get("elements") or []
        if not elements:
            raise LinkedInError(404, "LinkedIn did not enable the activity changelog")
        return elements[0]["memberComplianceAuthorizationKey"]["member"]

    async def async_changelog(self, start_time: int) -> list[Activity]:
        """Every changelog event processed since start_time (epoch ms)."""
        activities: list[Activity] = []
        for page in range(CHANGELOG_MAX_PAGES):
            resp = await self._request(
                "GET",
                "/rest/memberChangeLogs",
                version=CHANGELOG_VERSION,
                params={
                    "q": "memberAndApplication",
                    "startTime": start_time,
                    "count": CHANGELOG_PAGE_SIZE,
                    "start": page * CHANGELOG_PAGE_SIZE,
                },
            )
            elements = (await resp.json()).get("elements") or []
            activities.extend(parse_activity(e) for e in elements)
            if len(elements) < CHANGELOG_PAGE_SIZE:
                break
        return activities
