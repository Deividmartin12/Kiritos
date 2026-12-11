# Flujo de la conversación

Principio: la **descripción es obligatoria** y la **foto es opcional**. Nunca pedir a nadie que se acerque a una zona peligrosa para fotografiarla.

| Paso | El bot hace | Si falta o falla |
|---|---|---|
| 1. `inicio` | Saluda y pide describir qué ocurre | Si el texto no se entiende, repite la pregunta |
| 2. `ubicacion` | Pide compartir la ubicación (GPS) o escribir una dirección | Sin GPS, geocodifica la dirección con Location Service o pide marcar un punto en el mapa |
| 3. `foto` | "Si puedes hacerlo sin riesgo, una foto ayuda a atender más rápido". Botón **Omitir** | Omitir es válido: el reporte sigue sin foto |
| 4. `clasificando` | Llama a Bedrock con texto y, si existe, la foto | Si la respuesta es inválida, reintenta una vez y luego clasifica como `otro` con baja confianza |
| 5. `cercanos` | Busca incidencias abiertas del mismo tipo cerca y recientes | Si hay, pregunta: "Hay N reportes cercanos. ¿Es la misma situación?" |
| 6. `confirmacion` | Muestra un resumen y pide confirmar | Si hay `conflicto` entre foto y texto, pregunta qué es correcto |
| 7. `guardado` | Guarda el reporte y crea la incidencia o la suma a la existente | Informa el resultado al usuario |

## Estado inicial de la incidencia

| Situación | Estado |
|---|---|
| Con foto, sin conflicto, confianza alta | `validada` (o `pendiente_validacion` si el reporte es de invitado y la severidad es alta; ver nota) |
| Sin foto | `pendiente_validacion` |
| Con `conflicto` | `pendiente_validacion` |
| Severidad alta sin evidencia | Se muestra al personal con la marca "sin evidencia". No se descarta |

Nota: la regla exacta para invitados con severidad alta está por decidir con la municipalidad.

El estado de la conversación se guarda en la tabla `Conversaciones` (con TTL), asociado a la identidad de Cognito y no a la conexión WebSocket.
