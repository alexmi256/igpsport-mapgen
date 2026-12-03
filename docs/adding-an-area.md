# Adding an area

An area is one TOML file in `areas/`. Adding one is a two-minute job that needs no Python.

## 1. Pick a source extract

The map can only contain what the source contains. Geofabrik publishes per-region extracts
that are refreshed daily:

* index: <https://download.geofabrik.de/>
* use the **`.osm.pbf`** file, not the `.osm.bz2` (the pipeline converts to OPL itself)
* the URL always ends in `-latest.osm.pbf`

A country is usually too big (Quebec alone is 1.2 GB and about 26 M nodes) and a county is
usually right. If your area crosses a border, note that one extract cannot cover both — the
map is clipped to whatever you name here.

## 2. Choose the centre and radius

```toml
centre = [45.5019, -73.5674]   # lat, lon
radius_km = 150
```

The radius is a square, not a circle, and it is expanded outwards to whole z13 tiles (about
2.4 km at the equator) so no tile is half-covered. Half-covered tiles are what produced a
whole tile of missing POIs during development, so the alignment is not cosmetic.

Rules of thumb for the build cost:

| radius | tiles (z14) | build time | peak RAM |
|---|---|---|---|
| 25 km | ~500 | 2-3 min | ~1 GB |
| 60 km | ~3 000 | 6-8 min | ~2 GB |
| 150 km | ~20 000 | 20-30 min | ~7 GB |

## 3. Write the file

Copy `areas/montreal.toml`, change `name`, `country`, `centre`, `radius_km`, `source_url`
and `region`. Use a landmark or city-hall coordinate for `centre` — never a home address.

Then validate and build:

```bash
just areas                          # your area appears with its filenames
just build --area my-area
```

`just areas` printing a filename is the validation: it means the bbox parsed, the tiles
resolved and the geocode encoded.

## 4. Tune the rules (optional)

Everything under `[rules]` is optional; the defaults come from the bike profile and are
described in the comments of `areas/montreal.toml`. The parts worth knowing:

* **`protect`** — classes never pruned when a tile is over budget. Keep `cycleway` and
  `path` unless you have a reason.
* **`exclude`** — a list of tag pairs that must all match. A trailing `*` is a prefix match,
  so `surface = "concrete*"` covers `concrete`, `concrete:plates` and `concrete:lanes`.
  Exclusions never remove a way that carries bike tags.
* **`remap`** — rewrite a class on the way through. The shipped rule draws alleys as thin
  `pedestrian` lines instead of full-width service roads.
* **`name_pois`** — synthetic names for POI types the device would otherwise skip, because a
  POI without a name is not drawn at all.

## 5. Sending it upstream

If the area is broadly useful — a country's main cycling region, a popular holiday area —
open a PR adding the TOML file. Two things speed it up:

1. Say how big it is (radius and tile count from `just areas` plus a build log).
2. Keep it to one area per PR; the scheduled workflow builds every area in the directory,
   so a huge one has to be argued for rather than slipped in.

CI runs `just check` on every PR and `just areas` to prove the file parses. A build of the
new area is not run per-PR — that is what the manual workflow trigger is for.

## Forking instead

You do not need to send anything upstream to get your area. Fork, add the file, and enable
Actions in your fork: the scheduled workflow builds every area in `areas/` and publishes the
result as a release in your fork. Change `.github/workflows/build-map.yml` if you want a
different schedule.
