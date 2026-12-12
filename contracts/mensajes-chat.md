# Mensajes del chat (WebSocket)

Cada mensaje es un objeto JSON con el campo `tipo`. No se admiten campos adicionales. El cuerpo de un mensaje del cliente no puede superar 16 KB. Los modelos viven en `backend/functions/chat_ws/mensajes.py`.

La foto **no viaja por el WebSocket**: se sube a una URL prefirmada de S3 (ver `pedir_url_foto`).

### Subir la foto

1. El cliente envía `pedir_url_foto` con el tipo de la imagen (`image/jpeg` o `image/png`).
2. El servidor responde `url_subida`.
3. El cliente hace un `POST multipart/form-data` a `url`. Primero van todos los `campos`, en el orden recibido, y al final el archivo en un campo llamado `file`. S3 rechaza el archivo si pesa más de `max_bytes` o si su tipo no es `content_type`.
4. Si S3 responde 204, el cliente envía `foto_subida` con la `foto_key` recibida. El servidor verifica que el archivo existe, su tamaño y su tipo (incluido el contenido real).
5. Si el servidor responde `error` con `foto_invalida`, la persona puede intentarlo otra vez u omitir la foto.

La foto es opcional. El cliente puede enviar `accion` con `omitir` en cualquier momento del paso de la foto. Estos mensajes solo se aceptan cuando la conversación ya tiene descripción y ubicación.

## Cliente → servidor

| `tipo` | Campos | Notas |
|---|---|---|
| `texto` | `texto` (1 a 1000 caracteres) | Texto libre: descripción, dirección o respuesta a una pregunta |
| `ubicacion` | `lat` (-90 a 90), `lon` (-180 a 180), `origen` (`gps` o `mapa`) | `mapa` es un punto marcado a mano |
| `accion` | `valor`: `omitir`, `si`, `no`, `confirmar` o `cancelar` | Pulsación de un botón sugerido |
| `pedir_url_foto` | `content_type`: `image/jpeg` o `image/png` | Pide una URL prefirmada para subir la foto |
| `foto_subida` | `foto_key` (hasta 300 caracteres) | Aviso de que la subida terminó. El servidor la verifica |
| `reanudar` | (ninguno) | Pide retomar la conversación al reconectar |

## Servidor → cliente

| `tipo` | Campos | Notas |
|---|---|---|
| `bot` | `texto`, `paso`, `opciones[]` | `paso`: `inicio`, `ubicacion`, `foto`, `clasificando`, `cercanos`, `confirmacion`, `guardado` |
| `pedir_ubicacion` | `texto`, `permite_mapa` | Si el GPS se deniega, el cliente ofrece marcar un punto |
| `url_subida` | `url`, `campos` (objeto), `foto_key`, `content_type`, `expira_en` (segundos), `max_bytes` | Subir con `POST` de formulario (ver arriba) |
| `resumen` | `texto`, `opciones[]` | Resumen para confirmar |
| `guardado` | `texto`, `incidencia_id`, `estado`, `tipo_incidencia`, `severidad` | Resultado final. `tipo_incidencia` (`inundacion`, `atoro` u `otro`) y `severidad` (`baja`, `media` o `alta`) son la clasificación del reporte; el cliente los usa para sugerir números de emergencia |
| `error` | `codigo`, `texto` | Ver códigos abajo |

Cada elemento de `opciones` tiene `valor` (igual que el `valor` de `accion`) y `etiqueta` (hasta 40 caracteres). El usuario puede pulsar la opción o escribir.

### Códigos de error

`mensaje_invalido`, `demasiados_mensajes`, `ubicacion_invalida`, `foto_invalida`, `servicio_no_disponible`, `no_autorizado`.

## Avisos al panel

Al conectar, la URL lleva `canal` (obligatorio). El ciudadano usa `?canal=chat&invitado=<id>`, donde el id lo genera el navegador (16 a 64 caracteres: letras, números, `-` y `_`), o `?canal=chat&token=<ID token>` si tiene cuenta. Lo valida `backend/functions/autorizador_ws`. El servidor local (`dev_chat.py`) acepta además `?identidad=` para pruebas.

