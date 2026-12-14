---
title: Show a dataset in MapLibre
description: Load Amatl vector tiles and GeoJSON in MapLibre GL JS.
---

Amatl serves a TileJSON document per dataset. MapLibre reads it directly. The tile layer inside each tile is named after the dataset id.

```html
<!doctype html>
<link rel="stylesheet" href="https://unpkg.com/maplibre-gl/dist/maplibre-gl.css">
<script src="https://unpkg.com/maplibre-gl/dist/maplibre-gl.js"></script>
<div id="map" style="height:100vh"></div>
<script>
  const api = 'https://amatl.example.com/api/v1/datasets/municipios';
  const map = new maplibregl.Map({
    container: 'map',
    style: { version: 8, sources: {}, layers: [] },
    center: [-102, 23.5], zoom: 4,
  });
  map.on('load', () => {
    map.addSource('municipios', { type: 'vector', url: `${api}/tilejson.json` });
    map.addLayer({
      id: 'municipios', type: 'fill', source: 'municipios',
      'source-layer': 'municipios',
      paint: { 'fill-color': '#d9483b', 'fill-outline-color': '#ffffff' },
    });
  });
  map.on('click', 'municipios', async (e) => {
    const res = await fetch(`${api}/items?bbox=${[e.lngLat.lng - 0.01, e.lngLat.lat - 0.01, e.lngLat.lng + 0.01, e.lngLat.lat + 0.01]}&limit=1`);
    console.log(await res.json());
  });
</script>
```

Two settings make this work from a browser:

- **`public_url`**, so the TileJSON contains absolute tile URLs.
- **`[cors] allowed_origins`** with the page's origin, unless the page and the API share a host.

For private datasets, add the token to tile requests with MapLibre's `transformRequest` option.

Leaflet, OpenLayers and QGIS guides are [open for contributions](https://github.com/DatzinDev/Atlas/labels/good%20first%20issue).
