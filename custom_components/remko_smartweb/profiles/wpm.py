from __future__ import annotations

from ..const import DEVICE_KIND_DIAGNOSTICS
from .base import SmartWebDeviceProfile
from .value_mapping import ValueWriteSpec, build_value_write


def looks_like_wpm_name(device_name: str | None) -> bool:
    name = (device_name or "").casefold()
    return any(
        token in name
        for token in (
            "wpm",
            "wpk",
            "wkf",
            "wsp",
            "wkm",
            "sqw",
            "waermepumpe",
            "wärmepumpe",
            "modulare_waermepumpe",
            "modulare wärmepumpe",
        )
    )


def _first_word(hexstr: str | None):
    if not hexstr or len(hexstr) < 4:
        return None
    try:
        value = int(hexstr[0:4], 16)
    except Exception:
        return None
    if value > 0x7FFF:
        return value - 0x10000
    return value


def _first_byte(hexstr: str | None):
    if not hexstr:
        return None
    try:
        return int(hexstr[0:2], 16)
    except Exception:
        return None


def _first_present_word(values: dict, *value_ids: str):
    for value_id in value_ids:
        value = _first_word(values.get(value_id))
        if value is not None:
            return value
    return None


def _first_present_tenths(values: dict, *value_ids: str):
    value = _first_present_word(values, *value_ids)
    if value is None:
        return None
    return value / 10


def _first_present_byte(values: dict, *value_ids: str):
    for value_id in value_ids:
        value = _first_byte(values.get(value_id))
        if value is not None:
            return value
    return None


WPM_DHW_MODE_OPTIONS = ("automatic_comfort", "automatic_eco", "solar_pv_only", "off")
WPM_MAIN_MODE_OPTIONS = ("auto", "heating", "standby", "cooling")
WPM_TIME_MODE_OPTIONS = ("reduction", "deactivation")
WPM_USER_PROFILE_OPTIONS = ("profile_a", "profile_b", "profile_c")


def _option_from_byte(values: dict, value_id: str, options: tuple[str, ...], offset: int = 0):
    value = _first_byte(values.get(value_id))
    if value is None:
        return None
    index = value - offset
    if 0 <= index < len(options):
        return options[index]
    return None


