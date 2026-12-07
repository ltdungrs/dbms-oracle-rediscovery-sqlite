# PROTOCOL LOCK — Feature 041: SQLancer Phase 1
## Empirical Study — Replicated Bug-Detection Experiment

> ⚠️ **FILE NÀY PHẢI TỒN TẠI VÀ ĐƯỢC INVESTOR DUYỆT TRƯỚC KHI WORKER CHẠY BẤT KỲ LỆNH NÀO**
> Trạng thái: `CONDITIONAL APPROVE — 2026-11-30 (xem 03_investor_review/INVESTOR_CHECKLIST.md)`
> Lần cuối cập nhật: 2026-11-30

---

## 0. Quyết định đã chốt (User, 2026-11-29)

| Quyết định | Giá trị |
|-----------|---------|
| Venue mục tiêu | **IEEE TSE** (Transactions on Software Engineering, JCR Q1, IF 6.0) |
| Máy thực nghiệm | **Lenovo Legion Y545** (i7-9750H, 32GB, NVMe, Docker) |
| Phase | **Phase 1** — N = 10 seeds/cell |
| Phase 2 | Chưa chốt — chờ kết quả Phase 1 |
| Bug verification | Tích hợp trong Phase 1 workflow (không verify riêng trước) |

---

## 1. Môi trường thực nghiệm (Y545)

### 1.1 Phần cứng

| Thành phần | Thông số |
|-----------|---------|
| CPU | Intel Core i7-9750H · 6 cores / 12 threads · base 2.6 GHz · boost 4.5 GHz |
| RAM | 32 GB DDR4 |
| Storage | NVMe SSD (không benchmark I/O, chỉ đọc ghi log) |
| Tản nhiệt | Fan laptop — cần theo dõi nhiệt độ; pause 60s giữa runs |

### 1.2 Phần mềm (cần verify trước khi chạy)

| Thành phần | Yêu cầu | Lệnh kiểm tra |
|-----------|---------|--------------|
| Docker Desktop | ≥ 24.x | `docker --version` |
| Java (host) | Không cần trên host nếu chạy hoàn toàn trong container | — |
| SQLancer JAR | Build từ commit `a7d60ee` hoặc HEAD mới nhất | `java -jar sqlancer.jar --version` |
| SQLite | Embedded trong SQLancer (không cần cài riêng) | — |
| DuckDB | Embedded trong SQLancer (không cần cài riêng) | — |
| MySQL server | Container `mysql:8.4` | `docker pull mysql:8.4` |
| PostgreSQL server | Container `postgres:16` | `docker pull postgres:16` |

### 1.3 Docker setup

```bash
# Network chung cho các container giao tiếp
docker network create sqlancer-net

# MySQL server (chạy nền, dùng cho mọi run MySQL)
docker run -d --name mysql-server \
  --network sqlancer-net \
  -e MYSQL_ROOT_PASSWORD=root \
  -e MYSQL_DATABASE=test \
  mysql:8.4

# PostgreSQL server (chạy nền, dùng cho mọi run PostgreSQL)
docker run -d --name postgres-server \
  --network sqlancer-net \
  -e POSTGRES_PASSWORD=root \
  -e POSTGRES_DB=test \
  postgres:16

# SQLancer container (chạy từng run, không daemon)
# → xem mục 3 (Run Commands)
```

---

## 2. Ma trận thực nghiệm Phase 1

### 2.1 Cells (engine × oracle)

> **Lưu ý oracle**: TLP-WHERE cần xác minh xem SQLite và DuckDB có hỗ trợ không (chạy `--help` trước khi campaign). Nếu không có → chỉ chạy oracle mặc định cho engine đó.

| Cell ID | Engine | Oracle (Enum chính xác trong `*OracleFactory.java`) | Trạng thái hỗ trợ |
|---------|--------|---------------------------------------------------|------------------|
| `sqlite-norec` | SQLite 3.x | `NoREC` (mặc định) | ✅ Xác minh `SQLite3OracleFactory.java` |
| `sqlite-where` | SQLite 3.x | `WHERE` (`TLPWhereOracle`) | ✅ Xác minh `SQLite3OracleFactory.java` |
| `duckdb-qp` | DuckDB v1.3.0+ | `QUERY_PARTITIONING` (mặc định) | ✅ Xác minh `DuckDBOracleFactory.java` |
| `duckdb-where` | DuckDB v1.3.0+ | `WHERE` (`TLPWhereOracle`) | ✅ Xác minh `DuckDBOracleFactory.java` |
| `duckdb-norec` | DuckDB v1.3.0+ | `NOREC` (`NoRECOracle`) | ✅ Xác minh `DuckDBOracleFactory.java` |
| `mysql-tlp` | MySQL 8.4 | `TLP_WHERE` (mặc định, `TLPWhereOracle`) | ✅ Xác minh `MySQLOracleFactory.java` |
| `pgsql-qp` | PostgreSQL 16 | `QUERY_PARTITIONING` (mặc định) | ✅ Xác minh `PostgresOracleFactory.java` |
| `pgsql-where` | PostgreSQL 16 | `WHERE` (`TLPWhereOracle`) | ✅ Xác minh `PostgresOracleFactory.java` |
| `pgsql-norec` | PostgreSQL 16 | `NOREC` (`NoRECOracle`) | ✅ Xác minh `PostgresOracleFactory.java` |

