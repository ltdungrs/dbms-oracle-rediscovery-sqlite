// F41 ground-truth replay: for every <id>.sql in a directory (one statement per line), open a FRESH in-memory database
// with the single JDBC driver on the classpath, run the statements, and print one JSON line per statement outcome.
// usage: java -cp <jdbc.jar> ReplayAll.java <sqlite|duckdb> <input-dir> > out.jsonl
import java.nio.file.*;
import java.sql.*;
import java.util.*;

public class ReplayAll {
    static String q(String s) {
        if (s == null) return "null";
        StringBuilder b = new StringBuilder("\"");
        for (char ch : s.toCharArray()) {
            if (ch == '"' || ch == '\\') b.append('\\').append(ch);
            else if (ch < 0x20) b.append(String.format("\\u%04x", (int) ch));
            else b.append(ch);
        }
        return b.append('"').toString();
    }

    public static void main(String[] a) throws Exception {
        boolean sqlite = a[0].equals("sqlite");
        Driver drv = (Driver) Class.forName(sqlite ? "org.sqlite.JDBC" : "org.duckdb.DuckDBDriver").getDeclaredConstructor().newInstance();
        String url = sqlite ? "jdbc:sqlite::memory:" : "jdbc:duckdb:";
        List<Path> files = new ArrayList<>();
        try (DirectoryStream<Path> ds = Files.newDirectoryStream(Paths.get(a[1]), "*.sql")) { ds.forEach(files::add); }
        Collections.sort(files);
        String ver;
        try (Connection c = drv.connect(url, new Properties())) {
            ver = c.getMetaData().getDatabaseProductVersion();
        }
        System.out.println("{\"engine_version\":" + q(ver) + ",\"driver_version\":" + q(drv.getMajorVersion() + "." + drv.getMinorVersion()) + "}");
        for (Path f : files) {
            String id = f.getFileName().toString().replace(".sql", "");
            List<String> lines = Files.readAllLines(f);
            try (Connection c = drv.connect(url, new Properties())) {
                int i = 0;
                for (String sql : lines) {
                    i++;
                    if (sql.isBlank()) continue;
                    String out;
                    long t0 = System.nanoTime();
                    try (Statement s = c.createStatement()) {
                        try {
                            s.setQueryTimeout(10);
                        } catch (SQLException unsupported) {
                            // duckdb_jdbc 0.1.x-0.2.x does not implement query timeouts
                        }
                        if (s.execute(sql)) {
                            try (ResultSet r = s.getResultSet()) {
                                int n = r.getMetaData().getColumnCount();
                                List<String> rows = new ArrayList<>();
                                while (r.next() && rows.size() < 1000) {
                                    StringBuilder b = new StringBuilder();
                                    for (int k = 1; k <= n; k++) b.append(k > 1 ? "|" : "").append(r.getString(k));
                                    rows.add(b.toString());
                                }
                                out = "{\"kind\":\"rows\",\"rows\":" + q(String.join("\n", rows)) + ",\"n\":" + rows.size() + "}";
                            }
                        } else {
                            out = "{\"kind\":\"ok\"}";
                        }
                    } catch (Throwable e) {
                        out = "{\"kind\":\"error\",\"msg\":" + q(e.getClass().getSimpleName() + ": " + e.getMessage()) + "}";
                    }
                    System.out.println("{\"id\":" + q(id) + ",\"stmt\":" + i + ",\"ms\":" + (System.nanoTime() - t0) / 1000000 + ",\"out\":" + out + "}");
                }
            } catch (Throwable e) {
                System.out.println("{\"id\":" + q(id) + ",\"stmt\":0,\"out\":{\"kind\":\"connect_error\",\"msg\":" + q(String.valueOf(e)) + "}}");
            }
        }
    }
}
