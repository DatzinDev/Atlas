# Convenciones

## Idioma

- **Español**: documentación interna, issues, PRs, plantillas.
- **Inglés**: módulos, tipos, funciones, variables, comentarios de código, mensajes de error,
  commits y labels.

## Código

- Un único paquete Cargo en `rust/`; módulos concretos con las fronteras de
  [`docs/rust/architecture.md`](rust/architecture.md). Sin crates extra ni microservicios.
- `cargo fmt --check` y `cargo clippy --all-targets --all-features -- -D warnings` sin avisos.
- Un módulo hace una cosa. Si un archivo crece mucho, probablemente son dos módulos.
- Sin abstracciones especulativas: un trait solo existe si hay dos implementaciones reales o el
  requisito lo pide explícitamente.
- Dependencias nuevas solo con un ADR en `docs/adr/` aprobado antes del PR que las instala.

## SQL

Regla dura, sin excepciones:

- Valores siempre con `push_bind` de `sqlx::QueryBuilder` o parámetros `$n`; nunca formateados
  dentro del texto SQL.
- Identificadores solo desde la introspección del dataset, citados con
  `postgis::introspection::quote_identifier`. Nunca directamente desde la petición.
- Toda reproyección es `ST_Transform` en PostGIS; Rust no hace aritmética de coordenadas.
- Los filtros espaciales usan `&&` o `ST_Intersects` sobre la columna sin envolverla en
  funciones, para no invalidar el índice GiST.
- Todo listado está acotado por los límites de la configuración; las descargas van por cursor.

## Errores

Los errores públicos son variantes de `domain::Error` y salen con el sobre y los códigos de
[`docs/rust/api.md`](rust/api.md). Nunca se deja escapar un error crudo de SQLx al cliente.

## Tests

- **Un archivo de test por módulo**: `rust/src/query/predicate.rs` → `rust/tests/query_predicate.rs`.
- La integración geoespacial corre contra PostGIS real (`make test`), nunca contra mocks.
- Cada issue entrega su test. Un PR sin test es un PR incompleto, salvo que el issue diga
  explícitamente lo contrario.
- Los tests de seguridad de filtros y SQL no son opcionales: cada operador y cada lista
  permitida necesita un caso que verifique que lo no permitido se rechaza.

## Commits y ramas

- Conventional Commits de **una sola línea**: `type(scope): descripción simple`.
- Sin cuerpo. Si el commit necesita un párrafo para justificarse, hay que partirlo.
- Sin trailers de co-autoría.
- Una rama por issue: `type/nombre-corto` (ej. `feat/geojson-export`), cortada desde `develop`.
- Los PRs de issues van contra `develop`. `main` solo recibe releases.
- Nunca commit directo a `develop` ni a `main`.

## Documentación

- Cambiar el contrato HTTP obliga a actualizar `docs/rust/api.md` y `docs/rust/openapi.yaml` en
  el mismo PR (`rust/tests/openapi.rs` lo comprueba).
- Una decisión que descarta una alternativa razonable (dependencia, motor, protocolo) va a
  `docs/adr/` antes de implementarse.
