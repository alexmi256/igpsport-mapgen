# What the firmware actually renders

Everything here was measured on a **BiNavi Air** by putting test maps on the device and
looking at them. It is the reason this project exists: the vendor's own maps are built from
OSM too, but they are not built to these limits, so they lose most bike parking, most
toilets and — in dense areas — most footpaths.

Treat the numbers as behaviour of one firmware version, not as a specification.

## 1. A tile that holds too much stops drawing

The map file stores data per tile. A z14 tile (about 1.7 × 1.7 km) that carries more than
roughly 2 300 records is truncated by the renderer, and it does not truncate one class — the
whole tile degrades.

| tile load (records / points) | what drew |
|---|---|
| 1 731 / 6 868 — paths only | every path |
| 1 753 / 7 481 — paths + areas | every path (areas are innocent) |
| 2 062 / 8 353 | every path |
| 2 323 / ~8 500 | every path |
| **2 350 / 8 600** | **every path** |
| **2 400 / 9 038** | **paths missing** |
| 2 422 / 8 890 — paths + roads | most paths missing |
| 2 444 / 9 503 | most paths missing, some area fills gone |
| 2 350 / 17 976 | paths, roads *and* area fills gone |

So the ceiling sits between 2 350 and 2 400 records at typical geometry, and the failure is
not selective: push a tile over with vertices alone and the area fills disappear with the
paths.

Vertices are not free but they are cheap. Two builds pull the two metrics apart:

| build | records | points | drew |
|---|---|---|---|
| many records, few points | 2 481 | 6 668 | paths missing |
| few records, many points | 1 972 | 22 902 | everything |

That bounds the weight of one vertex at roughly 1/40 to 1/160 of a record, so the budget this
project uses is `score = records + points/50`. It thins towards 2 300, and it refuses to
publish a map that still has any tile past **2 530** — the midpoint between the tile that
draws and the tile that fails. Nothing in the format warns you; the loss is silent and looks
like a missing feature.

## 2. A POI renders only if it has a name

Two `amenity=bicycle_parking` nodes across the street from each other, both present in the
built map with identical tags, differed only by `name=Stationnement pour vélos`. The named
one drew; the unnamed one never appeared. A probe map where no POI carried a name drew
nothing at all — not even a restaurant, which normally draws.

The name is **never displayed**. Naming 133 racks within 600 m produced icons and no labels.

This matters in real data: a Montréal block holds 6 849 bike racks of which 9 are named,
and 128 toilets of which 3 are. A stock build therefore shows a handful.

## 3. Zoom gates the minor classes

Path classes (`footway`, `path`, `cycleway`) appear at 200 m and closer, and are absent at
500 m and wider even when the map contains them. A map that looks empty at 1 km is not
necessarily missing anything — this cost a full investigation before it was understood.

Labels go the other way: `place=village` draws its name at any zoom, `place=town` only at
500 m and wider, and `place=country` never.

## 4. Some tags simply never render

`amenity=toilets` draws nothing, named or not, although it appears in the POI dictionary of
every official package. `place=city` draws as a text label and no icon. Of 234 OSM Carto
symbols probed, the types that rendered something were: restaurant, fast_food, hospital,
bicycle_parking, `shop=bicycle`, `tourism=attraction`, `railway=station`, plus the `place=*`
labels above.

The vendor's Andorra file contains 68 unnamed POIs out of 363 — all 31 toilets, 6 of 7
hospitals, 3 of 4 racks. Under rule 2 those never render on their own maps, which is the
clearest evidence that their pipeline is not validated against the device.

## 5. Things that were tested and ruled out

Worth recording so nobody repeats them:

* **Segment length is not a factor.** 25 m lines draw as reliably as 250 m ones.
* **Areas do not paint over lines.** A tile with every park polygon and no roads draws
  every path.
* **Sub-metre segments vanish.** The renderer culls sub-pixel segments, so a way built only
  from 0.4-0.7 m steps disappears entirely, and 3 m stubs are invisible at any zoom.
* **Merging collinear ways is not a lever.** Joining same-tag chains at degree-2 nodes
  recovered 0.75 % on a dense city block: footpath networks are grids, not chains.
* **Input order cannot set draw order.** The mapsforge writer re-sorts ways, so emitting
  areas before lines changes nothing.

## 6. Absolute placement is not yet verified

Feature presence and tile load are measured; absolute placement is not. The map file's tiles
are geographically consistent when decoded with the stock reader, and the writer round-trips
a 1 200 m probe to within 8 cm, but the firmware can still draw a valid file in the wrong
place. A report of drift that is zero at the rider's position and grows about a kilometre
away is consistent with a per-tile origin or scale error, not a whole-file shift.

Three one-tile probes (`plain`, `vendorflag`, `z14only`), the exact coordinates and the
expected-vs-observed table per zoom are in [placement.md](placement.md). The on-device result
is still `device-needed`; do not treat a renderer preview as a placement measurement.
