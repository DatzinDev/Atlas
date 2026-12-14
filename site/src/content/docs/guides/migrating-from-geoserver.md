---
title: Migrating from GeoServer
description: How GeoServer concepts map to Amatl, and what Amatl does not do.
---

Amatl replaces the vector-data side of a typical GeoServer setup with a REST API and vector tiles. Rendering moves to the client, usually MapLibre or OpenLayers.

| GeoServer | Amatl |
|---|---|
| Workspace + PostGIS store | `allowed_schemas` in the configuration |
| Layer | Dataset publication |
| WFS GetFeature (GeoJSON) | `GET /datasets/{id}/items` and `POST /datasets/{id}/query` |
| CQL_FILTER | JSON filter (`eq`, `in`, `like`, `and`, `intersects`…) |
| WMS GetMap, WMTS, GeoWebCache | MVT tiles + TileJSON, rendered by the client |
| SLD styles | MapLibre style JSON in your application |
| GetFeatureInfo | Click on a tile feature, then fetch it from `/items` |
| WFS output "shape-zip"/GeoJSON download | `GET /datasets/{id}/export` (GeoJSON) |
| Layer security, users and roles | Roles in JWTs from your identity provider |
| SQL views | PostgreSQL views, published like tables |

## What Amatl does not do

- WMS image rendering, server-side printing and legends.
- Rasters (GeoTIFF, COG).
- WFS-T or any feature editing.
- OGC services. QGIS and ArcGIS can read the GeoJSON and vector tiles, but not as WFS. OGC API Features is under discussion.
- An admin UI. Publications are managed through the API.

## Migration path

1. List the GeoServer layers your applications actually use, and the PostGIS tables behind them.
2. Publish each one with the same properties and access rules.
3. Convert SLD styles to MapLibre styles. [GeoStyler](https://geostyler.org/) converts most simple styles.
4. Move each client from WMS/WFS URLs to TileJSON and items URLs, one application at a time, while GeoServer keeps running.
5. Compare responses for a sample of requests before switching off each GeoServer layer.
