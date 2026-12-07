// F41 matcher helper (DEVIATIONS.md DV1): replay a SQLancer bug log's setup statements on ONE historical SQLite JDBC jar
// (fresh file database), then run the oracle's check queries and print, per query, the engine version, the first-column
// values (String, null kept), the row count and the sum of getInt(1). Setup-statement errors are counted, not fatal.
// Usage: java -cp <sqlite-jdbc.jar>;<classes> MatchReplay <db-file> <setup.sql> <queries.sql>   (one statement per line)
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.sql.*;
import java.util.*;

public class MatchReplay {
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
        Driver drv = (Driver) Class.forName("org.sqlite.JDBC").getDeclaredConstructor().newInstance();
        List<String> setup = Files.readAllLines(Paths.get(a[1]), StandardCharsets.UTF_8);
        List<String> queries = Files.readAllLines(Paths.get(a[2]), StandardCharsets.UTF_8);
        StringBuilder out = new StringBuilder("{");
        try (Connection c = drv.connect("jdbc:sqlite:" + a[0], new Properties())) {
            out.append("\"engine\":").append(q(c.getMetaData().getDatabaseProductVersion()));
            int errs = 0, n = 0;
            for (String sql : setup) {
                if (sql.isBlank()) continue;
                n++;
                try (Statement s = c.createStatement()) {
                    try { s.setQueryTimeout(20); } catch (Exception ignored) { }
                    s.execute(sql);
                } catch (Exception e) {
                    errs++;
                }
            }
            out.append(",\"setup_n\":").append(n).append(",\"setup_errors\":").append(errs).append(",\"queries\":[");
            boolean first = true;
            for (String sql : queries) {
                if (sql.isBlank()) continue;
                if (!first) out.append(',');
                first = false;
                out.append('{');
                try (Statement s = c.createStatement()) {
                    try { s.setQueryTimeout(60); } catch (Exception ignored) { }
                    try (ResultSet r = s.executeQuery(sql)) {
                        StringBuilder vals = new StringBuilder("[");
                        long rows = 0, isum = 0;
                        while (r.next()) {
                            if (rows > 0) vals.append(',');
                            vals.append(q(r.getString(1)));
                            isum += r.getInt(1);
                            rows++;
                        }
                        out.append("\"ok\":true,\"rows\":").append(rows).append(",\"intsum\":").append(isum)
                                .append(",\"values\":").append(vals).append(']');
                    }
                } catch (Exception e) {
                    out.append("\"ok\":false,\"error\":").append(q(String.valueOf(e.getMessage())));
                }
                out.append('}');
            }
            out.append(']');
        }
        out.append('}');
        System.out.println(out);
    }
}
