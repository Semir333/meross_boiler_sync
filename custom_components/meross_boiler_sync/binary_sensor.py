"""Diagnosztikai szenzorok: szobánkénti hőigény és nyári mód."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_ROOM_ID, CONF_ROOM_NAME, DOMAIN, HEATING_RATE_MIN_SAMPLES
from .controller import BoilerController


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    controller: BoilerController = hass.data[DOMAIN][entry.entry_id]

    entities: list[_BaseSensor] = [SummerModeSensor(controller, entry)]
    if controller.cycle_monitor:
        entities.append(ShortCyclingSensor(controller, entry))
    entities += [
        RoomDemandSensor(controller, entry, room[CONF_ROOM_ID], room[CONF_ROOM_NAME])
        for room in controller.rooms
    ]

    # törölt szobák entitásainak eltávolítása
    valid = {entity.unique_id for entity in entities}
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.domain == "binary_sensor" and reg_entry.unique_id not in valid:
            registry.async_remove(reg_entry.entity_id)

    async_add_entities(entities)


def _iso(ts: float | None) -> str | None:
    """Epoch -> ISO 8601 (UTC); a kártyák ebből számolják a visszaszámlálót."""
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _rate_last_attr(rec: dict[str, Any] | None) -> dict[str, Any] | None:
    """2.19.1: az utolsó felfűtési minta: mikor ért véget a mért fűtés, a sebesség (°C/óra), az időtartam (perc, a rövid
    szünetekkel együtt), az emelkedés (°C), hogyan ért véget (`target` / `pause` / `restart`) és a rövid szünetek száma."""
    if not rec:
        return None
    return {
        "time": _iso(rec["ts"]),
        "rate": round(rec["rate"], 2),
        "minutes": rec["minutes"],
        "rise": round(rec["rise"], 1),
        "ended": rec["ended"],
        "pauses": rec.get("pauses", 0),
    }


def _rate_drop_attr(rec: dict[str, Any] | None) -> dict[str, Any] | None:
    """2.19.1: az utolsó, mintának nem számító fűtési alkalom: mikor, miért (`short` / `small_rise` / `window` / `sensor` /
    `valves_unreachable` / `frost`), hogyan ért véget (`target` / `pause` / `restart` / `interrupted`), és meddig tartott."""
    if not rec:
        return None
    return {
        "time": _iso(rec["ts"]),
        "reason": rec["reason"],
        "ended": rec["ended"],
        "minutes": rec["minutes"],
        "rise": round(rec["rise"], 1),
    }


def _rate_session_attr(run: dict[str, Any] | None) -> dict[str, Any] | None:
    """2.19.1: a most futó fűtési alkalom: kezdete, az eddigi időtartam és emelkedés (az utolsó hőleadás közbeni mérésig),
    kap-e most hőt, és hány rövid szünete volt."""
    if not run:
        return None
    return {
        "since": _iso(run["t0"]),
        "minutes": round(max(run["t_heat"] - run["t0"], 0.0) / 60),
        "rise": round(run["temp_heat"] - run["temp0"], 1),
        "heating": bool(run.get("heating")),
        "pauses": int(run.get("pauses", 0)),
    }


class _BaseSensor(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self, controller: BoilerController, entry: ConfigEntry, key: str
    ) -> None:
        # a név a translations/<nyelv>.json "entity" szekciójából jön (translation_key)
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Meross Boiler Sync",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self._controller.async_add_listener(self.async_write_ha_state)
        )


class RoomDemandSensor(_BaseSensor):
    """Be: a szoba hőt kér a kazántól."""

    _attr_icon = "mdi:radiator"
    _attr_translation_key = "room_demand"
    # a kártyák visszaszámlálóihoz / trendjéhez kellenek, de az előzményekbe nem érdemes menteni őket
    _unrecorded_attributes = frozenset(
        {
            "temperature_trend",
            "valve_boost_starts_at",
            "valve_boost_rest_until",
            "valve_boost_max_until",
            "window_open_pending_until",
            # 2.9: "Fűts most" és előfűtés időpontjai, tanult sebesség
            "manual_boost_until",
            "preheat_start_at",
            "preheat_ready_by",
            "heating_rate",
            # 2.19.1: a felfűtési tanulás részletei (a futó alkalom percenként változik)
            "heating_rate_last_sample",
            "heating_rate_last_drop",
            "heating_rate_session",
            # 2.11: szelep kalibráció (a mérések gyakran változnak, az előzményekbe nem kellenek)
            "valve_calibration",
            # 2.13: tanult maradékhő (minden hőciklus után változhat)
            "residual_heat",
            "residual_samples",
            "stop_lead",
        }
    )

    def __init__(
        self, controller: BoilerController, entry: ConfigEntry, room_id: str, name: str
    ) -> None:
        super().__init__(controller, entry, f"room_{room_id}")
        self._room_id = room_id
        # a fordított név "{room} ..." helyőrzőjébe kerül a szoba neve
        self._attr_translation_placeholders = {"room": name}

    @property
    def is_on(self) -> bool:
        return self._controller.status[self._room_id].boiler_demand

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self._controller
        st = c.status[self._room_id]
        times = c.room_times(st)
        return {
            "room_name": st.name,
            "valves": st.valves,
            "valve_active": st.active,
            "current_temperature": None if st.current is None else round(st.current, 1),
            "temperature_source": st.source,
            "target_temperature": st.target,
            "effective_target": st.effective_target,
            "humidity": st.humidity,
            "humidity_boost": st.humidity_boost,
            "room_below_target": st.calling,
            "deviation": st.deviation,
            "valve_demand_link": st.valve_demand_link,
            "valve_open_estimate": st.valve_open if st.valve_demand_link else None,
            # 2.19.2: mi alapján: a szelepek jelentése (`hvac_action`), a mérésük becslése, vagy vegyesen
            "valve_open_basis": st.valve_basis if st.valve_demand_link else None,
            "boost_threshold": st.boost_threshold,
            "boost_delay_minutes": round(st.boost_delay_s / 60, 1),
            "release_margin": st.release_margin,
            "valve_control": st.valve_control,
            "temperature_sensor": st.temp_sensor,
            "window_sensors": st.window_sensors,
            "temperature_sensor_stale": st.sensor_stale,
            "temperature_sensor_unreliable": st.sensor_bad is not None,
            # 2.19: fűtés közben nem jelentő (elakadt) hőmérő; a szelepek nem elérhetők (a szoba hőmérője és az utolsó
            # ismert cél vezérel); fagyvédelem; szelep-zárás túlfűtés ellen
            "temperature_sensor_stuck": st.sensor_stuck,
            "valves_unreachable": st.fallback,
            "valves_unreachable_paused": st.fallback_paused,
            "frost_protection": st.frost,
            "valve_cut": st.cut_active,
            "window_open": st.window_open,
            "window_open_pending": st.window_open_since is not None and not st.window_open,
            "valve_boost_resting": st.rest_until is not None,
            "valve_boost_waiting": st.cold_since is not None and not st.boost_wanted,
            "valve_boosted": st.boosted,
            "valve_dry_run": self._controller.valve_dry_run,
            # a kártyákhoz: trend és a visszaszámlálók időpontjai (ISO, UTC)
            "temperature_trend": st.trend,
            "valve_boost_starts_at": _iso(times["boost_starts_at"]),
            "valve_boost_rest_until": _iso(times["boost_rest_until"]),
            "valve_boost_max_until": _iso(times["boost_max_until"]),
            "window_open_pending_until": _iso(times["window_pending_until"]),
            # 2.9: "Fűts most" (megemelt cél)
            "manual_boost_available": c.manual_boost_enabled,
            "manual_boost_active": st.manual_until is not None,
            "manual_boost_until": _iso(st.manual_until),
            "manual_boost_offset": st.manual_offset if st.manual_until is not None else None,
            "manual_boost_default_minutes": c.manual_boost_minutes,
            "manual_boost_default_offset": c.manual_boost_offset,
            # 2.9: előfűtés
            "preheat_available": c.preheat_enabled,
            "preheat_status": st.preheat_status,
            "preheat_start_at": _iso(st.preheat_start_at),
            "preheat_ready_by": _iso(st.preheat_ready_by),
            "preheat_target": st.preheat_target,
            "preheat_source": st.preheat_source,
            "heating_rate": None if st.heating_rate is None else round(st.heating_rate, 2),
            "heating_rate_learned": st.heating_samples >= HEATING_RATE_MIN_SAMPLES,
            "heating_rate_samples": st.heating_samples,
            # 2.19.1: az utolsó minta, az utolsó mintának nem számító alkalom (okkal) és a most futó alkalom
            "heating_rate_last_sample": _rate_last_attr(st.rate_last),
            "heating_rate_last_drop": _rate_drop_attr(st.rate_drop),
            "heating_rate_session": _rate_session_attr(st.rate_run),
            # 2.11: a szelepek hőmérőjének automata kalibrációja (szelepenként egy elem)
            "calibration_enabled": c.cal_enabled,
            "calibration_dry_run": c.cal_dry_run,
            "calibration_room": st.calibrate,
            "trv_offset": st.trv_offset,
            # 2.18: a szelepek egyedi eltolása (szelep -> előjeles eltolás); amelyik szelep nincs benne, a szoba eltolását használja
            "valve_trv_offsets": dict(st.valve_offsets),
            "valve_calibration": st.calibration,
            # 2.13: a leállás utáni maradékhő (a tanult medián), és az ebből adódó korábbi leállítás
            "residual_heat": st.residual,
            "residual_samples": len(st.resid_samples),
            "residual_comp": c.residual_comp,
            "stop_lead": st.stop_lead,
        }


class SummerModeSensor(_BaseSensor):
    """Be: nyári mód aktív, a kazán nem kap hőigényt."""

    _attr_icon = "mdi:weather-sunny"
    _attr_translation_key = "summer_mode"

    def __init__(self, controller: BoilerController, entry: ConfigEntry) -> None:
        super().__init__(controller, entry, "summer_mode")

    @property
    def is_on(self) -> bool:
        return self._controller.summer_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self._controller
        return {
            "boiler_entity": c.boiler,
            "outdoor_sensor": c.outdoor_sensor,
            "outdoor_temperature": c.outdoor_now,
            "outdoor_sensor_stale": c.outdoor_stale,
            "outdoor_average_24h": c.outdoor_avg,
            "threshold": c.summer_temp,
            "in_summer_period": c.in_summer_period,
            "period_start": "{:02d}-{:02d}".format(*c.summer_start),
            "period_end": "{:02d}-{:02d}".format(*c.summer_end),
        }


class ShortCyclingSensor(_BaseSensor):
    """Be: a kazán gyakran kapcsolgat (kopás, pazarlás): sok indítás vagy túl rövid bekapcsolt idő."""

    _attr_icon = "mdi:fire-alert"
    _attr_translation_key = "short_cycling"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, controller: BoilerController, entry: ConfigEntry) -> None:
        super().__init__(controller, entry, "short_cycling")

    @property
    def is_on(self) -> bool:
        return self._controller.short_cycling

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self._controller
        return {
            "starts_last_hour": c.cycle_info["starts_last_hour"],
            "avg_on_minutes": c.cycle_info["avg_on_minutes"],
            "max_starts_per_hour": c.cycle_max_starts,
            "min_avg_on_minutes": c.cycle_min_avg_on,
        }
