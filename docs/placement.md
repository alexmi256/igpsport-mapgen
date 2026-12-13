# Map placement: what is measured, what only the device can answer

Issue #6 reports a map that is correct at the rider's position and increasingly wrong about
a kilometre away. That signature is consistent with a per-tile origin or scale error, not a
whole-file offset: a fixed translation would be wrong everywhere, including where the rider
stands.

Everything in this document is either **measured offline with the stock mapsforge reader**
or marked **device-needed**. No on-device result for the probes exists yet. Do not replace a
"device-needed" row with a renderer preview; the firmware is the only oracle for placement.

## The probe files

All three probes cover the same z14 tile and contain the same geometry. They differ only in
the header version or the zoom subfiles, so the comparison is controlled.

| probe | file | what differs | hypothesis |
|---|---|---|---|
| plain | `plain/CA00002612133QJ4IR000000.map` | stock version `0x00000003`, z13 + z14 subfiles | baseline |
| vendor flag | `vendorflag/CA00002612133QJ4IR000000.map` | version `0x80000003`, one byte different | H1 |
| z14 only | `z14only/CA00002612133QJ4IR000000.map` | one z14 subfile, no z13 | H3 |

The filename is deliberately identical in all three directories: the device should see the
same name and geocode, and only the content changes. **Install one at a time**; remove the
previous probe from `Maps/` first. Keeping the plain and patched files on the device at once
would recreate the ambiguity this probe is meant to remove.

Generate the source and coordinates with:

```bash
PYTHONPATH=src python tools/make_probe.py --outdir work/probe
```

`work/probe/README.md` is the same coordinate table in the directory with the maps.
`work/probe/expected.json` is the machine-readable truth table used by the checker.

## Exact coordinates

Area: z14 tile x=4843, y=5859.

| field | value |
|---|---|
| bounds | 45.5217439, -73.5864258 → 45.5371367, -73.5644531 |
| origin (distance 0) | **45.5236516, -73.5837028** |
| bearing | **45° true** (clockwise from north, not magnetic) |
| length | 1 200 m |
| tile size | 1 713.5 m east-west, 1 710.6 m north-south |

The way is `highway=primary`, so it is present in both the z13 and z14 subfiles. The POIs are
`tourism=attraction`, whose profile rule is `zoom-appear=14`, so they exist **only in the
z14 subfile**. If the device draws the z13 subfile at a z14 zoom, every POI icon disappears.

### POIs, every 100 m

Each POI is named with its true great-circle distance from the origin. The firmware does not
display POI names (measured, see `docs/device-limits.md`), so compare icon positions, not
labels.

| # | distance (m) | latitude | longitude |
|---|---|---|---|
| 0 | 0 | 45.5236516 | -73.5837028 |
| 1 | 100 | 45.5242875 | -73.5827952 |
| 2 | 200 | 45.5249234 | -73.5818875 |
| 3 | 300 | 45.5255593 | -73.5809798 |
| 4 | 400 | 45.5261952 | -73.5800720 |
| 5 | 500 | 45.5268311 | -73.5791643 |
| 6 | 600 | 45.5274670 | -73.5782565 |
| 7 | 700 | 45.5281028 | -73.5773487 |
| 8 | 800 | 45.5287387 | -73.5764409 |
| 9 | 900 | 45.5293746 | -73.5755331 |
| 10 | 1 000 | 45.5300104 | -73.5746253 |
| 11 | 1 100 | 45.5306462 | -73.5737174 |
| 12 | 1 200 | 45.5312821 | -73.5728095 |

### Vertices, every 50 m

