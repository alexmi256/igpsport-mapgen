# Contributing

Thanks for looking. Two kinds of contribution are welcome and they have different costs.

## Adding an area

The cheapest useful contribution: one TOML file. Read
[docs/adding-an-area.md](docs/adding-an-area.md), open a PR with the file, and include the tile count
(`just areas`) and a build log. One area per PR.

The centre must be a landmark or a city hall — never a home address. That is a hard rule, not a nicety:
these files are the only place in the repo where a real location could leak.

## Changing the pipeline

Read [AGENTS.md](AGENTS.md) first, particularly the ground rules. The budget model, the bike guard and the
protection of cycleways exist because of specific failures measured on hardware; changing one without a new
measurement makes every published map a guess.

Run the gate before pushing:

```bash
just setup
just check          # ruff, format check, mypy, pytest with coverage
```

CI runs exactly that. Coverage must stay at or above the gate in `pyproject.toml` (currently 80 %, actual
95 %) — add a test rather than lowering the number.

## Reporting a rendering problem

"I installed the map and X is missing" is actionable only with the detail that separates the three causes:
the data, the budget, or the firmware.

Please include:

- the map filename (it carries the source date and the tile span),
- the zoom level where the feature is missing (the minor path classes only draw at 200 m and closer),
- the device model,
- an OSM link to one thing that is missing and one thing nearby that draws.

`docs/device-limits.md` explains which of those causes are already known: a z14 tile over about 2 300 records
loses classes wholesale, and a POI without a name is never drawn.

## Reporting a firmware difference

If a build that used to draw now does not, the budget numbers in this repo may have moved. Open an issue with
the firmware version — that is what the re-measurement harness (issue #3) is meant to make routine.

## Licence

Contributions are accepted under the MIT licence, and map data remains © OpenStreetMap contributors under
the ODbL.
