---
title: Publishing datasets
description: Create, change and remove publications through the admin API.
---

All admin routes need a token with the `amatl-admin` role and a non-empty `sub`.

## Create

```bash
curl -X POST "$A/admin/datasets" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d @dataset.json
```

```json
{
  "id": "municipios",
  "title": "Municipios",
  "description": "Municipal boundaries, 2020",
  "source": { "schema": "geo", "table": "municipios", "geometry_column": "geom", "id_column": "id" },
  "properties": ["clave", "nombre", "poblacion"],
  "filter": { "op": "gt", "field": "poblacion", "value": 0 },
  "access": {
    "public": false,
    "view_roles": ["analyst"],
    "query_roles": ["analyst"],
    "download_roles": ["analyst-export"]
  },
  "enabled": true
}
```

- `id`: lowercase letters, digits, `_` and `-`, up to 128 characters. It cannot change later.
- `source`: the schema must be in `allowed_schemas`. `geometry_column` is required when the relation has more than one; `id_column` must be a single-column primary key, or a unique non-null key of a view.
- `properties`: the only columns clients can read, filter or sort on.
- `filter`: optional fixed filter applied to every request. Its columns stay hidden.
- `access`: see [Concepts](/start/concepts/).

On create, Amatl inspects the source: geometry type and SRID, column types and SELECT permission. A source it cannot serve is rejected with `400 invalid_request`. The response carries an `ETag` with the revision.

## Change and remove

```bash
curl -X PATCH "$A/admin/datasets/municipios" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/merge-patch+json' -H 'If-Match: "1"' \
  -d '{"access":{"public":true}}'
curl -X DELETE "$A/admin/datasets/municipios" -H "Authorization: Bearer $TOKEN" -H 'If-Match: "2"'
```

`PATCH` is a JSON Merge Patch. Both `PATCH` and `DELETE` need `If-Match` with the current revision, so concurrent edits fail with `412` instead of overwriting each other. A `PATCH` also refreshes the dataset extent.

If a source table changes so that a publication no longer matches it, the dataset disappears from the public catalog and the admin API reports it as `schema_changed` until you fix or remove it.
