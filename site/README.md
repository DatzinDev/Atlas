# Sitio de Amatl

Sitio y documentación pública (Astro Starlight), en inglés. Las páginas están en
`src/content/docs/`; la portada es `index.mdx` y el mapa en vivo `src/components/LiveMap.astro`.

```bash
npm ci
npm run dev      # http://localhost:4321
npm run build    # genera dist/
```

El mapa de la portada carga `/api/v1` del mismo host, así que en local solo muestra datos si hay
un Amatl detrás del mismo origen.
