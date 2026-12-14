/*
 * Print the geometry of ways in one tile: coordinate dump for drift analysis
 * and the input to tools/check_probe.py.
 *
 * Usage:
 *   javac -cp "$READER_CLASSPATH" tools/CoordDump.java
 *   java -cp "$READER_CLASSPATH:tools" CoordDump map.map 14 x y [tiles] [maxWays]
 */

import java.io.File;
import java.util.*;

import org.mapsforge.core.model.LatLong;
import org.mapsforge.core.model.Tile;
import org.mapsforge.map.datastore.MapReadResult;
import org.mapsforge.map.datastore.Way;
import org.mapsforge.map.datastore.PointOfInterest;
import org.mapsforge.map.reader.MapFile;

public final class CoordDump {
    static final int TILE_SIZE = 256;

    public static void main(String[] args) throws Exception {
        String path = args[0];
        int z = Integer.parseInt(args[1]);
        int x0 = Integer.parseInt(args[2]);
        int y0 = Integer.parseInt(args[3]);
        int tiles = args.length > 4 ? Integer.parseInt(args[4]) : 1;
        int maxWays = args.length > 5 ? Integer.parseInt(args[5]) : 12;

        MapFile map = new MapFile(new File(path));
        System.out.println("# " + path);
        System.out.println("# bbox " + map.boundingBox());
        for (int dx = 0; dx < tiles; dx++) {
            for (int dy = 0; dy < tiles; dy++) {
                Tile tile = new Tile(x0 + dx, y0 + dy, (byte) z, TILE_SIZE);
                if (!map.supportsTile(tile)) continue;
                MapReadResult r = map.readMapData(tile);
                if (r == null) continue;
                System.out.println("## tile " + (x0 + dx) + "," + (y0 + dy) + " ways=" + r.ways.size()
                        + " pois=" + r.pois.size());
                int shown = 0;
                for (Way w : r.ways) {
                    if (shown++ >= maxWays) break;
                    String name = "", hw = "";
                    for (var t : w.tags) {
                        if (t == null || t.key == null) continue;
                        if (t.key.equals("name")) name = t.value;
                        if (t.key.equals("highway")) hw = t.value;
                    }
                    int total = 0;
                    for (LatLong[] part : w.latLongs) total += part.length;
                    System.out.println("  way hw=" + hw + " name=\"" + name + "\" pts=" + total);
                    int k = 0;
                    for (LatLong[] part : w.latLongs) {
                        for (LatLong ll : part) {
                            if (k >= 6) break;
                            System.out.printf(Locale.ROOT, "     %2d %.7f %.7f%n", k, ll.latitude, ll.longitude);
                            k++;
                        }
                    }
                }
                for (PointOfInterest p : r.pois) {
                    String name = "";
                    for (var t : p.tags) if (t.key != null && t.key.equals("name")) name = t.value;
                    System.out.printf(Locale.ROOT, "  poi %.7f %.7f name=\"%s\"%n",
                            p.position.latitude, p.position.longitude, name);
                }
            }
        }
        map.close();
    }
}