class WpmDeviceProfile(SmartWebDeviceProfile):
    """Experimental diagnostics/write profile for WPM/WPK/WKM/SQW heat pumps."""

    kind = DEVICE_KIND_DIAGNOSTICS
    profile_name = "WPM Heat Pump"
    protocol_name = "wpm_modbus"
    diagnostics_only = True
    supports_value_write = True
    query_value_ids = (
        1079,
        4110,
        4113,
        5734,
        5774,
        1352,
        2179,
        1082,
        1893,
        1894,
        1936,
        1951,
        1946,
        1972,
        1974,
        2149,
        5001,
        5032,
        5033,
        5034,
        5039,
        5055,
        5085,
        5693,
    )
    heat_cool_mode_value_ids = ("4110", "1951")
    sensor_descriptions = (
        ("wpm_heat_cool_mode", "WPM Heat/Cool Mode", None),
        ("wpm_manual_defrost", "WPM Manual Defrost", None),
        ("wpm_outdoor_temperature", "WPM Outdoor Temperature", "temperature"),
        ("wpm_mixed_temperature", "WPM Mixed Temperature", "temperature"),
        ("wpm_water_temperature", "WPM Water Temperature", "temperature"),
        ("wpm_target_temperature", "WPM Target Temperature", "temperature"),
        ("wpm_dhw_target_temperature", "WPM DHW Target Temperature", "temperature"),
        ("wpm_temperature_adjustment", "WPM Temperature Adjustment", "temperature"),
        ("wpm_fixed_temperature", "WPM Fixed Temperature", "temperature"),
        ("wpm_heating_water_target_temperature", "WPM Heating Water Target Temperature", "temperature"),
        ("wpm_setpoint_ch", "WPM CH Setpoint", "temperature"),
        ("wpm_setpoint_hp", "WPM HP Setpoint", "temperature"),
        ("wpm_unit_on", "WPM Unit On", None),
        ("wpm_absence_mode", "WPM Absence Mode", None),
        ("wpm_party_mode", "WPM Party Mode", None),
        ("wpm_heating_circuit_mode", "WPM Heating Circuit Mode", None),
        ("wpm_dhw_heating", "WPM One-Time DHW Heating", None),
        ("wpm_dhw_mode", "WPM DHW Mode", None),
        ("wpm_main_mode", "WPM Main Mode", None),
        ("wpm_time_mode", "WPM Time Mode", None),
        ("wpm_user_profile", "WPM User Profile", None),
    )
    number_descriptions = (
        ("wpm_target_temperature", "WPM Target Temperature", 0, 80, 1, "temperature"),
        ("wpm_dhw_target_temperature", "WPM DHW Target Temperature", 20, 60, 0.5, "temperature"),
        ("wpm_temperature_adjustment", "WPM Temperature Adjustment", -10, 10, 0.5, "temperature"),
        ("wpm_fixed_temperature", "WPM Fixed Temperature", 20, 60, 0.5, "temperature"),
        ("wpm_heating_water_target_temperature", "WPM Heating Water Target Temperature", 20, 60, 0.5, "temperature"),
        ("wpm_setpoint_ch", "WPM CH Setpoint", 0, 80, 1, "temperature"),
        ("wpm_setpoint_hp", "WPM HP Setpoint", 0, 80, 1, "temperature"),
    )
    select_descriptions = (
        ("wpm_dhw_mode", "WPM DHW Mode", WPM_DHW_MODE_OPTIONS),
        ("wpm_main_mode", "WPM Main Mode", WPM_MAIN_MODE_OPTIONS),
        ("wpm_time_mode", "WPM Time Mode", WPM_TIME_MODE_OPTIONS),
        ("wpm_user_profile", "WPM User Profile", WPM_USER_PROFILE_OPTIONS),
    )

    def value_query_ids(self) -> tuple[int, ...]:
        return tuple(self.query_value_ids)

    def parse_values_status(self, values: dict) -> dict | None:
        if not isinstance(values, dict):
            return None
        status = {}
        for key, value in (
            ("wpm_heat_cool_mode", _first_present_byte(values, *self.heat_cool_mode_value_ids)),
            ("wpm_manual_defrost", _first_present_byte(values, "4113")),
            ("wpm_unit_on", _first_present_byte(values, "5734", "5001")),
            ("wpm_absence_mode", _first_present_byte(values, "1893")),
            ("wpm_party_mode", _first_present_byte(values, "1894")),
            ("wpm_heating_circuit_mode", _first_present_byte(values, "1972")),
            ("wpm_dhw_heating", _first_present_byte(values, "5693")),
            ("wpm_dhw_mode", _option_from_byte(values, "1079", WPM_DHW_MODE_OPTIONS)),
            ("wpm_main_mode", _option_from_byte(values, "1951", WPM_MAIN_MODE_OPTIONS, offset=1)),
            ("wpm_time_mode", _option_from_byte(values, "2149", WPM_TIME_MODE_OPTIONS)),
            ("wpm_user_profile", _option_from_byte(values, "1936", WPM_USER_PROFILE_OPTIONS)),
            # WKF/WPM 4.26 local MQTT commonly exposes 1082/5032/5033/5034/5039/5055
            # instead of the newer SmartWeb IDs used by the cloud profile.
            ("wpm_outdoor_temperature", _first_present_tenths(values, "5032", "5055")),
            ("wpm_mixed_temperature", _first_present_tenths(values, "5055")),
            ("wpm_water_temperature", _first_present_tenths(values, "5039")),
            ("wpm_dhw_target_temperature", _first_present_tenths(values, "1082")),
            ("wpm_temperature_adjustment", _first_present_tenths(values, "1946")),
            ("wpm_fixed_temperature", _first_present_tenths(values, "1974")),
            ("wpm_heating_water_target_temperature", _first_present_tenths(values, "5085")),
            (
                "wpm_target_temperature",
                _first_present_word(values, "5774")
                if values.get("5774") is not None
                else _first_present_tenths(values, "1082", "5033"),
            ),
            (
                "wpm_setpoint_ch",
                _first_present_word(values, "1352")
                if values.get("1352") is not None
                else _first_present_tenths(values, "5033", "1082"),
            ),
            (
                "wpm_setpoint_hp",
                _first_present_word(values, "2179")
                if values.get("2179") is not None
                else _first_present_tenths(values, "5034", "5039"),
            ),
        ):
            if value is not None:
                status[key] = value
        status["unit"] = "C"
        return status if any(key != "unit" for key in status) else None

    def build_value_write(self, overrides: dict) -> dict[str, str] | None:
        return build_value_write(
            overrides,
            (
                ValueWriteSpec("wpm_heat_cool_mode", "4110"),
                ValueWriteSpec("wpm_manual_defrost", "4113"),
                ValueWriteSpec("wpm_absence_mode", "1893"),
                ValueWriteSpec("wpm_party_mode", "1894"),
                ValueWriteSpec("wpm_heating_circuit_mode", "1972"),
                ValueWriteSpec("wpm_dhw_heating", "5693"),
                ValueWriteSpec(
                    "wpm_dhw_mode",
                    "1079",
                    enum={option: index for index, option in enumerate(WPM_DHW_MODE_OPTIONS)},
                ),
                ValueWriteSpec(
                    "wpm_main_mode",
                    "1951",
                    enum={option: index + 1 for index, option in enumerate(WPM_MAIN_MODE_OPTIONS)},
                ),
                ValueWriteSpec(
                    "wpm_time_mode",
                    "2149",
                    enum={option: index for index, option in enumerate(WPM_TIME_MODE_OPTIONS)},
                ),
                ValueWriteSpec(
                    "wpm_user_profile",
                    "1936",
                    enum={option: index for index, option in enumerate(WPM_USER_PROFILE_OPTIONS)},
                ),
                ValueWriteSpec("wpm_target_temperature", "5774", digits=4),
                ValueWriteSpec("wpm_dhw_target_temperature", "1082", digits=4, scale=10),
                ValueWriteSpec("wpm_temperature_adjustment", "1946", digits=4, scale=10, signed=True),
                ValueWriteSpec("wpm_fixed_temperature", "1974", digits=4, scale=10),
                ValueWriteSpec("wpm_heating_water_target_temperature", "5085", digits=4, scale=10),
                ValueWriteSpec("wpm_setpoint_ch", "1352", digits=4),
                ValueWriteSpec("wpm_setpoint_hp", "2179", digits=4),
            ),
        )


