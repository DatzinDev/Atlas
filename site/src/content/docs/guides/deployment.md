---
title: Deployment
description: Database roles, reverse proxy and shutdown for a production setup.
---

## Database roles

Use two roles:

- **Migration role** (used by `amatl migrate`): owns `amatl_catalog` and can `CREATE` on the database.
- **Service role** (used by `amatl serve`): `USAGE` on `amatl_catalog`, `SELECT/INSERT/UPDATE/DELETE` on `amatl_catalog.datasets`, `SELECT` on `amatl_catalog.migrations`, and `USAGE`/`SELECT` on the source schemas you publish.

Both need `USAGE` on the PostGIS extension schema. `serve` never runs DDL, and it refuses to start if the catalog is not at the expected migration.

Amatl needs PostgreSQL 14 or later.

## Reverse proxy

Put Amatl behind a proxy that terminates TLS and enforces connection limits, request timeouts and rate limits; Amatl does not do these itself. Then:

- Set `public_url` to the public address, including any path prefix.
- Disable response buffering for `/api/v1/datasets/*/export`, which streams, and allow at least `stream_seconds` for it.
- Compression and caching are safe only for public datasets. Amatl sends `Cache-Control: no-store` on all data.

## Health and shutdown

- `GET /api/v1/health` answers 200 while the process runs.
- `GET /api/v1/ready` answers 200 when the database is reachable and the catalog is current, otherwise 503.

On SIGTERM Amatl stops accepting connections and drains for up to `shutdown_seconds`. Give your supervisor a longer stop timeout.

Logs are one JSON object per line on stderr; see [Operations](/reference/operations/).
