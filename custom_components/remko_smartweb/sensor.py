from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfMass,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfVolumeFlowRate,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

LEGACY_DIAGNOSTIC_KEYS = (
    "detected_profile",
    "profile_class",
    "profile_protocol",
    "profile_write_support",
    "portal_id",
    "portal_name",
    "portal_type",
    "portal_dev",
    "mqtt_topic",
)


def _client_uses_local_mqtt(client) -> bool:
    uses_local_mqtt = getattr(client, "uses_local_mqtt", False)
    if callable(uses_local_mqtt):
        return bool(uses_local_mqtt())
    return bool(uses_local_mqtt)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    client = data["client"]
    device_name = data["device_name"]
    profile = data["device_profile"]

    _remove_legacy_diagnostic_entities(hass, device_name)

    entities = [
        RemkoSmartWebSensor(coordinator, device_name, key, name, kind)
        for (key, name, kind) in profile.sensors_for_data(coordinator.data)
    ]
    entities.append(RemkoSmartWebDiagnosticSensor(coordinator, client, device_name))
    if getattr(profile, "protocol_name", None) == "wpm_modbus":
        entities.append(RemkoSmartWebRegisterMappingSensor(coordinator, client, device_name))
    entities.append(RemkoSmartWebCommunicationStatusSensor(coordinator, client, device_name))
    if _client_uses_local_mqtt(client):
        entities.append(RemkoSmartWebLocalPortalStatusSensor(coordinator, client, device_name))
    entities.append(RemkoSmartWebLastSyncSensor(coordinator, device_name))
    async_add_entities(entities)



def _remove_legacy_diagnostic_entities(hass: HomeAssistant, device_name: str) -> None:
    registry = er.async_get(hass)
    slug = device_name.lower().replace(" ", "_")
    for key in LEGACY_DIAGNOSTIC_KEYS:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{slug}_{key}")
        if entity_id:
            registry.async_remove(entity_id)


class RemkoSmartWebSensor(CoordinatorEntity, SensorEntity):
    def __init__(self, coordinator, device_name: str, key: str, name: str, kind: str | None):
        super().__init__(coordinator)
        self._key = key
        self._kind = kind
        self._attr_has_entity_name = True
        self._attr_translation_key = key
        self._attr_name = name
        if kind and kind.startswith("diagnostic_"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_unique_id = f"{device_name.lower().replace(' ', '_')}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_name)},
            name=device_name,
            manufacturer="REMKO",
            model="SmartWeb",
        )

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return data.get(self._key)

    @property
    def native_unit_of_measurement(self):
        data = self.coordinator.data or {}
        if self._kind == "temperature":
            unit = data.get("unit", "C")
            return UnitOfTemperature.FAHRENHEIT if unit == "F" else UnitOfTemperature.CELSIUS
        if self._kind in ("percentage", "pump_percentage"):
            return PERCENTAGE
        if self._kind in ("hours", "diagnostic_hours"):
            return "h"
        if self._kind in ("energy_kwh", "energy_kwh_jittery"):
            return UnitOfEnergy.KILO_WATT_HOUR
        if self._kind == "power_kw":
            return UnitOfPower.KILO_WATT
        if self._kind == "frequency_hz":
            return UnitOfFrequency.HERTZ
        if self._kind == "mass_kg":
            return UnitOfMass.KILOGRAMS
        if self._kind == "pressure_bar":
            return UnitOfPressure.BAR
        if self._kind == "flow_rate":
            return UnitOfVolumeFlowRate.LITERS_PER_MINUTE
        if self._kind == "valve_percentage":
            return PERCENTAGE
        return None

    @property
    def device_class(self):
        if self._kind == "temperature":
            return SensorDeviceClass.TEMPERATURE
        if self._kind == "percentage":
            return SensorDeviceClass.HUMIDITY
        if self._kind == "energy_kwh":
            return SensorDeviceClass.ENERGY
        # Home Assistant disallows energy + measurement. Register 5600 can
        # decrease by ~1 kWh, so expose it as a measured value, not a meter.
        if self._kind == "energy_kwh_jittery":
            return None
        if self._kind == "power_kw":
            return SensorDeviceClass.POWER
        if self._kind == "frequency_hz":
            return SensorDeviceClass.FREQUENCY
        if self._kind == "mass_kg":
            return SensorDeviceClass.WEIGHT
        if self._kind == "pressure_bar":
            return SensorDeviceClass.PRESSURE
        if self._kind == "flow_rate":
            return SensorDeviceClass.VOLUME_FLOW_RATE
        return None

    @property
    def state_class(self):
        if self._kind in ("temperature", "percentage", "pump_percentage", "power_kw", "frequency_hz", "mass_kg", "pressure_bar", "flow_rate", "valve_percentage", "energy_kwh_jittery"):
            return SensorStateClass.MEASUREMENT
        if self._kind in ("hours", "diagnostic_hours", "energy_kwh", "counter"):
            return getattr(SensorStateClass, "TOTAL_INCREASING", SensorStateClass.MEASUREMENT)
        return None

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data or {}
        attrs = {}
        if self._key == "mxw_timer_schedule":
            attrs["slots"] = data.get("mxw_timer_slots", [])
        getter = getattr(self.coordinator, "last_value_update_time", None)
        if callable(getter):
            updated_at = getter(self._key)
            if updated_at:
                attrs["last_successful_value_update"] = updated_at
        if self._key == "wpm_time_mode":
            schedules = data.get("wpm_schedules")
            if schedules:
                attrs["schedules"] = schedules
        return attrs or None

    @property
    def suggested_display_precision(self) -> int | None:
        if self._kind in ("temperature", "power_kw", "pressure_bar", "flow_rate"):
            return 1
        if self._kind in ("frequency_hz", "pump_percentage", "valve_percentage"):
            return 0
        return None


