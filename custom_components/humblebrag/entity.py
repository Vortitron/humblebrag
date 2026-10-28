"""Base entity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN

if TYPE_CHECKING:
    from . import HumblebragConfigEntry


class HumblebragEntity(Entity):
    """One service device per LinkedIn sign-in."""

    _attr_has_entity_name = True

    def __init__(self, entry: HumblebragConfigEntry, key: str) -> None:
        """Initialise."""
        self._entry = entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="LinkedIn",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.linkedin.com/feed/",
        )
