# Diagrama de arquitectura: reporte de incidencias

Archivo: [`arquitectura-incidencias.drawio`](./arquitectura-incidencias.drawio) (versión "Arquitectura MVP v4").

Se abre con [diagrams.net](https://app.diagrams.net) o con la extensión Draw.io de VS Code / Kiro.

## Qué muestra

Un sistema para que los ciudadanos reporten incidencias urbanas (inundación, atoro) desde el celular o el PC, y para que el personal de la municipalidad las gestione en un panel con avisos en vivo. Todo corre en AWS con servicios administrados.

## Actores

| Actor | Acceso |
|---|---|
| Ciudadano | Web responsive. Puede reportar como invitado; el login es opcional. |
| Personal de la municipalidad | Login obligatorio con MFA, grupo `municipalidad` de Cognito. Usa la ruta `/admin`. |

## Componentes

| Servicio | Función |
|---|---|
| Amplify Hosting | Aloja una sola app web: `/` y `/reportar` para el ciudadano, `/admin` para la municipalidad. El mapa usa MapLibre. |
| Amazon Cognito | Acceso de invitado, login opcional y grupo `municipalidad`. |
| API Gateway WebSocket | Canal del chat y de los avisos en vivo al panel. |
| Lambda Chatbot | Atiende el chat y los eventos `$connect`/`$disconnect`. Coordina Bedrock, Location, S3 y DynamoDB, y agrupa los reportes por cercanía. |
| Amazon Bedrock | Modelo multimodal que analiza el texto y la foto (si existe) y devuelve la clasificación en JSON. |
| Amazon Location Service | Geocodifica la dirección y sirve los mapas. |
| Amazon S3 | Almacena las fotos, subidas con URL prefirmada. |
| DynamoDB `Reportes` | Un registro por persona y envío. La foto es opcional. |
| DynamoDB `Incidencias` | Casos agrupados por cercanía, tipo y tiempo. Es el pin del mapa. Streams activado. |
| DynamoDB `Conversaciones` | Estado del chat, con TTL. |
| DynamoDB `Conexiones` | Conexiones WebSocket de los paneles conectados. |
| API Gateway HTTP API | Rutas `/incidencias` y `/admin/...`. |
| Lambda API (FastAPI o Express) | Lee y actualiza incidencias. |
| Lambda Notificar | Se dispara por el Stream de `Incidencias` y avisa al panel. |

## Flujos

Los números de abajo coinciden con las etiquetas de las flechas del diagrama.

### Ciudadano (1 a 12)

1. Abre la web (`/` y `/reportar`, con mapa MapLibre).
2. Entra como invitado o con login opcional (Cognito).
3. Sube la foto, que es opcional, a S3 con URL prefirmada.
4. Abre el chat por WebSocket.
5. API Gateway invoca a Lambda Chatbot.
6. Lambda Chatbot lee la foto de S3, si existe.
7. Envía el texto y la foto opcional a Bedrock y recibe la clasificación en JSON.
8. Geocodifica la dirección con Location Service.
9. Guarda el reporte en `Reportes`.
9b. Busca incidencias cercanas del mismo tipo y reciente (por geohash) y crea una incidencia nueva o suma el reporte a la existente en `Incidencias`.
9c. Lee y guarda el estado del chat en `Conversaciones`.
10. El mapa pide `GET /incidencias` al HTTP API.
11. API Gateway invoca a Lambda API.
12. Lambda API lee y actualiza `Incidencias`.

### Panel de la municipalidad (P1 a P5)

- P1. Login en Cognito (grupo `municipalidad`).
- P2. Abre `/admin` en Amplify.
- P3. Lista y gestiona incidencias a través del HTTP API.
- P4. Abre el WebSocket para recibir avisos en vivo.
- P5. `$connect` guarda la conexión en `Conexiones`.

### Aviso en vivo (13 a 15)

13. El Stream de `Incidencias` dispara Lambda Notificar cuando hay una incidencia nueva o cambia su prioridad.
14. Lambda Notificar lee las conexiones del panel en `Conexiones`.
15. Envía el aviso a cada panel con `postToConnection` por el WebSocket.

## Convenciones del diagrama

- Reporte = lo que envía una persona. Incidencia = caso agrupado; es lo que se dibuja como pin, con el número de personas distintas.
- Pines del mapa: azul = inundación, naranja = atoro, gris = otro. La prioridad se muestra con tamaño o anillo, no con el color del tipo.
- `/admin` está protegido por el grupo `municipalidad`, y la API verifica el grupo.
- Fase 2 (plus): notificaciones con SNS. No está dibujada.

## Región

Todos los recursos regionales deben crearse en la Región asignada al proyecto. Confírmala en AWS Settings > View all projects > Overview > Additional Info > Region.

## Cómo editar

1. Abre el `.drawio` y edita.
2. Si cambias la arquitectura, actualiza el nombre de la página (por ejemplo "Arquitectura MVP v5") y este README.
3. Mantén la numeración de las flechas consistente con la sección Flujos.

## Notas del diagrama v4

- El diagrama se generó sin verlo renderizado. Algunas flechas pueden cruzarse o solaparse con los íconos; reordénalas en draw.io si es necesario.
- Las reglas de agrupación, la prioridad y las tablas están en [`docs/modelo-datos.md`](../docs/modelo-datos.md). Las decisiones pendientes, en [`docs/decisiones.md`](../docs/decisiones.md).
