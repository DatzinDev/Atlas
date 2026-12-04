#!/usr/bin/env bash
# #231 campaign on one host: each engine alone, 2 CPU/1 GiB; PostGIS 2 CPU/2 GiB.
# Usage (repo root, PostGIS and GeoServer containers created): run.sh [rust] [python] [geoserver]
# Resumes: benchmarks.matrix skips finished runs; an existing soak.jsonl skips that soak.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
EV=${ATLAS_BENCH_EVIDENCE:-docs/rust/evidence/2026-12-osm}  # override only for a smoke run
PY=${ATLAS_BENCH_PYTHON:-$HOME/.cache/atlas-bench/py/bin/python}
export ATLAS_DATABASE_URL=postgresql://atlas:atlas@127.0.0.1:5433/atlas_bench_osm
LIMITS=(-p CPUQuota=200% -p MemoryMax=1G -p MemorySwapMax=0)

wait_for() {
  for _ in $(seq 120); do curl -fs -o /dev/null "$1" && return 0; sleep 1; done
  echo "not ready: $1" >&2
  return 1
}

start() {
  case $1 in
    rust)
      systemd-run --user --scope --unit atlas-bench-rust "${LIMITS[@]}" \
        env TOKIO_WORKER_THREADS=2 rust/target/release/atlas serve --config "$EV/atlas.toml" \
        >"$EV/raw/rust/server.log" 2>&1 &
      wait_for http://127.0.0.1:8080/api/v1/ready ;;
    python)
      systemd-run --user --scope --unit atlas-bench-python "${LIMITS[@]}" \
        "$PY" -m uvicorn benchmarks.python_app:app --host 127.0.0.1 --port 8082 --workers 1 \
        --no-access-log >"$EV/raw/python/server.log" 2>&1 &
      wait_for http://127.0.0.1:8082/atlas/layers ;;
    geoserver)
      docker start atlas-geoserver-1 >/dev/null
      wait_for 'http://127.0.0.1:8081/geoserver/ows?service=WFS&request=GetCapabilities' ;;
  esac
}

stop() {
  case $1 in
    geoserver) docker stop atlas-geoserver-1 >/dev/null ;;
    *) systemctl --user stop "atlas-bench-$1.scope" ;;
  esac
}

docker update --cpus 2 --memory 2g --memory-swap 2g atlas-postgis >/dev/null
[ $# -gt 0 ] || set -- rust python geoserver
failed=0
for name in "$@"; do
  mkdir -p "$EV/raw/$name"
  start "$name"
  trap 'stop '"$name" EXIT
  python3 -m benchmarks.matrix --plan "$EV/matrix-$name.json" --output-dir "$EV/raw/$name" ||
    failed=1
  [ -e "$EV/raw/$name/soak.jsonl" ] ||
    python3 -m benchmarks.soak --plan "$EV/soak-$name.json" --output "$EV/raw/$name/soak.jsonl" ||
    failed=1
  stop "$name"
  trap - EXIT
done
exit "$failed"  # a failed run is kept and reported, never hides the rest
