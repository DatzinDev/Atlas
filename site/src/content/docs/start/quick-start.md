---
title: Quick start
description: Run Amatl with sample data and publish your first dataset in five minutes.
---

You need Docker with Compose, `make`, `curl` and `openssl`. Rust is not needed on the host.

## 1. Start PostGIS and Amatl

```bash
git clone https://github.com/DatzinDev/Atlas.git amatl && cd amatl
make up
curl http://127.0.0.1:8080/api/v1/ready
```

`make up` starts PostGIS with a small sample schema (`geo`) and serves Amatl on port 8080. This first instance has no configuration file, so it only reads the `public` schema and has no administration.

## 2. Serve with a configuration

Publishing needs a configuration with the source schemas and a JWT key. For local testing, the repository ships a **fake** key pair. Never use it outside development.

```bash
mkdir -p tmp && cat > tmp/amatl-dev.toml <<'TOML'
allowed_schemas = ["geo"]
public_url = "http://127.0.0.1:8081"

[auth]
public_key_file = "tests/fixtures/jwt-test-public.pem"
issuer = "amatl-test"
audience = "amatl"
TOML
docker compose --profile rust run --rm -p 127.0.0.1:8081:8081 rust \
  cargo run --locked -- serve --config /work/tmp/amatl-dev.toml --listen 0.0.0.0:8081
```

## 3. Get an admin token

In production your identity provider issues the token. Here we sign one with the fake key:

```bash
b64() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
h=$(printf '{"alg":"RS256","typ":"JWT"}' | b64)
p=$(printf '{"sub":"dev","iss":"amatl-test","aud":"amatl","exp":%d,"roles":["amatl-admin"]}' \
  $(($(date +%s) + 3600)) | b64)
s=$(printf '%s.%s' "$h" "$p" | openssl dgst -sha256 -sign rust/tests/fixtures/jwt-test-private.pem | b64)
TOKEN="$h.$p.$s"
```

## 4. Publish a dataset

```bash
curl -X POST http://127.0.0.1:8081/api/v1/admin/datasets \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"id":"municipios","title":"Municipios",
       "source":{"schema":"geo","table":"municipios"},
       "properties":["clave","nombre","poblacion"],
       "access":{"public":true,"public_download":true}}'
```

Amatl inspects the table, checks the geometry, id and columns, and stores the publication in its catalog.

## 5. Query it

```bash
A=http://127.0.0.1:8081/api/v1
curl "$A/datasets"
curl "$A/datasets/municipios/items?bbox=-103,20,-102,22&properties=nombre&sort=poblacion:desc&limit=2"
curl -X POST "$A/datasets/municipios/query" -H 'Content-Type: application/json' \
  -d '{"filter":{"op":"gte","field":"poblacion","value":100000},"limit":10}'
curl -o tile.mvt "$A/datasets/municipios/tiles/8/55/112.mvt"
curl "$A/datasets/municipios/tilejson.json"
curl -OJ "$A/datasets/municipios/export?format=geojson"
```

Next: [show it on a map](/guides/maplibre/) or [read the configuration reference](/configuration/reference/).
