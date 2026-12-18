# AMProductos ML Tool

Herramienta interna en Python para apoyar la gestión operativa y el análisis comercial de mi tienda en Mercado Libre México.

## Objetivo
- Consultar métricas y datos de publicaciones propias mediante la API oficial de Mercado Libre.
- Monitorear precios y variaciones en costos de envío.
- Estimar márgenes netos y apoyar la toma de decisiones de inventario y reabastecimiento.

## Estructura
- `cazador_ml.py`: Script base para consulta de datos, validación de parámetros y exportación de reportes en CSV.

## Seguridad
Las credenciales OAuth (`ML_ACCESS_TOKEN`) se gestionan exclusivamente mediante variables de entorno locales y nunca se almacenan en este repositorio.
