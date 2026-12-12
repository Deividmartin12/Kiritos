# Modelo de datos (propuesta)

Propuesta validada con pruebas contra DynamoDB simulado (`moto`). Confirmar las claves con consultas reales antes de crear las tablas.

## Tablas DynamoDB

Fuente de las claves e índices: `backend/common/repositorios/esquemas.py`. La infraestructura (`infra/stacks/data_stack.py`) debe definir lo mismo. Todas las claves son texto (`S`). Las fechas se guardan como texto UTC de formato fijo (`2026-01-10T12:00:00.000000Z`) y los números decimales como `Decimal`.

| Tabla | Qué guarda | Clave | Índices | TTL |
|---|---|---|---|---|
| `Incidencias` | Caso agrupado (el pin del mapa). Streams activado | PK `id` | `por_geohash`, `por_estado` | No |
| `Reportes` | Un registro por persona y envío | PK `incidencia_id`, SK `id` | `por_identidad` | No |
| `Conversaciones` | Estado del chat de cada persona | PK `identidad` | Ninguno | `ttl` |
| `Conexiones` | Paneles de la municipalidad conectados por WebSocket | PK `connection_id` | `por_rol` | `ttl` |
| `Limites` | Contadores del límite de mensajes por persona | PK `clave` | Ninguno | `ttl` |

Todas usan capacidad bajo demanda (`PAY_PER_REQUEST`).

### `Incidencias`

| Atributo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `id` | texto | Sí | Clave de partición |
| `tipo` | `inundacion`, `atoro`, `otro` | Sí | Tipo del caso |
| `severidad` | `baja`, `media`, `alta` | Sí | La mayor entre los reportes |
| `prioridad` | `baja`, `media`, `alta` | Sí | Severidad ajustada por personas distintas. Nunca baja |
| `num_reportes` | número entero | Sí | Reportes sumados |
| `num_personas` | número entero | Sí | Identidades distintas |
| `con_foto` | booleano | Sí | Al menos un reporte trae foto |
| `lat`, `lon` | número | Sí | Ubicación del primer reporte (no se mueve) |
| `geohash` | texto | Sí | Celda de la ubicación. Clave del índice `por_geohash` |
| `estado` | `pendiente`, `atendido` | Sí | Clave del índice `por_estado`. Toda incidencia nueva empieza `pendiente`; solo el personal la marca `atendido` |
| `creada` | fecha | Sí | |
| `ultimo_reporte` | fecha | Sí | Clave de orden de ambos índices |
| `atencion` | objeto | Solo en `atendido` | Quién la atiende: `responsable` (`municipalidad` o `tercero`), `entidad` (solo con tercero), `nota`, `por` (identidad del trabajador) y `fecha`. No sale por la API pública |
| `version` | número entero | Sí (solo en la base de datos) | Control de concurrencia. No está en el modelo ni en `contracts/` |

| Índice | Clave | Para qué |
|---|---|---|
| `por_geohash` | PK `geohash`, SK `ultimo_reporte` | Buscar incidencias cercanas y recientes |
| `por_estado` | PK `estado`, SK `ultimo_reporte` | Lista del panel, de más reciente a más antigua |

Patrones de acceso: crear (condicional); obtener por `id`; actualizar con control de versión; buscar candidatas (9 celdas); listar por estado. El Stream avisa de incidencias nuevas o con prioridad cambiada.

### `Reportes`

| Atributo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `incidencia_id` | texto | Sí | Clave de partición |
| `id` | texto | Sí | Clave de orden (id del reporte) |
| `identidad` | texto | Sí | Id de Cognito (invitado o cuenta). Clave del índice |
| `tipo_identidad` | `invitado`, `cuenta` | Sí | |
| `descripcion` | texto (máx. 1000) | No | |
| `foto_key` | texto | No | Clave del objeto en S3. Ausente si omitió la foto |
| `lat`, `lon` | número | Sí | |
| `geohash` | texto | Sí | |
| `clasificacion` | objeto | Sí | `tipo`, `severidad`, `confianza`, `resumen`, `conflicto` |
| `fecha` | fecha | Sí | Clave de orden del índice |

| Índice | Clave | Para qué |
|---|---|---|
| `por_identidad` | PK `identidad`, SK `fecha` | "Mis reportes", de más reciente a más antiguo |

Patrones de acceso: guardar (condicional); listar los reportes de una incidencia; personas distintas de una incidencia; reportes de una persona.

### `Conversaciones`

Un registro por persona. Se identifica con la identidad de Cognito y no con la conexión WebSocket, para que la persona retome la conversación si se reconecta.