| # | distance (m) | latitude | longitude |
|---|---|---|---|
| 0 | 0 | 45.5236516 | -73.5837028 |
| 1 | 50 | 45.5239696 | -73.5832490 |
| 2 | 100 | 45.5242875 | -73.5827952 |
| 3 | 150 | 45.5246055 | -73.5823413 |
| 4 | 200 | 45.5249234 | -73.5818875 |
| 5 | 250 | 45.5252414 | -73.5814336 |
| 6 | 300 | 45.5255593 | -73.5809798 |
| 7 | 350 | 45.5258773 | -73.5805259 |
| 8 | 400 | 45.5261952 | -73.5800720 |
| 9 | 450 | 45.5265132 | -73.5796182 |
| 10 | 500 | 45.5268311 | -73.5791643 |
| 11 | 550 | 45.5271490 | -73.5787104 |
| 12 | 600 | 45.5274670 | -73.5782565 |
| 13 | 650 | 45.5277849 | -73.5778026 |
| 14 | 700 | 45.5281028 | -73.5773487 |
| 15 | 750 | 45.5284208 | -73.5768948 |
| 16 | 800 | 45.5287387 | -73.5764409 |
| 17 | 850 | 45.5290566 | -73.5759870 |
| 18 | 900 | 45.5293746 | -73.5755331 |
| 19 | 950 | 45.5296925 | -73.5750792 |
| 20 | 1 000 | 45.5300104 | -73.5746253 |
| 21 | 1 050 | 45.5303283 | -73.5741713 |
| 22 | 1 100 | 45.5306462 | -73.5737174 |
| 23 | 1 150 | 45.5309642 | -73.5732634 |
| 24 | 1 200 | 45.5312821 | -73.5728095 |

## What was measured offline

### 1. The writer round-trips the probe to within 8 cm

`CoordDump` decoded all 13 POIs from the built plain map. Compared with the truth table:

| measurement | result |
|---|---|
| POIs decoded | 13 of 13 |
| mean absolute error | 0.050 m |
| worst absolute error | **0.083 m** at 600 m |
| error at 1 200 m | 0.073 m |

The error does not grow with distance: at 1 200 m it is smaller than at 600 m. There is no
linear scale error in the file this pipeline writes, and no tile-origin error visible to the
stock reader.

`GeoCheck` walked every tile in each built band:

| file | zoom | tiles | points | outside tile | worst outside |
|---|---|---|---|---|---|
| plain | 13 | 1 | 25 | 0 | 0.0 m |
| plain | 14 | 1 | 25 | 0 | 0.0 m |
| z14 only | 14 | 1 | 25 | 0 | 0.0 m |

The z13 subfile stores the same 25 vertices; its first six decode 0.054 m from their z14
positions, a constant offset from z13's coarser coordinate grid, not a scale error.

### 2. The variant differs in exactly one byte

`patch_version` changes offsets `0x18..0x1C` from `00 00 00 03` to `80 00 00 03`:

| file | length | differing bytes | version |
|---|---|---|---|
| plain | 557 B | — | `0x00000003` |
| vendor flag | 557 B | 1 (`0x18`: `00` → `80`) | `0x80000003` |

The stock mapsforge reader rejects the patched file:

```text
org.mapsforge.map.reader.header.MapFileException: unsupported file version: -2147483645
```

That is expected and useful: the firmware accepts the vendor maps carrying this flag, so the
flag is read by the firmware but not by the stock reader. Any difference between `plain` and
`vendorflag` **on the device** therefore comes from the firmware's handling of the flag, not
from different coordinates.

### 3. Vendor and our coordinates agree where they share a feature

The released Montreal map and the vendor Canada map both contain the probe tile. Clearing the
vendor version byte (so the stock reader can open it) and decoding tile 4843,5859 from both:

| measurement | result |
|---|---|
| shared named POIs | 8 |
| coordinates identical to 1e-7° | 4 |
| within 4.05 m | 7 of 8 |
| largest difference | 32.95 m (`Vélo Urbain`) |

The 32.95 m case is a name shared by what are probably two different OSM nodes (the vendor map
is from 2023, ours from 2026), not a coordinate-convention difference. The four exactly equal
positions show that the high version bit does not change absolute coordinate decoding for a
reader that accepts the rest of the file.

This is offline evidence, not firmware evidence. It says the payload is not encoded
differently; it cannot say what the firmware does with the flag.

## Hypotheses and what separates them

| hypothesis | offline status | probe that decides it on device |
|---|---|---|
| **H1** — the firmware branches on `0x80000000` | payload identical, flag rejected by the stock reader; firmware behaviour unknown | `plain` vs `vendorflag`, same route and zooms |
| **H2** — firmware uses a different tile origin | writer stores every point inside its own tile and round-trips within 8 cm; a *firmware* origin convention is still possible | `plain`: a constant offset at every distance means H2; a scale error means H3 |
| **H3** — firmware draws the z13 subfile at z14 | confirmed in the file: plain has two subfiles, z14-only has one; z13 has **no POIs** because `tourism=attraction` is `zoom-appear=14` | `z14only`: if it is correct while `plain` drifts, H3 is confirmed |