> **Chốt so sánh ngang hàng**: `TLPWhereOracle` (`WHERE` trên SQLite3/DuckDB/PostgreSQL và `TLP_WHERE` trên MySQL) chạy được trên **cả 4 DBMS**; `NoREC` chạy được trên **3 DBMS** (SQLite3, DuckDB, PostgreSQL). Lưu ý tên flag seed chính xác trong `MainOptions.java` là **`--random-seed`** (không phải `--seed`).

### 2.2 Seed matrix — CHỐT (2026-11-30)

**Chính sách seed đã được Investor duyệt:**
- 10 seeds ngẫu nhiên (dùng chung cho tất cả cells)
- **Thêm 2 known seeds vào riêng DuckDB + MySQL** → tổng 12 seeds cho 2 engine này
- Known seeds KHÔNG thay thế 10 seeds ngẫu nhiên, APPEND vào cuối run_order

```python
# Sinh seed list (chạy 1 lần, lưu vào seed_list.txt trước campaign)
import random
random.seed(20261129)
seeds_common = [random.randint(1, 2**31 - 1) for _ in range(10)]

seeds_duckdb_extra  = [1794328717742]   # known bug seed từ campaign gốc
seeds_mysql_extra   = [1794328722686]   # known bug seed từ campaign gốc

# DuckDB cells: seeds_common + seeds_duckdb_extra  (11 seeds)
# MySQL cells:  seeds_common + seeds_mysql_extra   (11 seeds)
# SQLite cells: seeds_common                       (10 seeds)
# PgSQL cells:  seeds_common                       (10 seeds)
```

> **Lý do**: nếu known seeds tái sinh bug → verify ngay trong campaign, không mất thêm buổi riêng.

### 2.3 Thứ tự runs (Randomised Block)

```
Mỗi "block" = 1 seed chạy qua tất cả N_cell cells theo thứ tự ngẫu nhiên.
10 blocks → 10 × N_cell runs (phần seeds ngẫu nhiên).
2 runs extra (known seeds) append vào cuối, không mix vào blocks.

Thứ tự ngẫu nhiên được sinh và lưu vào run_order.csv TRƯỚC KHI bắt đầu chiến dịch.
Không thay đổi thứ tự sau khi đã bắt đầu.
```

---

## 3. Tham số từng run

### 3.1 Cấu hình cứng (KHÔNG được thay đổi)

| Tham số | Giá trị | Lý do |
|---------|---------|-------|
| `--num-threads` | `1` | Tránh nhập nhằng per-thread vs. aggregate throughput |
| `--num-tries` | `1` | Mỗi run độc lập, không retry tự động |
| `--timeout-seconds` | `900` | 15 phút/run = balance giữa thời gian & số runs feasible |
| Seed | Từ seed matrix (mục 2.2) | Fixed per run, ghi vào log |
| Working dir | Empty dir mới cho mỗi run | Không carry-over state giữa các runs |

### 3.2 Lệnh mẫu (SQLite NoREC, seed 1234567)

```bash
docker run --rm \
  -v "$(pwd)/results/run_sqlite_norec_1234567:/output" \
  sqlancer-image \
  java -jar sqlancer.jar \
    --log-each-select true \
    --num-threads 1 \
    --num-tries 1 \
    --timeout-seconds 900 \
    --random-seed 1234567 \
    sqlite3 \
    --oracle NoREC \
  2>&1 | tee /output/sqlancer.log

# Sau run: tính SHA256
sha256sum /output/*.log >> /output/sha256.txt
```

### 3.3 Lệnh mẫu (MySQL TLP_WHERE, seed 1234567)

