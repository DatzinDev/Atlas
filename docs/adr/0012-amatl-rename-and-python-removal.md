# ADR 0012 — Renombrar el proyecto a Amatl y retirar la librería Python

Estado: propuesto.
Fecha: 2026-12-12.

## Contexto

El producto es el servidor Rust (ADR 0008). La librería Python/FastAPI (`atlas-geo` 0.1.0) no se
seguirá desarrollando, pero su código, sus tests y su CI siguen en el repositorio. "Atlas" es un
nombre muy usado en GitHub, crates.io y PyPI, lo que dificulta encontrar el proyecto y publicar el
crate y la imagen con un nombre propio. Rust aún no tiene release ni usuarios externos, así que
este es el momento más barato para cambiar el contrato.

## Decisión

1. **Nombre: Amatl**, el papel amate sobre el que se pintaban los códices y mapas mexicas. Marca
   independiente "by Datzin"; la web vive en un subdominio de `datzin.com.mx`. No se encontró
   ningún proyecto geoespacial con ese nombre; crates.io, PyPI y Docker Hub lo tenían libre al
   2026-12-12.
2. **Se renombra todo el contrato de ejecución**, sin alias:
   - crate y binario `amatl` (`amatl serve|migrate`), archivo de ejemplo `amatl.toml`;
   - variables `AMATL_DATABASE_URL`, `AMATL_LISTEN` y `AMATL_TEST_DATABASE_URL`;
   - esquema del catálogo `amatl_catalog`; rol de administración JWT `amatl-admin`;
   - `application_name` `amatl-rust`, imágenes, servicios, volúmenes y credenciales de desarrollo.
3. **Migración del catálogo**: `amatl migrate` renombra `atlas_catalog` a `amatl_catalog` si el
   primero existe y el segundo no, dentro de la misma transacción y del mismo candado, y conserva
   datasets e historial de versiones. Se quita cuando no quede ningún catálogo anterior.
4. **Se retira Python**: `src/atlas`, sus tests, el workflow de PyPI, los documentos de componentes
   y los benchmarks que importaban la librería. `atlas-geo` 0.1.0 sigue en PyPI y en el tag
   `v0.1.0`. El arnés de comparación (`benchmarks/`, sin dependencia de la librería) se conserva
   con un `pyproject.toml` mínimo y su propio job de CI. R17 se reescribe en este sentido.
5. **El repositorio no se renombra todavía** (`DatzinDev/Atlas`); se hará en el lanzamiento.
   ADRs, evidencias y verificaciones anteriores quedan con el nombre que tenían al escribirse.

## Alternativas

- Conservar "Atlas" con prefijo (`atlas-geo`, `datzin-atlas`): no resuelve la búsqueda ni la
  colisión de nombres.
- Renombrar solo la marca y mantener `ATLAS_*`, `atlas_catalog` y `atlas-admin`: deja dos nombres
  para siempre en el contrato público.
- Aceptar los nombres viejos como alias deprecados: código y documentación extra para un contrato
  que nadie fuera del equipo usa todavía.
- Mantener Python hasta el primer release de Rust: duplica CI y documentación para una librería sin
  desarrollo.

## Consecuencias

Cambio incompatible: los despliegues de prueba deben renombrar variables, el rol `atlas-admin`
en su emisor JWT y el archivo de configuración, y ejecutar `amatl migrate`. Los entornos locales
de Compose crean volúmenes nuevos (`amatl-*`); los `atlas-*` anteriores no se borran. Una base de
benchmark `atlas_bench_*` se renombra con `ALTER DATABASE ... RENAME TO amatl_bench_...`.