class WspDeviceProfile(WpmDeviceProfile):
    """Experimental WSP heat pump profile with WSP-specific value IDs."""

    profile_name = "WSP Heat Pump"
    query_value_ids = tuple(
        value_id for value_id in WpmDeviceProfile.query_value_ids if value_id != 1951
    ) + (1088,)
    heat_cool_mode_value_ids = ("1088", "4110", "1951")


def _hex_int(values: dict, key: str) -> int | None:
    raw = values.get(key)
    if raw is None:
        return None
    try:
        return int(str(raw).strip(), 16)
    except (ValueError, TypeError):
        return None


_WEEKDAYS_DE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def _decode_wpm_schedule(hexstr: str | None) -> dict[str, list[str]] | None:
    # 168 hex chars = 7 days * 12 bytes (24 hex chars/day), representing 96 15-min
    # slots per day in LSB-first order (derived from SmartWeb portal patterns).
    if not hexstr:
        return None
    raw = str(hexstr).strip()
    if len(raw) != 168:  # 7 Tage * 12 Bytes * 2 Hex
        return None
    result: dict[str, list[str]] = {}
    for day_idx, day_name in enumerate(_WEEKDAYS_DE):
        day_hex = raw[day_idx * 24 : (day_idx + 1) * 24]
        try:
            # 96 Bits, backwards: Bit 0 = 23:45-24:00, Bit 95 = 00:00-00:15
            bits = bin(int(day_hex, 16))[2:].zfill(96)[::-1]
        except ValueError:
            return None
        slots: list[str] = []
        start: int | None = None
        for idx, bit in enumerate(bits):
            if bit == "1" and start is None:
                start = idx
            elif bit == "0" and start is not None:
                sh, sm = divmod(start * 15, 60)
                eh, em = divmod(idx * 15, 60)
                slots.append(f"{sh:02d}:{sm:02d}-{eh:02d}:{em:02d}")
                start = None
        if start is not None:
            sh, sm = divmod(start * 15, 60)
            slots.append(f"{sh:02d}:{sm:02d}-24:00")
        result[day_name] = slots
    return result


WKM_ENERGY_HEX_MAP = {
    "wpm_thermal_energy_kwh": "5119",
    "wpm_electrical_energy_kwh": "5105",
    "wpm_environmental_energy_kwh": "5600",
    "wpm_heating_energy_kwh": "5374",
    "wpm_dhw_energy_kwh": "5376",
    "wpm_co2_savings_kg": "5283",
    "wpm_tree_equivalent": "5284",
}

WKM_POWER_TENTHS_MAP = {
    "wpm_thermal_power_kw": "5321",
    "wpm_electrical_power_kw": "5320",
    "wpm_environmental_power_kw": "5314",
}

