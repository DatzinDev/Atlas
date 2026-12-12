---
title: Benchmarks
description: Amatl compared with GeoServer on OpenStreetMap Mexico, with method and caveats.
---

Measured on 2026-12-03 and 04 on OpenStreetMap Mexico: 2.3 million points, 5.0 million lines and 4.8 million polygons, in PostgreSQL 16.4 with PostGIS 3.4.3. Each server ran alone with 2 CPUs and 1 GiB of memory; PostGIS had 2 CPUs and 2 GiB.

Every response was compared with an answer computed directly in PostGIS. There were no invalid responses from any server.

## 30-minute soak, 16 concurrent clients

Mix: 40% GeoJSON pages, 40% queries, 20% tiles.

| Server | Valid requests | Requests per second | p50 / p95 / p99 | Peak memory |
|---|---|---|---|---|
| Amatl | 34,133 | **19.0** | 318 / 741 / 997 ms | **56 MiB** |
| GeoServer 3.0.2 | 21,563 | 12.0 | 505 / 1,458 / 1,775 ms | 1,024 MiB (limit) |

Total CPU per valid request (server + PostGIS): Amatl 21.5 ms, GeoServer 36.5 ms.

## Selected cases

p50 latency, one client, Amatl vs GeoServer:

| Case | Amatl | GeoServer |
|---|---|---|
| GeoJSON page, 1,000 points | 7 ms | 12 ms |
| GeoJSON page, 1,000 polygons | 36 ms | 57 ms |
| Spatial query, polygons | 21 ms | 40 ms |
| Vector tile z14, points | 9 ms | 17 ms |
| Export, 4,183 points | 45 ms | 47 ms |

## Caveats

- Amatl rejected 99 requests (0.3%) with `503 capacity_exceeded` during the soak, by design; GeoServer queued them instead. They are reported, not hidden.
- The servers ran one after another on the same PostGIS container, so later runs may have benefited from a warmer database cache. Amatl ran first.
- GeoServer line and polygon tiles were not measured: its tiles differ at the edges from `ST_AsMVT` with a 64-pixel buffer, so they could not be verified against the reference answers.

Method, queries, raw results and the scripts to reproduce them are in [docs/rust/evidence/2026-12-osm](https://github.com/DatzinDev/Atlas/tree/develop/docs/rust/evidence/2026-12-osm).
