#!/bin/bash
# F41 DV3 item 1.3: build one SQLite check-in as a Windows sqlite-jdbc native DLL (run in WSL2 Ubuntu-24.04).
# usage: dv3_build_one.sh <full_checkin_hash> <jdbc_tag 3.28.0|3.30.1|3.31.1> <exclusion: ex1|ex2>
# Steps (one heavy job at a time, nice 10):
#   1 fetch the fossil tarball from sqlite.org (?ex=... exclusions, DV3 item 6) unless already on disk
#   2 untar into WSL-native /root/f41build/<h16>, check manifest.uuid == hash, read manifest 'P' (primary parent)
#   3 ./configure --disable-tcl && make sqlite3.c   (amalgamation; tclsh8.6)
#   4 replicate the sqlite-jdbc <tag> Makefile recipe for Windows-x86_64 (perl edits, ext/*.c appended, -D flags,
#     -D_JNI_IMPLEMENTATION_ -Os, NativeDB.c, -Wl,--kill-at -shared -static-libgcc, strip) with mingw-w64 gcc
#   5 copy sqlitejdbc.dll to tools/builds/<h16>_<tag>/ and print one RESULT line (sizes, sha256, seconds)
set -euo pipefail
H="$1"; TAG="$2"; EXK="${3:-ex1}"
H16="${H:0:16}"
REPO=/mnt<F41_ROOT>
TAR="$REPO/tools/dl/dv3/tar/${H16}.tar.gz"
SRC="$REPO/tools/dl/dv3/sqlite-jdbc-src/$TAG"
JDK="$REPO/tools/jdk/jdk-21.0.13.1+2/include"
OUT="$REPO/tools/builds/${H16}_${TAG}"
W=/root/f41build/$H16
EX1='test/*,ext/lsm1/*,ext/fts5/test/*,doc/*,art/*,autoconf/*,mptest/*'
EX2='test/*'
EX=$([ "$EXK" = ex2 ] && echo "$EX2" || echo "$EX1")
mkdir -p "$(dirname "$TAR")" "$OUT"
T0=$(date +%s.%N)
FETCHED=0
if [ ! -s "$TAR" ]; then
  curl -sS -f -A f41-research-replay/1.0 -o "$TAR.part" "https://www.sqlite.org/src/tarball/${H16}/sqlite.tar.gz?ex=${EX}"
  mv "$TAR.part" "$TAR"; FETCHED=1
