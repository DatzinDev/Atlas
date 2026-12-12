# Amatl — guía para agentes

Servidor REST en Rust que publica tablas y vistas de PostGIS como GeoJSON, MVT y descargas, con
políticas por dataset sobre JWT externos. Un único paquete Cargo en `rust/`.

## Antes de tocar código

1. Lee el issue completo: trae contrato, archivos y criterios de aceptación.
2. El contrato está en `docs/rust/`: `spec.md` (R01–R17), `architecture.md` (fronteras de
   módulos), `api.md` y `openapi.yaml`. Lee la parte que el issue indica, no todo.
3. Las reglas de código, SQL y tests están en `docs/conventions.md`.

## Stack

Rust estable · Tokio · Axum · SQLx (Postgres) · Serde · jsonwebtoken · tracing (ADR 0008).

**No añadas dependencias.** Si crees que hace falta una, ábrelo como discusión en el issue y
escribe un ADR en `docs/adr/`; no la instales en el PR.

## Invariantes globales

1. **Nada de SQL por concatenación.** Valores con `push_bind`; identificadores solo desde la
   introspección, citados con `quote_identifier`.
2. **Toda reproyección es `ST_Transform` en PostGIS.** Nunca aritmética de coordenadas en Rust.
3. **Todo listado está acotado** por los límites de la configuración; las descargas van por cursor.
4. **Amatl no autentica.** Valida JWT de un emisor externo (ADR 0008, 0010) y aplica políticas
   por dataset. Nada de usuarios, login ni sesiones.
5. **Se respetan las fronteras de `docs/rust/architecture.md`.** `api/` y `auth/` no construyen SQL.
6. **Un módulo, un archivo de test.** `rust/src/query/predicate.rs` → `rust/tests/query_predicate.rs`.

Sin microservicios, crates extra ni abstracciones especulativas.

## Comandos

```bash
docker compose up -d          # PostGIS de desarrollo con datos de prueba (scripts/seed.sql)
make check                    # cargo fmt --check, clippy -D warnings y cargo test con PostGIS real
make up                       # migra y sirve la API en 127.0.0.1:8080
```

El arnés de benchmarks (`benchmarks/`, `tests/benchmarks/`) es Python estándar: `pytest` y `ruff`.

## Alcance

Antes de añadir cualquier capacidad:

> ¿Esta capacidad es necesaria para publicar, visualizar, consultar o descargar información de
> PostGIS desde una aplicación web?

Si no, no pertenece al núcleo. **Implementa lo que dice el issue y nada más**: un PR que añade
"de paso" algo que nadie pidió es un PR que se devuelve.

## Git

- **`develop` es la rama de integración**: todo PR de un issue va contra `develop`, nunca contra
  `main`. `main` solo recibe releases desde `develop`.
- Rama por issue: `type/nombre-corto` (`feat/geojson-export`), cortada desde `develop`.
- `main` y `develop` son ramas protegidas por convención: nunca commit directo a ninguna.
- Conventional Commits de **una sola línea**, sin cuerpo y sin trailers de co-autoría:
  `feat(exports): add GeoParquet export`
- Si el commit necesita un párrafo para justificarse, pártelo en varios commits.
- Un PR cierra un issue: `Closes #N`.

## Idioma

Docs, issues y PRs en **español**. Código, comentarios, mensajes de error, commits y labels en
**inglés**.
