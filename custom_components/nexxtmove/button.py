"""Nexxtmove button platform."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NexxtmoveDataUpdateCoordinator
from .const import DOMAIN
from .entity import NexxtmoveEntity
from .models import NexxtmoveItem

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Nexxtmove buttons."""
    coordinator: NexxtmoveDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    if coordinator.data:
        item = next(iter(coordinator.data.values()))
        async_add_entities([NexxtmoveRefreshButton(coordinator, item)])


class NexxtmoveRefreshButton(NexxtmoveEntity, ButtonEntity):
    """Button to trigger a data refresh."""

    def __init__(
        self, coordinator: NexxtmoveDataUpdateCoordinator, item: NexxtmoveItem
    ) -> None:
        """Initialize the button."""
        description = ButtonEntityDescription(key="refresh", translation_key="refresh")
        super().__init__(coordinator, description, item)
        self._attr_unique_id = f"{DOMAIN}_refresh_{item.device_key}"
        self._attr_icon = "mdi:refresh"
        self._attr_entity_category = EntityCategory.CONFIG
        self.entity_id = f"button.{DOMAIN}_refresh"

    async def async_press(self) -> None:
        """Trigger a data refresh."""
        self.coordinator.last_success_time = None
        await self.coordinator.async_request_refresh()
