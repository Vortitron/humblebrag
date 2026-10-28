"""An event entity for new LinkedIn activity."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import HumblebragConfigEntry
from .const import ACTIVITY_KINDS
from .coordinator import ActivityCoordinator
from .entity import HumblebragEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HumblebragConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the event entity."""
    assert entry.runtime_data.coordinator is not None
    async_add_entities([LinkedInActivityEvent(entry, entry.runtime_data.coordinator)])


class LinkedInActivityEvent(
    HumblebragEntity, CoordinatorEntity[ActivityCoordinator], EventEntity
):
    """Fires once per new changelog item.

    Message and post text stay out of the entity's attributes, so they never
    land in the recorder; automations that need the text use the
    humblebrag_activity bus event instead.
    """

    _attr_translation_key = "activity"
    _attr_event_types = ACTIVITY_KINDS

    def __init__(
        self, entry: HumblebragConfigEntry, coordinator: ActivityCoordinator
    ) -> None:
        """Initialise."""
        CoordinatorEntity.__init__(self, coordinator)
        HumblebragEntity.__init__(self, entry, "activity")

    @callback
    def _handle_coordinator_update(self) -> None:
        for activity in self.coordinator.data.new:
            self._trigger_event(
                activity.kind,
                {"resource": activity.resource, "actor_name": activity.actor_name},
            )
            self.async_write_ha_state()
