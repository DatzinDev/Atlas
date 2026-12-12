---
title: Configuration reference
description: Every key of amatl.toml with its default.
---

```bash
amatl serve|migrate [--config FILE] [--listen IP:PORT]
```

Configuration is one TOML file. Unknown keys are an error, and an invalid value stops startup with a `startup_failed` event before the port opens. `AMATL_DATABASE_URL` and `AMATL_LISTEN` override the file, and `--listen` overrides the environment.

```toml
listen = "127.0.0.1:8080"         # port 0: chosen by the OS (see the listening event)
# database_url = "postgresql://…" # no default; prefer AMATL_DATABASE_URL
allowed_schemas = ["public"]      # never amatl_catalog, information_schema or pg_*
# public_url = "https://host/prefix"  # absolute URLs in TileJSON; no trailing slash

[limits]
default_limit = 1000      # items/query without limit
max_limit = 10000
max_offset = 100000
catalog_default = 100     # catalog and admin listings
catalog_max = 1000
filter_bytes = 65536
filter_depth = 8          # at most 128
filter_nodes = 100
in_values = 1000
xy_pairs = 10000
pool_min = 1
pool_max = 10             # must exceed data_operations
acquire_seconds = 5
query_seconds = 30        # statement_timeout
stream_seconds = 300      # total time for one export
shutdown_seconds = 30     # 1..=3600
data_operations = 8       # concurrent items, tiles and exports
export_operations = 2     # ≤ data_operations
tile_candidates = 100000
tile_bytes = 8388608      # 8 MiB
tile_zoom = 22            # at most 22
tile_extent = 4096        # at most 65536
tile_buffer = 64          # ≤ tile_extent
export_features = 1000000
export_bytes = 268435456  # 256 MiB
query_body_bytes = 131072 # 128 KiB
admin_body_bytes = 262144 # 256 KiB
page_bytes = 33554432     # 32 MiB, at most 1 GiB

[auth]                    # optional; without it there is no administration
public_key_file = "/etc/amatl/jwt-public.pem"  # RSA 2048–8192 bits, SPKI or PKCS#1
# jwks_url = "https://identity.example.com/jwks"  # instead of public_key_file
issuer = "https://identity.example.com"
audience = "amatl"
leeway_seconds = 30       # 0..=300
roles_claim = "roles"     # dotted path, e.g. "realm_access.roles"

[cors]
allowed_origins = []      # empty: no CORS; ["*"] or up to 100 "http(s)://host[:port]"
```

Except `pool_min`, `max_offset`, `tile_zoom` and `tile_buffer`, limits must be greater than 0. Requests that exceed a limit fail with a clear error code instead of being truncated.

Set `public_url` whenever Amatl runs behind a proxy: it ignores `Forwarded` and `X-Forwarded-*` headers. Without it, TileJSON tile URLs are paths such as `/api/v1/...`.