| Atributo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `identidad` | texto | Sí | Clave de partición |
| `tipo_identidad` | `invitado`, `cuenta` | Sí | |
| `paso` | `inicio`, `ubicacion`, `foto`, `clasificando`, `cercanos`, `confirmacion`, `guardado` | Sí | Ver `docs/flujo-conversacion.md` |
| `descripcion` | texto (máx. 1000) | No | |
| `lat`, `lon` | número | No | Punto del incidente: la ubicación de la persona o, si dio una dirección válida, el punto de esa dirección |
| `lat_usuario`, `lon_usuario` | número | No | Ubicación de la persona (GPS o mapa). Es el ancla para validar la dirección escrita |
| `direccion` | texto (máx. 200) | No | Dirección escrita por la persona. Afina el punto del incidente |
| `direccion_estado` | `pendiente`, `resuelta`, `descartada` | No | `pendiente` falta geocodificarla; `resuelta` afinó el punto; `descartada` no se pudo usar |
| `mensajes` | número entero | Sí | Mensajes recibidos en la conversación. Por defecto 0. Tiene un tope para acotar el uso del modelo |
| `foto_key` | texto | No | |
| `foto_omitida` | booleano | Sí | `true` si la persona decidió no enviar foto. Por defecto `false` |
| `clasificacion` | objeto | No | Hasta clasificar |
| `incidencia_cercana_id` | texto | No | Incidencia propuesta en "¿es la misma situación?". Queda solo si la persona responde que sí |
| `cercanas_estado` | `sin_cercanas`, `preguntada`, `misma`, `distinta` | No | Vacío hasta que se busca. `preguntada` espera el sí o el no |
| `conflicto_resuelto` | booleano | Sí | `true` si la persona ya dijo qué es correcto cuando la foto y el texto se contradicen. Por defecto `false` |
| `reporte_id` | texto | No | Se fija al confirmar. Hace repetible el guardado del reporte sin duplicarlo |
| `cercana_reportes` | número entero | No | Reportes de la incidencia propuesta (el N de "Hay N reportes cercanos"). Permite repetir la pregunta al reconectar |
| `connection_id` | texto | No | Conexión actual, para responder por WebSocket |
| `actualizada` | fecha | Sí | |
| `ttl` | número entero | Sí | Segundos desde epoch. DynamoDB borra el registro vencido |

Patrones de acceso: leer, guardar y borrar por `identidad`. TTL provisional: 24 horas desde la última actividad.

### `Limites`

Un registro por persona y ventana de tiempo (un minuto y una hora). Cada mensaje suma 1 con una escritura atómica. El TTL borra los contadores poco después de que termina la ventana. Está en una tabla aparte, y no dentro de `Conversaciones`, para que cancelar o cerrar una conversación no reinicie el contador.

| Atributo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `clave` | texto | Sí | Clave de partición: hash de la identidad, tamaño de la ventana y número de ventana. No lleva la identidad en claro |
| `cuenta` | número entero | Sí | Mensajes contados en la ventana |
| `ttl` | número entero | Sí | Segundos desde epoch. Vence dos ventanas después del inicio de la ventana |

Patrón de acceso: `UpdateItem` con `ADD` sobre la clave, sin lecturas.

### `Conexiones`

Solo paneles de la municipalidad. Las conexiones del chat ciudadano no se guardan aquí (el id de conexión va en `Conversaciones`).

| Atributo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `connection_id` | texto | Sí | Clave de partición |
| `identidad` | texto | Sí | Persona del personal |
| `rol` | `municipalidad` | Sí | Clave del índice. Permite sumar otros roles después |
| `conectada` | fecha | Sí | Clave de orden del índice |
| `ttl` | número entero | Sí | El WebSocket dura como máximo 2 h. TTL provisional de 3 h |

| Índice | Clave | Para qué |
|---|---|---|
| `por_rol` | PK `rol`, SK `conectada` | Listar todas las conexiones del panel para enviar un aviso |

Patrones de acceso: guardar en `$connect`; borrar en `$disconnect`; listar por rol; borrar una conexión cuando `postToConnection` indica que ya no existe.

**El borrado por TTL no es inmediato.** Según la [documentación de DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html), los registros vencidos se borran típicamente en unos días, y los puedes seguir leyendo mientras tanto. Consecuencias para el código:

- **`Conversaciones`:** al leer, comparar `ttl` con la hora actual y tratar una conversación vencida como inexistente. Si no, una persona que vuelva al día siguiente retomaría una conversación vieja en lugar de empezar una nueva.
- **`Conexiones`:** al listar el panel, descartar las conexiones con `ttl` vencido, y borrar las que `postToConnection` indique que ya no existen.
- `Conversaciones`: ya la hace `RepositorioConversaciones.obtener`. `Conexiones`: la hacen `RepositorioConexiones.listar_panel` (descarta vencidas) y la Lambda Notificar (borra las que `postToConnection` da por cerradas).

