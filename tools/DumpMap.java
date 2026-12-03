import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.mapsforge.core.model.*;
import org.mapsforge.map.datastore.*;
import org.mapsforge.map.reader.MapFile;

/**
 * Dump the contents of a mapsforge .map file.
 *
 * Usage:
 *   DumpMap stats   <file.map> <zooms,comma>            -> JSON stats to stdout
 *   DumpMap geojson <file.map> <zooms,comma> <out.geojson>
 */
public final class DumpMap {

    static final int TILE_SIZE = 256;

    static int lon2x(double lon, int z) {
        double n = Math.pow(2, z);
        return (int) Math.floor((lon + 180.0) / 360.0 * n);
    }

    static int lat2y(double lat, int z) {
        double n = Math.pow(2, z);
        double r = Math.toRadians(lat);
        return (int) Math.floor((1.0 - Math.log(Math.tan(r) + 1.0 / Math.cos(r)) / Math.PI) / 2.0 * n);
    }

    static String tagString(List<Tag> tags) {
        TreeMap<String, String> m = new TreeMap<>();
        for (Tag t : tags) {
            if (t == null) continue;
            String k = t.key == null ? "" : t.key;
            String v = t.value == null ? "" : t.value;
            if (k.isEmpty()) continue;
            m.put(k, v);
        }
        StringBuilder sb = new StringBuilder();
        for (Map.Entry<String, String> e : m.entrySet()) {
            if (sb.length() > 0) sb.append('|');
            sb.append(e.getKey()).append('=').append(e.getValue());
        }
        return sb.toString();
    }

    static String nameOf(List<Tag> tags) {
        for (Tag t : tags) {
            if (t != null && "name".equals(t.key)) return t.value == null ? "" : t.value;
        }
        return null;
    }

    static double lineLengthDeg(LatLong[] pts) {
        double sum = 0;
        for (int i = 1; i < pts.length; i++) {
            double dx = pts[i].longitude - pts[i - 1].longitude;
            double dy = pts[i].latitude - pts[i - 1].latitude;
            sum += Math.sqrt(dx * dx + dy * dy);
        }
        return sum;
    }

    static class Collector {
        long ways = 0, pois = 0;
        Map<String, Integer> wayTagCount = new TreeMap<>();
        Map<String, Integer> poiTagCount = new TreeMap<>();
        Map<String, Integer> wayKeyCount = new TreeMap<>();
        Map<String, Integer> poiKeyCount = new TreeMap<>();
        Map<String, Double> wayLenDeg = new TreeMap<>();
        int namedWays = 0, namedPois = 0;
        long points = 0;
        Set<String> seen = new HashSet<>();
        int polygonWays = 0;

        void add(MapReadResult r) {
            if (r == null) return;
            for (Way w : r.ways) {
                if (w == null || w.latLongs == null) continue;
                String key = tagString(w.tags) + "#" + w.latLongs.length;
                double len = 0;
                int npts = 0;
                StringBuilder geoSig = new StringBuilder();
                for (LatLong[] line : w.latLongs) {
                    if (line == null) continue;
                    len += lineLengthDeg(line);
                    npts += line.length;
                    if (line.length > 0) {
                        geoSig.append(line[0].latitude).append(',').append(line[0].longitude).append(';');
                        geoSig.append(line[line.length - 1].latitude).append(',').append(line[line.length - 1].longitude).append(';');
                    }
                }
                key = key + "#" + String.format(Locale.ROOT, "%.7f", len) + "#" + geoSig;
                if (!seen.add(key)) continue;
                ways++;
                points += npts;
                if (w.latLongs.length == 1 && w.latLongs[0].length > 3
                        && w.latLongs[0][0].latitude == w.latLongs[0][w.latLongs[0].length - 1].latitude
                        && w.latLongs[0][0].longitude == w.latLongs[0][w.latLongs[0].length - 1].longitude) {
                    polygonWays++;
                }
                for (Tag t : w.tags) {
                    if (t == null || t.key == null) continue;
                    if (isNameKey(t.key)) {
                        continue;
                    }
                    String kv = t.key + "=" + (t.value == null ? "" : t.value);
                    wayTagCount.merge(kv, 1, Integer::sum);
                    wayKeyCount.merge(t.key, 1, Integer::sum);
                }
                wayLenDeg.merge(tagString(w.tags), len, Double::sum);
                if (nameOf(w.tags) != null) namedWays++;
            }
            for (PointOfInterest p : r.pois) {
                if (p == null) continue;
                String key = "P" + tagString(p.tags) + "#" + String.format(Locale.ROOT, "%.7f,%.7f",
                        p.position.latitude, p.position.longitude);
                if (!seen.add(key)) continue;
                pois++;
                for (Tag t : p.tags) {
                    if (t == null || t.key == null) continue;
                    if (isNameKey(t.key)) {
                        continue;
                    }
                    String kv = t.key + "=" + (t.value == null ? "" : t.value);
                    poiTagCount.merge(kv, 1, Integer::sum);
                    poiKeyCount.merge(t.key, 1, Integer::sum);
                }
                if (nameOf(p.tags) != null) namedPois++;
            }
        }
    }

