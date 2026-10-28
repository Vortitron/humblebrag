"""Polls the member changelog and turns it into Home Assistant events."""

from __future__ import annotations

import logging
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Activity, LinkedInAuthError, LinkedInClient, LinkedInError
from .const import (
    ACTIVITY_WINDOW,
    CONF_SCAN_MINUTES,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    EVENT_ACTIVITY,
    KIND_MESSAGE_RECEIVED,
)

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SEEN_LIMIT = 1000


@dataclass
class ActivityData:
    """What the entities read after each poll."""

    counts: Counter[str] = field(default_factory=Counter)
    new: list[Activity] = field(default_factory=list)
    last_message: Activity | None = None


class ActivityCoordinator(DataUpdateCoordinator[ActivityData]):
    """Fetches the last 24 hours of activity; fires only what is new."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: LinkedInClient
    ) -> None:
        """Initialise."""
        minutes = entry.options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} activity",
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client
        self._store: Store[dict] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.cursor"
        )
        # Everything processed at or before the cursor has been announced.
        self._cursor: int | None = None
        # Replays of one activity share an activityId; never announce twice.
        self._seen: deque[str] = deque(maxlen=SEEN_LIMIT)
        self._last_message: Activity | None = None

    async def _async_setup(self) -> None:
        stored = await self._store.async_load() or {}
        self._cursor = stored.get("cursor")
        self._seen.extend(stored.get("seen", []))
        if self._cursor is None:
            # A fresh install should not replay the last day as new events.
            self._cursor = int(time.time() * 1000)

    async def _async_update_data(self) -> ActivityData:
        window_start = int(time.time() * 1000 - ACTIVITY_WINDOW.total_seconds() * 1000)
        try:
            activities = await self.client.async_changelog(window_start)
        except LinkedInAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except LinkedInError as err:
            raise UpdateFailed(str(err)) from err

        activities.sort(key=lambda a: a.processed_at)
        assert self._cursor is not None
        new = [
            a
            for a in activities
            if a.processed_at > self._cursor and a.activity_id not in self._seen
        ]
        for activity in new:
            self._seen.append(activity.activity_id)
            self.hass.bus.async_fire(EVENT_ACTIVITY, activity.as_event_data())
        if activities:
            self._cursor = max(self._cursor, activities[-1].processed_at)
            await self._store.async_save(
                {"cursor": self._cursor, "seen": list(self._seen)}
            )

        for activity in activities:
            if activity.kind == KIND_MESSAGE_RECEIVED:
                self._last_message = activity

        return ActivityData(
            counts=Counter(a.kind for a in activities),
            new=new,
            last_message=self._last_message,
        )
