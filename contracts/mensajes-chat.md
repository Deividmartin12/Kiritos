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
| `guardado` | `texto`, `incidencia_id`, `estado` | Resultado final |
| `error` | `codigo`, `texto` | Ver códigos abajo |

Cada elemento de `opciones` tiene `valor` (igual que el `valor` de `accion`) y `etiqueta` (hasta 40 caracteres). El usuario puede pulsar la opción o escribir.

### Códigos de error

`mensaje_invalido`, `demasiados_mensajes`, `ubicacion_invalida`, `foto_invalida`, `servicio_no_disponible`, `no_autorizado`.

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