Geometric predictions:

* **H2, constant origin shift:** all POIs are displaced by the same vector, including the
  origin; the bearing is unchanged (or reflected, if the convention mirrors an axis).
* **H3, z13 content drawn at z14:** scale about the tile origin is 2×; at distance *d* the
  error is *d*. The 1 200 m POI would be drawn about 2 400 m from the origin. The z13 subfile
  also contains no POI icons at all, so "all icons vanish" is the first thing to check.
* **H1, flag semantics:** no change between `plain` and `vendorflag` disproves it; a change
  confirms it, and the change will look like H2 or H3 depending on what the flag selects.

## Ride and observe

The origin is on the ruler, not at the tile corner. Stand at the origin coordinate, then ride
or walk the line and take screenshots at 600 m and 1 200 m. Do the same at each zoom.

1. Install `plain` alone. At the origin, record the GPS position and a screenshot at 200 m,
   500 m and 1 km zoom.
2. Ride to the 600 m POI and then the 1 200 m POI; screenshot at each, same three zooms.
3. Record whether the line points 45° east of north and whether the far icon is 1 200 m away
   as measured by GPS.
4. Replace with `vendorflag`; repeat steps 1-3.
5. Replace with `z14only`; repeat steps 1-3.
6. Write the observed offset (metres, and the direction if visible) into the table below and
   comment on issue #6.

Expected readings, in metres, per zoom. `0 / 600 / 1 200` are the three observation points.

| probe | zoom | if correct | if H2 (constant shift) | if H3 (z13 drawn) | observed (m) |
|---|---|---|---|---|---|
| plain | 200 m | 0 / 0 / 0 | s / s / s | 0 / 600 / 1 200 |  |
| plain | 500 m | 0 / 0 / 0 | s / s / s | 0 / 600 / 1 200 |  |
| plain | 1 km | 0 / 0 / 0 | s / s / s | 0 / 600 / 1 200 |  |
| vendorflag | 200 m | 0 / 0 / 0 | s / s / s | 0 / 600 / 1 200 |  |
| vendorflag | 500 m | 0 / 0 / 0 | s / s / s | 0 / 600 / 1 200 |  |
| vendorflag | 1 km | 0 / 0 / 0 | s / s / s | 0 / 600 / 1 200 |  |
| z14only | 200 m | 0 / 0 / 0 | s / s / s | not applicable (no z13) |  |
| z14only | 500 m | 0 / 0 / 0 | s / s / s | not applicable (no z13) |  |
| z14only | 1 km | 0 / 0 / 0 | s / s / s | not applicable (no z13) |  |

`s` is whatever constant offset the origin screenshot shows. A negative result (all zeros on
all three probes) is as important as a positive one: it rules out all three hypotheses and
sends the investigation to the renderer's viewport or the GPS track, not the map file.

## Offline checker

The Java tools are ports of the checkers used to produce the numbers above:

```bash
# build the probe first (see work/probe/README.md)
javac -cp "$READER_CLASSPATH" tools/GeoCheck.java tools/CoordDump.java
java -cp "$READER_CLASSPATH:tools" GeoCheck work/probe/plain/*.map 14
java -cp "$READER_CLASSPATH:tools" CoordDump work/probe/plain/*.map 14 4843 5859 1 25 > dump.txt

PYTHONPATH=src python tools/map_header.py work/probe/*/*.map
PYTHONPATH=src python tools/check_probe.py \
  --expected work/probe/expected.json --dump dump.txt --tile-x 4843 --tile-y 5859
```

`tests/fixtures/probe-coord-dump.txt` is the real `CoordDump` output from the plain probe.
The map itself is not committed (`*.map` is ignored on purpose); the text dump is. The test
`test_built_probe_fixture_decodes_within_ten_centimetres` asserts every POI in that dump is
within 0.1 m of the coordinate table above.

## Next action

Ride the `plain` probe once and report the observed offset at 0 m, 600 m and 1 200 m at
200 m, 500 m and 1 km zoom. That single result separates H1/H2/H3; the other two probes only
confirm the winner. Until then, placement is the one firmware behaviour this project has not
measured.
