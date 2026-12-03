# AGENTS.md

Ground rules for anyone — human or agent — working in this repository.

## What this project is

A pipeline that turns an OSM extract into mapsforge `.map` files for iGPSPORT bike
computers. Python orchestrates; `osmium`, `osmosis` + the mapsforge writer, and a small Java
dumper do the heavy lifting. `areas/*.toml` describes what to build; everything else is
machinery.

## Ground rules

1. **Never ship a map you have not measured.** Every build runs `DumpMap tilecounts` and the
   build fails the budget check if a tile is over. A map that skips this looks fine in a
   renderer and truncates on hardware — the exact failure this project exists to avoid.
2. **Protection beats exclusion.** Cycleways and paths are removed from the pruning
   candidates entirely. Any new exclusion rule must be checked against the bike guard
   (`rules.has_bike_tags`) — 14 cycleways in Montreal are dual-tagged
   `highway=footway`+`footway=sidewalk` and were deleted before that check existed.
3. **The budget is per tile, not per map.** Thinning is applied only to tiles that are over;
   a global length filter drags a whole province down to fix one city block.
4. **POIs need a name to render.** Do not remove the name-injection rules thinking they are
   cosmetic; unnamed POIs are invisible on the device.
5. **Do not touch `Router/*.rtd` or `*C.map`.** Vendor routing and contours stay official.
6. **Never commit an extract, a `.map`, or a jar.** `work/`, `dist/`, `*.pbf`, `*.opl`,
   `*.map` are git-ignored on purpose; CI downloads and rebuilds.
7. **Coordinate precision in fixtures.** Area files may contain a city centre; they must
   never contain a contributor's home address. Use a landmark or a city-hall coordinate.

## Layout

```
src/igpsport_mapgen/
  areas.py      area TOML loading and validation
  build.py      subprocess wrappers: osmium, osmosis, java (no logic)
  cli.py        argparse entry point (excluded from coverage)
  geocode.py    tile maths, bbox alignment, iGPSPORT filename geocodes
  measure.py    tile-load parsing and the weighted score
  opl.py        OPL parse/rewrite, including the %20% escaping quirk
  pipeline.py   end-to-end orchestration for one area
  prepare.py    the streaming prepare pass (drop / name / remap)
  rules.py      tag matching, the bike guard, remap definitions
  thin.py       pruning planner (pure) + candidate loader (numpy)
  profiles/     mapsforge tag profiles shipped with the package
areas/          one TOML per map; montreal.toml is the worked example
tools/          DumpMap.java — per-tile record and point counts
docs/           device limits and the guide to adding an area
tests/          pytest suite; no network, no subprocesses
```

## Load-bearing numbers

| value | meaning | consequence if wrong |
|---|---|---|
| 2 300 | per-tile weighted limit (`records + points/50`) | above ~2 530 the firmware truncates the tile |
| 2 350 / 2 400 | records that draw / lose paths, measured | the whole budget is derived from this pair |
| 50 | points per record in the score | too low and vertex-heavy tiles slip through |
| 13,14 | zoom bands of the main map | the overview is 9-11, never merged into the main file |

These come from hardware testing, not from documentation. Changing one without a new
measurement makes every published map a guess.

## The core loop

```
extract -> OPL -> prepare -> PBF -> build -> measure -> (thin -> build) -> package
```

Invariants:

* `prepare` is streaming and constant-memory; it must stay that way or a 26 M-node area
  cannot be processed.
* `thin` only ever removes ways from tiles that exceeded the budget, and never a protected
  class.
* The filename encodes the source date and the tile span; a build must carry both
  truthfully. Spans are `tiles - 1`.
* `pipeline.build_area` is the only place that decides output filenames.

## Commands

```bash
just setup      # venv + dev deps
just check      # ruff, format check, mypy, pytest with coverage
just areas      # list buildable areas
just build --area montreal
```

`just check` must be green before any commit. mypy is expected to report
"no issues found" — getting there by deleting a check is not acceptable; annotate instead.

## Testing rules

* No test may open a socket or spawn a process; `tests/conftest.py` enforces both.
* Test the pure logic (rules, geocode, OPL rewriting, the pruning planner) rather than the
  subprocess wrappers, which are covered by argument-vector assertions.
* A test that encodes a hardware measurement must cite it in the docstring, so the next
  person knows what to re-measure rather than what to re-read.

## Conventions

* ruff, line length 120, single quotes; the formatter owns line length.
* Two requirement files; dev pulls runtime in with `-r requirements.txt`.
* Commit messages from a file or heredoc when they quote code, never `-m "..."`.
* Documentation states measurements and their provenance. If something is inferred and not
  tested on hardware, say so in that sentence.

## Known state

* Verified on hardware: the record ceiling, the named-POI requirement, zoom gating of
  minor path classes, `place=village`/`town` label behaviour, alleys disappearing from
  dense tiles, and that `amenity=toilets` never renders.
* Not verified: whether the ceiling differs at z9-11 overview zooms; the overview is built
  to the same budget by assumption. Merging road chains for a denser overview is not
  implemented.
* The `budget` extra (numpy) is required for areas big enough to need thinning; small areas
  build without it.