El panel de la municipalidad usa el mismo WebSocket, abierto con `?canal=panel&token=<ID token>`. Solo los trabajadores de la municipalidad (grupo `municipalidad`) pueden abrirlo; si no, `$connect` responde 403. La conexión se guarda en `Conexiones` y se borra en `$disconnect`. El panel no conversa con el bot: lo que envíe se ignora.

La Lambda Notificar (`backend/functions/notificar_stream`) lee el Stream de `Incidencias` y envía a cada panel conectado:

| `tipo` | Campos | Notas |
|---|---|---|
| `incidencia` | `motivo`, `incidencia` | `motivo`: `nueva` (se creó), `reporte` (se le unió otro reporte) o `cambio` (el personal cambió estado o prioridad). `incidencia` sigue `contracts/incidencia.schema.json` |

Un aviso se puede perder mientras el panel reconecta (API Gateway cierra el WebSocket tras 10 min sin tráfico o 2 h en total). Por eso el panel recarga la lista cada vez que se reconecta.

```json
{"tipo": "incidencia", "motivo": "nueva", "incidencia": {"id": "inc-9", "tipo": "inundacion", "prioridad": "alta", "estado": "pendiente", "...": "..."}}
```

## Ejemplos

```json
{"tipo": "texto", "texto": "Alcantarilla tapada en Av. Grau 450"}
{"tipo": "ubicacion", "lat": -12.0464, "lon": -77.0428, "origen": "gps"}
{"tipo": "accion", "valor": "omitir"}
{"tipo": "pedir_url_foto", "content_type": "image/jpeg"}
```

```json
{"tipo": "bot", "texto": "¿Qué ocurre?", "paso": "inicio", "opciones": []}
{"tipo": "error", "codigo": "mensaje_invalido", "texto": "No entendí el mensaje."}
```

## Reglas de la conversación

- **Al conectar,** el cliente envía `reanudar`. Si no hay avance, el servidor responde con el saludo (`bot`, `paso: inicio`). Si lo hay, responde "Retomemos donde ibas." y repite la pregunta del paso actual por la conexión nueva. La conversación se guarda por persona, no por conexión, y vence a las 24 h sin mensajes.
- **Varias respuestas por mensaje.** Un mensaje del cliente puede recibir más de una respuesta (por ejemplo, un aviso y luego la siguiente pregunta). Llegan en orden. El cliente no debe suponer una sola.
- **Cancelar.** El botón `cancelar`, o escribir "cancelar", borra el avance y empieza un reporte nuevo. Siempre se acepta, salvo después de confirmar.
- **Confirmar dos veces no duplica el reporte.** La conversación se cierra al guardar; un segundo `confirmar` encuentra una conversación nueva y recibe un `bot` de "No pude usar ese mensaje".
- **Límites.** 20 mensajes por minuto y 200 por hora por persona, y 60 por conversación. Cada mensaje de texto admite hasta 1000 caracteres, y el cuerpo completo hasta 16 KB.

### Cuándo llega cada error

| `codigo` | Cuándo | Qué puede hacer la persona |
|---|---|---|
| `mensaje_invalido` | El mensaje no cumple este contrato | Seguir: la conversación no cambia |
| `demasiados_mensajes` | Ritmo demasiado alto, o tope de 60 mensajes en la conversación | Esperar un momento, o enviar `cancelar` si es el tope |
| `ubicacion_invalida` | El punto está fuera de Perú | Enviar otro punto: el bot lo vuelve a pedir |
| `foto_invalida` | La foto subida no se pudo usar (no existe, pesa demasiado, no es JPEG o PNG) | Subir otra foto u omitirla |
| `servicio_no_disponible` | Falló algo interno | Repetir el mismo mensaje: lo enviado antes sigue guardado |
| `no_autorizado` | La conexión no trae identidad | Volver a iniciar sesión |
