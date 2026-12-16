"""Nexxtmove API Client."""

from __future__ import annotations

import copy
from datetime import datetime
import logging

from requests import Session

from .const import (
    BASE_HEADERS,
    CONNECTION_RETRY,
    DEFAULT_NEXXTMOVE_ENVIRONMENT,
    MAX_ROWS,
    REQUEST_TIMEOUT,
)
from .exceptions import BadCredentialsException, NexxtmoveServiceException
from .models import NexxtmoveEnvironment, NexxtmoveItem
from .utils import format_entity_name, mask_fields

_LOGGER = logging.getLogger(__name__)


class NexxtmoveClient:
    """Nexxtmove client."""

    session: Session
    environment: NexxtmoveEnvironment

    def __init__(
        self,
        session: Session | None = None,
        username: str | None = None,
        password: str | None = None,
        headers: dict | None = BASE_HEADERS,
        environment: NexxtmoveEnvironment = DEFAULT_NEXXTMOVE_ENVIRONMENT,
    ) -> None:
        """Initialize NexxtmoveClient."""
        self.session = session or Session()
        self.username = username
        self.password = password
        self.environment = environment
        self._headers = headers
        self.profile = {}
        self.request_error = {}
        self.token = None
        self.is_rate_limited = False

    def request(
        self,
        url,
        caller="Not set",
        data=None,
        expected=200,
        log=False,
        retrying=False,
        connection_retry_left=CONNECTION_RETRY,
    ) -> dict | bool:
        """Send a request to Nexxtmove with token and optional retries."""
        if data is None:
            _LOGGER.debug(f"{caller} Calling GET {url}")
            response = self.session.get(
                url,
                timeout=REQUEST_TIMEOUT,
                headers=self._headers | {"Authorize": f"Token {self.token}"},
                allow_redirects=True,
            )
        else:
            data_copy = copy.deepcopy(data)
            mask_fields(data_copy, ["password"])
            _LOGGER.debug(f"{caller} Calling POST {url} with {data_copy}")
            response = self.session.post(
                url,
                json=data,
                timeout=REQUEST_TIMEOUT,
                headers=self._headers | {"Authorize": f"Token {self.token}"},
                allow_redirects=True,
            )

        _LOGGER.debug(
            f"{caller} http status code = {response.status_code} (expecting {expected})"
        )

        if log:
            _LOGGER.debug(f"{caller} Response:\n{response.text}")

        if expected is not None and response.status_code != expected:
            if response.status_code in (404, 406, 400):
                self.request_error = response.json() if response.content else {}
                return False

            if 500 <= response.status_code < 600:
                return False

            if response.status_code == 429:
                _LOGGER.debug(f"{caller} Rate limited (429), skipping call")
                self.is_rate_limited = True
                return False

            if (
                response.status_code in (401, 403)
                and connection_retry_left > 0
                and not retrying
            ):
                _LOGGER.debug("[request] Token expired, retrying login...")
                self.token = None
                self.login()
                return self.request(
                    url, caller, data, expected, log, True, connection_retry_left - 1
                )

            raise NexxtmoveServiceException(
                f"[{caller}] Expecting HTTP {expected} | "
                f"Response HTTP {response.status_code}, "
                f"Response: {response.text}, Url: {response.url}"
            )

        return response

    def login(self) -> dict | bool:
        """Authenticate and get a session token."""
        _LOGGER.debug("[login|start]")

        if self.token is not None:
            return self.profile

        if self.username is None or self.password is None:
            return False

        response = self.request(
            f"{self.environment.api_endpoint}/user/authenticate",
            "[login|authenticate]",
            {"username": self.username, "password": self.password},
            200,
        )

        _LOGGER.debug(f"Login response: {response}, {self.request_error}")

        if response is False:
            if self.request_error:
                error_type = self.request_error.get("type")

                if error_type in (
                    "AUTHENTICATION_USERNAME_UNKNOWN",
                    "AUTHENTICATION_PASSWORD_INVALID",
                    "FORBIDDEN",
                ):
                    raise BadCredentialsException(
                        self.request_error.get("userMessage", "Invalid credentials")
                    )
                raise NexxtmoveServiceException(
                    self.request_error.get("userMessage", "Invalid credentials")
                )

            return False

        result = response.json()
        try:
            self.token = result.get("authToken")
            self.profile = result.get("profile")
        except Exception as exception:
            raise BadCredentialsException(
                f"HTTP {response.status_code} authToken {exception}"
            )

        return self.profile

    def fetch_data(
        self,
        charges_history: dict | None = None,
        year_graph_history: dict | None = None,
        last_year_refresh: dict | None = None,
        tz_name: str = "Europe/Brussels",
    ) -> dict:
        """Fetch all Nexxtmove data for the account."""
        data: dict = {}
        self.login()
        company = self.company()
        if not company or not isinstance(company, dict):
            _LOGGER.debug("[fetch_data] Failed to fetch company info, aborting")
            return {}

        device_key = format_entity_name(f"{self.username} company")
        device_name = company.get("name")
        device_model = company.get("type")

        # Company info
        key = format_entity_name(f"{self.username} company")
        data[key] = NexxtmoveItem(
            name=device_name,
            key=key,
            type="company",
            sensor_type="sensor",
            device_key=device_key,
            device_name=device_name,
            device_model=device_model,
            state=company.get("type"),
            extra_attributes=company,
        )

        # Work locations
        buildings = self.work_buildings()
        for location in buildings.get("locations", []) if buildings else []:
            key = format_entity_name(
                f"{self.username} work location {location.get('id')}"
            )
            data[key] = NexxtmoveItem(
                name=location.get("name"),
                key=key,
                type="work_location",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=location.get("city"),
                extra_attributes=location,
            )

        # Profile info
        device_key = format_entity_name(f"{self.username} account")
        device_name = f"Profile {self.username}"
        device_model = "Profile"
        key = format_entity_name(f"{self.username} profile")
        data[key] = NexxtmoveItem(
            name="Profile",
            key=key,
            type="profile",
            sensor_type="sensor",
            device_key=device_key,
            device_name=device_name,
            device_model=device_model,
            state=self.profile.get("username"),
            extra_attributes=self.profile,
        )

        # Charges
        charge_latest = self.charge_latest()
        if charge_latest and charge_latest.get("charges"):
            key = format_entity_name(f"{self.username} recent charges")
            data[key] = NexxtmoveItem(
                name="Recent charges",
                key=key,
                type="charges",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=len(charge_latest.get("charges")),
                extra_attributes=charge_latest,
            )

            # Non invoiced
            non_invoiced_charges = []
            non_invoiced_amount = 0
            for charge in charge_latest.get("charges"):
                if charge.get("cleared") is False:
                    non_invoiced_charges.append(charge)
                    cost = charge.get("costVat")
                    if isinstance(cost, int | float):
                        non_invoiced_amount += cost
            key = format_entity_name(f"{self.username} non invoiced")
            data[key] = NexxtmoveItem(
                name="Non invoiced",
                key=key,
                type="euro",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=non_invoiced_amount,
                extra_attributes={"charges": non_invoiced_charges},
            )

        # Consumption
        consumption = self.consumption()
        if consumption and consumption.get("consumptionInKwh") is not None:
            charges = self.charges() or {}
            key = format_entity_name(f"{self.username} consumption")
            data[key] = NexxtmoveItem(
                name="Consumption",
                key=key,
                type="consumptionTotal",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=consumption.get("consumptionInKwh"),
                extra_attributes=charges,
            )

        # Residential buildings
        buildings = self.residential_buildings()
        for location in buildings.get("locations", []) if buildings else []:
            key = format_entity_name(
                f"{self.username} residential location {location.get('id')}"
            )
            data[key] = NexxtmoveItem(
                name=location.get("name"),
                key=key,
                type="residential_location",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=location.get("city"),
                extra_attributes=location,
            )

        # Charging devices
        device_list = self.device_list()
        for charging_device in (
            device_list.get("chargingDevices", []) if device_list else []
        ):
            self._fetch_charging_device_data(charging_device, data)

        # Year cost sensors from graph API (must run before monthly construction)
        year_graph_history = year_graph_history or {}
        last_year_refresh = last_year_refresh or {}
        self.year_graph_history_complete = self._refresh_year_graph_history(
            year_graph_history, device_list, tz_name, last_year_refresh
        )
        self.last_year_refresh = last_year_refresh
        self._build_year_cost_sensors(
            year_graph_history, data, device_list, tz_name, charges_history or {}
        )
        self.year_graph_history = year_graph_history

        # Monthly cost sensors from charges history (always build, even if empty)
        self._build_monthly_cost_sensors(
            charges_history or {}, data, device_list, tz_name, year_graph_history
        )

        return data

    # ------------------------
    # Monthly cost from history
    # ------------------------
    @staticmethod
    def _charge_month(charge: dict, tz_name: str = "Europe/Brussels") -> str:
        """Return YYYY-MM in local timezone for a charge."""
        import zoneinfo

        ts = charge.get("startTimestamp", "")
        if not ts:
            return ""
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return dt.astimezone(zoneinfo.ZoneInfo(tz_name)).strftime("%Y-%m")
        except (ValueError, TypeError, KeyError):
            return ts[:7]

    @staticmethod
    def _graph_month(date_str: str, tz_name: str = "Europe/Brussels") -> str:
        """Return YYYY-MM for a graph API end-of-month UTC date.

        The API returns end-of-month timestamps (e.g. 2025-07-31T22:00:00Z)
        which represent data for the following month. Adding 1 day moves into
        the correct month before converting to local timezone.
        """
        from datetime import timedelta
        import zoneinfo

        if not date_str:
            return ""
        try:
            dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            dt += timedelta(days=1)
            return dt.astimezone(zoneinfo.ZoneInfo(tz_name)).strftime("%Y-%m")
        except (ValueError, TypeError):
            return date_str[:7]

    def _build_monthly_cost_sensors(
        self,
        charges_history: dict,
        data: dict,
        device_list: dict | bool,
        tz_name: str = "Europe/Brussels",
        year_graph_history: dict | None = None,
    ) -> None:
        """Build monthly_cost sensors per charging device from charges history."""
        from collections import defaultdict

        COST_CATEGORIES = {"home", "work", "payment", "guest", "mur"}

        # Map chargingPointId -> (device_key, device_name, device_model)
        point_to_device: dict[int, tuple] = {}
        all_devices: list[tuple] = []
        for charging_device in (
            device_list.get("chargingDevices", []) if device_list else []
        ):
            device_id = charging_device.get("id")
            device_key = format_entity_name(
                f"{self.username} charging device {device_id}"
            )
            device_meta_entry = (
                device_key,
                charging_device.get("name"),
                charging_device.get("type"),
            )
            all_devices.append(device_meta_entry)
            for cp in charging_device.get("chargingPoints", []):
                point_to_device[cp.get("id")] = device_meta_entry

        # Aggregate per device per month
        monthly: dict[str, dict[str, dict[str, float]]] = defaultdict(
            lambda: defaultdict(
                lambda: {
                    "home": 0.0,
                    "work": 0.0,
                    "payment": 0.0,
                    "guest": 0.0,
                    "mur": 0.0,
                    "energy_kwh": 0.0,
                    "sessions": 0,
                }
            )
        )

        for charge in charges_history.values():
            cp_id = charge.get("chargingPointId")
            if cp_id not in point_to_device:
                continue
            device_key, device_name, device_model = point_to_device[cp_id]
            month = self._charge_month(charge, tz_name)
            if not month:
                continue
            account_type = charge.get("accountType", "HOME").lower()
            cost = charge.get("costVat", 0) or 0
            energy = charge.get("energyConsumedKWh", 0) or 0
            if account_type in COST_CATEGORIES:
                monthly[device_key][month][account_type] += cost
            monthly[device_key][month]["energy_kwh"] += energy
            monthly[device_key][month]["sessions"] += 1

        import zoneinfo

        this_month = datetime.now(zoneinfo.ZoneInfo(tz_name)).strftime("%Y-%m")

        # Iterate over all devices, not just those with charges
        for device_key, device_name, device_model in all_devices:
            months = monthly.get(device_key, {})

            # Merge historical months from year_graph_history for months not in charges_history
            # Only skip months that already have graph-authoritative data (not partial session data)
            if year_graph_history:
                device_id = device_key.split("_charging_device_")[-1]
                graph_months: set[str] = set()
                for year_records in year_graph_history.get(device_id, {}).values():
                    for rec in year_records:
                        gm = self._graph_month(rec.get("date", ""), tz_name)
                        if gm:
                            graph_months.add(gm)
                for year_records in year_graph_history.get(device_id, {}).values():
                    for rec in year_records:
                        m = self._graph_month(rec.get("date", ""), tz_name)
                        if (
                            not m
                            or (m in graph_months and m in months)
                            or m >= this_month
                        ):
                            continue
                        details = rec.get("detailsPerAccount", {})
                        months[m] = {
                            "home": details.get("HOME", {}).get("cost", 0) or 0,
                            "work": details.get("WORK", {}).get("cost", 0) or 0,
                            "payment": details.get("PAYMENT", {}).get("cost", 0) or 0,
                            "guest": details.get("GUEST", {}).get("cost", 0) or 0,
                            "mur": details.get("MUR", {}).get("cost", 0) or 0,
                            "energy_kwh": (rec.get("energyWh") or 0) / 1000,
                            "sessions": sum(
                                details.get(cat, {}).get("charges", 0) or 0
                                for cat in ("HOME", "WORK", "PAYMENT", "GUEST", "MUR")
                            ),
                        }

            sorted_months = sorted(months.keys(), reverse=True)
            monthly_rows = [
                {
                    "month": m,
                    "home": round(months[m]["home"], 2),
                    "work": round(months[m]["work"], 2),
                    "payment": round(months[m]["payment"], 2),
                    "guest": round(months[m]["guest"], 2),
                    "mur": round(months[m].get("mur", 0.0), 2),
                    "energy_kwh": round(months[m]["energy_kwh"], 3),
                    "sessions": months[m]["sessions"],
                }
                for m in sorted_months
            ]
            # this_month sensors from store
            tm = months.get(this_month, {})
            tm_cost = round(
                tm.get("home", 0)
                + tm.get("work", 0)
                + tm.get("payment", 0)
                + tm.get("guest", 0)
                + tm.get("mur", 0),
                2,
            )
            tm_energy = round(tm.get("energy_kwh", 0), 3)
            tm_sessions = tm.get("sessions", 0)
            tm_charges = [
                c
                for c in charges_history.values()
                if self._charge_month(c, tz_name) == this_month
                and c.get("chargingPointId") in point_to_device
                and point_to_device[c.get("chargingPointId")][0] == device_key
            ]
            tm_dates = [c.get("startTimestamp", "")[:10] for c in tm_charges]
            tm_values = [
                {
                    cat: round(
                        (
                            c.get("costVat", 0)
                            if c.get("accountType", "HOME").lower() == cat
                            else 0
                        ),
                        2,
                    )
                    for cat in ("home", "work", "payment", "guest", "mur")
                }
                | {"energy_kwh": round(c.get("energyConsumedKWh", 0) or 0, 3)}
                for c in tm_charges
            ]
            for suffix, state_val, extra in [
                (
                    "cost",
                    tm_cost,
                    {"monthly": monthly_rows, "dates": tm_dates, "values": tm_values},
                ),
                ("energy", tm_energy, {"dates": tm_dates, "values": tm_values}),
                ("charges", tm_sessions, {}),
            ]:
                key = format_entity_name(f"{device_key} this month {suffix}")
                data[key] = NexxtmoveItem(
                    name=f"{device_name} this month {suffix}",
                    key=key,
                    type=(
                        "counter"
                        if suffix == "charges"
                        else "consumption" if suffix == "energy" else "euro"
                    ),
                    sensor_type="sensor",
                    device_key=device_key,
                    device_name=device_name,
                    device_model=device_model,
                    state=state_val,
                    extra_attributes=extra,
                )

    # ------------------------
    # Year cost from graph API
    # ------------------------
    def _refresh_year_graph_history(
        self,
        year_graph_history: dict,
        device_list: dict | bool,
        tz_name: str = "Europe/Brussels",
        last_year_refresh: dict | None = None,
    ) -> bool:
        """Fetch graph data for all devices that haven't been refreshed today.

        Returns True if all devices are up to date, False if any still pending.
        """
        if last_year_refresh is None:
            last_year_refresh = {}
        today = datetime.now().strftime("%Y-%m-%d")
        current_year = datetime.now().year
        all_complete = True
        for charging_device in (
            device_list.get("chargingDevices", []) if device_list else []
        ):
            device_id = str(charging_device.get("id"))

            # Skip if already refreshed today
            if last_year_refresh.get(device_id) == today:
                continue

            all_complete = False
            if device_id not in year_graph_history:
                year_graph_history[device_id] = {}

            device_years = year_graph_history[device_id]

            # Determine start: if no history yet, go back to 2020
            if not device_years:
                start_date = "20200101"
            else:
                # Refresh current year; also refresh previous year if we just crossed into a new year
                prev_year = current_year - 1
                prev_year_str = str(prev_year)
                prev_year_refreshed = any(
                    any((r.get("energyWh") or 0) > 0 for r in months)
                    for y, months in device_years.items()
                    if y == prev_year_str
                )
                if not prev_year_refreshed and prev_year_str in device_years:
                    start_date = f"{prev_year}0101"
                else:
                    start_date = f"{current_year}0101"

            end_date = datetime.now().strftime("%Y%m%d")
            graph_data = self.charging_device_graph(device_id, start_date, end_date)
            if not graph_data:
                _LOGGER.debug(
                    "[_refresh_year_graph_history] Failed to fetch graph for device %s",
                    device_id,
                )
                return False

            for record in graph_data.get("records", []):
                date = record.get("date", "")
                local_month = self._graph_month(date, tz_name)
                year = local_month[:4]
                if not year:
                    continue
                if year not in device_years:
                    device_years[year] = []
                # Replace or append record for this month
                month = self._graph_month(date, tz_name)
                device_years[year] = [
                    r
                    for r in device_years[year]
                    if self._graph_month(r.get("date", ""), tz_name) != month
                ]
                device_years[year].append(record)

            # Strip leading years and months with no data
            first_data_year = None
            for year in sorted(device_years.keys()):
                has_data = any((r.get("energyWh") or 0) > 0 for r in device_years[year])
                if has_data:
                    first_data_year = year
                    break
            if first_data_year:
                for year in list(device_years.keys()):
                    if year < first_data_year:
                        del device_years[year]
                # Strip leading empty months within the first data year
                if first_data_year in device_years:
                    records = sorted(
                        device_years[first_data_year], key=lambda r: r.get("date", "")
                    )
                    first_data_idx = next(
                        (
                            i
                            for i, r in enumerate(records)
                            if (r.get("energyWh") or 0) > 0
                        ),
                        None,
                    )
                    if first_data_idx is not None:
                        device_years[first_data_year] = records[first_data_idx:]

            last_year_refresh[device_id] = today
        return all_complete

    def _build_year_cost_sensors(
        self,
        year_graph_history: dict,
        data: dict,
        device_list: dict | bool,
        tz_name: str = "Europe/Brussels",
        charges_history: dict | None = None,
    ) -> None:
        """Build year_cost sensors per charging device from graph history."""
        import zoneinfo

        tz = zoneinfo.ZoneInfo(tz_name)
        current_year_str = str(datetime.now(tz).year)

        # Build point_to_device map for charges_history lookup
        point_to_device: dict[int, str] = {}
        for charging_device in (
            device_list.get("chargingDevices", []) if device_list else []
        ):
            dev_id = str(charging_device.get("id"))
            for cp in charging_device.get("chargingPoints", []):
                point_to_device[cp.get("id")] = dev_id

        # Aggregate all months from charges_history per device (authoritative for recent months)
        charges_by_device_month: dict[str, dict[str, dict]] = {}
        for charge in (charges_history or {}).values():
            cp_id = charge.get("chargingPointId")
            dev_id = point_to_device.get(cp_id)
            if not dev_id:
                continue
            m = self._charge_month(charge, tz_name)
            if not m:
                continue
            if dev_id not in charges_by_device_month:
                charges_by_device_month[dev_id] = {}
            if m not in charges_by_device_month[dev_id]:
                charges_by_device_month[dev_id][m] = {
                    "home": 0.0,
                    "work": 0.0,
                    "payment": 0.0,
                    "guest": 0.0,
                    "mur": 0.0,
                    "energy_kwh": 0.0,
                    "sessions": 0,
                }
            acc = charge.get("accountType", "HOME").lower()
            cost = charge.get("costVat", 0) or 0
            energy = charge.get("energyConsumedKWh", 0) or 0
            if acc in charges_by_device_month[dev_id][m]:
                charges_by_device_month[dev_id][m][acc] += cost
            charges_by_device_month[dev_id][m]["energy_kwh"] += energy
            charges_by_device_month[dev_id][m]["sessions"] += 1
        for charging_device in (
            device_list.get("chargingDevices", []) if device_list else []
        ):
            device_id = str(charging_device.get("id"))
            device_key = format_entity_name(
                f"{self.username} charging device {device_id}"
            )
            device_name = charging_device.get("name", "")
            device_model = charging_device.get("type", "")

            device_years = year_graph_history.get(device_id, {})
            if not device_years:
                continue

            yearly_rows = []
            monthly_by_year = {}
            for year in sorted(device_years.keys(), reverse=True):
                records = device_years[year]
                home = sum(
                    r.get("detailsPerAccount", {}).get("HOME", {}).get("cost", 0) or 0
                    for r in records
                )
                work = sum(
                    r.get("detailsPerAccount", {}).get("WORK", {}).get("cost", 0) or 0
                    for r in records
                )
                payment = sum(
                    r.get("detailsPerAccount", {}).get("PAYMENT", {}).get("cost", 0)
                    or 0
                    for r in records
                )
                guest = sum(
                    r.get("detailsPerAccount", {}).get("GUEST", {}).get("cost", 0) or 0
                    for r in records
                )
                mur = sum(
                    r.get("detailsPerAccount", {}).get("MUR", {}).get("cost", 0) or 0
                    for r in records
                )
                energy_kwh = sum((r.get("energyWh") or 0) for r in records) / 1000
                sessions = sum(
                    sum(
                        r.get("detailsPerAccount", {}).get(cat, {}).get("charges", 0)
                        or 0
                        for r in records
                    )
                    for cat in ("HOME", "WORK", "PAYMENT", "GUEST", "MUR")
                )
                yearly_rows.append(
                    {
                        "year": year,
                        "home": round(home, 2),
                        "work": round(work, 2),
                        "payment": round(payment, 2),
                        "guest": round(guest, 2),
                        "mur": round(mur, 2),
                        "energy_kwh": round(energy_kwh, 3),
                        "sessions": sessions,
                    }
                )
                # Monthly breakdown per year
                monthly_by_year[year] = [
                    {
                        "month": self._graph_month(r.get("date", ""), tz_name),
                        "home": round(
                            r.get("detailsPerAccount", {})
                            .get("HOME", {})
                            .get("cost", 0)
                            or 0,
                            2,
                        ),
                        "work": round(
                            r.get("detailsPerAccount", {})
                            .get("WORK", {})
                            .get("cost", 0)
                            or 0,
                            2,
                        ),
                        "payment": round(
                            r.get("detailsPerAccount", {})
                            .get("PAYMENT", {})
                            .get("cost", 0)
                            or 0,
                            2,
                        ),
                        "guest": round(
                            r.get("detailsPerAccount", {})
                            .get("GUEST", {})
                            .get("cost", 0)
                            or 0,
                            2,
                        ),
                        "mur": round(
                            r.get("detailsPerAccount", {}).get("MUR", {}).get("cost", 0)
                            or 0,
                            2,
                        ),
                        "energy_kwh": round((r.get("energyWh") or 0) / 1000, 3),
                        "sessions": sum(
                            r.get("detailsPerAccount", {})
                            .get(cat, {})
                            .get("charges", 0)
                            or 0
                            for cat in ("HOME", "WORK", "PAYMENT", "GUEST", "MUR")
                        ),
                    }
                    for r in sorted(records, key=lambda x: x.get("date", ""))
                    if r.get("date")
                ]
                # Override graph months with charges_history data where available (more accurate)
                dev_months = charges_by_device_month.get(device_id, {})
                if dev_months:
                    graph_months_in_year = {
                        row["month"] for row in monthly_by_year[year]
                    }
                    for m, tm in dev_months.items():
                        if m[:4] != year:
                            continue
                        if m not in graph_months_in_year:
                            # Month not in graph yet (e.g. current month) — append
                            monthly_by_year[year].append(
                                {
                                    "month": m,
                                    "home": round(tm["home"], 2),
                                    "work": round(tm["work"], 2),
                                    "payment": round(tm["payment"], 2),
                                    "guest": round(tm["guest"], 2),
                                    "mur": round(tm["mur"], 2),
                                    "energy_kwh": round(tm["energy_kwh"], 3),
                                    "sessions": tm["sessions"],
                                }
                            )
                        else:
                            # Override graph data with charges_history (more accurate for recent months)
                            for row in monthly_by_year[year]:
                                if row["month"] == m:
                                    row["home"] = round(tm["home"], 2)
                                    row["work"] = round(tm["work"], 2)
                                    row["payment"] = round(tm["payment"], 2)
                                    row["guest"] = round(tm["guest"], 2)
                                    row["mur"] = round(tm["mur"], 2)
                                    row["energy_kwh"] = round(tm["energy_kwh"], 3)
                                    row["sessions"] = tm["sessions"]
                                    break
                    monthly_by_year[year].sort(key=lambda x: x["month"])

            if not yearly_rows:
                continue

            # Recalculate current year total from monthly_by_year (includes charges_history overrides)
            if current_year_str in monthly_by_year:
                cur_row = next(
                    (r for r in yearly_rows if r["year"] == current_year_str), None
                )
                if cur_row:
                    cur_row["home"] = round(
                        sum(r["home"] for r in monthly_by_year[current_year_str]), 2
                    )
                    cur_row["work"] = round(
                        sum(r["work"] for r in monthly_by_year[current_year_str]), 2
                    )
                    cur_row["payment"] = round(
                        sum(r["payment"] for r in monthly_by_year[current_year_str]), 2
                    )
                    cur_row["guest"] = round(
                        sum(r["guest"] for r in monthly_by_year[current_year_str]), 2
                    )
                    cur_row["mur"] = round(
                        sum(r["mur"] for r in monthly_by_year[current_year_str]), 2
                    )
                    cur_row["energy_kwh"] = round(
                        sum(r["energy_kwh"] for r in monthly_by_year[current_year_str]),
                        3,
                    )
                    cur_row["sessions"] = sum(
                        r["sessions"] for r in monthly_by_year[current_year_str]
                    )

            current_year_row = next(
                (r for r in yearly_rows if r["year"] == current_year_str), None
            )
            current_year_total = (
                round(
                    current_year_row["home"]
                    + current_year_row["work"]
                    + current_year_row["payment"]
                    + current_year_row["guest"]
                    + current_year_row["mur"],
                    2,
                )
                if current_year_row
                else 0.0
            )
            key = format_entity_name(f"{device_key} year cost")
            data[key] = NexxtmoveItem(
                name=f"{device_name} year cost",
                key=key,
                type="euro",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=current_year_total,
                extra_attributes={
                    "yearly": yearly_rows,
                    "monthly_by_year": monthly_by_year,
                },
            )

    # ------------------------
    # Charging device helpers
    # ------------------------
    def _fetch_charging_device_data(self, charging_device: dict, data: dict) -> None:
        """Fetch all data related to a single charging device."""
        device_id = charging_device.get("id")
        device_key = format_entity_name(f"{self.username} charging device {device_id}")
        device_name = charging_device.get("name")
        device_model = charging_device.get("type")

        # Device info
        data[device_key] = NexxtmoveItem(
            name=device_name,
            key=device_key,
            type="charging_device",
            sensor_type="sensor",
            device_key=device_key,
            device_name=device_name,
            device_model=device_model,
            state=charging_device.get("buildingName"),
            extra_attributes=charging_device,
        )

        """
        # Device PIN removed since only applicable for Nexxtender
        # Device PIN
        pin = self.device_pin(device_id)
        if pin:
            key = format_entity_name(f"{self.username} charging device {device_id} pin")
            data[key] = NexxtmoveItem(
                name=f"{device_name} PIN",
                key=key,
                type="charging_device_pin",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=pin.get("pin"),
            )
        """

        # Device events
        events = self.device_events(device_id)
        if events and events.get("events"):
            key = format_entity_name(
                f"{self.username} charging device {device_id} events"
            )
            data[key] = NexxtmoveItem(
                name=f"{device_name} events",
                key=key,
                type="charging_events",
                sensor_type="sensor",
                device_key=device_key,
                device_name=device_name,
                device_model=device_model,
                state=len(events.get("events")),
                extra_attributes=events,
            )

        # Charging points
        for charging_point_info in charging_device.get("chargingPoints", []):
            self._fetch_charging_point_data(charging_point_info, device_key, data)

    def _fetch_charging_point_data(
        self, charging_point_info: dict, device_key: str, data: dict
    ) -> None:
        """Fetch info and events for a single charging point."""
        cp_id = charging_point_info.get("id")
        charging_point = self.charging_point(cp_id)
        if not charging_point:
            return
        key = format_entity_name(f"{self.username} charging point {cp_id}")
        data[key] = NexxtmoveItem(
            name=charging_point.get("name"),
            key=key,
            type="charging_point",
            sensor_type="sensor",
            device_key=device_key,
            device_name=charging_point.get("name"),
            device_model=charging_point.get("type"),
            state=charging_point.get("status"),
            extra_attributes=charging_point,
        )

        # Price info
        price = charging_point.get("price")
        if price:
            price_info = price.split(" ")
            try:
                price_value = float(price_info[0])
            except ValueError:
                price_value = 0.0
            unit = price_info[1] if len(price_info) > 1 else None
            key = format_entity_name(f"{self.username} charging point {cp_id} price")
            data[key] = NexxtmoveItem(
                name=f"{charging_point.get('name')} price",
                key=key,
                type="pricekwh",
                sensor_type="sensor",
                device_key=device_key,
                device_name=charging_point.get("name"),
                device_model=charging_point.get("type"),
                state=price_value,
                native_unit_of_measurement=(
                    self.price_to_ISO4217(unit) if unit else None
                ),
            )

        # Events
        events = self.charging_point_events(cp_id)
        if events and events.get("events"):
            key = format_entity_name(f"{self.username} charging point {cp_id} events")
            data[key] = NexxtmoveItem(
                name=f"{charging_point.get('name')} events",
                key=key,
                type="charging_events",
                sensor_type="sensor",
                device_key=device_key,
                device_name=charging_point.get("name"),
                device_model=charging_point.get("type"),
                state=len(events.get("events")),
                extra_attributes=events,
            )

    # ------------------------
    # Utility functions
    # ------------------------
    def price_to_ISO4217(self, unit: str) -> str:
        """Convert price info to ISO4217."""
        return unit.replace("€", "EUR")

    def company(self) -> dict | bool:
        """Fetch Company info."""
        _LOGGER.debug("[company] Fetching company info from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/company",
            "[company]",
            None,
            200,
        )
        return response.json() if response else False

    def device_list(self) -> dict | bool:
        """Fetch Device list."""
        _LOGGER.debug("[device_list] Fetching device list from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/device/list",
            "[device_list]",
            None,
            200,
        )
        return response.json() if response else False

    def device_events(self, device_id: str) -> dict | bool:
        """Fetch Device events."""
        _LOGGER.debug("[device_events] Fetching device events from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/device/{device_id}/events",
            "[device_events]",
            None,
            200,
        )
        return response.json() if response else False

    def device_pin(self, device_id: str) -> dict | bool:
        """Fetch Device PIN."""
        _LOGGER.debug("[device_pin] Fetching device pin from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/device/{device_id}/pin",
            "[device_pin]",
            None,
            200,
        )
        return response.json() if response else False

    def charging_device_tokens(self, device_id: str) -> dict | bool:
        """Fetch Device tokens."""
        _LOGGER.debug("[charging_device_tokens] Fetching device tokens from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/charging-device-token/list?chargingDeviceId={device_id}",
            "[charging_device_tokens]",
            None,
            200,
        )
        return response.json() if response else False

    def charging_device_graph(
        self, device_id: str, start_date: str, end_date: str
    ) -> dict | bool:
        """Fetch Charging graph data."""
        _LOGGER.debug(
            "[charging_device_graph] Fetching charging graph data from Nexxtmove"
        )
        response = self.request(
            f"{self.environment.api_endpoint}/graph/graph/{device_id}?startDate={start_date}&endDate={end_date}",
            "[charging_device_graph]",
            None,
            200,
        )
        return response.json() if response else False

    def charging_point(self, charging_point_id: str) -> dict | bool:
        """Fetch Charging point info."""
        _LOGGER.debug("[charging_point] Fetching charging point info from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/point/{charging_point_id}",
            "[charging_point]",
            None,
            200,
        )
        return response.json() if response else False

    def charging_point_events(self, device_id: str) -> dict | bool:
        """Fetch charging point events."""
        _LOGGER.debug(
            "[charging_point_events] Fetching charging point events from Nexxtmove"
        )
        response = self.request(
            f"{self.environment.api_endpoint}/point/{device_id}/events",
            "[charging_point_events]",
            None,
            200,
        )
        return response.json() if response else False

    def charge_latest(self) -> dict:
        """Fetch latest charges."""
        _LOGGER.debug("[charge_latest] Fetching charges from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/charge/latest?maxRows={MAX_ROWS}&offset=0",
            "[charge_latest]",
            None,
            200,
        )
        return response.json() if response else {}

    def consumption(self) -> dict | bool:
        """Fetch consumption."""
        _LOGGER.debug("[consumption] Fetching consumption from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/charge/consumption",
            "[consumption]",
            None,
            200,
        )
        return response.json() if response else False

    def charges(self) -> dict | bool:
        """Fetch current charges."""
        _LOGGER.debug("[charges] Fetching charges from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/charge/current?maxRows={MAX_ROWS}&offset=0",
            "[charges]",
            None,
            200,
        )
        return response.json() if response else False

    def residential_buildings(self) -> dict | bool:
        """Fetch residential buildings."""
        _LOGGER.debug(
            "[residential_buildings] Fetching residential buildings from Nexxtmove"
        )
        response = self.request(
            f"{self.environment.api_endpoint}/building/residential?maxRows={MAX_ROWS}&offset=0",
            "[residential_buildings]",
            None,
            200,
        )
        return response.json() if response else False

    def work_buildings(self) -> dict | bool:
        """Fetch work buildings."""
        _LOGGER.debug("[work_buildings] Fetching work buildings from Nexxtmove")
        response = self.request(
            f"{self.environment.api_endpoint}/building/list/work?maxRows={MAX_ROWS}&offset=0",
            "[work_buildings]",
            None,
            200,
        )
        return response.json() if response else False
