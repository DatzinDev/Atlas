---
title: HTTP API
description: Routes, parameters, filters and errors of the /api/v1 API.
---

All routes are under `/api/v1`. The full contract is the [OpenAPI document](https://github.com/DatzinDev/Atlas/blob/develop/docs/rust/openapi.yaml).

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/ready` | Liveness and readiness |
| GET | `/datasets` | Catalog visible to the caller |
| GET | `/datasets/{id}` | Dataset details: title, geometry type, extent, attributes |
| GET | `/datasets/{id}/items` | GeoJSON page |
| POST | `/datasets/{id}/query` | Same as items, with the query in a JSON body |
| GET | `/datasets/{id}/tiles/{z}/{x}/{y}.mvt` | Vector tile |
| GET | `/datasets/{id}/tilejson.json` | TileJSON 3.0 |
| GET | `/datasets/{id}/export?format=geojson` | Streamed download |
| GET, POST | `/admin/datasets` | List or create publications |
| GET, PATCH, DELETE | `/admin/datasets/{id}` | Read, change or remove a publication |

## Query parameters

| Parameter | Example | Applies to |
|---|---|---|
| `limit`, `offset` | `limit=100&offset=200` | items, catalog |
| `bbox` | `bbox=-103,20,-102,22` (EPSG:4326) | items, query, export |
| `filter` | URL-encoded JSON, see below | items, query, export, tiles |
| `properties` | `properties=nombre,poblacion` | items, query, export, tiles |
| `sort` | `sort=poblacion:desc,nombre:asc` | items, query |

Pages report `numberReturned` and `hasMore`. Unknown or repeated parameters are rejected, not ignored.

## Filters

```json
{"op": "and", "args": [
  {"op": "gte", "field": "poblacion", "value": 100000},
  {"op": "in", "field": "estado", "value": ["Jalisco", "Puebla"]},
  {"op": "not", "arg": {"op": "is_null", "field": "nombre"}},
  {"op": "intersects", "geometry": {"type": "Polygon", "coordinates": [[[-103,20],[-102,20],[-102,21],[-103,20]]]}}
]}
```

Operators: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `like`, `ilike`, `in`, `is_null`, `is_not_null`, `and`, `or`, `not`, `intersects`, `within`. Values are checked against the column type. Geometries are GeoJSON Polygon or MultiPolygon in EPSG:4326.

## Errors

Errors are JSON with a stable code and the request id, which also appears in the `x-request-id` header and the logs:

```json
{"code": "invalid_filter", "message": "…", "request_id": "…"}
```

Codes: `invalid_request`, `invalid_filter` (400), `invalid_token` (401), `permission_denied` (403), `dataset_not_found`, `not_found` (404), `method_not_allowed` (405), `publication_conflict`, `schema_changed` (409), `revision_mismatch` (412), `query_too_large` (413), `internal_error` (500), `capacity_exceeded`, `database_unavailable` (503), `query_timeout` (504).
