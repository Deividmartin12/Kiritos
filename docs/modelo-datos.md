# Modelo de datos (propuesta)

Validar las claves con las consultas reales antes de crear las tablas.

## Tablas DynamoDB

| Tabla | Qué guarda | Clave | Índices |
|---|---|---|---|
| `Reportes` | Un registro por persona y envío | PK `incidencia_id`, SK `reporte_id` | GSI por `identidad` (para "mis reportes") |
| `Incidencias` | Caso agrupado (lo que se dibuja como pin). Streams activado | PK `id` | GSI por `geohash` (PK) y `ultimo_reporte` (SK), para buscar cercanos. GSI por `estado` para el panel |
| `Conversaciones` | Estado del chat, con TTL | PK `identidad` | Ninguno |
| `Conexiones` | Paneles conectados por WebSocket, con TTL | PK `connection_id` | Ninguno |

## Agrupación por cercanía

1. Se calcula el `geohash` de las coordenadas del reporte.
2. Se consultan la celda y las 8 vecinas, para evitar el efecto de borde.
3. Se buscan incidencias **abiertas** del **mismo tipo** con `ultimo_reporte` dentro de la ventana de tiempo.
4. Si hay una, se suma el reporte (escritura condicional) y se actualizan los contadores. Si no, se crea una incidencia.
5. Si el usuario confirma "es la misma situación" en el chat, se une a esa incidencia sin depender del cálculo.

| Parámetro | Valor de partida | Estado |
|---|---|---|
| Precisión del geohash | 7 (unos 150 m por lado; verificar) | Por calibrar |
| Ventana de tiempo | 2 a 6 horas | Por confirmar con la municipalidad |
| Conteo | Personas distintas (`identidad`), no reportes | Decidido |

## Prioridad (regla inicial, por calibrar)

- Partir de la mayor `severidad` entre los reportes.
- Subir un nivel con 3 o más personas distintas.
- Los invitados cuentan, pero se puede darles menos peso. Los umbrales salen de datos reales.
- **No baja automáticamente.**

## Riesgos

| Riesgo | Mitigación |
|---|---|
| Reportes falsos coordinados | Peso menor a invitados, límite de reportes por identidad, revisión del personal |
| Duplicados por reportes simultáneos | Escrituras condicionales. El panel debe permitir unir incidencias |
| GPS impreciso | Usar coordenadas, no el texto de la dirección |
| Inundación extensa que cubre varias celdas | Al inicio varias incidencias cercanas. Fusionar adyacentes más adelante |
| Privacidad | El mapa público muestra solo el conteo, sin datos de quién reportó ni fotos |
