// F41 dbms2 ground-truth replay against a MySQL-protocol server (TiDB): for every <id>.sql in a directory (one statement per
// line) create a FRESH database, run the statements, drop it, print one JSON line per statement outcome (same format as
// ReplayAll.java). usage: java -cp <jdbc.jar> ReplayServer.java <jdbc-url-without-db> <input-dir> > out.jsonl
import java.nio.file.*;
import java.sql.*;
import java.util.*;

public class ReplayServer {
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
        String url = a[0];
        Properties p = new Properties();
        p.setProperty("user", "root");
        p.setProperty("password", "");
        List<Path> files = new ArrayList<>();
        try (DirectoryStream<Path> ds = Files.newDirectoryStream(Paths.get(a[1]), "*.sql")) { ds.forEach(files::add); }
        Collections.sort(files);
        try (Connection c = DriverManager.getConnection(url, p)) {
            System.out.println("{\"engine_version\":" + q(c.getMetaData().getDatabaseProductVersion()) + ",\"driver_version\":"
                    + q(c.getMetaData().getDriverVersion()) + "}");
        }
        for (Path f : files) {
            String id = f.getFileName().toString().replace(".sql", "");
            String db = "f41_" + id.replace('-', '_');
            List<String> lines = Files.readAllLines(f);
            try (Connection c = DriverManager.getConnection(url, p)) {
                try (Statement s = c.createStatement()) {
                    s.execute("DROP DATABASE IF EXISTS " + db);
                    s.execute("CREATE DATABASE " + db);
                    s.execute("USE " + db);
                }
                int i = 0;
                for (String sql : lines) {
                    i++;
                    if (sql.isBlank()) continue;
                    String out;
                    long t0 = System.nanoTime();
                    try (Statement s = c.createStatement()) {
                        s.setQueryTimeout(10);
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
                try (Statement s = c.createStatement()) { s.execute("DROP DATABASE IF EXISTS " + db); }
            } catch (Throwable e) {
                System.out.println("{\"id\":" + q(id) + ",\"stmt\":0,\"out\":{\"kind\":\"connect_error\",\"msg\":" + q(String.valueOf(e)) + "}}");
            }
        }
    }
}
