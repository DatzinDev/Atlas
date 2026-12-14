---
title: Operations
description: Commands, log events and limits for running Amatl.
---

## Commands

| Command | What it does |
|---|---|
| `amatl migrate --config FILE` | Creates or updates the `amatl_catalog` schema, under an advisory lock |
| `amatl serve --config FILE [--listen IP:PORT]` | Serves the API; never runs DDL |

## Log events

One JSON object per line on stderr. Logs never contain headers, bodies, tokens, SQL or connection strings.

| `event` | When |
|---|---|
| `listening` | The port is open, with the effective `address` |
| `startup_failed` | Invalid configuration, key or database URL; exits non-zero |
| `public_url_missing` | Started without `public_url` |
| `request` | Every request: `request_id`, `method`, `path`, `status`, `duration_ms`, and `code` on errors |
| `auth_failed` | Every 401, with a stable `reason` |
| `jwks_refresh_failed` | The key set could not be refreshed, with a `reason` |
| `export_failed` | An export was cut after headers were sent |
| `database_error` | A 500 from the database, with `sqlstate` or `kind` only |
| `shutdown_started`, `shutdown_forced`, `shutdown_complete` | Graceful shutdown after SIGINT or SIGTERM |

## Capacity

`data_operations` caps concurrent items, tile and export requests, and `export_operations` caps exports among them. Requests above the cap get `503 capacity_exceeded` at once. Size `pool_max` above `data_operations`, and scale by running more instances behind the proxy.

An export that ends without its closing `]}` is a failed download: clients should treat a truncated body as an error.
