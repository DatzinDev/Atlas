# Campaña #231: Python, Rust y GeoServer sobre OSM México

Medida del 2026-12-03 23:58 al 2026-12-04 06:12 (CST). Protocolo: [benchmarks.md](../../benchmarks.md)
(PERF01–PERF06); instrumento: [COMPARE.md](../../../../benchmarks/COMPARE.md).

## Corpus real (PERF03)

- Fuente: Geofabrik, `north-america/mexico/mexico-261202.osm.pbf` (estado 2026-12-03T23:00:51Z),
  650.012.300 bytes, SHA-256 `ac993b8b3e8774982c17c03187c514d1ca845d9b254c94f5aabacaaba6d8a056`.
  Este hash es el `dataset` de los planes.
- Licencia: ODbL 1.0, © OpenStreetMap contributors. El corpus derivado se redistribuye bajo ODbL
  como asset de la release de evidencia (el `.pbf` y las respuestas esperadas), nunca bajo la licencia MIT del repositorio.
- Carga: GDAL 3.12.0 (`ghcr.io/osgeo/gdal:alpine-normal-3.12.0`, capas `points`, `lines` y
  `multipolygons` a `osm_raw`, EPSG:4326) y después [load.sql](../../../../benchmarks/osm/load.sql), que
  reproyecta con `ST_Transform` a 3857 y crea PK, GiST y ANALYZE.
- Tablas `osm.points` (2.258.278 filas), `osm.lines` (4.959.904) y `osm.polygons` (4.756.932):
  `id` denso, `name`, `kind` y `geom`. GeoServer omite en MVT los ids mayores que 2^31, así que el
  id de OSM no permite verificar sus teselas; queda en `osm.<capa>_source`, sin publicar.
- Base de datos: PostgreSQL 16.4 / PostGIS 3.4.3,
  `postgis/postgis@sha256:44126d872ac91993766c341e369c539e8196614321765d36a6f1bab0419a5fa5`
  (servicio `postgis` de compose, base `atlas_bench_osm`).

## Motores (PERF01, PERF02)