WKM_TEMP_TENTHS_MAP = {
    "wpm_buffer_temp_b3": "5131",
    "wpm_heating_actual_temp": "5190",
    "wpm_dhw_target_temperature": "5038",
    "wpm_dhw_temp_b2": "5039",
    "wpm_circulation_target_temp": "5041",
    "wpm_circulation_temp_b6": "5027",
    "wpm_flow_temp": "5132",
    "wpm_return_temp": "5581",
    "wpm_condensing_temp": "5611",
    "wpm_discharge_temp": "5146",
    "wpm_suction_temp": "5612",
    "wpm_register_temp": "5200",
    "wpm_evaporating_temp": "5627",
    "wpm_outdoor_air_temp_am": "5145",
    "wpm_water_inlet_temp": "5609",
    "wpm_water_outlet_temp": "5610",
    "wpm_circulation_setpoint_temp": "1084",
    "wpm_norm_outdoor_temp_heating": "1250",
    "wpm_norm_outdoor_temp_cooling": "1388",
}

WKM_PRESSURE_TENTHS_MAP = {
    "wpm_evaporating_pressure_bar": "5613",
    "wpm_condensing_pressure_bar": "5614",
}

WKM_SENSOR_SPECS = (
    ("wpm_thermal_energy_kwh", "Thermische Energie", "energy_kwh"),
    ("wpm_electrical_energy_kwh", "Elektrische Energie", "energy_kwh"),
    ("wpm_environmental_energy_kwh", "Umweltenergie", "energy_kwh_jittery"),
    ("wpm_heating_energy_kwh", "Energie Heizen", "energy_kwh"),
    ("wpm_dhw_energy_kwh", "Energie Warmwasser", "energy_kwh"),
    ("wpm_co2_savings_kg", "CO2-Einsparung", "mass_kg"),
    ("wpm_tree_equivalent", "Baum-Äquivalent", "counter"),
    ("wpm_thermal_power_kw", "Leistung thermisch", "power_kw"),
    ("wpm_electrical_power_kw", "Leistung elektrisch", "power_kw"),
    ("wpm_environmental_power_kw", "Leistung Umwelt", "power_kw"),
)

WKM_EXTRA_SENSOR_SPECS = (
    ("wpm_compressor_frequency_hz", "Verdichterfrequenz", "frequency_hz"),
    ("wpm_hp1_pump_speed_pct", "Pumpendrehzahl HP 1", "pump_percentage"),
    ("wpm_buffer_temp_b3", "Temp. Pufferspeicher B3", "temperature"),
    ("wpm_heating_actual_temp", "Heizwasser Ist-Temp.", "temperature"),
    ("wpm_dhw_target_temperature", "Warmwasser Soll-Temp.", "temperature"),
    ("wpm_dhw_temp_b2", "Warmwasser Ist-Temp. B2", "temperature"),
    ("wpm_circulation_target_temp", "Zirk. Soll-Temp.", "temperature"),
    ("wpm_circulation_temp_b6", "Zirk. Ist-Temp. B6", "temperature"),
    ("wpm_flow_temp", "Vorlauf-Temp.", "temperature"),
    ("wpm_return_temp", "Rücklauf-Temp.", "temperature"),
    ("wpm_condensing_temp", "Kondensationstemp.", "temperature"),
    ("wpm_discharge_temp", "Heißgas-/Druckleitungstemp.", "temperature"),
    ("wpm_suction_temp", "Sauggastemp.", "temperature"),
    ("wpm_register_temp", "Registertemperatur", "temperature"),
    ("wpm_evaporating_temp", "Verdampfungstemp.", "temperature"),
    ("wpm_outdoor_air_temp_am", "Lufttemperatur AM", "temperature"),
    ("wpm_water_inlet_temp", "Wassereintrittstemp.", "temperature"),
    ("wpm_water_outlet_temp", "Wasseraustrittstemp.", "temperature"),
    ("wpm_circulation_setpoint_temp", "Zirkulation Soll-Temp.", "temperature"),
    ("wpm_norm_outdoor_temp_heating", "Norm Außentemp. (Heizen)", "temperature"),
    ("wpm_norm_outdoor_temp_cooling", "Norm Außentemp. (Kühlen)", "temperature"),
    ("wpm_actual_flow_rate", "Aktueller Durchfluss", "flow_rate"),
    ("wpm_expansion_valve_pct", "Expansionsventil", "valve_percentage"),
    ("wpm_evaporating_pressure_bar", "Verdampfungsdruck", "pressure_bar"),
    ("wpm_condensing_pressure_bar", "Kondensationsdruck", "pressure_bar"),
    ("wpm_demand_mode", "Anforderung", None),
    ("wpm_dhw_demand_state", "WW Anforderung", None),
    ("wpm_storage_energy_state", "Speicherenergie", None),
    ("wpm_circulation_pump_q4", "Zirkulationspumpe Q4", None),
)


