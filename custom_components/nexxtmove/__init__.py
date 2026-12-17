"""Nexxtmove integration."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace import DOMAIN as LOVELACE_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from requests.exceptions import ConnectionError

from .client import NexxtmoveClient
from .const import (
    API_RATE_LIMIT,
    CARD_FILENAME,
    CARD_ICON_FILENAME,
    CARD_ICON_URL,
    CARD_REGISTERED,
    CARD_URL,
    CHART_CARD_FILENAME,
    CHART_CARD_URL,
    COORDINATOR_RATE_LIMITED_UPDATE_INTERVAL,
    COORDINATOR_UPDATE_INTERVAL,
    COORDINATOR_YEAR_PENDING_UPDATE_INTERVAL,
    DOMAIN,
    PLATFORMS,
)
from .exceptions import NexxtmoveException, NexxtmoveServiceException
from .models import NexxtmoveItem

_LOGGER = logging.getLogger(__name__)


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the bundled Lovelace card and register it as a Lovelace resource."""
    if hass.data.setdefault(DOMAIN, {}).get(CARD_REGISTERED):
        return

    card_path = Path(__file__).parent / "frontend" / CARD_FILENAME
    icon_path = Path(__file__).parent / "frontend" / CARD_ICON_FILENAME
    chart_card_path = Path(__file__).parent / "frontend" / CHART_CARD_FILENAME
    if not await hass.async_add_executor_job(card_path.is_file):
        _LOGGER.warning(
            "Lovelace card %s not found, it will not be registered", card_path
        )
        return

    static_paths = [StaticPathConfig(CARD_URL, str(card_path), False)]
    if await hass.async_add_executor_job(icon_path.is_file):
        static_paths.append(StaticPathConfig(CARD_ICON_URL, str(icon_path), True))
    if await hass.async_add_executor_job(chart_card_path.is_file):
        static_paths.append(
            StaticPathConfig(CHART_CARD_URL, str(chart_card_path), False)
        )

    try:
        await hass.http.async_register_static_paths(static_paths)
    except (HomeAssistantError, RuntimeError, ValueError) as err:
        _LOGGER.error("Lovelace card could not be served: %s", err)
        return

    hass.data[DOMAIN][CARD_REGISTERED] = True

    from homeassistant.loader import async_get_integration

    integration = await async_get_integration(hass, DOMAIN)
    url = f"{CARD_URL}?v={integration.version}"
    chart_url = f"{CHART_CARD_URL}?v={integration.version}"

    data = hass.data.get(LOVELACE_DOMAIN)
    resources = (
        (
            data.get("resources")
            if isinstance(data, dict)
            else getattr(data, "resources", None)
        )
        if data
        else None
    )

    if resources is None or not hasattr(resources, "async_create_item"):
        _LOGGER.warning(
            "Could not register the Lovelace card automatically. Add %s and %s as "
            "JavaScript modules under Settings -> Dashboards -> Resources",
            url,
            chart_url,
        )
        return

    try:
        await resources.async_get_info()
        existing = [
            item
            for item in (resources.async_items() or [])
            if str(item.get("url", "")).split("?", 1)[0] == CARD_URL
        ]
        if not existing:
            await resources.async_create_item({"res_type": "module", "url": url})
            _LOGGER.debug("Lovelace card registered as a resource: %s", url)
        elif existing[0].get("url") != url:
            await resources.async_update_item(existing[0]["id"], {"url": url})
            _LOGGER.debug("Lovelace card resource updated to %s", url)
        # Register chart card
        existing_chart = [
            item
            for item in (resources.async_items() or [])
            if str(item.get("url", "")).split("?", 1)[0] == CHART_CARD_URL
        ]
        if not existing_chart:
            await resources.async_create_item({"res_type": "module", "url": chart_url})
            _LOGGER.debug("Lovelace chart card registered as a resource: %s", chart_url)
        elif existing_chart[0].get("url") != chart_url:
            await resources.async_update_item(
                existing_chart[0]["id"], {"url": chart_url}
            )
            _LOGGER.debug("Lovelace chart card resource updated to %s", chart_url)
    except (HomeAssistantError, KeyError, TypeError, ValueError) as err:
        _LOGGER.warning(
            "Could not register the Lovelace card automatically (%s). Add %s and %s as "
            "JavaScript modules under Settings -> Dashboards -> Resources",
            err,
            url,
            chart_url,
        )


