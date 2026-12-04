"""Fill the #231 plans for the OSM campaign: expectations from PostGIS, URLs, pins, cgroups.

Repo root, after loading the corpus, publishing the Rust datasets and running the GeoServer setup:
ATLAS_BENCH_DATABASE_URL=postgresql://... python3 docs/rust/evidence/2026-12-osm/prepare.py \
  --revision COMMIT --dataset PBF_SHA256 --geoserver-revision IMAGE_DIGEST
Refuses to overwrite: remove expected/ and the plans to regenerate them.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import urlopen

EV = Path(__file__).parent
LAYERS = ("points", "lines", "polygons")
TILE = "14/3680/7290"  # Zócalo, CDMX: ~1.9k points, 1.7k lines, 5.2k polygons
CENTRO = [[-99.15, 19.42], [-99.12, 19.42], [-99.12, 19.44], [-99.15, 19.44], [-99.15, 19.42]]
AREA = {"op": "intersects", "geometry": {"type": "Polygon", "coordinates": [CENTRO]}}
KIND = {"points": "crossing", "lines": "residential", "polygons": "building"}
RUST, PYTHON, GEOSERVER = "http://127.0.0.1:8080", "http://127.0.0.1:8082", "http://127.0.0.1:8081"
USER = f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/app.slice"
HOME = Path.home() / ".cache/atlas-bench"
# Not measured, reported in README.md: Python has no TileJSON; at the tile edge GeoServer drops
# one line and adds two polygons that ST_AsMVT with buffer 64 does not (strict coverage fails).
NOT_EQUIVALENT = {
    ("python", "tilejson"),
    ("geoserver", "tile-lines"),
    ("geoserver", "tile-polygons"),
}


def query(layer):
    fields = {"op": "eq", "field": "kind", "value": KIND[layer]}
    return {"filter": {"op": "and", "args": [AREA, fields]}, "properties": ["name", "kind"]}


def cases():
    """(label, case, layer, query or None) for the matrix; catalog/tilejson have no layer data."""
    yield "catalog", "catalog", None, None
    yield "tilejson", "tilejson", "polygons", None
    for layer in LAYERS:
        yield f"page-{layer}", "geojson-page", layer, {}
        yield f"query-{layer}", "geojson-query", layer, query(layer)
        yield f"tile-{layer}", "mvt-tile", layer, None
    yield "export-points", "export", "points", {"filter": AREA}


def rust(case, layer, q):
    base = f"{RUST}/api/v1/datasets"
    return {
        "catalog": base,
        "tilejson": f"{base}/{layer}/tilejson.json",
        "geojson-page": f"{base}/{layer}/items",
        "geojson-query": f"{base}/{layer}/query",
        "mvt-tile": f"{base}/{layer}/tiles/{TILE}.mvt",
        "export": f"{base}/{layer}/export?format=geojson&filter="
        + quote(json.dumps(q.get("filter", {}), separators=(",", ":")), safe=""),
    }[case]


def python_filter(node):
    """ADR 0005 in Python needs an explicit srid on spatial nodes; Rust rejects it."""
    if node["op"] == "and":
        return {**node, "args": [python_filter(arg) for arg in node["args"]]}
    return {**node, "srid": 4326} if node["op"] == "intersects" else node


def python(case, layer, q):
    base = f"{PYTHON}/atlas"
    wfs = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": layer,
        "outputFormat": "application/geo+json",
        "srsName": "EPSG:4326",
        "count": "1000",
        "sortBy": "id",
    }
    if q and "filter" in q:
        wfs["ATLAS_FILTER"] = json.dumps(python_filter(q["filter"]), separators=(",", ":"))
    if q and "properties" in q:
        wfs["propertyName"] = ",".join([*q["properties"], "geom"])  # WFS drops it otherwise
    if case == "catalog":
        return f"{base}/layers"
    if case == "mvt-tile":
        return f"{base}/tiles/{layer}/{TILE}.mvt"
    if case == "export":
        filter_ = json.dumps(python_filter(q["filter"]), separators=(",", ":"))
        return f"{base}/layers/{layer}/download?" + urlencode(
            {"format": "geojson", "ATLAS_FILTER": filter_}
        )
    return f"{base}/wfs?{urlencode(wfs)}"


def geoserver(case, layer, q, query_file):
    command = [sys.executable, "-m", "benchmarks.geoserver.cases", "--case", case]
    command += ["--layer", layer or "points", "--url", f"{GEOSERVER}/geoserver"]
    if case == "mvt-tile":
        command += ["--tile", TILE]
    elif query_file is not None:
        command += ["--query", str(query_file)]
    result = json.loads(subprocess.run(command, check=True, capture_output=True).stdout)
    return result.get("url")


def oracle(engine, case, layer, query_file, output):
    command = [sys.executable, "-m", "benchmarks.oracle", "--engine", engine, "--case", case]
    command += ["--layer", layer, "--output", str(output)]
    command += ["--tile", TILE] if case == "mvt-tile" else []
    command += ["--query", str(query_file)] if query_file is not None else []
    subprocess.run(command, check=True)


def kind(engine, case):
    if case == "mvt-tile":
        return {"geoserver": "gs-mvt"}.get(engine, "mvt")
    if case == "export" and engine != "geoserver":
        return "set-json"  # neither Atlas export promises an order
    return "json" if engine == "rust" or case == "catalog" else "gs-json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("revision", "dataset", "geoserver-revision"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    postgis = (
        subprocess.run(
            ["docker", "inspect", "-f", "{{.Id}}", "atlas-postgis"], check=True, capture_output=True
        )
        .stdout.decode()
        .strip()
    )
    db = f"/sys/fs/cgroup/system.slice/docker-{postgis}.scope"
    geoserver_id = (
        subprocess.run(
            ["docker", "inspect", "-f", "{{.Id}}", "atlas-geoserver-1"],
            check=True,
            capture_output=True,
        )
        .stdout.decode()
        .strip()
    )
    servers = {
        "rust": f"{USER}/atlas-bench-rust.scope",
        "python": f"{USER}/atlas-bench-python.scope",
        "geoserver": f"/sys/fs/cgroup/system.slice/docker-{geoserver_id}.scope",
    }
    pins = {
        "rust": ["rust/target/release/atlas", str(EV / "atlas.toml")],
        "python": [str(HOME / "python-freeze.txt"), "benchmarks/python_app.py"],
        "geoserver": [str(EV / "geoserver.json"), "benchmarks/geoserver/Dockerfile"],
    }
    common = ["benchmarks/oracle.py", "benchmarks/osm/load.sql", str(Path(__file__))]
    (EV / "queries").mkdir(exist_ok=True)
    for engine in ("rust", "python", "geoserver"):
        expected = EV / "expected" / engine
        expected.mkdir(parents=True)
        entries = []
        for label, case, layer, q in cases():
            query_file = None
            if q:
                query_file = EV / "queries" / f"{label}.json"
                if not query_file.exists():
                    query_file.write_text(json.dumps(q, indent=1) + "\n")
            url = {"rust": rust, "python": python}.get(engine)
            url = url(case, layer, q or {}) if url else geoserver(case, layer, q, query_file)
            if url is None or (engine, label) in NOT_EQUIVALENT:
                continue  # N/A: no equivalent route in this engine; reported, never measured
            suffix = ".mvt" if case == "mvt-tile" else ".json"
            target = expected / f"{label}{suffix}"
            if case in ("catalog", "tilejson"):
                # Metadata only, no PostGIS oracle: a snapshot of the running engine, checked by
                # hand against the published configuration before measuring (see README.md).
                target = expected / f"{label}.snapshot{suffix}"
                with urlopen(url) as response, target.open("xb") as out:
                    out.write(response.read())
            else:
                oracle(engine, case, layer, query_file, target)
            options = {"kind": kind(engine, case)}
            if engine == "rust" and case == "geojson-query":
                options["body"] = str(query_file)
            entries.append(
                {
                    "label": label,
                    "case": case,
                    "url": url,
                    "expected": str(target),
                    "options": options,
                }
            )
        revision = args.geoserver_revision if engine == "geoserver" else args.revision
        plan = {
            "engine": engine,
            "revision": revision,
            "dataset": args.dataset,
            "concurrency": [1, 4, 16],
            "repetitions": 3,
            "options": {
                "duration": 60,
                "warmup": 10,
                "server-cgroup": servers[engine],
                "db-cgroup": db,
                "pin": pins[engine] + common,
            },
            "cases": entries,
        }
        # The one tile all three engines cover identically, so the mix is the same everywhere.
        weights = {"page-polygons": 40, "tile-points": 40, "query-polygons": 20}
        mix = [
            {"case": e["case"], "url": e["url"], "expected": e["expected"], **e["options"]}
            | {"weight": weights[e["label"]]}
            for e in entries
            if e["label"] in weights
        ]
        soak = {
            "engine": engine,
            "revision": revision,
            "dataset": args.dataset,
            "concurrency": 16,
            "duration": 1800,
            "seed": 231,
            "warmup": 10,
            "server_cgroup": servers[engine],
            "db_cgroup": db,
            "mix": mix,
        }
        for name, value in ((f"matrix-{engine}.json", plan), (f"soak-{engine}.json", soak)):
            with (EV / name).open("x") as out:
                out.write(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
