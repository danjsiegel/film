# Chemistry profiles

Drop a JSON file in this folder to add a new chemistry kit. The app scans `data/*.json`
on startup and lists them in the **Chemistry kit** selector.

## Schema

Every profile must include:

```json
{
  "vendor": "Cinestill",
  "process": "C-41",
  "temperatures_f": [72, 75, 80, 85, 90, 95, 102],
  "temperatures_c": [22, 24, 27, 29.5, 32, 35, 39],
  "times": {
    "normal": { "72": 50.0, "75": 35.0, "80": 21.0, "85": 13.0, "90": 8.5, "95": 5.75, "102": 3.5 },
    "push_+1": { "72": null, "75": 50.0, "80": 28.0, "85": 17.0, "90": 11.0, "95": 7.5, "102": 4.55 },
    "pull_-1": { "72": null, "75": 27.0, "80": 16.25, "85": 10.0, "90": 6.5, "95": 4.5, "102": 2.75 }
  },
  "agitation_schedule": {
    "102": { "continuous_seconds": 10, "interval_seconds": 30 }
  },
  "blix_agitation_schedule": { "continuous_seconds": 10, "interval_seconds": 30 },
  "process_steps": [
    { "step": 1, "name": "Pre-Soak (Optional)", "time": "1 min", "temp": "Developer Temp", "agitation": "None" },
    { "step": 2, "name": "Developer", "time": "dynamic", "temp": "Selected Temp", "agitation": "dynamic" },
    { "step": 3, "name": "Bleach & Fix (Blix)", "time": "8 min", "temp": "75°F–105°F", "agitation": "Same as Developer" },
    { "step": 4, "name": "Wash", "time": "3 min", "temp": "75°F–105°F", "agitation": "Running water" },
    { "step": 5, "name": "Stabilizer", "time": "0.5 – 1 min", "temp": "Room Temp", "agitation": "None" }
  ],
  "reuse_rules": {
    "pint":   { "name": "1 Pint (473 ml)",   "increase_per_roll": 0.04 },
    "quart":  { "name": "1 Quart (946 ml)",  "increase_per_roll": 0.02 },
    "gallon": { "name": "1 Gallon (3.78 L)", "increase_per_roll": 0.005 }
  },
  "mix_ratios": {
    "1_quart": { "water": "20 oz (591 ml)", "dev_a": "8 oz (237 ml)", "dev_b": "2 oz (59 ml)", "dev_c": "2 oz (59 ml)" }
  }
}
```

### Optional fields

- `capacities` — film format capacity by volume
- `agitation_by_temp` — human-readable agitation instructions by temperature
- `blix_agitation_schedule` — agitation schedule for the Blix step. If omitted, defaults to `{ "continuous_seconds": 10, "interval_seconds": 30 }`.

The filename stem (e.g. `cinestill_c41`) becomes the profile ID. The label shown in the
selector is built from `vendor` and `process`.