class WkmDeviceProfile(WpmDeviceProfile):
    profile_name = "WKM 105 Pro Heat Pump"
    query_value_ids = WpmDeviceProfile.query_value_ids + (
        1081,
        1084,
        1250,
        1388,
        1555,
        1785,
        1939,
        1940,
        1941,
        1942,
        5027,
        5038,
        5040,
        5041,
        5064,
        5085,
        5105,
        5119,
        5130,
        5131,
        5132,
        5145,
        5146,
        5151,
        5190,
        5200,
        5205,
        5232,
        5283,
        5284,
        5314,
        5320,
        5321,
        5374,
        5376,
        5516,
        5575,
        5581,
        5582,
        5600,
        5609,
        5610,
        5611,
        5612,
        5613,
        5614,
        5615,
        5627,
    )

    def parse_values_status(self, values: dict) -> dict | None:
        if not isinstance(values, dict):
            return None
        # WKM-specific IDs can arrive without generic WPM IDs in an MQTT frame.
        status = super().parse_values_status(values) or {"unit": "C"}

        # Portal/field fallbacks for 5774/1352/2179 and WKM_*_MAP entries are based on
        # observed WKM 105 Pro frames; verify unconfirmed IDs during soak testing.

        if values.get("5774") is not None:
            fallback_target = _first_present_tenths(values, "1082", "5033")
            if fallback_target is not None:
                status["wpm_target_temperature"] = fallback_target
            else:
                status.pop("wpm_target_temperature", None)
        if values.get("1352") is not None:
            fallback_ch = _first_present_tenths(values, "5033", "1082")
            if fallback_ch is not None:
                status["wpm_setpoint_ch"] = fallback_ch
            else:
                status.pop("wpm_setpoint_ch", None)
        if values.get("2179") is not None:
            fallback_hp = _first_present_tenths(values, "5034", "5039")
            if fallback_hp is not None:
                status["wpm_setpoint_hp"] = fallback_hp
            else:
                status.pop("wpm_setpoint_hp", None)

        for key, val in (
            ("wpm_compressor_frequency_hz", _first_present_word(values, "5205")),
            ("wpm_hp1_pump_speed_pct", _first_present_word(values, "5575")),
            ("wpm_expansion_valve_pct", _first_present_word(values, "5615")),
            ("wpm_actual_flow_rate", _first_present_tenths(values, "5582")),
            ("wpm_demand_mode", _first_present_byte(values, "5040")),
            ("wpm_dhw_demand_state", _first_present_byte(values, "5064")),
            ("wpm_storage_energy_state", _first_present_byte(values, "5130")),
            ("wpm_circulation_pump_q4", _first_present_byte(values, "5151")),
        ):
            if val is not None:
                status[key] = val

        for key, reg_id in WKM_ENERGY_HEX_MAP.items():
            val = _hex_int(values, reg_id)
            if val is not None:
                status[key] = val

        for key, reg_id in WKM_POWER_TENTHS_MAP.items():
            val = _first_present_tenths(values, reg_id)
            if val is not None:
                status[key] = val

        for key, reg_id in WKM_TEMP_TENTHS_MAP.items():
            val = _first_present_tenths(values, reg_id)
            if val is not None:
                status[key] = val

        for key, reg_id in WKM_PRESSURE_TENTHS_MAP.items():
            val = _first_present_tenths(values, reg_id)
            if val is not None:
                status[key] = val

        schedule_map = {
            "wpm_schedule_dhw_a": "1081",
            "wpm_schedule_dhw_b": "1939",
            "wpm_schedule_dhw_c": "1940",
            "wpm_schedule_circulation": "1555",
            "wpm_schedule_hc_a": "1785",
            "wpm_schedule_hc_b": "1941",
            "wpm_schedule_hc_c": "1942",
        }
        schedules = {}
        for sched_key, reg_id in schedule_map.items():
            decoded = _decode_wpm_schedule(values.get(reg_id))
            if decoded is not None:
                schedules[sched_key] = decoded
        if schedules:
            status["wpm_schedules"] = schedules

        return status if any(key != "unit" for key in status) else None

    def sensors_for_data(self, data: dict | None):
        parent_fn = getattr(super(), "sensors_for_data", None)
        sensors = list(parent_fn(data) or ()) if callable(parent_fn) else []
        if not isinstance(data, dict):
            return sensors
        existing_keys = {item[0] for item in sensors}
        for key, name, kind in WKM_SENSOR_SPECS:
            if key in data and data[key] is not None and key not in existing_keys:
                sensors.append((key, name, kind))
                existing_keys.add(key)
        for key, name, kind in WKM_EXTRA_SENSOR_SPECS:
            if key in data and data[key] is not None and key not in existing_keys:
                sensors.append((key, name, kind))
                existing_keys.add(key)
        return sensors