# Flujo de la conversación

Principio: la **descripción es obligatoria** y la **foto es opcional**. Nunca pedir a nadie que se acerque a una zona peligrosa para fotografiarla.

| Paso | El bot hace | Si falta o falla |
|---|---|---|
| 1. `inicio` | Saluda y pide describir qué ocurre | Si el texto no se entiende, repite la pregunta |
| 2. `ubicacion` (en la web se pide **antes** de la conversación: el chat no se muestra hasta que hay ubicación por GPS, por búsqueda de calle y número, o marcada en el mapa; el servidor la recibe en `inicio` y responde "Recibí tu ubicación…") | Pide compartir la ubicación (GPS, un toque en el chat) o escribir una dirección. Marcar en el mapa es la última opción | Sin GPS, geocodifica la dirección con Location Service o pide marcar un punto en el mapa |
| 3. `foto` | "Si puedes hacerlo sin riesgo, una foto ayuda a atender más rápido". Botón **Omitir** | Omitir es válido: el reporte sigue sin foto. Aquí y en `confirmacion` se puede escribir una calle o esquina: se geocodifica cerca de la ubicación y afina el punto (la ubicación de la persona queda como ancla). Si no se encuentra, se conserva la ubicación |
| 4. `clasificando` | Llama a Bedrock con texto y, si existe, la foto | Si la respuesta es inválida, reintenta una vez y luego clasifica como `otro` con baja confianza |
| 5. `cercanos` | Busca incidencias abiertas del mismo tipo cerca y recientes | Si hay, pregunta: "Hay N reportes cercanos. ¿Es la misma situación?" |
| 6. `confirmacion` | Muestra un resumen y pide confirmar | Si hay `conflicto` entre foto y texto, pregunta qué es correcto |
| 7. `guardado` | Guarda el reporte y crea la incidencia o la suma a la existente | Informa el resultado al usuario |

## Paso `cercanos`

- La búsqueda usa el punto final del reporte (el de la dirección si se pudo ubicar, o la ubicación de la persona), el tipo clasificado y los parámetros de agrupación (radio, ventana).
- Si hay varias candidatas, se pregunta solo por la más cercana. Si la persona responde que no, el reporte genera una incidencia propia; no se ofrecen las demás.
- La pregunta indica el número de reportes de esa incidencia ("Hay N reportes cercanos...") y se acepta el botón o texto libre ("sí, es lo mismo").
- Si cambia el punto, la foto o la descripción después de responder, la respuesta se descarta y se busca de nuevo.
- Si la consulta falla, el reporte sigue sin sugerencia. Lo peor es una incidencia duplicada, que el personal puede unir.

## Pasos `confirmacion` y `guardado`

- **Conflicto entre foto y texto:** antes del resumen se pregunta "Según la foto, parece X. ¿Es correcto?". Si la persona dice que sí, se sigue con la clasificación de la foto y el reporte queda con la marca de conflicto. Si dice que no, se descarta la foto y se clasifica de nuevo solo con el texto. No se puede confirmar mientras el conflicto siga sin resolver.
- **Resumen:** muestra el tipo, la gravedad, de dónde sale la ubicación, si hay foto y si se sumará a un reporte existente. Son textos fijos: no repite lo que escribió la persona ni el resumen del modelo. Se confirma con el botón o escribiendo ("confirmar", "listo", "sí").
- **Guardado:** al confirmar, la conversación pasa a `guardado` con un `reporte_id` (escritura condicional: si llegan dos confirmaciones a la vez, solo una gana). Después se escribe el reporte y la incidencia en una transacción y se borra la conversación. Si se cae a mitad, el siguiente mensaje de la persona completa el guardado sin duplicar nada.
- **Incidencia cerrada mientras se confirma:** si la persona dijo "es la misma" pero esa incidencia ya no está abierta, el reporte abre una incidencia nueva.

## Cancelar, reconectar y límites

- **Cancelar:** el botón `cancelar` o escribir "cancelar", "reiniciar" o "empezar de nuevo" borra el avance y empieza un reporte nuevo, en cualquier paso salvo `guardado` (ya confirmado). Funciona aunque se haya llegado al tope de mensajes de la conversación.
- **Reconectar:** el cliente envía `reanudar` al abrir el WebSocket. Si había avance, el bot dice "Retomemos donde ibas." y repite la pregunta del paso actual por la conexión nueva. Cada mensaje renueva el TTL de 24 h, así que una conversación activa no vence. Si pasan 24 h sin mensajes, se empieza de nuevo.
- **Límite de tasa:** 20 mensajes por minuto y 200 por hora por persona. Al pasarse, el bot pide esperar y no procesa el mensaje (no gasta el modelo). Cancelar no reinicia este contador.
- **Tope por conversación:** 60 mensajes. Al llegar, solo se acepta cancelar.
- **Si falla una dependencia:** la persona recibe "Tuvimos un problema... intenta de nuevo". Lo que envió antes sigue guardado y puede repetir el mismo mensaje. Bedrock, Location Service, la búsqueda de incidencias y el contador de tasa degradan sin bloquear el reporte (ver la decisión #26).

## Estado inicial de la incidencia

Hay dos estados: `pendiente` (nadie la atiende todavía) y `atendido` (la atiende la propia municipalidad o un tercero: Bomberos, Defensa Civil, serenazgo, etc.). Al marcarla atendida, el personal registra quién la atiende.

Toda incidencia nueva empieza `pendiente`, sin importar la foto, la confianza del modelo o quién reporta: marcarla atendida lo decide siempre el personal. Un reporte que se suma a una incidencia no cambia su estado. Las dos siguen abiertas: los reportes nuevos de la zona se suman a ellas y aparecen en el mapa público.

Una incidencia de severidad alta sin foto se muestra al personal con la marca "sin evidencia".

El estado de la conversación se guarda en la tabla `Conversaciones` (con TTL), asociado a la identidad de Cognito y no a la conexión WebSocket.

## Probar el flujo completo

- **Pruebas automáticas:** `backend/tests/unit/test_e2e.py` recorre el flujo a través de la Lambda real (`handler.manejador`) con DynamoDB y S3 simulados y con los simuladores de Bedrock y Location: reporte con foto y dirección que se suma a una incidencia, sin foto, inyección de prompt, mensajes hostiles, servicios caídos, conflicto foto y texto, reconexión, doble confirmación y paso a la API del mapa.
- **En local, a mano:** `uv run python dev_chat.py` levanta el chat por WebSocket (`ws://127.0.0.1:8765/?identidad=ana`) y la API (`http://127.0.0.1:8000`) con los mismos datos, así que un reporte hecho por el chat aparece en `GET /publico/incidencias` y en el mapa. `uv run python dev_chat.py --demo` ejecuta cuatro conversaciones de ejemplo y muestra el resultado.