| Motor | Revisión | Ejecución |
|---|---|---|
| Rust | `a8f3f26` (develop), `cargo build --release --locked` | `atlas serve`, [atlas.toml](atlas.toml), `TOKIO_WORKER_THREADS=2` |
| Python | `a8f3f26`; `src/atlas` igual que en `e9ee488` (cierre de #210) | Python 3.11.14, uvicorn 1 worker, [python_app.py](../../../../benchmarks/python_app.py) |
| GeoServer | imagen `sha256:26eb9e6c…f85d` (3.0.2 + vector-tiles) | [geoserver.json](geoserver.json) |

Python no tiene lockfile. La resolución exacta (`uv pip freeze`) es
[python-freeze.txt](python-freeze.txt), copia byte a byte del pin `~/.cache/atlas-bench/python-freeze.txt`. uvicorn solo se usa en el venv del
benchmark; no es una dependencia de Atlas. Cada motor corre solo, con 2 CPU / 1 GiB y sin swap
(scope de systemd o contenedor). PostGIS va con 2 CPU / 2 GiB, y el pool máximo es 10 en los tres.
Todos los límites quedan en sus valores por defecto.

## Casos (PERF04)

Hay tres capas. En cada una se mide la página GeoJSON (1.000 elementos ordenados por id), la
consulta y la tesela z14 `14/3680/7290` (Zócalo). La consulta interseca un polígono del Centro
Histórico y filtra `kind` (`crossing`, `residential` y `building`); devuelve las propiedades
`name` y `kind`. Además se miden el catálogo, el TileJSON de polígonos y la exportación de los
puntos del Centro (4.183 elementos).

Las respuestas esperadas salen de PostGIS con [oracle.py](../../../../benchmarks/oracle.py), nunca de un
motor, y las genera [prepare.py](prepare.py). Catálogo y TileJSON son metadatos sin oráculo: son
snapshots del motor (`*.snapshot.json`), revisados contra la configuración publicada.

### Diferencias declaradas

- **Conteo:** Python WFS siempre hace COUNT (`numberMatched`). Rust y GeoServer
  (`skipNumberMatched`) no lo hacen. En la página sin filtro es un COUNT sobre la capa completa:
  4.756.932 filas en la de polígonos, que es el 40% de la mezcla del soak.
- **Workers:** Python corre con uvicorn de 1 worker, un solo proceso que usa ~1 de sus 2 CPU. En el
  soak gasta 1.537 s de CPU en 1.800 s, unos 0,85 núcleos. Rust usa 2 hilos de Tokio y GeoServer
  los hilos de la JVM.
- **Orden y caché:** los motores corrieron en serie, Rust, Python y GeoServer, cada uno con su
  matriz y después su soak. PostGIS no se reinició entre motores (mismo contenedor en las 282
  corridas), así que su caché se comparte y puede favorecer a los motores posteriores.
- **bbox:** en Python, `bbox` compara solo la envolvente (`&&`), y en Rust y GeoServer es una
  intersección exacta. Por eso la consulta usa un `intersects` común. Python exige `"srid":4326`
  en ese nodo y Rust lo rechaza (ADR 0005); el adaptador lo añade solo en la URL de Python.
- **Comparación por contenido:** Python serializa los flotantes por su cuenta, así que se compara
  por contenido (`gs-json`), igual que GeoServer. Rust se compara byte a byte en la ortografía
  numérica.
- **Orden de la exportación:** ninguna exportación de Atlas promete orden; se compara como
  conjunto (`set-json`).
- **No medidos:** TileJSON en Python y en GeoServer, catálogo en GeoServer, y las teselas de líneas
  y polígonos en GeoServer. En el borde, GeoServer omite 1 línea y agrega 2 polígonos que
  `ST_AsMVT` con buffer 64 no incluye, así que su tesela no coincide con el oráculo. Podrían medirse
  informando esa diferencia de cobertura; esta campaña las excluye.
- **Rechazos de Rust:** Rust rechaza con 503 `capacity_exceeded` lo que excede
  `export_operations=2` y `data_operations=8`. Esos rechazos se informan aparte de las latencias
  válidas, y una corrida con rechazos figura como `failed` en la matriz.

## Resultados

Host: AMD Ryzen 5 7640HS (6 núcleos / 12 hilos), 14 GiB, Linux 7.0.0. El generador (Python
3.14.4) corre en el mismo host, fuera de las cuotas. Terminaron (`finished`) las 279 corridas de
matriz y los 3 soaks. **No hubo ninguna respuesta inválida ni error** en ningún motor: todo
cuerpo coincidió con su oráculo. Las 32 corridas `failed` son de Rust y se deben solo a rechazos
503 `capacity_exceeded`.

### Matriz

Cada celda es la mediana de las 3 repeticiones: p50 / p95 en ms · solicitudes válidas por segundo.
Entre paréntesis va la proporción de rechazos 503. El p99 queda en los crudos: algunos grupos lentos
a c1 no llegan a 1.000 muestras válidas.

| Caso | c | Rust | Python | GeoServer |
|---|---|---|---|---|
| catalog | 1 | 3 / 6 · 239 | 4 / 5 · 219 | N/A |
| catalog | 4 | 4 / 6 · 661 | 5 / 8 · 540 | N/A |
| catalog | 16 | 10 / 52 · 738 | 11 / 55 · 673 | N/A |
| tilejson | 1 | 4 / 5 · 231 | N/A | N/A |
| tilejson | 4 | 4 / 6 · 630 | N/A | N/A |
| tilejson | 16 | 9 / 53 · 747 | N/A | N/A |
| page-points | 1 | 7 / 9 · 93 | 78 / 101 · 11 | 12 / 15 · 53 |
| page-points | 4 | 14 / 25 · 206 | 290 / 392 · 14 | 29 / 45 · 100 |
| page-points | 16 | 32 / 58 · 259 (0,1% 503) | 1105 / 1464 · 14 | 69 / 142 · 116 |
| page-lines | 1 | 18 / 22 · 22 | 238 / 270 · 3 | 30 / 36 · 11 |
| page-lines | 4 | 89 / 134 · 28 | 796 / 1100 · 5 | 149 / 205 · 15 |
| page-lines | 16 | 282 / 469 · 24 (0,1% 503) | 3591 / 4288 · 4 | 481 / 733 · 15 |
| page-polygons | 1 | 36 / 47 · 9 | 414 / 497 · 2 | 57 / 65 · 5 |
| page-polygons | 4 | 200 / 284 · 12 | 968 / 1558 · 3 | 309 / 412 · 7 |
| page-polygons | 16 | 713 / 1181 · 10 (1,3% 503) | 3922 / 5590 · 4 | 1372 / 1888 · 6 |
| query-points | 1 | 7 / 9 · 119 | 15 / 17 · 61 | 11 / 14 · 75 |
| query-points | 4 | 10 / 20 · 311 | 40 / 53 · 92 | 15 / 26 · 200 |
| query-points | 16 | 31 / 66 · 302 (0,5% 503) | 156 / 215 · 95 | 43 / 76 · 218 |
| query-lines | 1 | 10 / 13 · 69 | 36 / 43 · 22 | 13 / 18 · 49 |
| query-lines | 4 | 18 / 36 · 146 | 97 / 150 · 34 | 30 / 46 · 94 |
| query-lines | 16 | 44 / 85 · 183 (0,4% 503) | 341 / 455 · 43 | 71 / 135 · 103 |
| query-polygons | 1 | 21 / 27 · 27 | 76 / 105 · 10 | 40 / 46 · 15 |
| query-polygons | 4 | 54 / 88 · 48 | 220 / 317 · 16 | 81 / 131 · 27 |
| query-polygons | 16 | 126 / 233 · 57 (1,6% 503) | 831 / 1013 · 18 | 201 / 361 · 32 |
| tile-points | 1 | 9 / 14 · 38 | 10 / 12 · 33 | 17 / 22 · 21 |
| tile-points | 4 | 42 / 69 · 48 | 43 / 71 · 45 | 55 / 93 · 34 |
| tile-points | 16 | 94 / 207 · 50 (0,2% 503) | 108 / 270 · 46 | 112 / 281 · 41 |
| tile-lines | 1 | 11 / 14 · 30 | 12 / 16 · 25 | N/A |
| tile-lines | 4 | 47 / 79 · 41 | 57 / 96 · 31 | N/A |
| tile-lines | 16 | 109 / 262 · 43 (0,6% 503) | 125 / 311 · 35 | N/A |
| tile-polygons | 1 | 50 / 70 · 9 | 53 / 65 · 8 | N/A |
| tile-polygons | 4 | 141 / 209 · 14 | 149 / 227 · 13 | N/A |
| tile-polygons | 16 | 366 / 699 · 13 (8,1% 503) | 380 / 698 · 12 | N/A |
| export-points | 1 | 45 / 61 · 13 | 103 / 120 · 8 | 47 / 60 · 13 |
| export-points | 4 | 99 / 136 · 24 (44,0% 503) | 345 / 533 · 9 | 106 / 169 · 22 |
| export-points | 16 | 187 / 294 · 26 (34,4% 503) | 1254 / 1630 · 12 | 346 / 539 · 22 |

### Soak (30 min a c16, mezcla 40/40/20)

| Motor | Válidas | 503 | p50 / p95 / p99 ms | Válidas/s | CPU servidor | CPU PostGIS | Pico de memoria del servidor |
|---|---|---|---|---|---|---|---|
| Rust | 34.133 | 99 | 318 / 741 / 997 | 19,0 | 99 s | 636 s | 56 MiB |
| Python | 13.733 | 0 | 1.521 / 4.084 / 5.221 | 7,6 | 1.537 s | 2.277 s | 237 MiB |
| GeoServer | 21.563 | 0 | 505 / 1.458 / 1.775 | 12,0 | 551 s | 237 s | 1.024 MiB (tope de la cuota) |

La página de polígonos de Python incluye el COUNT sobre 4.756.932 filas, así que su latencia y su
CPU no se comparan directamente con las de Rust y GeoServer. CPU total (servidor + PostGIS) por
solicitud válida: Rust 21,5 ms, GeoServer 36,5 ms y Python 278 ms. De esa CPU, PostGIS pone
18,6 ms en Rust, 11,0 en GeoServer y 166 en Python.

Por caso (p50 / p95 ms): la página de polígonos queda en 451 / 850 en Rust, 2.917 / 4.729 en Python
y 1.047 / 1.655 en GeoServer. La tesela de puntos queda en 206 / 502, 663 / 1.558 y 269 / 621.
La consulta de polígonos queda en 311 / 661, 1.397 / 2.817 y 422 / 834.

### Lectura

- **Rust admite carga en lugar de encolarla.** Con `data_operations=8` y 16 clientes, rechaza entre
  el 0,1% y el 8% de las solicitudes. Con `export_operations=2` rechaza el 34–44% de las
  exportaciones a c4 y c16. Sus latencias a c16 son de solicitudes admitidas, no de la misma carga
  que sostienen Python y GeoServer, que encolan sin rechazar. Por eso se informan aparte y ese
  rechazo no cuenta como falla de integridad.
- **Páginas y consultas:** Rust tiene la menor latencia en todas las capas y concurrencias. GeoServer
  queda segundo y Python, con COUNT en cada solicitud WFS, tercero. Por PERF03, esto no se presenta
  como ventaja del lenguaje: la semántica de conteo difiere.
- **Teselas MVT:** Rust y Python quedan cerca (p50 a menos de un 20%) porque el costo es de `ST_AsMVT` en
  PostGIS. GeoServer es más lento en la tesela de puntos, la única equivalente.
- **Recursos:** la CPU del servidor sola engaña, porque Rust serializa con `ST_AsGeoJSON` en
  PostGIS y GeoServer codifica la geometría en Java. Contando servidor y PostGIS, en el soak Rust
  gasta 21,5 ms de CPU por solicitud válida, GeoServer 36,5 ms y Python 278 ms (con COUNT). Rust
  tiene la memoria más baja; GeoServer agota su cuota de 1 GiB sin errores.
- **Sin medir:** la memoria de PostGIS. El pico del cgroup (3,9 GB) es el acumulado desde el arranque
  del contenedor, incluida la carga del corpus, y no se reinicia entre motores. El límite de 2 GiB
  estuvo aplicado durante toda la campaña.
- **Ruido:** el host es una laptop con escalado de frecuencia y el generador comparte CPU. Cada motor
  corrió solo y las tres repeticiones son coherentes entre sí.

## Carga (PERF05) y ejecución

Los planes son `matrix-*.json` (c1/c4/c16, 3 repeticiones de 60 s, 10 warmups) y `soak-*.json`
(30 min a c16, semilla 231). La mezcla del soak es 40% página de polígonos, 40% tesela de puntos
(la única que los tres motores cubren igual) y 20% consulta de polígonos. Duró 6 h 14 min.

```bash
docker compose up -d postgis && docker compose --profile bench up --no-start geoserver
docs/rust/evidence/2026-12-osm/run.sh            # o: run.sh rust | python | geoserver
```

`run.sh` reanuda las corridas terminadas y sigue aunque una corrida falle. Al final sale con 1 si
alguna falló. `raw/` y `expected/` no van a Git. Están publicados, junto con el `.pbf` del corpus y
`SHA256SUMS`, en la release
[evidence-231-osm-2026-12](https://github.com/DatzinDev/Atlas/releases/tag/evidence-231-osm-2026-12):

```text
62d885f1c496f81b725f6b02e7212033760234dff6f20ec267643b0547466390  osm-2026-12-expected.tar.gz
fd448916cde7e2fccc7fa8502815c367ca07690db3c0f83f718717464a62b529  osm-2026-12-raw.tar.gz
ac993b8b3e8774982c17c03187c514d1ca845d9b254c94f5aabacaaba6d8a056  mexico-261202.osm.pbf
```

En Git quedan los planes, este informe y `benchmarks.md`. Los planes son exactamente los que se ejecutaron
(su SHA-256 está en los crudos), así que conservan las rutas absolutas del host.