```bash
# Giả sử mysql-server container đang chạy trên sqlancer-net
docker run --rm \
  --network sqlancer-net \
  -v "$(pwd)/results/run_mysql_tlp_1234567:/output" \
  sqlancer-image \
  java -jar sqlancer.jar \
    --log-each-select true \
    --num-threads 1 \
    --num-tries 1 \
    --timeout-seconds 900 \
    --random-seed 1234567 \
    mysql \
    --host mysql-server \
    --port 3306 \
    --username root \
    --password root \
    --oracle TLP_WHERE \
  2>&1 | tee /output/sqlancer.log

sha256sum /output/*.log >> /output/sha256.txt
```

---

## 4. Output structure

```
02_experiments/raw/
├── run_order.csv                    ← thứ tự runs (sinh trước, không đổi)
├── SHA256SUMS.txt                   ← tổng hợp SHA256 toàn bộ (append mỗi run)
│
├── run_<cell>_<seed>_<yyyymmdd_hhmm>/
│   ├── sqlancer.log                 ← log thực thi chính
│   ├── reduce_<db>.log              ← reduce log (0 byte = không có bug)
│   └── sha256.txt                   ← SHA256 của file trong run này
│
└── ...

# Tổng số runs tối đa (nếu tất cả cell đều hợp lệ):
#   7 cells × 10 seeds = 70 runs × 15 phút = 17.5 giờ
# Tối thiểu (chỉ oracle mặc định):
#   4 cells × 10 seeds = 40 runs × 15 phút = 10 giờ
```

---

## 5. Bug handling trong campaign

### 5.1 Khi SQLancer tìm thấy bug (Threads shut down: N > 0)

```
Worker thực hiện ngay:
1. Lưu toàn bộ log của run đó (đảm bảo chưa xoá)
2. Ghi nhận: cell, seed, oracle, timestamp
3. Chạy lại với --use-reducer (nếu oracle là TLP-WHERE hoặc NoREC)
   → lưu reduced case vào run_<cell>_<seed>_reduced/
4. Nếu oracle là HAVING/AGGREGATE → ghi nhận "reducer không support"
   → lưu nguyên log gốc, Worker viết tay minimal case thủ công
5. SHA256 tất cả
6. Tiếp tục run tiếp theo trong run_order.csv (không dừng toàn campaign)
```

### 5.2 Known seeds cần chú ý đặc biệt

| Engine | Seed đã biết | Oracle | Hành động nếu bug tái xuất |
|--------|-------------|--------|---------------------------|
| DuckDB | `1794328717742` | QUERY_PARTITIONING | → Chạy reducer (HAVING — phải manual); verify qua DuckDB CLI |
| MySQL | `1794328722686` | TLP_WHERE | → Chạy reducer (hỗ trợ); verify qua MySQL CLI; tra bugs.mysql.com |

> Nếu seed này không nằm trong 10 seeds của Phase 1, Worker thêm 2 known seeds vào cuối (không thay thế seed ngẫu nhiên) — tổng 12 seeds cho DuckDB và MySQL.

---

## 6. Metrics thu thập mỗi run

Script `compute_metrics.py` trích từ `sqlancer.log`:

| Metric | Nguồn | Đơn vị |
|--------|-------|--------|
| `queries_executed` | Dòng "Executed N queries" (cumulative, lấy giá trị cuối) | count |
| `statements_accepted` | Dòng "Successfully executed N statements" | count |
| `acceptance_rate` | `statements_accepted / queries_executed` | % |
| `throughput_window` | queries trong mỗi cửa sổ 60s (tính từ timestamp dòng log) | queries/60s |
| `threads_shutdown` | Dòng "Threads shut down: N" | count |
| `bug_found` | `threads_shutdown > 0` hoặc `reduce.log > 0 bytes` | bool |
| `time_to_first_bug` | Timestamp dòng "Thread X shut down" − timestamp dòng đầu | giây (hoặc censored = 900) |
| `run_status` | "RUN_FINISHED" / "TIMEOUT" / "ERROR" | enum |

---

## 7. Phân tích thống kê (03_derived)

| Phân tích | Phương pháp | Script | Output |
|-----------|------------|--------|--------|
| Time-to-first-bug | Kaplan-Meier + log-rank test (lifelines library) | `analyze.py` | `fig1_km_curves.png` + `table_logrank.tex` |
| Throughput so sánh | Mann-Whitney U + 95% bootstrap CI (B=10,000) | `analyze.py` | `table_throughput.tex` |
| Acceptance rate | Descriptive (mean ± SD per cell) | `compute_metrics.py` | trong `metrics.json` |
| Throughput decay | Sliding window 60s, hồi quy tuyến tính (slope) | `analyze.py` | `fig2_decay.png` |
| Bug density | Bugs / 1000 queries per cell | `compute_metrics.py` | trong `metrics.json` |

