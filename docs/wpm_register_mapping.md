# WPM/WKF register mapping assistant

Version 0.5.1 adds a read-only mapping assistant for WPM/WKF devices. It helps
identify unknown SmartWeb value IDs without sending speculative writes to the
heat pump.

## Capture one setting

1. Wait until the REMKO communication-status sensor reports `ready` and values
   are updating.
2. On the device page, press the diagnostic button **Start register mapping
   capture**.
3. Change exactly one setting in the official REMKO app or on the controller.
4. Open the diagnostic sensor **Register mapping capture** and inspect its
   `observations` attribute. Each observation contains a timestamp and the
   changed value IDs with `old` and `new` raw values.
5. Restore the setting to its original value. A matching reverse transition is
   much stronger evidence than a single change.
6. Repeat the capture separately for each setting. Do not combine unrelated
   changes in one observation.

The capture stays in memory only. Starting a new capture clears the previous
result, and restarting Home Assistant removes it. At most 20 observations and
50 changes per observation are retained.

## Interpreting the result

- Prefer IDs that change in both directions exactly when the selected setting
  changes.
- Ignore temperatures, counters, and operating values that continue changing
  independently.
- Repeat the same test at least once before assigning a meaning to an ID.
- An observed correlation proves a read mapping, not necessarily that writing
  the same ID is safe. Write support needs separate device readback evidence.

## WKF 120 firmware 4.26 status

From the 35 IDs reported in issue #13:

- Already interpreted by the WPM profile: `1082`, `1946`, `1951`, `5001`,
  `5034`, `5039`, `5055`.
- General portal/device metadata in the REMKO JavaScript, not confirmed WPM
  controls: `3950`, `5074`, `5106`, `5198`.
- `1088` belongs to the separate WSP profile and is not treated as a WKF/WPM
  mapping.
- `1137` is only a commented/unconfirmed candidate in the REMKO JavaScript.
- Still unidentified: `1014`, `1220`, `1249`, `1726`, `1727`, `1935`, `1937`,
  `1938`, `1967`, `1976`, `1978`, `1979`, `5029`, `5109`, `5148`, `5182`,
  `5229`, `5230`, `5240`, `5292`, `5763`, `5870`.

When reporting a mapping, include the device model and firmware, the setting
changed, both forward and reverse transitions, and approximate timestamps.
Remove credentials and personal data before sharing diagnostics.

## WKM 105 Pro: identified values and remaining validation

The WKM-specific profile extends the general WPM profile. It can decode
WKM-only MQTT status frames even when no generic WPM IDs are included.
Known mappings tested with synthetic, **redacted** value frames include:

| SmartWeb value ID | Decoding / entity | Notes |
|---|---|---|
| `5600` | `wpm_environmental_energy_kwh`, integer kWh | ±1 kWh jitter observed; `MEASUREMENT`, no `device_class` |
| `5119`, `5105` | Thermal / electrical energy, integer kWh | `TOTAL_INCREASING` only for these normal counters |
| `5321`, `5320`, `5314` | Power, tenths of kW | Validate device-specific availability |
| `5205` | Compressor frequency, Hz | Value as reported |
| `5131`, `5038` | Buffer / DHW target temperature, tenths °C | Read-only telemetry |
| `5582` | Flow, tenths L/min | Validate scaling on device |
| `5613`, `5614` | Pressures, tenths bar | Validate scaling on device |
| `1951`, `1079`, `1936`, `2149` | Main, DHW, profile and time-mode selects | Writes require confirmed readback |

**Register 5600 / recorder:** This energy value is *not monotonic* on the
observed WKM 105 Pro. Assigning `TOTAL_INCREASING` would interpret a small
downward correction as a counter reset. The integration therefore presents
this sensor as `state_class=measurement`, with unit `kWh` and **no**
`device_class` (Home Assistant forbids `energy` + `measurement`). It remains
a readable kWh value, but is not an energy-meter entity and must not be
added to the Energy Dashboard as a consumption source. Other monotonic
energy sensors retain `device_class=energy` and `total_increasing`.
Older Home Assistant long-term statistics for the same entity may require
inspection or repair in Developer Tools → Statistics after upgrading. Unit
tests validate the metadata and the 1000 → 999 → 1000 kWh transition; they
do **not** operate a real Home Assistant recorder database.

**Value ID 4113 / manual defrost:** This is a SmartWeb *value ID*, not a
Modbus register number. Both the WPM read translation and write translation
map it to **Modbus coil 88** (decimal; address `0x0058`). A read of coil 88
= 0 produces `4113: "00"`; a read of coil 88 = 1 produces `"01"`.
Coil 82 must not be confused with coil 88. The WPM value writer exposes the
same ID but the device-side effects, permissions and pulse/hold behavior of
manual defrost are **not verified**. Do not automate this control without
manufacturer guidance and device readback testing.

**Soak test status:** Not completed in this repository snapshot.
