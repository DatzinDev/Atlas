# Amatl

A Rust server that publishes PostGIS tables and views to the web as GeoJSON, vector tiles
(MVT/TileJSON) and downloads, with per-dataset access policies on top of an external JWT issuer.

> **Status:** experimental. The REST API and configuration may still change. The former Python
> library (`atlas-geo` 0.1.0) is no longer developed; its last release stays on PyPI and in tag
> `v0.1.0`.

## Quickstart

Requires Docker with Compose and `make`; no Rust toolchain on the host.

```bash
make up                                        # PostGIS with sample data + the server on :8080
curl -fsS http://127.0.0.1:8080/api/v1/health
```

See [rust/README.md](rust/README.md) for configuration, publishing a dataset and the API tour.

## Documentation

| Document | What for |
|---|---|
| [rust/README.md](rust/README.md) | Quickstart, configuration and examples |
| [docs/rust/](docs/rust/README.md) | Specification, architecture, REST contract and [OpenAPI](docs/rust/openapi.yaml) |
| [docs/rust/evidence/2026-12-osm](docs/rust/evidence/2026-12-osm/README.md) | Benchmark against GeoServer on OSM Mexico |
| [docs/adr/](docs/adr/) | Technical decisions and discarded alternatives |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to work on an issue |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |

Internal docs are in Spanish.

## License

MIT. See [LICENSE](LICENSE).