class RemkoSmartWebLastSyncSensor(CoordinatorEntity, SensorEntity):
    def __init__(self, coordinator, device_name: str):
        super().__init__(coordinator)
        self._attr_has_entity_name = True
        self._attr_translation_key = "last_sync"
        self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_unique_id = f"{device_name.lower().replace(' ', '_')}_last_sync"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_name)},
            name=device_name,
            manufacturer="REMKO",
            model="SmartWeb",
        )

    @property
    def native_value(self):
        return getattr(self.coordinator, "last_successful_update", None)

_PROFILE_NAME_DE = {
    "WKM 105 Pro Heat Pump": "WKM 105 Pro Wärmepumpe",
}

class RemkoSmartWebDiagnosticSensor(CoordinatorEntity, SensorEntity):
    def __init__(self, coordinator, client, device_name: str):
        super().__init__(coordinator)
        self._client = client
        self._attr_has_entity_name = True
        self._attr_translation_key = "diagnostics"
        self._attr_unique_id = f"{device_name.lower().replace(' ', '_')}_diagnostics"
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_name)},
            name=device_name,
            manufacturer="REMKO",
            model="SmartWeb",
        )

    @property
    def native_value(self):
        value = self._client.diagnostic_metadata().get("Detected Profile")
        if value in (None, ""):
            return None
        hass = getattr(self.coordinator, "hass", None)
        lang = (getattr(getattr(hass, "config", None), "language", "") or "").lower()
        if lang.startswith("de"):
            return _PROFILE_NAME_DE.get(value, value)
        return value

    @property
    def extra_state_attributes(self):
        return {
            key.lower().replace(" ", "_"): value
            for key, value in self._client.diagnostic_metadata().items()
            if value not in (None, "")
        }


