# ADR 0011 — Exportación GeoParquet 1.1 y FlatGeobuf indexado

Estado: propuesto.
Fecha: 2026-11-25. Seguimiento: [#234](https://github.com/DatzinDev/Atlas/issues/234)
(implementación [#235](https://github.com/DatzinDev/Atlas/issues/235),
[#236](https://github.com/DatzinDev/Atlas/issues/236)).

## Contexto

La exportación GeoJSON (R11) es texto, pesada y sin índice. ADR 0008 deja GeoParquet y
FlatGeobuf para después y exige un ADR por formato. La stdlib no escribe Parquet (Thrift,
páginas, compresión) ni FlatBuffers/R-tree, y ningún crate de `rust/Cargo.lock` lo hace.
Este ADR es la decisión y la especificación (SDD) de ambos formatos; no los implementa.

## Decisión

### Alcance y reutilización

Dos valores nuevos de `format` en la ruta existente `GET /api/v1/datasets/{id}/export`:
`geoparquet` y `flatgeobuf`. Son idénticos a la exportación GeoJSON: parámetros (`format`,
`filter`, `bbox`, `properties`), parser único de query string, validación de `Query` y
`Predicate` antes de cualquier I/O, restricción AND(filtro fijo, filtro del usuario, bbox)
(R07), política view+download y `public_download` para anónimos (R13–R14), semántica
404/403/401, admisión (cupo `export_operations` que consume también uno de `data_operations`;
sin cupo, 503 capacity_exceeded sin cola), transacción REPEATABLE READ de solo lectura con
cursor de servidor, conteo previo contra `export_features`, sobre de error y códigos (R15).
SQL parametrizado: valores con `push_bind`, identificadores solo desde la introspección.
No hay usuarios, autenticación ni códigos de error nuevos. Las únicas diferencias son:

1. El fichero se escribe completo en disco y la respuesta empieza solo después de que el
   escritor cierra con éxito, con `Content-Length`. Todo error de límites, validación o base
   de datos ocurre antes de las cabeceras y usa el sobre normal; después solo hay errores de
   transporte (cuerpo cortado y evento `export_failed`). Nunca hay un 200 con fichero parcial.
2. La geometría sale de PostGIS como WKB ISO 2D: `ST_AsBinary(ST_Transform(g, 4326))` (sin
   `ST_Transform` si el SRID es 4326), con `ST_Multi(...)` si el tipo publicado es MultiX
   (publicaciones X+MultiX); GeoJSON no aplica `ST_Multi`. Rust no hace aritmética de
   coordenadas ni escribe a mano bytes WKB, Parquet o FlatBuffers: lo hacen las librerías.
3. Las propiedades se seleccionan como columnas tipadas (tabla de tipos), no como JSON.
4. `format=flatgeobuf` con alguna geometría nula o vacía (`ST_IsEmpty`) en la selección es
   400 invalid_request antes de escribir; se cuenta en la misma consulta del conteo previo.

### Crates

| Crate | Versión y features | Licencia, repositorio, mantenimiento | Por qué |
|---|---|---|---|
| `parquet` | `=60.2.0`, `default-features = false`, `["arrow", "snap"]` | Apache-2.0, apache/arrow-rs (Apache Software Foundation); 2026-11-21 | `ArrowWriter`, metadatos clave-valor y compresión |
| `arrow-array`, `arrow-schema` | `=60.2.0`, `default-features = false`, sin features | Apache-2.0 AND MIT / Apache-2.0, apache/arrow-rs; 2026-11-21 | Lotes y esquema que recibe `ArrowWriter` |
| `flatgeobuf` | `=6.0.1`, `default-features = false` (sin `http`/`reqwest`) | BSD-2-Clause, github.com/flatgeobuf/flatgeobuf (org flatgeobuf); 2025-12-28 | `FgbWriter`: cabecera, R-tree Hilbert empaquetado |
| `geozero` | `=0.15.1`, `default-features = false`, `["with-wkb"]` | MIT OR Apache-2.0, georust/geozero (org georust); 2025-12-11 | `geozero::wkb::Wkb` alimenta `FgbWriter::add_feature_geom` |
| `tempfile` | `=3.27.0`, `default-features = false`, `["getrandom"]` | MIT OR Apache-2.0, Stebalien/tempfile; 2026-03-11 | Ya lo trae `flatgeobuf`; directo para `override_temp_dir` |

Compresión: Snappy (`snap`, Rust puro), por columna. Quedan fuera `zstd`/`zstd-sys` (C),
`brotli`, `lz4`, `flate2`, `async`, `object_store`, `cli`, `geospatial` (`parquet-geospatial`)
y `variant_experimental`. Tokio gana la feature `fs` para leer el fichero terminado; el
cuerpo se compone con `futures-util` (ADR 0009): sin `tokio-util`. GeoParquet 1.1 es una
columna BYTE_ARRAY con WKB más la clave `geo` de metadatos del fichero; no se escribe el
tipo lógico GEOMETRY nativo de Parquet: GeoParquet 1.1 no lo exige y los lectores 1.1
anteriores a ese tipo no lo leen). `flatgeobuf` arrastra `flatbuffers =24.12.23`, `geo-traits`,
`fallible-streaming-iterator` y `tempfile`; `arrow-ipc` trae `flatbuffers` 25.12.19.

Crates nuevos en `rust/Cargo.lock` (51, en 2026-11-25), ninguno con compilación C/C++
(`cc`, `cmake`, `*-sys` nativos); `android_system_properties`, `core-foundation-sys`,
`iana-time-zone-haiku` y `windows-*` no se compilan en Linux. Todas las licencias son
compatibles con MIT. El lock gana además `approx` 0.5.1, opcional de `geo-types`, que no
aparece en el árbol `normal,build`:

```text
ahash 0.8.13 (MIT OR Apache-2.0); android_system_properties 0.1.6 (MIT OR Apache-2.0);
arrow-array 60.2.0 (Apache-2.0 AND MIT); arrow-buffer, arrow-cmp, arrow-data, arrow-ipc,
arrow-schema, arrow-select 60.2.0 (Apache-2.0); base64 0.23.1 (MIT OR Apache-2.0);
bitflags 1.3.2 (MIT/Apache-2.0); chrono 0.4.45 (MIT OR Apache-2.0); const-random 0.1.20,
const-random-macro 0.1.18 (MIT OR Apache-2.0); core-foundation-sys 0.8.7 (MIT OR Apache-2.0);
crunchy 0.2.4 (MIT); fallible-streaming-iterator 0.1.9 (MIT/Apache-2.0); fastrand 2.5.0
(Apache-2.0 OR MIT); flatbuffers 24.12.23, 25.12.19 (Apache-2.0); flatgeobuf 6.0.1
(BSD-2-Clause); geo-traits 0.3.0, geo-types 0.7.20, geozero 0.15.1, half 2.7.1,
iana-time-zone 0.1.65, iana-time-zone-haiku 0.1.2 (MIT OR Apache-2.0); libm 0.2.16 (MIT);
linux-raw-sys 0.12.1, rustix 1.1.6 (Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT);
num-bigint 0.5.1, num-complex 0.4.6 (MIT OR Apache-2.0); parquet 60.2.0 (Apache-2.0);
rustc_version 0.4.1 (MIT OR Apache-2.0); scroll 0.13.0 (MIT); semver 1.0.28, seq-macro 0.3.6
(MIT OR Apache-2.0); snap 1.1.2 (BSD-3-Clause); tempfile 3.27.0, thiserror 1.0.69,
thiserror-impl 1.0.69 (MIT OR Apache-2.0); tiny-keccak 2.0.2 (CC0-1.0); twox-hash 2.1.5 (MIT);
windows-core 0.62.2, windows-implement 0.60.2, windows-interface 0.59.3, windows-result 0.4.1,
windows-strings 0.5.1, wkt 0.14.0 (MIT OR Apache-2.0); zerocopy 0.8.65, zerocopy-derive 0.8.65
(BSD-2-Clause OR Apache-2.0 OR MIT)
```

Comando reproducible (manifiesto de prueba fuera de `rust/`; `$S` es un directorio vacío):

```sh
mkdir -p "$S/src" && cp rust/Cargo.toml rust/Cargo.lock "$S" && touch "$S/src/lib.rs"
sed -i 's/"net", "signal"\]/"net", "signal", "fs"]/' "$S/Cargo.toml"
cat >> "$S/Cargo.toml" <<'EOF'
parquet = { version = "=60.2.0", default-features = false, features = ["arrow", "snap"] }
arrow-array = { version = "=60.2.0", default-features = false }
arrow-schema = { version = "=60.2.0", default-features = false }
flatgeobuf = { version = "=6.0.1", default-features = false }
geozero = { version = "=0.15.1", default-features = false, features = ["with-wkb"] }
tempfile = { version = "=3.27.0", default-features = false, features = ["getrandom"] }
EOF
COMPOSE_PROJECT_NAME=atlas docker compose --profile rust run --rm --no-deps \
  -e CARGO_NET_OFFLINE=false -v "$S:/deptree" -w /deptree rust \
  cargo tree -e normal,build --target all --prefix none --format '{p} {l}' > "$S/tree.txt"
# Nuevos = pares nombre+versión de tree.txt ausentes de rust/Cargo.lock.
```

### Tipos, columnas y CRS

Columnas en este orden: `id_column` (no nula; en FlatGeobuf `nullable = false`,
`unique = true`), la columna de geometría con el nombre de `geometry_column`, y las
propiedades pedidas (o todas) en el orden de publicación. Los nombres son columnas de una
misma relación y por tanto distintos; la geometría nunca es propiedad (lo garantiza el
catálogo). Si `id_column` también es propiedad publicada, se escribe una sola vez, como id.
La nulabilidad sale de la introspección (`NOT attnotnull`); la geometría GeoParquet es
siempre opcional. Texto en UTF-8. Una selección vacía produce un fichero válido: Parquet con
esquema y cero filas; FlatGeobuf con cabecera, `features_count = 0` y sin bytes de índice.

| PostgreSQL | Parquet físico / lógico (Arrow) | FlatGeobuf `ColumnType` | Valores especiales |
|---|---|---|---|
| int2 | INT32 / INT(16, signed) (`Int16`) | Short | — |
| int4 | INT32 / INT(32, signed) (`Int32`) | Int | — |
| int8 | INT64 / INT(64, signed) (`Int64`) | Long | extremos exactos |
| float4 | FLOAT (`Float32`) | Float | NaN, ±Infinity IEEE tal cual |
| float8 | DOUBLE (`Float64`) | Double | NaN, ±Infinity IEEE tal cual |
| numeric | BYTE_ARRAY / STRING (`Utf8`) | String | `numeric::text` de PostgreSQL, nunca f64: `NaN`, `Infinity`, `-Infinity` |
| bool | BOOLEAN (`Boolean`) | Bool | — |
| text, varchar | BYTE_ARRAY / STRING (`Utf8`) | String | — |
| bpchar | BYTE_ARRAY / STRING (`Utf8`) | String | relleno conservado: se lee sin `::text`, que lo quita |
| date | INT32 / DATE (`Date32`) | DateTime, `YYYY-MM-DD` | ±infinity → null |
| timestamp | INT64 / TIMESTAMP(MICROS, isAdjustedToUTC=false) (`Timestamp(µs, None)`) | DateTime, ISO sin zona | ±infinity y fuera de i64 µs desde 1970 → null |
| timestamptz | INT64 / TIMESTAMP(MICROS, isAdjustedToUTC=true) (`Timestamp(µs, "UTC")`) | DateTime, ISO con `+00:00` | igual que timestamp |
| id int2/int4/int8 | como la fila int2/int4/int8, requerido | Short/Int/Long | — |
| id text/varchar/bpchar | como la fila de texto, requerido | String | relleno conservado |
| POINT…MULTIPOLYGON, GEOMETRYCOLLECTION | BYTE_ARRAY WKB (`Binary`), `geometry_types` = [`Point`] … [`GeometryCollection`] | cabecera `geometry_type` Point … GeometryCollection | nula: GeoParquet null; FlatGeobuf 400 |

Null de una propiedad es null en Parquet y propiedad ausente en FlatGeobuf. Los enteros de
fecha y tiempo los calcula PostgreSQL (`CASE WHEN isfinite(c) ... END` con el rango de i64);
el texto ISO de FlatGeobuf es el mismo `to_json(c)#>>'{}'` que usa la exportación GeoJSON,
con la sesión en UTC. Rust no formatea fechas.

CRS: siempre EPSG:4326 longitud/latitud (R09), reproyectado solo con `ST_Transform` en
PostGIS. GeoParquet: metadato `geo` = `{"version": "1.1.0", "primary_column":
<geometry_column>, "columns": {<geometry_column>: {"encoding": "WKB", "geometry_types":
[<tipo>]}}}`, sin `crs` (por defecto OGC:CRS84, eje x = longitud), sin `edges` (planar), sin
`bbox` ni `covering`. FlatGeobuf: `crs` org `EPSG`, code 4326, x = longitud, y = latitud;
índice siempre escrito con `index_node_size` 16 (`PackedRTree::DEFAULT_NODE_SIZE`,
`packed_r_tree.rs:294`), `detect_type` y `promote_to_multi` desactivados, `features_count`
y la envolvente de cabecera los calcula la librería (`file_writer.rs:250,258`). El orden de
ejes lo comprueba GDAL en las pruebas.

### Ficheros temporales, disco y memoria

`[export] temp_dir` (opcional; por defecto `<std::env::temp_dir()>/atlas-export`). Al
arrancar, Atlas lo crea con modo 0700 si falta; si existe debe ser un directorio, no enlace,
del usuario del proceso y sin permisos de grupo ni otros; si no, el arranque falla con
`{"event":"export_temp_dir_invalid"}`. Después borra los ficheros regulares que contenga y
llama a `tempfile::env::override_temp_dir` (tempfile 3.27.0, `src/env.rs:25`). Atlas crea
su fichero con `tempfile::tempfile()`; `FgbWriter::create_with_options` crea el suyo con la
misma función (flatgeobuf 6.0.1, `src/file_writer.rs:196`), que usa `env::temp_dir()`
(`src/file/mod.rs:51`). En Linux es `O_TMPFILE`, si no un nombre aleatorio desenlazado al
crearse, ambos 0600 (`src/file/imp/unix.rs:23,46-79`); ningún nombre deriva del cliente.

Presupuesto: cada fila suma `octet_length(wkb)` + bytes de texto de las propiedades + 8 por
propiedad no textual + 64; superar `export_bytes` es 413 query_too_large antes de cabeceras.
El fichero final pasa por un `Write` contador: más de `export_bytes` es el mismo 413. Disco
máximo = `export_operations × k × export_bytes`, k = 1 GeoParquet, k = 2 FlatGeobuf
(features en el temporal de la librería y luego copia ordenada al final,
`file_writer.rs:249,294-310`): 2 × 2 × 256 MiB = 1 GiB por defecto. ENOSPC, EDQUOT o EIO al
escribir → 503 capacity_exceeded antes de cabeceras, evento
`{"event":"export_temp_failed","errno":"ENOSPC"}`, temporal cerrado y cupo liberado.

Memoria: `ArrowWriter` con `set_max_row_group_bytes(Some(32 MiB))` (parquet 60.2.0,
`src/file/properties.rs:809`) y `flush()` explícito cuando `in_progress_size()` llega a
32 MiB (`src/arrow/arrow_writer/mod.rs:318,466`); un lote de 128 filas del cursor nunca
supera el presupuesto restante. `geo` se añade con `append_key_value_metadata`
(`mod.rs:482`) antes de `close()` (`mod.rs:520`). FlatGeobuf mantiene por feature 40 B de
`NodeItem` y 16 B de offset y, al escribir, 40 B de copia, ~43 B del árbol y 20 B de la
ordenación: ≤ 160 B × `export_features` = 153 MiB por exportación por defecto. Los
escritores son síncronos: corren en `tokio::task::spawn_blocking`, alimentados por un canal
acotado de capacidad 1; nunca bloquean el runtime.

Tiempo: `stream_seconds` (300 s) cubre construcción y envío; `statement_timeout` no cambia.
Vencido durante la construcción: 504 query_timeout antes de cabeceras. Vencido durante el
envío: cuerpo cortado y `export_failed` con query_timeout.

### Cancelación y limpieza

El cupo y la transacción viven hasta que termina la tarea bloqueante. La tarea comprueba el
canal en cada lote; las fases `FgbWriter::write` y `ArrowWriter::close` no se interrumpen.

| Caso | Qué se detiene | Cupo y temporal |
|---|---|---|
| Desconexión en construcción | Se descarta el handler; cursor cerrado y rollback; el escritor para al siguiente lote | Liberados al acabar la tarea, ≤ 10 s con límites por defecto |
| Desconexión en envío | Se deja de leer el fichero | Liberados al soltar el cuerpo, inmediato |
| Plazo `stream_seconds` | Igual que desconexión en su fase; 504 si aún no hay cabeceras | Igual, ≤ 10 s |
| Apagado (`shutdown_seconds`) | Las exportaciones siguen hasta el plazo; luego el proceso sale | El cierre de descriptores borra los temporales |
| Error del escritor o de la base | Rollback; error normal antes de cabeceras | Liberados en el mismo retorno |
| Caída (SIGKILL) | Todo | El núcleo libera los ficheros desenlazados; el arranque purga `temp_dir` |

### Cambios de contrato previstos (no disponibles)

Hasta que se integren #235 y #236, `format=geoparquet|flatgeobuf` sigue siendo 400
invalid_request y `Dataset.formats` sigue siendo `[geojson, mvt]`; `docs/rust/openapi.yaml`
no cambia (lo prueba `rust/tests/openapi.rs`). Diff previsto:

```diff
-        - {name: format, in: query, schema: {type: string, enum: [geojson], default: geojson}}
+        - {name: format, in: query, schema: {type: string, enum: [geojson, geoparquet, flatgeobuf], default: geojson}}
+  # 200 también: application/vnd.apache.parquet (binary) y application/octet-stream (binary, FlatGeobuf)
+  # Cabeceras: Content-Length, Cache-Control: no-store, X-Content-Type-Options: nosniff,
+  # Content-Disposition: attachment; filename="<id>.parquet" | "<id>.fgb"
-  formats: {type: array, items: {type: string, enum: [geojson, mvt]}}
+  formats: {type: array, items: {type: string, enum: [geojson, mvt, geoparquet, flatgeobuf]}}
```

`application/vnd.apache.parquet` está registrado en IANA; FlatGeobuf no tiene tipo
registrado, así que se usa `application/octet-stream` y la extensión `.fgb`.

### Pruebas de interoperabilidad (para #235 y #236)

Archivos: `rust/tests/exports_geoparquet.rs` para `rust/src/exports/geoparquet.rs`,
`rust/tests/exports_flatgeobuf.rs` para `rust/src/exports/flatgeobuf.rs` y casos HTTP en
`rust/tests/api_export.rs`. Lectores independientes en contenedores fijados por digest, fuera
de los árboles Rust y Python: GDAL/OGR 3.12.0 (`ghcr.io/osgeo/gdal:ubuntu-full-3.12.0@sha256:f1377176e822d694434e6329a29eface9de367b9604949534fdafecc6962c0db`;
drivers Parquet y FlatGeobuf, GeoParquet 1.1 desde GDAL 3.9); `geopandas==1.2.0` con
`pyarrow==26.0.1` en `python:3.13.9-slim@sha256:326df678c20c78d465db501563f3492d17c42a4afe33a1f2bf5406a1d56b0e86`
para GeoParquet; `flatgeobuf@4.6.1` (npm) en
`node:22.21.1-slim@sha256:25b3eb23a00590b7499f2a2ce939322727fcce1b15fdd69754fcd09536a3ae2c`
para FlatGeobuf.

Oráculo: `ogr2ogr` reimporta cada fichero en un esquema temporal de la base de pruebas
desechable y SQL compara con la selección de origen: número de filas, conjunto de ids,
igualdad por tipo (numeric exacto como texto, extremos int8, NaN/±Infinity, nulos, relleno
bpchar, fechas y zonas), geometría con `ST_OrderingEquals` tras `ST_Transform(…, 4326)` y
CRS informado. Los lectores no GDAL comprueban filas, ids, tipos y metadato `geo`/cabecera.
FlatGeobuf: `ogrinfo` informa del índice y `ogrinfo -spat` devuelve las mismas filas que la
consulta bbox en PostGIS. Fixture: todos los tipos de propiedad e id, los siete tipos de
geometría con GeometryCollection y promoción X+MultiX, geometría nula, selección vacía,
SRID 4326, 3857 y otro SRID nativo.

Recursos y cancelación: sobre `export_bytes` → 413; sobre `export_features` → 413 antes de
escribir; desconexión en construcción → cupo libre y uso de `temp_dir` de vuelta a la base
(`df` de un tmpfs dedicado y sin descriptores abiertos en `/proc/<pid>/fd`) en ≤ 10 s;
ENOSPC con un tmpfs diminuto → 503 y limpieza; `export_operations + 1` concurrentes → 503.
Evidencia: PostGIS real desechable, nunca mocks; comandos, versiones de lectores y salidas
en el PR.

## Alternativas

- `geoparquet`/`geoarrow` (geoarrow-rs): anteriores a 1.0 y con más árbol; aquí basta escribir
  WKB y un JSON de metadatos.
- GDAL (bindings): runtime C/C++ y build nativo; contradice ADR 0008.
- DuckDB: motor C++ embebido para escribir un fichero; duplica PostGIS.
- Codificar Parquet o FlatBuffers a mano: reimplementa formatos binarios; descartado por ADR 0008.
- Streaming sin temporal: FlatGeobuf necesita el índice antes de las features y Parquet el
  pie al final; un error tardío dejaría un 200 parcial (R15).
- CRS nativo: rompe la regla EPSG:4326 de R09 y obliga a PROJJSON por SRID.
- `zstd`: mejor compresión, pero compila C (`zstd-sys`).

## Consecuencias

Atlas necesita disco: hasta 1 GiB en `temp_dir` y ~306 MiB de índice con los valores por
defecto. Un despliegue sin `temp_dir` válido no arranca tras #235. Los clientes reciben la
respuesta solo al terminar el fichero, así que el primer byte llega más tarde que en
GeoJSON. Hasta la aprobación de este ADR, #235 y #236 no añaden dependencias.
