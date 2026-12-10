# ADR 0011 — Exportación GeoParquet 1.1 y FlatGeobuf indexado

Estado: propuesto.
Fecha: 2026-11-25. Seguimiento: [#234](https://github.com/DatzinDev/Atlas/issues/234)
(implementación [#235](https://github.com/DatzinDev/Atlas/issues/235),
[#236](https://github.com/DatzinDev/Atlas/issues/236)).

## Contexto

GeoJSON (R11) es texto, pesado y sin índice. ADR 0008 exige un ADR por formato y ni la stdlib ni
`rust/Cargo.lock` escriben Parquet ni FlatBuffers/R-tree; este ADR especifica (SDD) ambos formatos.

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
4. El conteo previo (tras la admisión) rechaza filas no conformes: una columna sin typmod o una
   vista admite filas de otro tipo, SRID o Z/M. `invalid` es 400 invalid_request en ambos
   formatos; `fgb_empty`, solo en FlatGeobuf. Un error de PROJ en `ST_Transform` (XX000) es 500
   internal_error antes de cabeceras (en GeoJSON, quizá tras un 200).

   ```sql
   -- g: columna de geometría. x: expresión de la diferencia 2 sin ST_AsBinary.
   -- S: SRID publicado. T: tipo publicado como en GeometryType ('POINT'). S y T con push_bind.
   -- e: geometría exportada, calculada una vez por fila en la subconsulta OFFSET 0.
   SELECT count(*) FILTER (WHERE g IS NOT NULL AND (e IS NULL OR GeometryType(e) <> T
            OR CASE WHEN T = 'GEOMETRYCOLLECTION' AND octet_length(ST_AsBinary(e)) <= 33554432
                    THEN ST_AsText(e) ~ '(CURVE|CIRCULAR|SURFACE|TIN|TRIANGLE)' END
            OR EXISTS (SELECT 1 FROM ST_DumpPoints(e) p
                       WHERE ST_X(p.geom) IN ('NaN','Infinity','-Infinity')
                          OR ST_Y(p.geom) IN ('NaN','Infinity','-Infinity')))) > 0 AS invalid,
          count(*) FILTER (WHERE g IS NULL OR ST_IsEmpty(g)
            OR EXISTS (SELECT 1 FROM ST_Dump(g) d WHERE ST_IsEmpty(d.geom))) > 0 AS fgb_empty
   FROM (SELECT g, CASE WHEN ST_SRID(g) = S AND ST_Zmflag(g) = 0 THEN x END AS e
         FROM selección OFFSET 0) s;
   ```

5. `export_bytes` se comprueba en el conteo previo y otra vez con el `Write` contador, y el tope de
   32 MiB por fila en el conteo previo: siempre 413 antes de cabeceras, aunque haya filas del 400 de
   la diferencia 4. El conteo previo es una sentencia bajo `query_seconds` que transforma toda la
   selección: si vence, 504 antes de cabeceras donde GeoJSON (transforma por `FETCH`) da 200
   (medido: 16 M vértices en SRID 31467, > 30 s). En una exportación normal (OSM México de #231,
   1 M filas en SRID 3857, PostGIS 3.4.3) el conteo previo tarda 8,0 s en polígonos (8,2 M
   vértices) y 3,7 s en puntos; sin `invalid` ni `fgb_empty`, 3,9 s y 1,9 s; ese recorrido en
   GeoJSON, 2,5 s y 0,5 s. `data_operations` vuelve al cerrar el cursor.
6. Si `id_column` también es propiedad publicada, se escribe una sola vez, como id. El fichero
   usa los nombres de origen `id_column` y `geometry_column`, que GeoJSON no expone (aceptado).
7. FlatGeobuf no se ofrece para publicaciones `GEOMETRYCOLLECTION` (el escritor fijado corrompe
   las que tienen un Polygon o un Multi*; GDAL 3.12.0; también 7.1.0, [flatgeobuf#557](https://github.com/flatgeobuf/flatgeobuf/issues/557);
   se quita cuando una versión fijada nueva pase el oráculo GC de #236): `Dataset.formats` omite
   `flatgeobuf` y `format=flatgeobuf` es 400 invalid_request tras validar query string,
   `filter`, `bbox` y `properties` y resolver dataset y política (ganan sus errores y
   404/403/401), antes de pedir cupo (gana a 503) y de abrir transacción.

### Crates

| Crate | Versión y features | Licencia, repositorio, mantenimiento | Por qué |
|---|---|---|---|
| `parquet` | `=60.2.0`, `default-features = false`, `["arrow", "snap"]` | Apache-2.0, apache/arrow-rs (Apache Software Foundation); 2026-11-21 | `ArrowWriter`, metadatos clave-valor y compresión |
| `arrow-array`, `arrow-schema` | `=60.2.0`, `default-features = false`, sin features | Apache-2.0 AND MIT / Apache-2.0, apache/arrow-rs; 2026-11-21 | Lotes y esquema que recibe `ArrowWriter` |
| `flatgeobuf` | `=6.0.1`, `default-features = false` (sin `http`/`reqwest`) | BSD-2-Clause, github.com/flatgeobuf/flatgeobuf (org flatgeobuf); 2025-12-28 | `FgbWriter`: cabecera, R-tree Hilbert empaquetado |
| `geozero` | `=0.15.1`, `default-features = false`, `["with-wkb"]` | MIT OR Apache-2.0, georust/geozero (org georust); 2025-12-11 | `geozero::wkb::Wkb` alimenta `FgbWriter::add_feature_geom` |
| `tempfile` | `=3.27.0`, `default-features = false`, `["getrandom"]` | MIT OR Apache-2.0, Stebalien/tempfile; 2026-03-11 | Ya lo trae `flatgeobuf`; directo para `override_temp_dir` |

Compresión Snappy (`snap`, Rust puro) por columna; fuera `zstd`/`zstd-sys` (C), `brotli`, `lz4`,
`flate2`, `async`, `object_store`, `cli`, `geospatial` y `variant_experimental`. Tokio gana `fs`
para leer el fichero; el cuerpo usa `futures-util` (ADR 0009), sin `tokio-util`. GeoParquet 1.1 es
una columna BYTE_ARRAY WKB más la clave `geo`, sin el tipo lógico GEOMETRY de Parquet (1.1 no lo
exige y los lectores 1.1 anteriores no lo leen). `flatgeobuf` trae `flatbuffers =24.12.23`,
`geo-traits`, `fallible-streaming-iterator` y `tempfile`; `arrow-ipc`, `flatbuffers` 25.12.19.

Crates nuevos en `rust/Cargo.lock` (51, en 2026-11-25), sin compilación C/C++ (`cc`, `cmake`,
`*-sys` nativos); `android_system_properties`, `core-foundation-sys`, `iana-time-zone-haiku` y
`windows-*` no se compilan en Linux. Licencias compatibles con MIT. El lock gana además `approx`
0.5.1, opcional de `geo-types`, fuera del árbol `normal,build`:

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

Columnas en este orden: `id_column` (no nula; en FlatGeobuf `nullable = false`, `unique = true`), la
columna de geometría con el nombre de `geometry_column`, y las propiedades pedidas (o todas) en el
orden de publicación. Los nombres son columnas de una misma relación y por tanto distintos; la
geometría nunca es propiedad (lo garantiza el catálogo). La nulabilidad sale de la introspección
(`NOT attnotnull`); la geometría GeoParquet es siempre opcional. Texto en UTF-8. Una selección vacía
produce un fichero válido: Parquet con esquema y cero filas; FlatGeobuf con cabecera,
`features_count = 0`, `index_node_size = 0` (`write_index: false`) y sin índice: con 16, la librería
omite el árbol (`file_writer.rs:273`) y GDAL 3.12.0 y npm `flatgeobuf@4.6.1` rechazan el fichero.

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
| date | INT32 / DATE (`Date32`) | DateTime, `YYYY-MM-DD` | ±infinity y fuera de 0001-01-01..9999-12-31 → null |
| timestamp | INT64 / TIMESTAMP(MICROS, isAdjustedToUTC=false) (`Timestamp(µs, None)`) | DateTime, ISO sin zona | igual que date |
| timestamptz | INT64 / TIMESTAMP(MICROS, isAdjustedToUTC=true) (`Timestamp(µs, "UTC")`) | DateTime, ISO con `+00:00` | igual que timestamp |
| id int2/int4/int8 | como la fila int2/int4/int8, requerido | Short/Int/Long | — |
| id text/varchar/bpchar | como la fila de texto, requerido | String | relleno conservado |
| POINT…MULTIPOLYGON | BYTE_ARRAY WKB (`Binary`), `geometry_types` = [`Point`] … [`MultiPolygon`] | cabecera `geometry_type` Point … MultiPolygon | nula o vacía: GeoParquet tal cual; FlatGeobuf 400 (diferencia 4) |
| GEOMETRYCOLLECTION | BYTE_ARRAY WKB (`Binary`), `geometry_types` = [`GeometryCollection`] | no se ofrece: 400 (diferencia 7) | GeoParquet tal cual |

Null de una propiedad es null en Parquet y propiedad ausente en FlatGeobuf. La regla de
rango es la misma en ambos formatos y la aplica PostgreSQL: `CASE WHEN c BETWEEN '0001-01-01'
AND '9999-12-31 23:59:59.999999' THEN ... END` (en UTC para timestamptz), así que nunca hay
años a. C. ni de más de 4 cifras. Los enteros (días, µs desde 1970) los calcula PostgreSQL;
el texto ISO de FlatGeobuf es el mismo `to_json(c)#>>'{}'` que usa la exportación GeoJSON,
con la sesión en UTC. Rust no formatea fechas. Una geometría vacía en GeoParquet es el WKB
que devuelve PostGIS (`POINT EMPTY` con coordenadas NaN), sin cambiar `geometry_types`.

Metadatos (solo columnas publicadas; el filtro fijo, `filter_attributes`, esquema, tabla,
roles y rutas nunca llegan a datos ni metadatos). FlatGeobuf: cabecera `name` = id del
dataset; `title`, `description` y `metadata` ausentes; cada columna lleva `name` (nombre
publicado), `type` y `nullable` (`unique` solo el id); `title`/`description` ausentes y
`width`/`precision`/`scale` en su valor por defecto −1 (`header_generated.rs:473-475`).
Parquet: único par clave-valor `geo`; `ARROW:schema` desactivado con
`ArrowWriterOptions::with_skip_arrow_metadata(true)` (`arrow_writer/mod.rs:670`);
`created_by` es el de la librería, `parquet-rs version 60.2.0` (`properties.rs:42`).

CRS: siempre EPSG:4326 longitud/latitud (R09), reproyectado solo con `ST_Transform` en PostGIS.
GeoParquet: metadato `geo` = `{"version": "1.1.0", "primary_column": <geometry_column>, "columns":
{<geometry_column>: {"encoding": "WKB", "geometry_types": [<tipo>]}}}`, sin `crs` (por defecto
OGC:CRS84, eje x = longitud), sin `edges` (planar), sin `bbox` ni `covering`. FlatGeobuf: `crs` org
`EPSG`, code 4326, x = longitud, y = latitud; con features, índice con `index_node_size` 16
(`PackedRTree::DEFAULT_NODE_SIZE`, `packed_r_tree.rs:294`), `detect_type` y `promote_to_multi`
desactivados, `features_count` y la envolvente de cabecera los calcula la librería
(`file_writer.rs:250,258`). El orden de ejes lo comprueba GDAL en las pruebas.

### Ficheros temporales, disco y memoria

`[export] temp_dir` (opcional; por defecto `<std::env::temp_dir()>/atlas-export`). Al
arrancar, Atlas lo crea con modo 0700 si falta; si existe debe ser un directorio, no enlace,
del usuario del proceso y sin permisos de grupo ni otros; si no, el arranque falla con
`{"event":"export_temp_dir_invalid"}`. No borra nada: todos los temporales están desenlazados.
Después llama a `tempfile::env::override_temp_dir` (tempfile 3.27.0, `src/env.rs:21-36`,
global del proceso y de una sola vez); si devuelve `Err(p)` con `p` distinto de `temp_dir`,
el arranque falla con el mismo evento. Atlas crea su fichero con `tempfile::tempfile()`;
`FgbWriter::create_with_options` crea el suyo con la misma función (flatgeobuf 6.0.1,
`src/file_writer.rs:196`), que usa `env::temp_dir()` (`src/file/mod.rs:51`). En Linux es
`O_TMPFILE` sin modo explícito, es decir `0o666 & !umask` (`src/file/imp/unix.rs:47-64`); el
nombre aleatorio de reserva se crea 0600 y se desenlaza al instante (`unix.rs:23,29-44`). La
protección es el directorio 0700 del usuario del servicio; ningún nombre deriva del cliente.

Presupuesto por fila (SQL; cota de la feature FlatGeobuf, `feature_writer.rs:161-237,403-472`, y
de la fila en el cable): 128 + `coalesce(octet_length(ST_AsBinary(e)), 0)` +
64 × `(SELECT count(*) FROM ST_Dump(g))` (tabla, vtable, vectores y relleno por parte) +
Σ propiedades: nula 4; int2…float8 y bool 12 (2 de índice + ≤ 8, o 4 + 8 en el cable);
text/varchar/bpchar 6 + `octet_length(c)` y numeric 6 + `octet_length(c::text)`; date y
timestamps 6 + `octet_length` del texto ISO. Domina también la estimación Parquet (4 +
bytes por valor). El conteo previo devuelve `count(*)`, `sum(presupuesto)` y `max(presupuesto)`:
sobre `export_features`, `export_bytes` o, el máximo, sobre R = 32 MiB es 413 query_too_large
antes de leer features. El cursor lee con `FETCH n`, n = min(128, ⌊32 MiB / máximo⌋).
El fichero final pasa por un `Write` contador; más de `export_bytes` es el mismo 413 (un
indicador del contador, no el texto del error). Así el temporal de la librería (las mismas
features) y el final valen cada uno ≤ `export_bytes`. Disco máximo = `export_operations × k ×
export_bytes`, k = 1 GeoParquet, k = 2 FlatGeobuf (`file_writer.rs:249,294-310`):
2 × 2 × 256 MiB = 1 GiB por defecto.

Errores, siempre antes de cabeceras, con temporal cerrado y cupos liberados:

| Origen | HTTP y código | Evento |
|---|---|---|
| `io::Error` de Atlas en el temporal, `flatgeobuf::Error::IO`, `GeozeroError::Feature` de `add_feature_geom` (el errno se pierde, `file_writer.rs:364-367`), `ParquetError::External` cuyo origen es `io::Error` (`downcast_ref`; los demás `External`, como `snap::Error` o `Utf8Error`, `errors.rs:91-108`, son la fila siguiente) | 503 capacity_exceeded | `{"event":"export_temp_failed"}` |
| Cualquier otro error de `flatgeobuf`, `geozero` o `parquet` | 500 internal_error | `{"event":"export_writer_failed"}` |
| `JoinError` (pánico) de `spawn_blocking` | 500 internal_error | `{"event":"export_writer_panicked"}` |

Memoria por exportación, con B = 32 MiB por lote (`FETCH n`) y R = 32 MiB por fila, sumando la cota
de cada copia: lote en el handler (filas y valores decodificados, 2B), en el canal (capacidad 1, B)
y en la tarea bloqueante (B). GeoParquet: copia Arrow (B); grupo en curso < M = 32 MiB, pues
`set_max_row_group_bytes(Some(32 MiB))` (`properties.rs:809`) vacía al llegar a M
(`arrow_writer/mod.rs:430-440`); búfer del codificador ≤ 2B (`arrow_writer/byte_array.rs:188-189`);
página sin comprimir ≤ B y Snappy ≤ 2 × 1,2B (`column/writer/mod.rs:1562,1566-1568`). Diccionario y
estadísticas, que copian cada valor, van desactivados: `set_dictionary_enabled(false)` y
`set_statistics_enabled(EnabledStatistics::None)` (`properties.rs:1144,1186`). Total ≤ 4B + B + M +
2B + B + 2,4B ≤ 12 × 32 MiB = 384 MiB. FlatGeobuf: vector `xy` (`feature_writer.rs:245,298`) y
`FeatureWriter.properties`, copia de cada valor (`feature_writer.rs:34,224,445-449`), con
xy + properties ≤ 3R; `FlatBufferBuilder` ≤ 3R (duplica, `flatbuffers builder.rs:86-90`);
`to_vec()` ≤ R (`feature_writer.rs:234`); copia de `write` ≤ R (`file_writer.rs:302-306`); xy,
properties y builder conservan capacidad (`feature_writer.rs:53,224,235`); índice ≤ 160 B ×
feature (40 B de `NodeItem`, 16 de offset, 40 de copia, ~43 del árbol, 20 de ordenación). Total ≤
4B + 8R + 160 B × `export_features` = 537 MiB. Límite de memoria recomendado del contenedor: RSS
en reposo + `export_operations` × 537 MiB (1,05 GiB con los valores por defecto). `geo` va con `append_key_value_metadata`
(`mod.rs:482`) antes de `close()` (`mod.rs:520`). Los escritores corren en `spawn_blocking`.

Tiempo: `stream_seconds` (300 s) cubre construcción y envío; `query_seconds` no cambia. Vencido
en construcción: 504 query_timeout antes de cabeceras; en envío: cuerpo cortado y `export_failed`.

### Cancelación y limpieza

El handler lleva transacción, cursor y cupo `data_operations`: al agotarse el cursor lo cierra, hace
rollback y devuelve conexión y cupo, antes de `FgbWriter::write`/ `ArrowWriter::close` y del envío.
El cupo `export_operations` y el temporal los posee la tarea bloqueante y, tras cerrar el escritor,
el cuerpo. La tarea comprueba el canal en cada lote; `write` y `close` no se interrumpen.

| Caso | Qué se detiene | Cupos y temporal |
|---|---|---|
| Desconexión en construcción | Se descarta el handler: cursor cerrado, rollback, conexión y `data_operations` devueltos; el escritor para al siguiente lote | `export_operations` y temporal al acabar la tarea, ≤ 10 s con límites por defecto |
| Desconexión en envío | Se deja de leer el fichero | `export_operations` y fichero al soltar el cuerpo, inmediato |
| Plazo `stream_seconds` | Igual que desconexión en su fase; 504 si aún no hay cabeceras | Igual |
| Apagado (`shutdown_seconds`) | Drenado; luego aborta, cierra el pool en ≤ 5 s y `main` sale con `Runtime::shutdown_timeout(0)` sin esperar tareas bloqueantes (spec.md) | El núcleo libera los temporales desenlazados |
| Error del escritor o de la base | Rollback; tabla de errores o mapeo de base de api.md | Liberados al acabar la tarea |
| Caída (SIGKILL) | Todo | El núcleo libera los ficheros desenlazados; no hay purga al arrancar |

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
+  # <id> cumple ^[a-z0-9_-]+$ (openapi.yaml): sin comillas ni bytes fuera de ASCII
-  formats: {type: array, items: {type: string, enum: [geojson, mvt]}}
+  formats: {type: array, items: {type: string, enum: [geojson, mvt, geoparquet, flatgeobuf]}}
```

`application/vnd.apache.parquet` está registrado en IANA; FlatGeobuf no, así que usa
`application/octet-stream` y `.fgb`. El 413 a mitad de cuerpo de api.md (líneas 202-205) queda
para GeoJSON: los formatos nuevos dan 413 antes de cabeceras y aplican `ST_Multi`.

### Pruebas de interoperabilidad (para #235 y #236)

Archivos: `rust/tests/exports_geoparquet.rs` para `rust/src/exports/geoparquet.rs`,
`rust/tests/exports_flatgeobuf.rs` para `rust/src/exports/flatgeobuf.rs` y casos HTTP en
`rust/tests/api_export.rs`. Lectores independientes en contenedores fijados por digest, fuera
de los árboles Rust y Python: GDAL/OGR 3.12.0 (`ghcr.io/osgeo/gdal:ubuntu-full-3.12.0@sha256:f1377176e822d694434e6329a29eface9de367b9604949534fdafecc6962c0db`;
drivers Parquet y FlatGeobuf, GeoParquet 1.1 desde GDAL 3.9); solo `pyarrow==26.0.1` (sin
dependencias en PyPI) en `python:3.13.9-slim@sha256:326df678c20c78d465db501563f3492d17c42a4afe33a1f2bf5406a1d56b0e86`
para GeoParquet; `flatgeobuf@4.6.1` (npm, con `package-lock.json` versionado por #236 y
`npm ci --omit=optional`, que instala solo `flatbuffers@25.9.23`, `slice-source@0.4.1`,
`@bokuweb/zstd-wasm@0.0.27` y `@repeaterjs/repeater@3.1.0`) en
`node:22.21.1-slim@sha256:25b3eb23a00590b7499f2a2ce939322727fcce1b15fdd69754fcd09536a3ae2c`
para FlatGeobuf.

Oráculo: `ogr2ogr` reimporta cada fichero en un esquema temporal de la base de pruebas desechable y
SQL compara con la selección de origen: número de filas, conjunto de ids, igualdad por tipo (numeric
exacto como texto, extremos int8, NaN/±Infinity, nulos, relleno bpchar con `octet_length` y
`to_json(c)#>>'{}'`, nunca `=` entre bpchar y text), geometría con `ST_OrderingEquals` contra
`ST_GeomFromWKB(ST_AsBinary(e), 4326)`, `e` la expresión exportada (diferencia 2; `GC(POINT EMPTY)`
sale como GC vacía), y CRS informado. OGR guarda DateTime en ms: los µs se comparan exactos con
`pyarrow` (int64 contra µs desde 1970 de SQL) y con el texto ISO crudo del lector npm contra
`to_json(c)#>>'{}'`. Los lectores no GDAL comprueban además filas, ids, claves de metadatos
(`pyarrow`: solo `geo`) y cabecera. FlatGeobuf con features: el lector npm exige
`header.indexNodeSize == 16` y que la primera feature empiece en 12 + cabecera + tamaño de
`PackedRTree(features_count, 16)`, y su consulta `rect` y `ogrinfo -spat` devuelven las mismas filas
que el bbox en PostGIS; el de cero features tiene `indexNodeSize == 0` y abre en ambos lectores con
0 filas. GeoParquet: `pyarrow` compara bytes WKB con `ST_AsBinary(e)`. Esquema ancho (#236): 200
text vacíos, 50 timestamptz y un MultiPolygon de 1.000 partes; los bytes de features del fichero
(iguales a los del temporal de la librería) ≤ `sum(presupuesto)` de SQL. Fixture: todos los tipos de
propiedad e id, los siete tipos de geometría, promoción X+MultiX, geometría nula, vacía y con hojas
vacías (FlatGeobuf 400), filas GeometryCollection (anidadas, con Polygon, Multi* y miembros vacíos)
para GeoParquet, una publicación GeometryCollection para el 400 de FlatGeobuf, una sin typmod con
filas de otro tipo, Z, otro SRID y NaN/±Infinity (cada una 400 en ambos formatos), una
GeometryCollection con `CIRCULARSTRING` y otra con `TIN` (400), `POINT(1.75e7 0)` en SRID 54030 (500
antes de cabeceras en ambos), selección vacía, SRID 4326, 3857 y otro SRID nativo.

Recursos y cancelación: sobre `export_bytes` → 413; sobre `export_features` → 413 antes de escribir,
también con una fila NaN; desconexión en construcción → cupo libre y uso de `temp_dir` de vuelta a
la base (`df` de un tmpfs dedicado y sin descriptores abiertos en `/proc/<pid>/fd`) en ≤ 10 s;
ENOSPC con un tmpfs diminuto → 503 y limpieza; `export_operations + 1` concurrentes → 503; fila de
32 MiB + 1 → 413; `query_seconds = 1` con 1 M puntos en SRID 32630 (conteo previo ≈ 4 s; cada
`FETCH` de GeoJSON < 1 s) → 504 en ambos y 200 en GeoJSON; VmHWM del binario menos el de reposo, con
una fila de 32 MiB − 4 KiB y con esos puntos, ≤ 384 MiB (GeoParquet) y ≤ 537 MiB (FlatGeobuf).
`api_export.rs` corre el router en el proceso de prueba y `override_temp_dir` es de una sola vez:
los casos con `temp_dir` propio lanzan el binario (`CARGO_BIN_EXE_atlas`, como
`rust/tests/acceptance.rs`) con su configuración; los tmpfs (64 MiB y 1 MiB, modo 0700) son
volúmenes `type: tmpfs` del servicio `rust` en `compose.yaml`, añadidos por #236. Evidencia: PostGIS
real desechable, nunca mocks; comandos, versiones de lectores y salidas en el PR.

Evidencia de este ADR (97 filas del predicado, oráculo 16/16, corrupción GC y costo del conteo
previo): release [`evidence-234-adr0011`](https://github.com/DatzinDev/Atlas/releases/tag/evidence-234-adr0011).

## Alternativas

- `geoparquet`/`geoarrow` (geoarrow-rs): anteriores a 1.0 y más árbol; basta WKB y un JSON.
- GDAL (bindings) o DuckDB: runtime C/C++ y build nativo (ADR 0008); DuckDB duplica PostGIS.
- Codificar Parquet o FlatBuffers a mano: reimplementa formatos binarios (ADR 0008).
- Streaming sin temporal: FlatGeobuf necesita el índice antes de las features y Parquet el pie
  al final; un error tardío dejaría un 200 parcial (R15).
- CRS nativo: rompe EPSG:4326 (R09) y obliga a PROJJSON por SRID.
- Omitir en FlatGeobuf las filas con geometría nula o vacía en vez del 400: el fichero tendría
  menos filas que la selección sin aviso, un éxito parcial oculto (R15).

## Consecuencias

Los costes son las diferencias 1–7 y las cotas de disco, memoria y tiempo de arriba; sin `temp_dir`
válido Atlas no arranca tras #235. Hasta aprobar este ADR, #235 y #236 no añaden dependencias.