    static final Set<String> CLASS_KEYS = new HashSet<>(Arrays.asList(
            "highway", "natural", "landuse", "leisure", "waterway", "railway", "boundary",
            "amenity", "shop", "tourism", "place", "barrier", "man_made", "ele", "building",
            "sport", "historic", "office", "healthcare", "highway_extra"));

    static boolean isNameKey(String k) {
        return k.equals("name") || k.startsWith("name:") || k.equals("int_name") || k.equals("ref")
                || k.equals("official_name") || k.equals("alt_name") || k.equals("ele_extra");
    }

    static String classes(Map<String, Integer> tagCount, Set<String> keys) {
        Map<String, TreeMap<String, Integer>> byKey = new TreeMap<>();
        for (Map.Entry<String, Integer> e : tagCount.entrySet()) {
            int i = e.getKey().indexOf('=');
            if (i < 0) continue;
            String k = e.getKey().substring(0, i);
            if (!keys.contains(k)) continue;
            byKey.computeIfAbsent(k, x -> new TreeMap<>()).put(e.getKey().substring(i + 1), e.getValue());
        }
        StringBuilder sb = new StringBuilder("{");
        boolean f1 = true;
        for (Map.Entry<String, TreeMap<String, Integer>> e : byKey.entrySet()) {
            if (!f1) sb.append(", ");
            f1 = false;
            sb.append('"').append(esc(e.getKey())).append("\": {");
            boolean f2 = true;
            for (Map.Entry<String, Integer> v : e.getValue().entrySet()) {
                if (!f2) sb.append(", ");
                f2 = false;
                sb.append('"').append(esc(v.getKey())).append("\": ").append(v.getValue());
            }
            sb.append('}');
        }
        return sb.append('}').toString();
    }