---

## 8. Ước tính thời gian & tài nguyên (Y545)

### 8.1 Thời gian (Tổng Phase 1 trên Y545)

| Giai đoạn | Việc làm | Ước tính |
|-----------|---------|---------|
| **Pre-flight** | Verify `--help`, build SQLancer image, test 4 runs 60s | 2–3 giờ |
| **Campaign Phase 1** | 42–72 runs × 15 phút + nghỉ 60s (40–70 seeds + 2 known seeds) | **11–19.5 giờ** |
| **Bug verification** | Nếu có bug: MySQL (~1–2h/bug), DuckDB HAVING (~4–8h/bug) | 1–8 giờ |
| **SQLRight baseline** | Build image + gcov DBMS (~1.5–4h) + 15 runs × 15 phút (~4h) | **5.5–8 giờ** |
| **Analysis** | Chạy scripts, generate figures/tables (`03_derived/`) | 1–2 giờ |
| **Tổng Phase 1** | | **~20–36 giờ** |

> 💡 Có thể chia thành nhiều buổi / chạy qua đêm (mỗi run 15 phút độc lập, giữ nguyên `run_order.csv`).
> 💡 Nếu mở rộng **Phase 2 (`N=30`)**: phần SQLancer tăng thêm **~20–36 giờ** nữa (SQLRight không cần chạy lại).

### 8.2 Tài nguyên Y545

| Tài nguyên | Mức sử dụng (ước tính 1 run) |
|-----------|-------------------------------|
| CPU | 1 core (--num-threads 1) + ~0.5 core Docker overhead |
| RAM | SQLancer JVM ~512MB + DBMS server ~256–512MB |
| Disk | ~50–200 MB log/run × 70 runs ≈ **tối đa 14 GB** (cần check và cleanup sau mỗi batch) |
| Network | 0 (tất cả local) |

> ⚠️ Disk space: 14 GB tổng. Sau mỗi batch 10 runs, Worker xem xét compress/cleanup log cũ (giữ SHA256SUMS.txt và số liệu đã extract).

---

## 9. Checklist Pre-flight (Worker thực hiện trước khi bắt đầu campaign)

```
[ ] 1. Investor đã APPROVE file này (gate bắt buộc)
[ ] 2. docker --version ≥ 24
[ ] 3. docker pull mysql:8.4 && docker pull postgres:16 (thành công)
[ ] 4. Build SQLancer image:
        docker build -t sqlancer-image .
        → ghi SHA256 image vào 00_meta/environment.lock
[ ] 5. Test run 1: sqlite + NoREC + seed 42 + timeout 60s → RUN_FINISHED, không lỗi
[ ] 6. Test run 2: mysql + TLP_WHERE + seed 42 + timeout 60s → RUN_FINISHED
[ ] 7. Test run 3: duckdb + QUERY_PARTITIONING + seed 42 + timeout 60s → RUN_FINISHED
[ ] 8. Test run 4: postgres + QUERY_PARTITIONING + seed 42 + timeout 60s → RUN_FINISHED
[ ] 9. Xác minh oracle TLP-WHERE cho SQLite: java -jar sqlancer.jar sqlite3 --help | grep -i tlp
[ ] 10. Xác minh oracle TLP-WHERE cho DuckDB: java -jar sqlancer.jar duckdb --help | grep -i tlp
[ ] 11. Xác minh oracle TLP-WHERE cho PostgreSQL: java -jar sqlancer.jar postgres --help | grep -i tlp
[ ] 12. Sinh run_order.csv (script) và commit vào git
[ ] 13. Sinh 10 seeds và ghi vào seed_list.txt (script, seed generator seed = 20261129)
[ ] 14. Disk check: ≥ 20 GB trống trên ổ chứa results/
[ ] 15. Tắt Windows Update / Sleep / Hibernate trong thời gian campaign
[ ] 16. Bật monitoring nhiệt độ (HWiNFO64 hoặc tương đương)
```

---

## 10. Điều kiện dừng sớm (không dừng toàn campaign)

