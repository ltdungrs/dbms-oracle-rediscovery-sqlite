// F41: print the JDBC driver + engine version actually loaded, then (optional) run SQL statements from a file, one per
// line, printing every result set. Java 21 single-file launch: java -cp <jdbc.jar> JdbcReplay.java <jdbc-url> [sql-file]
import java.nio.file.*;
import java.sql.*;
import java.util.*;

public class JdbcReplay {
    public static void main(String[] a) throws Exception {
        String url = a[0];
        Driver drv = (Driver) Class.forName(url.startsWith("jdbc:sqlite") ? "org.sqlite.JDBC" : "org.duckdb.DuckDBDriver")
                .getDeclaredConstructor().newInstance();
        System.out.println("DRIVER_JAR " + drv.getClass().getProtectionDomain().getCodeSource().getLocation());
        try (Connection c = drv.connect(url, new Properties())) {
            DatabaseMetaData md = c.getMetaData();
            System.out.println("DRIVER " + md.getDriverName() + " " + md.getDriverVersion());
            System.out.println("ENGINE " + md.getDatabaseProductName() + " " + md.getDatabaseProductVersion());
            if (a.length < 2) return;
            List<String> lines = Files.readAllLines(Paths.get(a[1]));
            int i = 0;
            for (String sql : lines) {
                i++;
                if (sql.isBlank()) continue;
                try (Statement s = c.createStatement()) {
                    boolean rs = s.execute(sql);
                    if (rs) {
                        try (ResultSet r = s.getResultSet()) {
                            int n = r.getMetaData().getColumnCount();
                            List<String> rows = new ArrayList<>();
                            while (r.next()) {
                                StringBuilder b = new StringBuilder();
                                for (int k = 1; k <= n; k++) b.append(k > 1 ? "|" : "").append(r.getString(k));
                                rows.add(b.toString());
                            }
                            System.out.println("RESULT " + i + " rows=" + rows.size() + " " + rows);
                        }
                    }
                } catch (SQLException e) {
                    System.out.println("ERROR " + i + " " + e.getMessage().replace('\n', ' '));
                }
            }
        }
    }
}