    static String esc(String s) {
        StringBuilder sb = new StringBuilder();
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
            }
        }
        return sb.toString();
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 3) {
            System.err.println("usage: DumpMap stats|geojson <map> <zooms> [out]");
            System.exit(2);
        }
        String mode = args[0];
        MapFile map = new MapFile(new File(args[1]));
        BoundingBox bb = map.boundingBox();
        int[] zooms = Arrays.stream(args[2].split(",")).mapToInt(Integer::parseInt).toArray();

        if ("tilecounts".equals(mode)) {
            // args: tilecounts <map> <zoom> [mincount]
            int z = Integer.parseInt(args[2]);
            int minc = args.length > 3 ? Integer.parseInt(args[3]) : 0;
            int x0 = lon2x(bb.minLongitude, z), x1 = lon2x(bb.maxLongitude, z);
            int y0 = lat2y(bb.maxLatitude, z), y1 = lat2y(bb.minLatitude, z);
            int total = 0, tiles = 0, max = 0;
            java.util.List<String> rows = new ArrayList<>();
            for (int x = x0; x <= x1; x++) {
                for (int y = y0; y <= y1; y++) {
                    Tile tile = new Tile(x, y, (byte) z, TILE_SIZE);
                    if (!map.supportsTile(tile)) continue;
                    MapReadResult r = map.readMapData(tile);
                    if (r == null) continue;
                    int n = r.ways.size() + r.pois.size();
                    if (n == 0) continue;
                    int pts = 0;
                    for (Object o2 : r.ways) {
                        org.mapsforge.core.model.LatLong[][] ll = ((org.mapsforge.map.datastore.Way) o2).latLongs;
                        for (org.mapsforge.core.model.LatLong[] part : ll) pts += part.length;
                    }
                    tiles++; total += n; max = Math.max(max, n);
                    if (n >= minc) rows.add(x + "," + y + " records=" + n + " points=" + pts);
                }
            }
            System.out.println("tiles=" + tiles + " records=" + total + " max=" + max
                    + " mean=" + String.format(Locale.ROOT, "%.1f", tiles == 0 ? 0 : (double) total / tiles));
            for (String s2 : rows) System.out.println(s2);
            map.close();
            return;
        }

        if ("tileorder".equals(mode)) {
            // args: tileorder <map> <zoom> <x> <y>
            int z = Integer.parseInt(args[2]);
            int tx = Integer.parseInt(args[3]);
            int ty = Integer.parseInt(args[4]);
            Tile tile = new Tile(tx, ty, (byte) z, TILE_SIZE);
            MapReadResult r = map.readMapData(tile);
            int i = 0;
            for (Way w : r.ways) {
                StringBuilder sb = new StringBuilder();
                for (Tag t : w.tags) {
                    if (t == null || t.key == null) continue;
                    if (t.key.equals("name")) { sb.append("name=\"").append(t.value).append("\" "); continue; }
                    sb.append(t.key).append('=').append(t.value).append(' ');
                }
                System.out.println((i++) + "\t" + (w.latLongs == null ? 0 : w.latLongs.length) + "\t" + sb);
            }
            for (PointOfInterest poi : r.pois) {
                StringBuilder sb = new StringBuilder();
                for (Tag t : poi.tags) sb.append(t.key).append('=').append(t.value).append(' ');
                System.out.println("POI\t" + sb);
            }
            map.close();
            return;
        }

        if ("stats".equals(mode)) {
            System.out.println("{");
            System.out.println("  \"file\": \"" + esc(args[1]) + "\",");
            System.out.println("  \"bbox\": [" + bb.minLatitude + ", " + bb.minLongitude + ", " + bb.maxLatitude + ", " + bb.maxLongitude + "],");
            System.out.println("  \"zoomLevels\": " + Arrays.toString(zooms) + ",");
            System.out.println("  \"perZoom\": {");
            boolean firstZ = true;
            Map<String, Collector> byZoom = new LinkedHashMap<>();
            for (int z : zooms) {
                Collector c = new Collector();
                int x0 = lon2x(bb.minLongitude, z), x1 = lon2x(bb.maxLongitude, z);
                int y0 = lat2y(bb.maxLatitude, z), y1 = lat2y(bb.minLatitude, z);
                for (int x = x0; x <= x1; x++) {
                    for (int y = y0; y <= y1; y++) {
                        Tile tile = new Tile(x, y, (byte) z, TILE_SIZE);
                        if (!map.supportsTile(tile)) continue;
                        c.add(map.readMapData(tile));
                    }
                }
                byZoom.put(String.valueOf(z), c);
            }
            for (Map.Entry<String, Collector> e : byZoom.entrySet()) {
                Collector c = e.getValue();
                if (!firstZ) System.out.println(",");
                firstZ = false;
                System.out.println("    \"" + e.getKey() + "\": {");
                System.out.println("      \"ways\": " + c.ways + ", \"polygonWays\": " + c.polygonWays + ", \"pois\": " + c.pois + ", \"wayPoints\": " + c.points + ",");
                System.out.println("      \"namedWays\": " + c.namedWays + ", \"namedPois\": " + c.namedPois + ",");
                System.out.println("      \"wayClasses\": " + classes(c.wayTagCount, CLASS_KEYS) + ",");
                System.out.println("      \"poiClasses\": " + classes(c.poiTagCount, CLASS_KEYS) + ",");
                System.out.println("      \"wayKeys\": " + jsonMap(c.wayKeyCount) + ",");
                System.out.println("      \"poiKeys\": " + jsonMap(c.poiKeyCount) + ",");
                System.out.println("      \"wayTagCount\": " + c.wayTagCount.size() + ", \"poiTagCount\": " + c.poiTagCount.size());
                System.out.println("    }");
            }
            System.out.println("  }");
            System.out.println("}");
            map.close();
            return;
        }

        // geojson
        PrintWriter out = new PrintWriter(new OutputStreamWriter(new FileOutputStream(args[3]), StandardCharsets.UTF_8));
        out.println("{\"type\":\"FeatureCollection\",\"features\":[");
        boolean first = true;
        Set<String> seen = new HashSet<>();
        for (int z : zooms) {
            int x0 = lon2x(bb.minLongitude, z), x1 = lon2x(bb.maxLongitude, z);
            int y0 = lat2y(bb.maxLatitude, z), y1 = lat2y(bb.minLatitude, z);
            for (int x = x0; x <= x1; x++) {
                for (int y = y0; y <= y1; y++) {
                    Tile tile = new Tile(x, y, (byte) z, TILE_SIZE);
                    if (!map.supportsTile(tile)) continue;
                    MapReadResult r = map.readMapData(tile);
                    if (r == null) continue;
                    for (Way w : r.ways) {
                        StringBuilder sb = new StringBuilder();
                        double len = 0; int npts = 0;
                        for (LatLong[] line : w.latLongs) {
                            if (line == null) continue;
                            len += lineLengthDeg(line); npts += line.length;
                            if (line.length > 0) {
                                sb.append(line[0].latitude).append(',').append(line[0].longitude).append(';');
                                sb.append(line[line.length - 1].latitude).append(',').append(line[line.length - 1].longitude).append(';');
                            }
                        }
                        String key = "W" + tagString(w.tags) + "#" + w.latLongs.length + "#"
                                + String.format(Locale.ROOT, "%.7f", len) + "#" + sb;
                        if (!seen.add(key)) continue;
                        boolean closed = w.latLongs.length == 1 && w.latLongs[0].length > 3
                                && w.latLongs[0][0].latitude == w.latLongs[0][w.latLongs[0].length - 1].latitude
                                && w.latLongs[0][0].longitude == w.latLongs[0][w.latLongs[0].length - 1].longitude;
                        String geom;
                        if (closed) {
                            StringBuilder ring = new StringBuilder("[");
                            for (int i = 0; i < w.latLongs[0].length; i++) {
                                if (i > 0) ring.append(',');
                                ring.append('[').append(w.latLongs[0][i].longitude).append(',').append(w.latLongs[0][i].latitude).append(']');
                            }
                            ring.append(']');
                            geom = "{\"type\":\"Polygon\",\"coordinates\":[" + ring + "]}";
                        } else {
                            StringBuilder ls = new StringBuilder("[");
                            boolean f = true;
                            for (LatLong[] line : w.latLongs) {
                                if (line == null || line.length < 2) continue;
                                if (!f) ls.append(',');
                                f = false;
                                ls.append(lsString(line));
                            }
                            ls.append(']');
                            geom = "{\"type\":\"MultiLineString\",\"coordinates\":" + ls + "}";
                        }
                        StringBuilder props = new StringBuilder("{\"kind\":\"way\",\"zoom\":").append(z);
                        for (Tag t : w.tags) {
                            if (t == null || t.key == null) continue;
                            props.append(",\"").append(esc(t.key)).append("\":\"").append(esc(t.value == null ? "" : t.value)).append('"');
                        }
                        props.append('}');
                        if (!first) out.println(",");
                        first = false;
                        out.println("{\"type\":\"Feature\",\"properties\":" + props + ",\"geometry\":" + geom + "}");
                    }
                    for (PointOfInterest p : r.pois) {
                        String key = "P" + tagString(p.tags) + "#" + String.format(Locale.ROOT, "%.7f,%.7f",
                                p.position.latitude, p.position.longitude);
                        if (!seen.add(key)) continue;
                        StringBuilder props = new StringBuilder("{\"kind\":\"poi\",\"zoom\":").append(z);
                        for (Tag t : p.tags) {
                            if (t == null || t.key == null) continue;
                            props.append(",\"").append(esc(t.key)).append("\":\"").append(esc(t.value == null ? "" : t.value)).append('"');
                        }
                        props.append('}');
                        if (!first) out.println(",");
                        first = false;
                        out.println("{\"type\":\"Feature\",\"properties\":" + props + ",\"geometry\":{\"type\":\"Point\",\"coordinates\":["
                                + p.position.longitude + "," + p.position.latitude + "]}}");
                    }
                }
            }
        }
        out.println("]}");
        out.close();
        map.close();
    }

    static String lsString(LatLong[] line) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < line.length; i++) {
            if (i > 0) sb.append(',');
            sb.append('[').append(line[i].longitude).append(',').append(line[i].latitude).append(']');
        }
        return sb.append(']').toString();
    }

    static Map<String, Integer> categorize(Map<String, Integer> wayTags) {
        Map<String, Integer> out = new TreeMap<>();
        for (Map.Entry<String, Integer> e : wayTags.entrySet()) {
            String kv = e.getKey();
            String cat;
            if (kv.startsWith("highway=")) cat = "highway";
            else if (kv.startsWith("natural=")) cat = "natural";
            else if (kv.startsWith("landuse=")) cat = "landuse";
            else if (kv.startsWith("leisure=")) cat = "leisure";
            else if (kv.startsWith("waterway=")) cat = "waterway";
            else if (kv.startsWith("railway=")) cat = "railway";
            else if (kv.startsWith("boundary=")) cat = "boundary";
            else if (kv.startsWith("ele=")) cat = "ele";
            else cat = "other";
            out.merge(cat, e.getValue(), Integer::sum);
        }
        return out;
    }

    static String jsonMap(Map<String, Integer> m) {
        StringBuilder sb = new StringBuilder("{");
        boolean f = true;
        for (Map.Entry<String, Integer> e : m.entrySet()) {
            if (!f) sb.append(", ");
            f = false;
            sb.append('"').append(esc(e.getKey())).append("\": ").append(e.getValue());
        }
        return sb.append('}').toString();
    }

    static String jsonDoubleMap(Map<String, Double> m) {
        StringBuilder sb = new StringBuilder("{");
        boolean f = true;
        for (Map.Entry<String, Double> e : m.entrySet()) {
            if (!f) sb.append(", ");
            f = false;
            sb.append('"').append(esc(e.getKey())).append("\": ").append(String.format(Locale.ROOT, "%.5f", e.getValue()));
        }
        return sb.append('}').toString();
    }
}