async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Migrate old config entry to new version."""
    _LOGGER.debug(f"Migrating config entry from version {config_entry.version}")

    if config_entry.version == 1:
        entity_reg = er.async_get(hass)
        entries = er.async_entries_for_config_entry(entity_reg, config_entry.entry_id)
        for entity in entries:
            if entity.unique_id and entity.unique_id.endswith("_charges"):
                entity_reg.async_remove(entity.entity_id)
                _LOGGER.debug(
                    f"Migrated entity {entity.entity_id}: removed for re-creation with correct type"
                )

        hass.config_entries.async_update_entry(config_entry, version=2)
        _LOGGER.debug("Migration to version 2 complete")

    if config_entry.version == 2:
        entity_reg = er.async_get(hass)
        entries = er.async_entries_for_config_entry(entity_reg, config_entry.entry_id)
        for entity in entries:
            if entity.unique_id and (
                "_period_" in entity.unique_id
                or "_month_" in entity.unique_id
                or entity.unique_id.endswith("_pin")
            ):
                entity_reg.async_remove(entity.entity_id)
                _LOGGER.debug(
                    f"Migrated entity {entity.entity_id}: removed old period/month/pin sensor"
                )

        hass.config_entries.async_update_entry(config_entry, version=3)
        _LOGGER.debug("Migration to version 3 complete")

    if config_entry.version == 3:
        entity_reg = er.async_get(hass)
        entries = er.async_entries_for_config_entry(entity_reg, config_entry.entry_id)
        for entity in entries:
            if entity.unique_id and entity.unique_id.endswith("_monthly_cost"):
                entity_reg.async_remove(entity.entity_id)
                _LOGGER.debug(
                    f"Migrated entity {entity.entity_id}: removed redundant monthly_cost sensor"
                )

        hass.config_entries.async_update_entry(config_entry, version=4)
        _LOGGER.debug("Migration to version 4 complete")

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Nexxtmove from a config entry."""
    await _async_register_card(hass)

    hass.data.setdefault(DOMAIN, {})

    client = NexxtmoveClient(
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
    )

    dev_reg = dr.async_get(hass)
    store = Store(hass, 1, f"{DOMAIN}/{entry.entry_id}/charges")
    hass.data[DOMAIN][entry.entry_id] = coordinator = NexxtmoveDataUpdateCoordinator(
        hass,
        config_entry=entry,
        dev_reg=dev_reg,
        client=client,
        store=store,
    )

    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove a config entry and clean up stored data."""
    store = Store(hass, 1, f"{DOMAIN}/{entry.entry_id}/charges")
    await store.async_remove()
    _LOGGER.debug(f"Removed charges store for {entry.entry_id}")

    def _cleanup_dir():
        storage_dir = Path(hass.config.path(".storage")) / DOMAIN / entry.entry_id
        if storage_dir.is_dir() and not any(storage_dir.iterdir()):
            storage_dir.rmdir()
        parent = storage_dir.parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()

    await hass.async_add_executor_job(_cleanup_dir)


class NexxtmoveDataUpdateCoordinator(DataUpdateCoordinator):
    """Data update coordinator for Nexxtmove."""

    data: list[NexxtmoveItem]
    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        dev_reg: dr.DeviceRegistry,
        client: NexxtmoveClient,
        store: Store,
    ) -> None:
        """Initialize coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=COORDINATOR_UPDATE_INTERVAL,
            config_entry=config_entry,
        )
        self._config_entry_id = config_entry.entry_id
        self._device_registry = dev_reg
        self.client = client
        self.hass = hass
        self.store = store
        self.charges_history: dict = {}
        self.last_success_time = None
        self.year_graph_history: dict = {}
        self.last_year_refresh: dict = {}
        self.force_refresh: bool = False
        _LOGGER.debug("Init")

    async def async_config_entry_first_refresh(self) -> None:
        """Load data, charges history and last_success_time from store before first refresh."""
        stored = await self.store.async_load()
        if stored:
            self.charges_history = stored.get("charges", {})
            last_success = stored.get("last_success_time")
            if last_success:
                self.last_success_time = datetime.fromisoformat(last_success)
            self.year_graph_history = stored.get("year_graph_history", {})
            raw_lyr = stored.get("last_year_refresh")
            # migrate old string format to dict
            if isinstance(raw_lyr, str):
                self.last_year_refresh = {}
            elif isinstance(raw_lyr, dict):
                self.last_year_refresh = raw_lyr
            else:
                self.last_year_refresh = {}
            stored_data = stored.get("data", {})
            if stored_data:
                self.data = {
                    key: NexxtmoveItem.from_dict(item)
                    for key, item in stored_data.items()
                }
            _LOGGER.debug(
                f"Loaded {len(self.charges_history)} charges from store, last success: {self.last_success_time}"
            )
        await super().async_config_entry_first_refresh()

    async def _save_store(self) -> None:
        """Save charges, data and last_success_time to store."""
        await self.store.async_save(
            {
                "charges": self.charges_history,
                "last_success_time": (
                    self.last_success_time.isoformat()
                    if self.last_success_time
                    else None
                ),
                "year_graph_history": self.year_graph_history,
                "last_year_refresh": self.last_year_refresh,
                "data": {
                    key: item.to_dict() for key, item in (self.data or {}).items()
                },
            }
        )

    async def _merge_charges(self, new_charges: list) -> None:
        """Merge new charges into history, overwriting existing by csid."""
        for charge in new_charges:
            csid = str(charge.get("csid"))
            if csid:
                self.charges_history[csid] = charge
        await self._save_store()
        _LOGGER.debug(
            f"Charges history now contains {len(self.charges_history)} entries"
        )

    async def _async_update_data(self) -> dict | None:
        """Update data."""
        now = datetime.now(timezone.utc)

        if self.last_success_time and self.data and not self.force_refresh:
            last = self.last_success_time
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if now - last < API_RATE_LIMIT:
                _LOGGER.debug("Skipping update: within rate limit window")
                return self.data
        self.force_refresh = False
        _LOGGER.debug("Updating")

        try:
            items = await self.hass.async_add_executor_job(
                self.client.fetch_data,
                self.charges_history,
                self.year_graph_history,
                self.last_year_refresh,
                self.hass.config.time_zone,
            )
        except ConnectionError as exception:
            raise UpdateFailed(f"ConnectionError {exception}") from exception
        except NexxtmoveServiceException as exception:
            raise UpdateFailed(f"NexxtmoveServiceException {exception}") from exception
        except NexxtmoveException as exception:
            raise UpdateFailed(f"NexxtmoveException {exception}") from exception
        except Exception as exception:
            raise UpdateFailed(f"Exception {exception}") from exception

        if self.client.is_rate_limited:
            _LOGGER.debug("Rate limited, backing off")
            self.client.is_rate_limited = False
            self.update_interval = COORDINATOR_RATE_LIMITED_UPDATE_INTERVAL
            return self.data or {}
        else:
            self.last_success_time = datetime.now(timezone.utc)
            new_history = getattr(self.client, "year_graph_history", None)
            new_lyr = getattr(self.client, "last_year_refresh", None)
            if new_history is not None:
                self.year_graph_history = new_history
            if new_lyr is not None:
                self.last_year_refresh = new_lyr
            year_complete = getattr(self.client, "year_graph_history_complete", False)
            self.update_interval = (
                COORDINATOR_UPDATE_INTERVAL
                if year_complete
                else COORDINATOR_YEAR_PENDING_UPDATE_INTERVAL
            )

        items: list[NexxtmoveItem] = items

        if not items:
            _LOGGER.debug("fetch_data returned empty, returning stored data")
            return self.data or {}

        # Merge new charges into persistent history
        self.data = items
        charges_merged = False
        for item in (items or {}).values():
            if item.type == "charges" and isinstance(
                item.extra_attributes.get("charges"), list
            ):
                await self._merge_charges(item.extra_attributes["charges"])
                item.extra_attributes["charges"] = list(self.charges_history.values())
                item.state = len(self.charges_history)
                charges_merged = True
                break

        if not charges_merged:
            await self._save_store()

        current_items = {
            list(device.identifiers)[0][1]
            for device in dr.async_entries_for_config_entry(
                self._device_registry, self._config_entry_id
            )
        }

        if items:
            fetched_items = {str(item.device_key) for item in items.values()}

            if stale_items := current_items - fetched_items:
                for device_key in stale_items:
                    if device := self._device_registry.async_get_device_by_identifier(
                        (DOMAIN, device_key), self._config_entry_id
                    ):
                        self._device_registry.async_remove_device(device.id)

        return items or {}