### Protecciones a definir en la infraestructura (CDK)

| Medida | `Incidencias` | `Reportes` | `Conversaciones` | `Conexiones` |
|---|---|---|---|---|
| Recuperación a un punto en el tiempo | Sí | Sí | No | No |
| Protección contra eliminación y política de retención | Sí | Sí | No | No |
| Cifrado en reposo | Sí (por defecto) | Sí (por defecto) | Sí (por defecto) | Sí (por defecto) |
| Streams (`NEW_AND_OLD_IMAGES`) | Sí | No | No | No |

## Agrupación por cercanía

1. Se calcula el `geohash` de las coordenadas del reporte.
2. Se consultan la celda y las 8 vecinas, para evitar el efecto de borde.
3. Se buscan incidencias **abiertas** del **mismo tipo** con `ultimo_reporte` dentro de la ventana de tiempo.
4. Si hay una, se suma el reporte (escritura condicional) y se actualizan los contadores. Si no, se crea una incidencia.
5. Si el usuario confirma "es la misma situación" en el chat, se une a esa incidencia sin depender del cálculo.

| Parámetro | Valor de partida | Estado |
|---|---|---|
| Precisión del geohash | 7 (celda de ~153 m en el ecuador; más angosta al alejarse: ~117 m a 40° y ~76 m a 60°) | Por calibrar |
| Radio | 100 m. **Debe ser menor que el lado de la celda** en esa latitud, o la búsqueda de 9 celdas puede perder incidencias cercanas. El código lo valida y falla con un mensaje claro | Por confirmar con la municipalidad |
| Ventana de tiempo | 4 horas (rango a evaluar: 2 a 6) | Por confirmar con la municipalidad |
| Umbral de personas | 3 personas distintas suben la prioridad un nivel | Por calibrar |
| Conteo | Personas distintas (`identidad`), no reportes | Decidido |

## Implementación

- `backend/common/geohash.py`: codificar, decodificar, vecinos y distancia (sin dependencias externas).
- `backend/common/agrupacion.py`: lógica pura de agrupación. Las pruebas están en `tests/unit/test_geohash.py` y `test_agrupacion.py`.
- `backend/common/repositorios/`: `incidencias.py` y `reportes.py` (probados con `moto`, sin tocar AWS). `esquemas.py` define las claves e índices; `infra/stacks/data_stack.py` debe definir los mismos.
- `conversaciones.py` (repositorio de `Conversaciones`) y `guardado.py` (transacción que escribe el reporte y su incidencia juntos). `conexiones.py` (repositorio de `Conexiones`, paneles conectados por WebSocket).
- **Guardado atómico:** el reporte y la incidencia se escriben con una sola `TransactWriteItems`. Cada escritura es condicional: el reporte solo se crea si no existe, la incidencia nueva solo si no existe, y una incidencia existente solo si su `version` es la esperada. Así el conteo de reportes y de personas siempre coincide con las filas de `Reportes`.
- **"Sin evidencia":** una incidencia con `severidad` alta y `con_foto` falso se muestra al personal con la marca "sin evidencia". No hay un campo aparte: el panel la deduce de esos dos campos.
- **Control de concurrencia:** cada incidencia guarda un atributo `version` (solo en la base de datos, no en el modelo ni en `contracts/`). `actualizar()` solo se aplica si la versión no cambió; si no, lanza `ConflictoDeEscritura` y quien llama debe releer y reintentar.
- **El índice por geohash es eventualmente consistente.** Una incidencia recién creada puede tardar un instante en aparecer en la búsqueda, y dos reportes casi simultáneos pueden crear dos incidencias. Se mitiga con la pregunta "¿es la misma situación?" del chat y con la opción de unir incidencias en el panel.
- **Pendiente: atomicidad entre tablas.** Guardar la incidencia y el reporte son dos escrituras separadas. Si falla la segunda, los contadores quedan desfasados. Lo previsto es usar una transacción de DynamoDB (`TransactWriteItems`) en la capa que orquesta, en lugar de dos llamadas sueltas.
- Las fechas se guardan como texto UTC de formato fijo (`2026-01-10T12:00:00.000000Z`) para que el orden alfabético sea el cronológico.
- La ubicación de una incidencia es la del **primer reporte** (punto de anclaje) y no se mueve. Así el índice por geohash no cambia cuando entran más reportes.
- Agrupar un reporte no cambia el `estado` de la incidencia. Marcarla atendida lo hace el personal.
- Si se quiere radio mayor a ~100 m, bajar la precisión a 6 (celdas de ~1.2 km x 0.6 km), a costa de buscar en un área mayor.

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
