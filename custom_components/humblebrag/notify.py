"""A notify entity that posts to LinkedIn."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HumblebragConfigEntry
from .entity import HumblebragEntity
from .services import async_publish

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HumblebragConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the notify entity."""
    async_add_entities([LinkedInNotifyEntity(entry)])


class LinkedInNotifyEntity(HumblebragEntity, NotifyEntity):
    """notify.send_message here publishes a post as you."""

    _attr_translation_key = "post"

    def __init__(self, entry: HumblebragConfigEntry) -> None:
        """Initialise."""
        super().__init__(entry, "post")

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Publish a post, with the title as its first line."""
        text = f"{title}\n\n{message}" if title else message
        await async_publish(self.hass, self._entry, text)
