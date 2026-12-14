# ADR 0013 — Snapshots PMTiles por dataset

Estado: propuesto.
Fecha: 2026-12-14. Seguimiento: [#237](https://github.com/DatzinDev/Atlas/issues/237)
(implementación [#238](https://github.com/DatzinDev/Atlas/issues/238)).

## Contexto

Los tiles MVT (R10, ADR 0006) se generan bajo demanda: cada petición es una consulta a PostGIS.
Un consumidor que sirve un mapa estático (CDN, almacenamiento de objetos) necesita la pirámide en
un solo archivo legible por HTTP Range. PMTiles v3 es ese formato. El plan (Rust 5) pide un comando
de operador, no infraestructura de trabajos, y #237 fija el requisito de consumidor: comando por
dataset con zooms, extensión y salida; resumen JSON en stdout y código de salida distinto de cero
ante cualquier fallo; escritura atómica; la subida queda fuera del comando; decisión explícita
sobre datasets privados. Este ADR especifica (SDD) ese comando antes de #238.

## Decisión

### Comando

```text
atlas pmtiles --dataset ID --minzoom Z --maxzoom Z --out RUTA
              [--bbox MINLON,MINLAT,MAXLON,MAXLAT] [--config FILE]
```

- Mismo parser que `serve` y `migrate`: pares `--opción valor`, cada opción una vez; opción
  desconocida, repetida o sin valor es error de uso. Lee la configuración de `serve`
  (`database_url`, `[limits]`); no necesita `auth`, no abre puerto ni emite JWT.
- `0 ≤ minzoom ≤ maxzoom ≤ limits.tile_zoom`. `--bbox`: cuatro números finitos, longitudes en
  [−180, 180], latitudes en [−85.0511287798, 85.0511287798], mínimo < máximo (sin cruzar el
  antimeridiano). `--out`: su directorio padre existe y `--out` no es un directorio.
- No hay ruta HTTP nueva, ni cambio en `openapi.yaml`, ni cola, ni regeneración por filtro: el
  servidor no sabe que existen los archivos. La cola, si la hay, es del consumidor.

### Acceso: solo publicaciones públicas descargables

El comando genera solo si la publicación cumple `enabled`, `access.public` y
`access.public_download`. Si no existe o está deshabilitada, `dataset_not_found`; si existe pero
no es pública o no admite descarga anónima, `permission_denied`. Ningún flag lo salta, y
`atlas-admin` no aplica: no hay principal (R13).

- Un archivo es la pirámide completa fuera del motor de políticas: una vez subido, Atlas no puede
  verificar tokens ni revocarlo. Hasta `maxzoom` equivale a una descarga masiva, por eso exige
  `public_download` además de `public`.
- **Revocación.** Atlas no registra ni sirve los archivos. Si la publicación pasa a privada, se
  deshabilita o cambia su filtro fijo, los archivos ya generados siguen donde el consumidor los
  puso, y borrarlos es responsabilidad suya. Para detectarlo, el resumen trae `revision`: todo
  `PATCH` la incrementa (`catalog.rs`), así que basta comparar con `GET /api/v1/datasets/{id}`
  sin token; un 404 es señal de retirar. Borrar y volver a crear con el mismo id reinicia
  `revision` en 1: `revision` identifica la configuración, no el contenido (ver Frescura).

### Selección y tiles

Cada tile se genera con `postgis::mvt::tile` exactamente como `GET .../tiles/{z}/{x}/{y}.mvt` sin
`filter` ni `properties`: filtro fijo de la publicación (R07), todos los atributos publicados,
capa con el id del dataset, `tile_extent`, `tile_buffer`, `tile_candidates` y `tile_bytes`. Para
los mismos datos, el tile del archivo, descomprimido, es byte a byte el del servidor (oráculo).

**Orden de las features.** Hoy `ST_AsMVT` agrega las filas en el orden en que llegan del plan, que
cambia entre un plan con índice GiST y uno secuencial (en el prototipo, probablemente el plan
genérico que PostgreSQL adopta tras cinco ejecuciones en la misma conexión). Mismas features,
otros bytes: 2 de
1500 tiles de polígonos y 6 de 1500 de puntos difirieron del servidor. Para que el oráculo y el
`sha256` sean estables, `mvt.rs` agrega con `ST_AsMVT(... ORDER BY <clave>)` en **ambos** caminos,
servidor y snapshot: la clave es `id_column`, que `candidates` lleva como columna interna aunque
no sea entera. Costo medido: +1 a +3 % de tiempo por tile (15,3 s frente a 15,4–15,9 s en 11 973
tiles de puntos); el archivo salió 2–4 % menor.

- Un tile vacío (`''::bytea`) no se guarda: la especificación PMTiles no admite entradas vacías y
  el lector devuelve "sin tile", que el cliente pinta igual que el 200 vacío.
- Un tile que en el servidor sería 413 hace fallar todo el comando con `query_too_large` e indica
  `z/x/y` en el detalle. No se omite (R15: nunca éxito parcial oculto); el operador sube
  `--minzoom` o acota `--bbox`.

### Consistencia y frescura

La extensión y todos los tiles salen de **una sola** transacción `REPEATABLE READ READ ONLY`
(`begin_data`), con `statement_timeout = query_seconds` por sentencia: el archivo refleja una
única foto de los datos aunque la fuente cambie durante la generación.

- `revision` es la del catálogo leída al empezar; un `PATCH` concurrente no afecta al archivo.
- `revision` no versiona los datos: cambiar filas de la fuente no la mueve. La frescura de los
  datos es `data_as_of` = `transaction_timestamp()` de esa transacción, en el resumen.
- La identidad del contenido es `sha256` del archivo (ver Archivo). Mismo `sha256`, mismo archivo.
- La transacción larga retiene el horizonte de `VACUUM` hasta `snapshot_seconds` (Consecuencias).

### Extensión y conteo previo

Sin `--bbox`, la extensión es `ST_Extent` **exacto** de la selección (no `ST_EstimatedExtent`,
que se queda viejo, #440), en la misma transacción, con la envolvente densificada y transformada
como en `mvt.rs` y recortada a la latitud de Mercator. Con `--bbox`, se usa tal cual y no se
consulta la extensión. Selección vacía sin `--bbox`: archivo válido con 0 tiles y `bounds` del
mundo.

Si `ST_Extent` vence `query_seconds` en una fuente grande, es `query_timeout`: el operador pasa
`--bbox`. Por cada zoom se calculan en Rust los tiles XYZ cuya celda corta la extensión, con `x` e
`y` recortados a [0, 2^z − 1] (una longitud de 180 cae en la última columna); si la suma supera
`snapshot_tiles`, `query_too_large` antes del primer tile. Los tiles se piden en orden de
`TileId` (zoom y Hilbert) para que el archivo quede `clustered`.

### Archivo

Escritor `pmtiles::PmTilesWriter` (`TileType::Mvt`): tiles gzip y directorios gzip (valores por
defecto), deduplicación por contenido, `bounds` en EPSG:4326 y `center` en el centro de la
extensión. `min_zoom`/`max_zoom` de la cabecera son los del primer y último tile **guardado**, no
los pedidos: a zoom bajo un polígono pequeño no llega a un píxel y el tile sale vacío, y
`pmtiles verify` exige que la cabecera coincida con los tiles (medido: celdas de 1,4 km dan z0 y
z1 vacíos). El resumen conserva los zooms pedidos. Metadata JSON, sin fechas ni datos de la
instancia:

```json
{"name": "<title>", "vector_layers": [{"id": "<id>", "fields": {"<attr>": "String"},
  "minzoom": 0, "maxzoom": 14}], "atlas": {"dataset": "<id>", "revision": 3, "format": 1}}
```

`fields` usa el mismo tipo que TileJSON. No incluye `schema`, `table`, políticas, SQL, host ni
usuario (R03). Construcción determinista: mismos datos, `revision`, argumentos y versión de Atlas
dan los mismos bytes (orden fijo, gzip con `mtime` 0); la prueba de determinismo lo comprueba.
`sha256` se calcula al terminar, releyendo el temporal en bloques de 64 KiB antes de renombrarlo.

`pmtiles` 0.28.1 deja `leaf_offset = 0` cuando el directorio raíz basta (archivos pequeños, sin
hojas). La especificación solo define que `leaf_length = 0` significa "sin hojas", y los lectores
(go-pmtiles, GDAL) lo abren, pero `pmtiles verify` lo rechaza. Reportado en stadiamaps/pmtiles-rs#202; #238 fija
la versión que lo corrija o, si no la hay, acepta en el oráculo solo ese mensaje cuando
`leaf_length = 0`.
Nombre recomendado para publicar sin colisiones: `<id>-<sha256[0..16]>.pmtiles` (no se impone).

### Escritura atómica y límites

1. Temporal `<dir de --out>/.<nombre>.<pid>.tmp`, creado con `create_new`: mismo sistema de
   archivos, así que el `rename` final es atómico.
2. Escritor contador: superar `snapshot_bytes` es `query_too_large` en cuanto ocurre.
3. Éxito: `finalize` → `fsync` del archivo → `sha256` → `rename` sobre `--out` (reemplaza un
   archivo previo de forma atómica) → `fsync` del directorio → resumen en stdout.
4. Cualquier error, `snapshot_seconds` vencido, `SIGINT` o `SIGTERM`: se descarta el escritor, se
   borra el temporal, `ROLLBACK`, y `--out` queda intacto (o sin crear). Un `SIGKILL` puede dejar
   el `.tmp`, nunca `--out` a medias; la siguiente ejecución no lo reutiliza.

Límites nuevos en `[limits]`, mayores que 0:

| Límite | Defecto | Controla |
|---|---|---|
| `snapshot_tiles` | 1000000 | tiles XYZ del conteo previo |
| `snapshot_bytes` | 2147483648 | bytes del archivo (2 GiB) |
| `snapshot_seconds` | 3600 | tiempo total del comando |

Memoria: por tile guardado, una `DirEntry` (24 B) y una entrada del mapa de deduplicación (128
bits de hash y 16 B de ubicación); con el crecimiento de `Vec` y `HashMap`, ≤ 128 B ×
`snapshot_tiles` (122 MiB por defecto), más la lista de un zoom (8 B por tile) y 2 × `tile_bytes`
(tile y su gzip). Medido: 25 MiB de RSS máximo del proceso entero con 178 371 tiles. El comando
usa una conexión y tiles secuenciales; no pasa por la admisión del
servidor (otro proceso), así que su carga sobre PostGIS es responsabilidad del operador.

### Salida

Éxito: código 0 y una sola línea JSON en stdout.

```json
{"dataset": "<id>", "revision": 3, "data_as_of": "2026-12-14T18:00:00.123Z",
 "minzoom": 0, "maxzoom": 14, "bounds": [-99.36, 19.05, -98.94, 19.59],
 "tiles": 48213, "tile_contents": 41022, "bytes": 18839552,
 "sha256": "<64 hex>", "path": "/ruta/absoluta/al/archivo.pmtiles"}
```

`tiles` son los tiles no vacíos direccionados; `tile_contents`, los distintos tras deduplicar.
Fallo: stdout vacío y una línea JSON en stderr, `{"error": "<código>", "detail": "<texto>"}`, con
los códigos de la API. Los logs no llevan `database_url` ni secretos (R16).

| Código de salida | `error` |
|---|---|
| 2 | uso o configuración inválidos, `invalid_request` |
| 3 | `dataset_not_found`, `permission_denied`, `schema_changed` |
| 4 | `query_too_large` (tile 413, `snapshot_tiles`, `snapshot_bytes`) |
| 5 | `query_timeout` (`query_seconds` o `snapshot_seconds`) |
| 1 | `database_unavailable`, `internal_error`, E/S, señal |

### Crates

```toml
pmtiles = { version = "=0.28.1", default-features = false, features = ["write"] }
sha2 = "0.10"
```

`sha2` 0.10 ya está en `rust/Cargo.lock`. `pmtiles` añade 6 crates, todos Rust puro, sin C:

| Crate | Versión | Licencia |
|---|---|---|
| `pmtiles` | 0.28.1 | MIT OR Apache-2.0 (stadiamaps/pmtiles-rs) |
| `fast_hilbert` | 2.1.0 | MIT |
| `flate2` | 1.1.11 | MIT OR Apache-2.0 |
| `zlib-rs` | 0.6.9 | Zlib |
| `integer-encoding` | 4.1.0 | MIT |
| `twox-hash` | 2.1.5 | MIT |

Reproducir en el contenedor `rust`: `cargo add pmtiles@=0.28.1 --no-default-features -F write`,
`cargo add sha2@0.10` y comparar los `name =` de `Cargo.lock` antes y después. `Zlib` es una
licencia nueva en el árbol, permisiva y compatible con MIT.

### Pruebas (para #238)

PostGIS real desechable, nunca mocks; `rust/tests/pmtiles.rs` lanza el binario
(`CARGO_BIN_EXE_atlas`):

1. **Oráculo de tiles**: cada tile del archivo, leído con `pmtiles::PmTilesReader` y
   descomprimido, es igual al del servidor para el mismo z/x/y; los tiles vacíos del servidor no
   están en el archivo; `n_addressed_tiles` y `n_tile_contents` coinciden con el resumen.
2. **Determinismo**: dos ejecuciones dan el mismo `sha256`, también tras más de cinco tiles en la
   misma conexión (plan genérico); cambiar una fila lo cambia.
3. **Foto única**: una fila insertada por otra conexión después del primer tile no aparece.
4. **Acceso**: privado, deshabilitado, sin `public_download` e inexistente → código 3, sin
   `--out` ni temporal.
5. **Límites**: tile sobre `tile_candidates`, `snapshot_tiles` y `snapshot_bytes` → código 4;
   un `--out` previo queda byte a byte igual y no queda `.tmp`.
6. **Señal**: `SIGTERM` a mitad → código distinto de 0, sin temporal, `--out` intacto.
7. **Bordes**: selección vacía (0 tiles, archivo legible), `--bbox` fuera de rango, zooms
   invertidos y `maxzoom > tile_zoom` → código 2.
8. **Salida**: stdout es una línea JSON con los campos del contrato y stderr no contiene
   `database_url`.

Lectores independientes en la evidencia del PR (no en CI): `pmtiles verify` y `pmtiles show`
(go-pmtiles), `ogrinfo` con el driver PMTiles de GDAL, y `pmtiles show` contra el archivo servido
por un servidor estático con soporte de Range, para probar el acceso por HTTP Range.

### Evidencia del prototipo

Prototipo desechable (no se integra) sobre `develop` con `pmtiles` 0.28.1 y PostGIS 3.4.3 en
`postgis-rust`; datos sintéticos: 200 000 puntos en EPSG:4326 y 19 600 polígonos de 1,4 km en
EPSG:32613. Lectores: go-pmtiles 1.31.2, GDAL 3.14.0dev y nginx 1.30.8 para Range.

| Prueba | Resultado |
|---|---|
| Oráculo, polígonos z0–14, todos los tiles | 11 590: 11 459 iguales al servidor, 131 vacíos en ambos, 0 distintos |
| Oráculo, puntos z8–14, muestra | 3000: 2999 iguales, 1 vacío en ambos, 0 distintos |
| Sin `ORDER BY` | 2/1500 (polígonos) y 6/1500 (puntos) distintos; mismas features en otro orden (GDAL) |
| Determinismo | mismo `sha256` en dos ejecuciones de polígonos y en dos de puntos |
| Foto única | fila insertada 3 s después de empezar: ausente del archivo, presente en el servidor |
| Acceso | privado, sin `public_download`, deshabilitado e inexistente → 3, sin archivo |
| Límites | tile 0/0/0 de 200 000 puntos, `snapshot_tiles` y `snapshot_bytes` → 4; `--out` previo intacto |
| Bordes | selección vacía → 0 tiles, archivo legible; bbox y zooms inválidos → 2 |
| GDAL | `ogrinfo` abre la capa en EPSG:3857 con 52 731 features a z14 |
| HTTP Range | 315 tiles por Range (nginx, 206) idénticos a la lectura local |
| Escala | 178 371 tiles z0–16 en 46 s, 21 MB, 25 MiB de RSS |

Falta en el prototipo la señal (`SIGTERM`): queda para #238.

## Alternativas

- **Generar privados hacia una ruta "no pública"**: Atlas no puede verificar que una ruta no sea
  pública ni seguir el archivo después; movería la política al consumidor sin poder auditarla.
- **Ruta HTTP que genere o sirva el archivo**: añade estado, cola y almacenamiento al servidor;
  #237 lo deja fuera.
- **`martin-cp`, `tippecanoe` o `planetiler`**: binarios externos con su propio SQL o su propia
  generalización; los tiles dejarían de ser los de R10 y saltarían filtro fijo y límites.
- **Omitir tiles 413**: archivo incompleto sin aviso (R15).
- **Transacción por zoom o por tile**: más corta, pero mezcla fotos de datos dentro del archivo.
- **Paralelismo con `pg_export_snapshot`**: posible después sin cambiar el contrato; el primer
  corte es secuencial para acotar memoria y carga.

## Consecuencias

- Atlas gana un subcomando y tres límites; el servidor y la API no cambian.
- Solo hay snapshots de publicaciones públicas descargables; la retirada de archivos ya subidos
  es del consumidor, con `revision` y el 404 del detalle como señales.
- La transacción larga retiene el horizonte de `VACUUM` de la base hasta `snapshot_seconds`;
  conviene correr el comando fuera de picos y con `--maxzoom` acotado.
- `mvt.rs` ordena las features por la clave en el servidor también: mismo contenido, bytes
  estables, +1 a +3 % de tiempo por tile.
- Un tile 413 a zoom bajo obliga a subir `--minzoom`: es la misma frontera que ve un cliente HTTP.