class RemkoSmartWebRegisterMappingSensor(CoordinatorEntity, SensorEntity):
    """Expose the read-only WPM register mapping assistant result."""

    def __init__(self, coordinator, client, device_name: str):
        super().__init__(coordinator)
        self._client = client
        self._attr_has_entity_name = True
        self._attr_translation_key = "register_mapping_capture"
        self._attr_unique_id = f"{device_name.lower().replace(' ', '_')}_register_mapping_capture"
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_name)},
            name=device_name,
            manufacturer="REMKO",
            model="SmartWeb",
        )
        self._attr_device_class = SensorDeviceClass.ENUM
        self._attr_options = ["idle", "running", "completed", "failed"]

    @property
    def native_value(self):
        capture = self._client.register_mapping_capture()
        value = capture.get("status") if isinstance(capture, dict) else None
        # Map raw client/diagnostic states onto the fixed HA ENUM options so
        # translations/de.json and en.json stay in sync with device_class ENUM.
        if value == "waiting_for_baseline":
            return "running"
        if value == "capturing":
            return "running"
        return value if value in self._attr_options else None

    @property
    def extra_state_attributes(self):
        return {
            key: value
            for key, value in self._client.register_mapping_capture().items()
            if key != "status" and value not in (None, "")
        }


class RemkoSmartWebCommunicationStatusSensor(CoordinatorEntity, SensorEntity):
    # Map raw client/diagnostic states onto the fixed HA ENUM options so
    # translations/de.json and en.json stay in sync with device_class ENUM.
    _STATUS_MAP = {
        "ready": "ok",
        "ok": "ok",
        "incomplete": "incomplete",
        "degraded": "incomplete",
        "error": "error",
        "offline": "offline",
    }

    def __init__(self, coordinator, client, device_name: str):
        super().__init__(coordinator)
        self._client = client
        self._attr_has_entity_name = True
        self._attr_translation_key = "communication_status"
        self._attr_unique_id = f"{device_name.lower().replace(' ', '_')}_communication_status"
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_name)},
            name=device_name,
            manufacturer="REMKO",
            model="SmartWeb",
        )
        self._attr_device_class = SensorDeviceClass.ENUM
        self._attr_options = ["ok", "incomplete", "error", "offline"]

    @property
    def native_value(self):
        diagnostics = self._client.communication_diagnostics()
        raw_status = diagnostics.get("status") if isinstance(diagnostics, dict) else None
        mapped = self._STATUS_MAP.get(str(raw_status).lower()) if raw_status is not None else None
        return mapped if mapped in self._attr_options else None

    @property
    def extra_state_attributes(self):
        diagnostics = self._client.communication_diagnostics()
        return {
            key: value
            for key, value in diagnostics.items()
            if key != "status" and value not in (None, "")
        }


class RemkoSmartWebLocalPortalStatusSensor(CoordinatorEntity, SensorEntity):
    # Map raw client/diagnostic states onto the fixed HA ENUM options so
    # translations/de.json and en.json stay in sync with device_class ENUM.
    _STATUS_MAP = {
        "ready": "connected",
        "connected": "connected",
        "incomplete": "disconnected",
        "degraded": "disconnected",
        "disconnected": "disconnected",
        "error": "error",
        "cloud": "disabled",
        "disabled": "disabled",
    }

    def __init__(self, coordinator, client, device_name: str):
        super().__init__(coordinator)
        self._client = client
        self._attr_has_entity_name = True
        self._attr_translation_key = "local_portal_status"
        self._attr_unique_id = f"{device_name.lower().replace(' ', '_')}_local_portal_status"
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_name)},
            name=device_name,
            manufacturer="REMKO",
            model="SmartWeb",
        )
        self._attr_device_class = SensorDeviceClass.ENUM
        self._attr_options = ["connected", "disconnected", "error", "disabled"]

    @property
    def native_value(self):
        diagnostics = self._client.local_portal_diagnostics()
        raw_status = diagnostics.get("status") if isinstance(diagnostics, dict) else None
        mapped = self._STATUS_MAP.get(str(raw_status).lower()) if raw_status is not None else None
        return mapped if mapped in self._attr_options else None

    @property
    def extra_state_attributes(self):
        diagnostics = self._client.local_portal_diagnostics()
        return {
            key: value
            for key, value in diagnostics.items()
            if key != "status" and value not in (None, "")
        }
