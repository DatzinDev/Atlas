"""Expected bodies for #231 built from PostGIS alone, never from an engine response.

AMATL_BENCH_DATABASE_URL=postgresql://... python3 -m benchmarks.oracle --engine rust \
  --case geojson-query --layer polygons --query query.json --output expected.json
"""

import argparse
import json
import os
from pathlib import Path

import psycopg
from psycopg import sql

PROPERTIES = ["name", "kind"]


def predicate(node):
    """The ADR 0005 subset the campaign queries use; anything else is an error."""
    # ponytail: and/eq/intersects only; extend when a plan uses another operator.
    op = node["op"]
    if op == "and":
        parts = [predicate(arg) for arg in node["args"]]
        return sql.SQL("({})").format(sql.SQL(" AND ").join(p for p, _ in parts)), [
            v for _, values in parts for v in values
        ]
    if op == "eq":
        return sql.SQL("{} = %s").format(sql.Identifier(node["field"])), [node["value"]]
    if op == "intersects":
        return sql.SQL(
            "ST_Intersects(geom, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3857))"
        ), [json.dumps(node["geometry"])]
    raise ValueError(f"unsupported operator {op!r}")


def features(conn, layer, query, paged):
    where, values = predicate(query["filter"]) if "filter" in query else (sql.SQL("TRUE"), [])
    names = query.get("properties", PROPERTIES)
    properties = sql.SQL(", ").join(
        sql.SQL("{}, {}").format(sql.Literal(n), sql.Identifier(n)) for n in names
    )
    page = sql.SQL("")
    if paged:
        page = sql.SQL(" LIMIT %s OFFSET %s")
        values += [query.get("limit", 1000) + 1, query.get("offset", 0)]
    rows = conn.execute(
        sql.SQL(
            "SELECT json_build_object('type','Feature','id',id,"
            "'geometry',ST_AsGeoJSON(ST_Transform(geom,4326))::json,"
            "'properties',json_build_object({}))::text FROM {} WHERE {} ORDER BY id{}"
        ).format(properties, sql.Identifier("osm", layer), where, page),
        values,
    ).fetchall()
    return [row[0] for row in rows]


def geojson(conn, engine, case, layer, query):
    paged = case != "export"
    rows = features(conn, layer, query, paged)
    limit = query.get("limit", 1000)
    body = '{"type":"FeatureCollection","features":[' + ",".join(rows[:limit] if paged else rows)
    if engine == "rust" and paged:
        more = "true" if len(rows) > limit else "false"
        return body + f'],"numberReturned":{min(len(rows), limit)},"hasMore":{more}}}'
    return body + "]}"


def tile(conn, engine, layer, z, x, y):
    """ST_AsMVT as each engine publishes it: Python also repeats the key as a property."""
    fid = "fid" if engine == "python" else "id"
    extra = sql.SQL("id, ") if engine == "python" else sql.SQL("")
    return conn.execute(
        sql.SQL(
            "SELECT ST_AsMVT(q, %s, 4096, 'geom', %s) FROM ("
            " SELECT {}name, kind, id AS {}, ST_AsMVTGeom(geom, ST_TileEnvelope(%s,%s,%s),"
            " 4096, 64, true) AS geom FROM {}"
            " WHERE geom && ST_TileEnvelope(%s,%s,%s, margin => 64/4096.0)"
            " AND NOT ST_IsEmpty(geom)) q WHERE geom IS NOT NULL"
        ).format(extra, sql.Identifier(fid), sql.Identifier("osm", layer)),
        [layer, fid, z, x, y, z, x, y],
    ).fetchone()[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True, choices=("rust", "python", "geoserver"))
    parser.add_argument(
        "--case", required=True, choices=("geojson-page", "geojson-query", "export", "mvt-tile")
    )
    parser.add_argument("--layer", required=True, choices=("points", "lines", "polygons"))
    parser.add_argument("--query", type=Path, help="Amatl Query JSON")
    parser.add_argument("--tile", help="z/x/y")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    with psycopg.connect(os.environ["AMATL_BENCH_DATABASE_URL"]) as conn:
        if args.case == "mvt-tile":
            z, x, y = (int(v) for v in args.tile.split("/"))
            body = bytes(tile(conn, args.engine, args.layer, z, x, y))
        else:
            query = json.loads(args.query.read_text()) if args.query else {}
            body = geojson(conn, args.engine, args.case, args.layer, query).encode()
    with args.output.open("xb") as out:
        out.write(body)


if __name__ == "__main__":
    main()
