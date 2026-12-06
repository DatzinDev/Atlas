#!/usr/bin/env bash
# #231 campaign from scratch, as it ran on 2026-12-03. Usage: repo root of this branch, with
# Docker, GDAL via Docker, cargo, uv, openssl and the host's python3; a stopped host with free
# ports 5433 and 8080-8082. Expects no osm schema in atlas_bench_osm and no plans in $EV.
# The source tree (src/, rust/, pyproject.toml) here is identical to a8f3f26, the measured revision.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
export COMPOSE_PROJECT_NAME=atlas  # run.sh and setup.py use atlas-postgis / atlas-geoserver-1
EV=docs/rust/evidence/2026-12-osm
BENCH=$HOME/.cache/atlas-bench  # prepare.py pins $BENCH/python-freeze.txt
REVISION=a8f3f26f3ddb8a99dbf6fc76a4545fe281ad1b6f
PBF=mexico-261202.osm.pbf
PBF_SHA256=ac993b8b3e8774982c17c03187c514d1ca845d9b254c94f5aabacaaba6d8a056
GEOSERVER_IMAGE=sha256:26eb9e6c786e1124ede1454f34fbd12ee1864ef4659863fca9753e7e3304f85d
URL=postgresql://atlas:atlas@127.0.0.1:5433/atlas_bench_osm
PSQL=(docker exec -i atlas-postgis psql -v ON_ERROR_STOP=1 -q -U atlas)
mkdir -p "$BENCH/osm"

# 1. Corpus: the Geofabrik daily extract expires, the evidence release keeps a copy.
release=https://github.com/DatzinDev/Atlas/releases/download/evidence-231-osm-2026-12
[ -e "$BENCH/osm/$PBF" ] || curl -fL -o "$BENCH/osm/$PBF" "$release/$PBF"
echo "$PBF_SHA256  $BENCH/osm/$PBF" | sha256sum -c -

# 2. PostGIS (compose; the run resolved postgis/postgis:16-3.4 to sha256:44126d87…5fa5).
docker compose up -d --wait postgis
"${PSQL[@]}" -d atlas -c "CREATE DATABASE atlas_bench_osm"
"${PSQL[@]}" -d atlas_bench_osm -c "CREATE EXTENSION postgis" -c "CREATE SCHEMA osm_raw"

# 3. Load: ogr2ogr to osm_raw (EPSG:4326), then load.sql builds osm.points/lines/polygons.
docker run --rm --network atlas_default -v "$BENCH/osm:/data:ro" \
  ghcr.io/osgeo/gdal:alpine-normal-3.12.0 ogr2ogr -f PostgreSQL \
  "PG:host=atlas-postgis dbname=atlas_bench_osm user=atlas password=atlas" "/data/$PBF" \
  points lines multipolygons -lco SCHEMA=osm_raw -lco GEOMETRY_NAME=geom \
  -lco SPATIAL_INDEX=NONE --config PG_USE_COPY YES -gt 100000
"${PSQL[@]}" -d atlas_bench_osm <benchmarks/osm/load.sql

# 4. Rust: build, migrate and publish the three datasets with a test-key JWT (atlas.toml [auth]).
(cd rust && cargo build --release --locked)
export ATLAS_DATABASE_URL=$URL
rust/target/release/atlas migrate --config "$EV/atlas.toml"
rust/target/release/atlas serve --config "$EV/atlas.toml" >"$BENCH/rust-publish.log" 2>&1 &
servers=$!
trap 'kill $servers 2>/dev/null || true' EXIT
until curl -fs -o /dev/null http://127.0.0.1:8080/api/v1/ready; do sleep 1; done
b64() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
h=$(printf '{"alg":"RS256","typ":"JWT"}' | b64)
p=$(printf '{"sub":"bench","iss":"atlas-test","aud":"atlas","exp":%d,"roles":["atlas-admin"]}' \
  $(($(date +%s) + 600)) | b64)
s=$(printf '%s.%s' "$h" "$p" | openssl dgst -sha256 -sign rust/tests/fixtures/jwt-test-private.pem | b64)
for l in points lines polygons; do
  curl -fsS -o /dev/null -X POST http://127.0.0.1:8080/api/v1/admin/datasets \
    -H "Authorization: Bearer $h.$p.$s" -H 'Content-Type: application/json' \
    -d "{\"id\":\"$l\",\"title\":\"OSM $l\",\"source\":{\"schema\":\"osm\",\"table\":\"$l\"},\
\"properties\":[\"name\",\"kind\"],\"access\":{\"public\":true,\"public_download\":true}}"
done

# 5. Python: venv with atlas-geo at the measured revision (the run installed the local checkout
#    at that revision with `uv pip install .`, hence file:// in python-freeze.txt).
uv python install 3.11.14
uv venv -p 3.11.14 "$BENCH/py"
VIRTUAL_ENV=$BENCH/py uv pip install "atlas-geo @ git+https://github.com/DatzinDev/Atlas@$REVISION" uvicorn \
  -c <(grep -v '^atlas-geo' "$EV/python-freeze.txt")
VIRTUAL_ENV=$BENCH/py uv pip freeze >"$BENCH/python-freeze.txt"
"$BENCH/py/bin/python" -m uvicorn benchmarks.python_app:app --host 127.0.0.1 --port 8082 \
  --workers 1 --no-access-log >"$BENCH/python-dry.log" 2>&1 &
servers="$servers $!"

# 6. GeoServer: build the pinned image, start it and configure workspace, store and layers by REST.
f=$BENCH/geoserver.env
[ -e "$f" ] || (umask 077 && printf 'GEOSERVER_ADMIN_PASSWORD=%s\nATLAS_BENCH_DB_PASSWORD=atlas\n' \
  "$(openssl rand -hex 16)" >"$f")
set -a && . "$f" && set +a
docker compose --profile bench build geoserver
docker compose --profile bench up -d geoserver
until curl -fs -o /dev/null 'http://127.0.0.1:8081/geoserver/ows?service=WFS&request=GetCapabilities'; do
  sleep 2
done
"$BENCH/py/bin/python" -m benchmarks.geoserver.setup --database atlas_bench_osm --schema osm \
  --layer points=points --layer lines=lines --layer polygons=polygons --output "$EV/geoserver.json"

# 7. Plans and expectations from PostGIS (all three engines must be up), then the campaign.
#    Pins that can differ from the run: the atlas-geo line of the freeze (git+https, not file://),
#    the Rust binary if the toolchain build is not bit-identical, and the local GeoServer image id.
ATLAS_BENCH_DATABASE_URL=$URL "$BENCH/py/bin/python" "$EV/prepare.py" --revision "$REVISION" \
  --dataset "$PBF_SHA256" --geoserver-revision "$GEOSERVER_IMAGE"
kill $servers
trap - EXIT
docker stop atlas-geoserver-1 >/dev/null
"$EV/run.sh"