fi
TSZ=$(stat -c %s "$TAR"); TSHA=$(sha256sum "$TAR" | cut -d' ' -f1)
T1=$(date +%s.%N)
rm -rf "$W"; mkdir -p "$W"
tar -xzf "$TAR" -C "$W"
cd "$W"/*/
UUID=$(cat manifest.uuid | tr -d '\r\n ')
[ "$UUID" = "$H" ] || { echo "UUID_MISMATCH $UUID $H"; exit 3; }
PARENT=$(grep -m1 '^P ' manifest | awk '{print $2}')
mkdir -p bld; cd bld
nice -n 10 ../configure --disable-tcl --enable-shared=no >configure.log 2>&1
nice -n 10 make -j1 sqlite3.c >make_amalg.log 2>&1
SQLITE_SOURCE=$PWD
SO=$PWD/jdbcout; mkdir -p "$SO"
cp ../src/sqlite3ext.h "$SQLITE_SOURCE/" 2>/dev/null || true
perl -p -e "s/sqlite3_api;/sqlite3_api = 0;/g" "$SQLITE_SOURCE/sqlite3ext.h" > "$SO/sqlite3ext.h"
if [ "$TAG" = "3.28.0" ]; then
  perl -p -e "s/^opendb_out:/  if(!db->mallocFailed && rc==SQLITE_OK){ rc = RegisterExtensionFunctions(db); }\nopendb_out:/;" \
    "$SQLITE_SOURCE/sqlite3.c" > "$SO/sqlite3.c"
  STAT=-DSQLITE_ENABLE_STAT2
else
  perl -p -e "s/^opendb_out:/  if(!db->mallocFailed && rc==SQLITE_OK){ rc = RegisterExtensionFunctions(db); }\nopendb_out:/;" \
    "$SQLITE_SOURCE/sqlite3.c" > "$SO/sqlite3.c.tmp"
  perl -p -e "s/#if SQLITE_LIKE_DOESNT_MATCH_BLOBS/  \"JDBC_EXTENSIONS\",\n#if SQLITE_LIKE_DOESNT_MATCH_BLOBS/;" \
    "$SO/sqlite3.c.tmp" > "$SO/sqlite3.c"
  STAT=-DSQLITE_ENABLE_STAT4
fi
cat "$SRC/src_main_ext_extension-functions.c" >> "$SO/sqlite3.c"
CC=x86_64-w64-mingw32-gcc
CCF="-I$SO -I$SQLITE_SOURCE -D_JNI_IMPLEMENTATION_ -I$JDK -I$JDK/win32 -Os"
T2=$(date +%s.%N)
nice -n 10 $CC -o "$SO/sqlite3.o" -c $CCF \
  -DSQLITE_ENABLE_LOAD_EXTENSION=1 -DSQLITE_HAVE_ISNAN -DSQLITE_HAVE_USLEEP -DHAVE_USLEEP=1 \
  -DSQLITE_ENABLE_COLUMN_METADATA -DSQLITE_CORE -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS3_PARENTHESIS \
  -DSQLITE_ENABLE_FTS5 -DSQLITE_ENABLE_JSON1 -DSQLITE_ENABLE_RTREE $STAT -DSQLITE_THREADSAFE=1 \
  -DSQLITE_DEFAULT_MEMSTATUS=0 -DSQLITE_DEFAULT_FILE_PERMISSIONS=0666 -DSQLITE_MAX_VARIABLE_NUMBER=250000 \
  -DSQLITE_MAX_MMAP_SIZE=1099511627776 "$SO/sqlite3.c" >compile.log 2>&1
mkdir -p "$SO/common-lib"
cp "$SRC/jh/org_sqlite_core_NativeDB.h" "$SO/common-lib/NativeDB.h"
cp "$SRC/src_main_java_org_sqlite_core_NativeDB.c" "$SO/NativeDB.c"
nice -n 10 $CC $CCF -I "$SO/common-lib" -c -o "$SO/NativeDB.o" "$SO/NativeDB.c" >>compile.log 2>&1
nice -n 10 $CC $CCF -o "$SO/sqlitejdbc.dll" "$SO/sqlite3.o" "$SO/NativeDB.o" -Wl,--kill-at -shared -static-libgcc >>compile.log 2>&1
x86_64-w64-mingw32-strip "$SO/sqlitejdbc.dll"
T3=$(date +%s.%N)
cp "$SO/sqlitejdbc.dll" "$OUT/sqlitejdbc.dll"
IMPORTS=$(x86_64-w64-mingw32-objdump -p "$OUT/sqlitejdbc.dll" | grep 'DLL Name' | awk '{print $3}' | sort -u | tr '\n' ',')
SRCID=$(grep -m1 '#define SQLITE_SOURCE_ID' "$SQLITE_SOURCE/sqlite3.h" | sed 's/.*"\(.*\)".*/\1/')
DSZ=$(stat -c %s "$OUT/sqlitejdbc.dll"); DSHA=$(sha256sum "$OUT/sqlitejdbc.dll" | cut -d' ' -f1)
cp configure.log make_amalg.log compile.log "$OUT/" 2>/dev/null || true
cd /; rm -rf "$W"
python3 - "$H" "$TAG" "$PARENT" "$FETCHED" "$TSZ" "$TSHA" "$DSZ" "$DSHA" "$IMPORTS" "$SRCID" "$EXK" "$T0" "$T1" "$T2" "$T3" <<'EOF'
import json, sys
k = ["checkin", "tag", "manifest_parent", "fetched_now", "tar_bytes", "tar_sha256", "dll_bytes", "dll_sha256",
     "dll_imports", "sqlite_source_id", "exclusion"]
d = dict(zip(k, sys.argv[1:12]))
t0, t1, t2, t3 = map(float, sys.argv[12:16])
d.update(fetch_s=round(t1 - t0, 1), amalgamation_s=round(t2 - t1, 1), compile_s=round(t3 - t2, 1), total_s=round(t3 - t0, 1))
print("RESULT " + json.dumps(d))
EOF
