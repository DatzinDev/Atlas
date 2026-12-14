# Seguridad

## Reportar una vulnerabilidad

Usa [Report a vulnerability](https://github.com/DatzinDev/Atlas/security/advisories/new)
para enviar un reporte privado. Incluye versión, entorno, reproducción e impacto;
no publiques credenciales, datos personales ni un exploit en un issue público.
No se requiere acceso a infraestructura de producción para reproducir un fallo.

## Versiones soportadas

Las correcciones se publican en la última versión disponible de Amatl. Las ramas de
trabajo y versiones anteriores no reciben soporte de seguridad independiente.

## Releases

Los releases salen de `main` con un tag vX.Y.Z inmutable que coincide con la versión de
`rust/Cargo.toml`. No se publica automáticamente con cada push.

## Integración

Amatl no autentica: valida JWT de un emisor externo y aplica las políticas por dataset
(ADR 0008, ADR 0010). Quien lo despliega configura HTTPS, límites de tráfico y credenciales
PostGIS de mínimo privilegio. El contenedor Compose es de desarrollo y solo expone localhost.
