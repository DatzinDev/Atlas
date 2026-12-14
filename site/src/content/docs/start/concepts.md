---
title: Concepts
description: Datasets, the catalog, and how access is decided.
---

**Dataset.** A table or view in PostGIS that you publish under an id such as `municipios`. A publication names the source (schema, table, geometry and id columns), the properties to expose, an optional fixed filter, and its access rules. Columns you do not list are never exposed.

**Catalog.** Amatl keeps publications in its own schema, `amatl_catalog`, in the same database. You manage it through the admin API; it survives restarts. Amatl never runs DDL on your data.

**Formats.** Each dataset is available as paged GeoJSON (EPSG:4326), MVT vector tiles (EPSG:3857) with a TileJSON document, and a streamed GeoJSON download. Reprojection always happens in PostGIS with `ST_Transform`.

**Access.** Amatl does not have users. It verifies JWTs issued by your identity provider and compares their roles with each dataset's rules:

| Action | Allowed when |
|---|---|
| See it in the catalog | the dataset is public, or a token role is in `view_roles` |
| Query items and tiles | public, or a role is in `query_roles` |
| Download | `public_download`, or a role is in `download_roles` |
| Administer | the token has the `amatl-admin` role |

`amatl-admin` does not grant access to data. Requests without a token are anonymous; a token that is present must be valid.

**Limits.** Every listing is bounded, every query has a timeout, and the number of concurrent data operations is capped. Excess load gets a fast `503 capacity_exceeded` instead of a slow queue.
