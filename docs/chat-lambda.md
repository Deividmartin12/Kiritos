# Lambda del chat: requisitos de despliegue

Requisitos que cumple `infra/stacks/chat_stack.py`. Todo lo de abajo sale del código de `backend/functions/chat_ws` y se probó con simuladores: **nada de esto se ha desplegado ni probado contra AWS real**, salvo la llamada a Location Service (Tarea 6).

## Función

| | |
|---|---|
| Handler | `functions.chat_ws.handler.manejador` |
| Runtime | Python 3.14 (decisión #6). `boto3` viene en el runtime; `pydantic` hay que empaquetarlo |
| Contenido del paquete | `functions/` y `common/`. **No** incluir `dev_*.py` ni `tests/` (son de desarrollo) |
| Rutas del WebSocket | `$connect`, `$disconnect` y `$default`, las tres hacia esta Lambda |
| Tiempo máximo | Recomendado 60 s. API Gateway WebSocket espera la respuesta 29 s, y clasificar puede tardar |
| Región | La del proyecto (`us-east-2`). Todo en esa Región |

## Variables de entorno

| Variable | Obligatoria | Valor |
|---|---|---|
| `BUCKET_FOTOS` | Sí | Bucket de las fotos |
| `MODELO_ID` | Sí | Modelo de Bedrock para clasificar e interpretar (decisiones #15 y #16, pendientes) |
| `TABLA_INCIDENCIAS`, `TABLA_REPORTES`, `TABLA_CONVERSACIONES`, `TABLA_LIMITES` | Recomendada | Nombres reales de las tablas. Si faltan se usan los nombres lógicos (`Incidencias`, `Reportes`, `Conversaciones`, `Limites`) |
| `RADIO_DIRECCION_KM` | No | Distancia máxima entre la persona y la dirección que escribe. Por defecto 5 |
| `LOG_LEVEL` | No | `INFO` por defecto. Las librerías de AWS se quedan en WARNING aunque se pida `DEBUG` |

Si falta una variable obligatoria o `RADIO_DIRECCION_KM` es inválido, la primera invocación falla con un mensaje que las nombra todas (`ConfiguracionInvalida`).

## Contexto del authorizer del WebSocket

El chat lee la identidad de `requestContext.authorizer`:

- `sub` (o `principalId`): identidad de Cognito de la persona. **Obligatorio**: sin él, `$connect` responde 403.
- `tipo_identidad`: `invitado` o `cuenta`. Cualquier otro valor se trata como `invitado`.

El autorizador (`backend/functions/autorizador_ws`) fija esa identidad. El frontend se conecta con `?canal=chat&invitado=<id>`: el id lo genera el navegador y lo guarda en `localStorage`. En local manda además `?identidad=...`, que solo acepta `dev_chat.py`.

## Permisos de IAM de la Lambda

| Servicio | Acciones | Recurso |
|---|---|---|
| DynamoDB `Conversaciones` | `GetItem`, `PutItem`, `DeleteItem` | La tabla |
| DynamoDB `Incidencias` | `GetItem`, `PutItem`, `Query` | La tabla y el índice `por_geohash` |
| DynamoDB `Reportes` | `GetItem`, `PutItem`, `Query` | La tabla |
| DynamoDB `Limites` | `UpdateItem` | La tabla |
| S3 | `PutObject` (firmar la URL de subida) y `GetObject` (verificar y leer) | `fotos/*` del bucket |
| S3 | `ListBucket` | El bucket (no los objetos). Sin él, S3 responde 403 y no 404 cuando falta un objeto, y el chat lo trataría como un fallo del servicio y no como "la foto no se subió" |
| Bedrock | `bedrock:InvokeModel` | El modelo o perfil de inferencia elegido |
| Location Service | `geo-places:Geocode` | — |
| API Gateway | `execute-api:ManageConnections` | La etapa del WebSocket (para `post_to_connection`) |
| CloudWatch Logs | Escritura | El grupo de la Lambda |

El guardado usa una transacción (`TransactWriteItems`); no necesita un permiso aparte, pero cada escritura de la transacción exige el `PutItem` de su tabla.

## Tablas y bucket

- **Claves e índices:** `backend/common/repositorios/esquemas.py` es la fuente. `Conversaciones`, `Conexiones` y `Limites` llevan TTL en el atributo `ttl`. `Incidencias` lleva Streams (`NEW_AND_OLD_IMAGES`).
- **Bucket de fotos:** cifrado en reposo, bloqueo de acceso público, y CORS que permita `POST` desde el sitio web (la subida es un `POST` de formulario con URL prefirmada). Falta decidir la retención (decisión #18) y una regla de ciclo de vida para fotos subidas que nunca se usaron.

## Protección frente a abuso

El límite por persona (20 mensajes por minuto, 200 por hora) **no detiene a quien crea muchas identidades de invitado**. Hace falta además:

- Límites de peticiones en la etapa de API Gateway del WebSocket.
- Una regla de WAF por IP delante de la API.

## Pendiente antes de desplegar

1. **Perfil de inferencia entre Regiones (#15).** Los modelos con visión solo se invocan con perfiles `us.*` o `global.*`, que pueden procesar la solicitud en otras Regiones. Choca con la regla del proyecto de no usar acciones entre Regiones.
2. **Modelo (#16)** y una prueba con una foto de 5 MiB (el máximo que acepta el chat): la referencia de la API Converse no publica un límite de tamaño por imagen, y depende del modelo.
3. **Probar contra AWS real** Bedrock (clasificación e interpretación), la transacción de guardado y la subida de la foto con URL prefirmada. Hoy solo se probaron con simuladores.
4. **Probar contra AWS real** Location Service desde la Lambda de la API (`/publico/lugares/*`). Desde local ya funciona con `dev_chat.py --lugares-real`.
