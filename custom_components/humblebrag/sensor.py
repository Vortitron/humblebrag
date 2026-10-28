"""Sensors: token expiry, and 24-hour activity counts."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import HumblebragConfigEntry
from .const import (
    KIND_COMMENT,
    KIND_INVITATION_RECEIVED,
    KIND_MESSAGE_RECEIVED,
    KIND_POST_CREATED,
    KIND_REACTION,
)
from .coordinator import ActivityCoordinator
from .entity import HumblebragEntity

PARALLEL_UPDATES = 0

COUNTED_KINDS = [
    KIND_MESSAGE_RECEIVED,
    KIND_INVITATION_RECEIVED,
    KIND_REACTION,
    KIND_COMMENT,
    KIND_POST_CREATED,
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HumblebragConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    entities: list[SensorEntity] = [TokenExpirySensor(entry)]
    if (coordinator := entry.runtime_data.coordinator) is not None:
        entities.extend(
            ActivityCountSensor(entry, coordinator, kind) for kind in COUNTED_KINDS
        )
        entities.append(LastMessageSensor(entry, coordinator))
    async_add_entities(entities)


class TokenExpirySensor(HumblebragEntity, SensorEntity):
    """When the 60-day token runs out, for a reminder automation."""

    _attr_translation_key = "token_expires"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: HumblebragConfigEntry) -> None:
        """Initialise."""
        super().__init__(entry, "token_expires")

    @property
    def native_value(self) -> datetime | None:
        """Expiry of the current token."""
        expires_at = self._entry.runtime_data.oauth.token.get("expires_at")
        return dt_util.utc_from_timestamp(expires_at) if expires_at else None


class ActivityCountSensor(
    HumblebragEntity, CoordinatorEntity[ActivityCoordinator], SensorEntity
):
    """How many of one kind of activity in the last 24 hours."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: HumblebragConfigEntry,
        coordinator: ActivityCoordinator,
        kind: str,
    ) -> None:
        """Initialise."""
        CoordinatorEntity.__init__(self, coordinator)
        HumblebragEntity.__init__(self, entry, f"{kind}_24h")
        self._kind = kind
        self._attr_translation_key = f"{kind}_24h"

    @property
    def native_value(self) -> int:
        """Count in the window."""
        return self.coordinator.data.counts.get(self._kind, 0)


class LastMessageSensor(
    HumblebragEntity, CoordinatorEntity[ActivityCoordinator], SensorEntity
):
    """Who last messaged you (the name only, never the text)."""

    _attr_translation_key = "last_message_from"

    def __init__(
        self, entry: HumblebragConfigEntry, coordinator: ActivityCoordinator
    ) -> None:
        """Initialise."""
        CoordinatorEntity.__init__(self, coordinator)
        HumblebragEntity.__init__(self, entry, "last_message_from")

    @property
    def native_value(self) -> str | None:
        """Sender of the latest message seen."""
        message = self.coordinator.data.last_message
        if message is None:
            return None
        return message.actor_name or message.actor