| Điều kiện | Hành động |
|-----------|-----------|
| 1 run bị ERROR (không phải bug) | Log lỗi, skip run, tiếp tục |
| Nhiệt độ CPU > 95°C liên tục 5 phút | Dừng run đang chạy, chờ 15 phút, resume |
| Disk < 5 GB | Compress + cleanup logs cũ, resume |
| Bug tìm thấy | Verify (mục 5.1), tiếp tục campaign |
| **Dừng toàn campaign** chỉ khi | SQLancer crash loop không recover, hoặc User yêu cầu |

---

## 11. SQLRight Baseline — Kế hoạch (Investor chốt 2026-11-30: BẮT BUỘC Phase 1)

> [!IMPORTANT]
> SQLRight cần Linux environment. Trên Y545 (Windows + Docker) → chạy trong Docker Linux container.
> SQLRight hỗ trợ: SQLite, PostgreSQL, MySQL (không hỗ trợ DuckDB).

### 11.1 Setup SQLRight container

```bash
# Clone SQLRight
git clone https://github.com/PSU-Security-Universe/sqlright.git
cd sqlright

# Build Docker image (theo Dockerfile trong repo — Investor verify README)
docker build -t sqlright-image -f docker/Dockerfile .

# Verify: chạy thử 60s với SQLite
docker run --rm sqlright-image \
  python3 src/run_sqlright_sqlalchemy.py --dbms sqlite --time 60

# Ghi SHA256 image
docker inspect sqlright-image --format='{{.Id}}' >> ../00_meta/environment.lock
```

### 11.2 SQLRight cells (baseline, không dùng oracle như SQLancer)

| Cell ID | Engine | Mode | Metric thu thập |
|---------|--------|------|----------------|
| `sqlright-sqlite` | SQLite | Coverage-guided + logic-bug oracle | Branch coverage (gcov/lcov mỗi 5 phút) |
| `sqlright-mysql` | MySQL 8.4 | Coverage-guided + logic-bug oracle | Branch coverage (gcov/lcov mỗi 5 phút) |
| `sqlright-pgsql` | PostgreSQL 16 | Coverage-guided + logic-bug oracle | Branch coverage (gcov/lcov mỗi 5 phút) |

> **Lưu ý**: SQLRight cần build DBMS từ source (với gcov instrumentation) để đo branch coverage. Đây là phần setup tốn thời gian nhất (~1–3h build). Worker cần đọc README SQLRight trước.

### 11.3 Thời lượng SQLRight runs

```
Mỗi SQLRight run: 900s (cùng timeout với SQLancer)
Seeds: 5 seeds/engine (không cần N=10 vì SQLRight không phải replicated study — chỉ dùng làm baseline coverage)
Thứ tự: SAU khi SQLancer campaign hoàn thành (tránh cạnh tranh tài nguyên)
```

> **Lý do chạy sau**: SQLRight cần build DBMS with gcov instrumentation (nặng) — chạy song song với SQLancer campaign sẽ gây nhiễu throughput measurement.

### 11.4 Output SQLRight

```
02_experiments/raw/sqlright/
├── run_sqlright_<engine>_<seed>/
│   ├── sqlright.log
│   ├── coverage_<t>s.lcov   (mỗi 5 phút)
│   └── sha256.txt
└── coverage_summary.csv     (branch coverage theo thời gian, mỗi engine)
```

### 11.5 Ước tính thời gian SQLRight

| Giai đoạn | Ước tính |
|-----------|---------|
| Build SQLRight image | 30–60 phút |
| Build SQLite/MySQL/PostgreSQL với gcov | 1–3 giờ |
| 3 engine × 5 seeds × 15 phút | **3.75 giờ** |
| **Tổng SQLRight** | **~5–8 giờ** (thêm vào sau SQLancer) |

---

## 12. Collector Song Song — Quy tắc (Investor chốt 2026-11-30)

> **Quyết định**: Collector chạy song song với SQLancer campaign, **có điều kiện**:

| Quy tắc | Chi tiết |
|---------|---------|
| ✅ Collector được phép | Khi Collector thực hiện: web search, download PDF (network-bound), LLM summarization (remote API) |
| ❌ Collector KHÔNG được phép | Chạy script Python local nặng (compute_metrics, build large index) TRONG KHI SQLancer đang chạy |
| ✅ Lý do an toàn | Y545: 12 threads, 32 GB RAM. SQLancer dùng 1 thread + ~1 GB RAM → còn 11 threads trống cho background tasks |
| 📏 Giám sát | Worker mở Task Manager / htop để xác nhận SQLancer process không bị context-switch quá nhiều |
| ⚠️ Nếu throughput bị ảnh hưởng | Dừng Collector ngay, ghi nhận thời điểm vào log, resume sau khi run đó kết thúc |
