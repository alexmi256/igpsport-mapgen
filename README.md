# igpsport-mapgen

Build **mapsforge maps for iGPSPORT bike computers** from OpenStreetMap data — with bike
lanes protected, pavement you don't want removed, and every tile kept under the load
limit the firmware actually tolerates.

Built for the **BiNavi Air / BiNavi / iGS800 / BSC500** ("V3") map family, which all share
one map format. The iGS630S and lower models use a different format and are **not**
supported.

## Get a map without building one

Every successful build is published as a GitHub release tagged `map-<area>-<YYMMDD>`, the
date being the OSM extract's publication date, so two releases never carry the same data.
Download the `.map` files from the latest release and copy them into the `Maps/` folder of the
device. A scheduled run that finds the source unchanged publishes nothing.

```text
<device>/Maps/
  CA00002611071U128402H02I.map     main map (zoom 13 + 14)
  CA00A0261107044050006005.map     overview (zoom 9-11), optional but recommended
```

Two rules for installing:

1. Remove or back up the vendor map you are replacing. Two files covering the same tiles
   produce rendering that looks broken rather than merged.
2. Keep the vendor `Router/*.rtd` and `*C.map` (contours) files. This project generates
   visual maps only — routing and contours stay official.

## Build a map for your own area

You need `osmium`, a JDK, osmosis and the mapsforge jars. The Python side installs into a venv.

```bash
# 1. tooling
sudo apt install osmium-tool default-jdk unzip     # Debian/Ubuntu

# 2. jars: the writer is on GitHub releases, the reader stack on Maven Central,
#    and osmosis is required because the writer is an osmosis task, not a program.
mkdir -p ~/jars && cd ~/jars
curl -LO https://github.com/mapsforge/mapsforge/releases/download/0.27.0/mapsforge-map-writer-0.27.0-jar-with-dependencies.jar
curl -LO https://repo1.maven.org/maven2/org/mapsforge/mapsforge-map-reader/0.25.0/mapsforge-map-reader-0.25.0.jar
curl -LO https://repo1.maven.org/maven2/org/mapsforge/mapsforge-map/0.25.0/mapsforge-map-0.25.0.jar
curl -LO https://repo1.maven.org/maven2/org/mapsforge/mapsforge-core/0.25.0/mapsforge-core-0.25.0.jar
curl -LO https://github.com/openstreetmap/osmosis/releases/download/0.49.2/osmosis-0.49.2.zip
unzip -q osmosis-0.49.2.zip

# 3. this repo
git clone https://github.com/<you>/igpsport-mapgen.git && cd igpsport-mapgen
just setup
```

Now describe your area in `areas/<name>.toml` — a centre and a radius is enough:

```toml
name = "my-area"
country = "FR"
centre = [45.7640, 4.8357]          # Lyon
radius_km = 60
source_url = "https://download.geofabrik.de/europe/france/rhone-alpes-latest.osm.pbf"
region = "rhone-alpes"
```

Check it, then build:

```bash
just areas                          # list what will be built
just build --area my-area           # needs MAPSFORGE_* variables, see below
```

`just build` reads five environment variables so no jar paths are committed:

```bash
export MAPSFORGE_WRITER=~/jars/mapsforge-map-writer-0.27.0-jar-with-dependencies.jar
export MAPSFORGE_READER_API=~/jars/mapsforge-map-reader-0.25.0.jar
export MAPSFORGE_READER=~/jars/mapsforge-map-0.25.0.jar
export MAPSFORGE_CORE=~/jars/mapsforge-core-0.25.0.jar
export OSMOSIS_LIB=~/jars/osmosis-0.49.2/lib
just build --area my-area
```

Output lands in `dist/` with the filename the device expects. A city-sized area builds in
a few minutes; a 150 km area takes roughly 20 minutes and peaks around 7 GB of RAM.

## What goes into the map

The defaults are tuned for riding, not for cartographic completeness:

| rule | why |
|---|---|
| cycleways and paths are **never** pruned | the point of the map |
| concrete and asphalt sidewalks dropped, plus signalised crossings | you ride on the road, not the pavement |
| alleys drawn as thin `pedestrian` lines | they are ridable and previously vanished |
| restaurants and fast food excluded | hundreds of them, no use on a ride |
| unnamed POIs get a synthetic name | the firmware only draws POIs that carry one |

Every area file controls this; see the comments in `areas/montreal.toml`.

## Why not just use the vendor map, or another generator?

Two measured firmware limits explain most of the difference, and both were discovered by
testing on hardware rather than inferred:

* **A z14 tile that holds more than ~2 300 records stops drawing.** Paths go first, then
  roads and area fills. Dense city tiles in a naive build hold 7 000 and lose most of the
  park paths. This project measures every tile of the finished map and thins **only** the
  ones that are over.
* **A POI renders only if it has a name**, and the name is never displayed. A Montréal
  block holds 6 849 bike racks of which 9 are named in OSM — so a stock build shows 9.

The details, including the experiments behind them, are in
[docs/device-limits.md](docs/device-limits.md). Absolute placement — whether the firmware
draws a correctly encoded map in the right place — is a separate question and has its own
one-tile probes and observation sheet in [docs/placement.md](docs/placement.md).

## Adding an area to this repository

If your area is one a lot of people would want, add an `areas/<name>.toml` and open a PR —
CI validates every area file and builds should stay under the workflow budget. The full
walkthrough, including how to pick a source extract and a radius, is in
[docs/adding-an-area.md](docs/adding-an-area.md); [CONTRIBUTING.md](CONTRIBUTING.md) covers the
review expectations.

## Development

```bash
just check     # ruff + ruff format --check + mypy + pytest with coverage
```

Typed with mypy (no untyped definitions), tested with pytest, coverage gated at 80 % (95 %
today). `AGENTS.md` records the invariants a change must not break.

## Limitations

* Visual maps only — no routing graph (`Router/*.rtd`) and no contours (`*C.map`).
* Coverage is clipped to the source extract. An area that crosses a border needs one
  source per country; the Montreal area is Quebec-only for that reason.
* The 2 300-record budget is a measured value for this firmware family, not a documented
  specification; a firmware update could move it. A build is refused rather than published
  if any tile still exceeds the measured failure point (2 530 on the weighted score).
* The overview layer keeps roads, water and place labels. A generalisation pass that
  merges road chains would let it carry landcover too — see the issues.

## Licence

MIT. Map data © OpenStreetMap contributors, ODbL.
