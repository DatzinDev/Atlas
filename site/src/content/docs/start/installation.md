---
title: Installation
description: Build and run Amatl as a container or a binary.
---

Amatl is one binary with two commands: `amatl migrate` creates or updates its catalog schema, and `amatl serve` runs the HTTP server. Prebuilt binaries and a container image will come with the first release; until then, build from source.

## Requirements

- PostgreSQL 14 or later with PostGIS 3.
- To build: Docker, or the Rust toolchain pinned in `rust/rust-toolchain.toml` plus a C compiler and CMake.

## Container image

```bash
git clone https://github.com/DatzinDev/Atlas.git amatl && cd amatl
docker build --target runtime -t amatl rust
```

The image holds only the binary and runs as uid/gid 65532.

```bash
docker run --rm --env-file amatl-ddl.env -v "$PWD/amatl.toml:/etc/amatl.toml:ro" \
  amatl migrate --config /etc/amatl.toml
docker run -d --name amatl -p 127.0.0.1:8080:8080 --env-file amatl-service.env \
  -v "$PWD/amatl.toml:/etc/amatl.toml:ro" -v "$PWD/public.pem:/etc/amatl/jwt-public.pem:ro" \
  amatl serve --config /etc/amatl.toml
```

Each env file sets `AMATL_DATABASE_URL`. Use a database role that can run DDL for `migrate` and a restricted one for `serve`; see [Deployment](/guides/deployment/).

## From source

```bash
cd rust
cargo build --release --locked
./target/release/amatl serve --config amatl.toml
```
