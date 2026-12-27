/*
 * For every tile in a zoom band, check that the geometry stored in that tile
 * falls inside the tile's own bounds. A tile holding data from a neighbouring
 * tile is the signature of a tile-index or coordinate-precision problem.
 *
 * Usage:
 *   javac -cp "$READER_CLASSPATH" tools/GeoCheck.java
 *   java -cp "$READER_CLASSPATH:tools" GeoCheck map.map 14 [step]
 *
 * "Points outside" is not automatically a bug: a way crossing a tile edge is
 * legitimately duplicated into both tiles. What matters is the worst distance.
 */

import java.io.File;
import java.util.*;

import org.mapsforge.core.model.LatLong;
import org.mapsforge.core.model.Tile;
import org.mapsforge.core.model.BoundingBox;
import org.mapsforge.map.datastore.MapReadResult;
import org.mapsforge.map.datastore.Way;
import org.mapsforge.map.reader.MapFile;

public final class GeoCheck {
    static final int TILE_SIZE = 256;

    static int lon2x(double lon, int z) { return (int) Math.floor((lon + 180.0) / 360.0 * (1L << z)); }

    static int lat2y(double lat, int z) {
        double r = Math.toRadians(lat);
        double v = (1.0 - Math.log(Math.tan(r) + 1.0 / Math.cos(r)) / Math.PI) / 2.0;
        return (int) Math.floor(v * (1L << z));
    }

    public static void main(String[] args) throws Exception {
        MapFile map = new MapFile(new File(args[0]));
        int z = Integer.parseInt(args[1]);
        int step = args.length > 2 ? Integer.parseInt(args[2]) : 1;
        BoundingBox bb = map.boundingBox();
        int x0 = lon2x(bb.minLongitude, z), x1 = lon2x(bb.maxLongitude, z);
        int y0 = lat2y(bb.maxLatitude, z), y1 = lat2y(bb.minLatitude, z);

        int checked = 0, bad = 0, totalPoints = 0, outsidePoints = 0;
        double worstOutside = 0;
        String worstTile = "";
        long t0 = System.currentTimeMillis();

        for (int x = x0; x <= x1; x += step) {
            for (int y = y0; y <= y1; y += step) {
                Tile tile = new Tile(x, y, (byte) z, TILE_SIZE);
                if (!map.supportsTile(tile)) continue;
                MapReadResult r = map.readMapData(tile);
                if (r == null || r.ways.isEmpty()) continue;
                double minLon = x / (double) (1L << z) * 360.0 - 180.0;
                double maxLon = (x + 1) / (double) (1L << z) * 360.0 - 180.0;
                double maxLat = Math.toDegrees(Math.atan(Math.sinh(Math.PI * (1 - 2 * y / (double) (1L << z)))));
                double minLat = Math.toDegrees(Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + 1) / (double) (1L << z)))));
                checked++;
                int out = 0, pts = 0;
                double w = 0;
                for (Way way : r.ways) {
                    for (LatLong[] part : way.latLongs) {
                        for (LatLong ll : part) {
                            pts++;
                            double dy = Math.max(0, Math.max(minLat - ll.latitude, ll.latitude - maxLat));
                            double dx = Math.max(0, Math.max(minLon - ll.longitude, ll.longitude - maxLon));
                            if (dy > 0 || dx > 0) {
                                double m = Math.hypot(dy * 111320, dx * 111320 * Math.cos(Math.toRadians(ll.latitude)));
                                out++;
                                if (m > w) w = m;
                            }
                        }
                    }
                }
                totalPoints += pts;
                outsidePoints += out;
                if (out > 0) bad++;
                if (w > worstOutside) {
                    worstOutside = w;
                    worstTile = x + "," + y;
                }
            }
        }
        System.out.printf(Locale.ROOT,
                "zoom=%d tilesChecked=%d tilesWithPointsOutside=%d points=%d outside=%d (%.3f%%) worstOutside=%.1fm at %s  %dms%n",
                z, checked, bad, totalPoints, outsidePoints,
                100.0 * outsidePoints / Math.max(1, totalPoints), worstOutside, worstTile,
                System.currentTimeMillis() - t0);
        map.close();
    }
}
