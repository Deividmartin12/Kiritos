# Decisiones de arquitectura

Estado: **Decidida** (acordada con el equipo) o **Pendiente** (falta decidir o validar).

| # | Decisión | Estado | Motivo / nota |
|---|---|---|---|
| 1 | Arquitectura serverless en AWS (Lambda, API Gateway, DynamoDB, S3) | Decidida | Poca operación y tráfico irregular (picos en emergencias) |
| 2 | Una sola web con rutas: `/` y `/reportar` (ciudadano), `/admin` (municipalidad). Sin app móvil por ahora | Decidida | Menos complejidad. La seguridad real está en la API, no en ocultar rutas |
| 3 | Frontend: React + Vite + TypeScript, modo estático en Amplify Hosting | Decidida | No hace falta SSR. Se puede migrar a Next.js si aparece una necesidad real de SEO |
| 4 | Backend en Python (Lambda). Chat con handlers directos; API REST con FastAPI | Decidida | El WebSocket de API Gateway no encaja con un framework web |
| 5 | Infraestructura con AWS CDK en Python | Decidida | Mismo lenguaje que el backend |
| 6 | Python 3.14 en local y en Lambda | Decidida | `python3.15` figura en Lambda, pero hay que confirmar si en Event Functions es GA o vista previa |
| 7 | Cognito para identidad: invitado, login opcional y grupos `operador` y `gerente` para el personal de la municipalidad (login obligatorio con MFA) | Decidida | No escribir autenticación propia. El reporte como invitado no debe bloquearse |
| 8 | Aviso en vivo al panel por WebSocket (Streams + Lambda Notificar + tabla Conexiones) | Decidida | La municipalidad debe ver los reportes al instante |
| 9 | Notificaciones por SNS (correo; SMS requiere revisar el plan) | Fase 2 | Se hace al terminar lo principal |
| 10 | Clasificación con una sola llamada multimodal (foto + texto) a Bedrock; salida JSON validada con Pydantic | Decidida | El texto se trata como dato, nunca como instrucción |
| 11 | **La foto es opcional.** La descripción es obligatoria | Decidida | No bloquear a quien no puede fotografiar. Un reporte sin foto o con conflicto queda como `pendiente_validacion` |
| 12 | Se separa **Reporte** (lo que envía una persona) de **Incidencia** (caso agrupado) | Decidida | Permite subir la prioridad según cuántas personas distintas reportan lo mismo |
| 13 | Agrupación por geohash + mismo tipo + ventana de tiempo, contando personas distintas | Decidida. Lógica implementada y probada; falta la parte con DynamoDB | Ver `modelo-datos.md`. Radio y ventana se calibran con datos reales y con la municipalidad |
| 14 | La prioridad nunca baja automáticamente | Decidida | Un caso grave no debe perder prioridad por pocos reportes |
| 15 | Modelos de Bedrock con visión solo se invocan con perfiles de inferencia (`us.*` o `global.*`), que pueden procesar la solicitud en otras Regiones | **Pendiente** | Choca con la regla del proyecto de no usar acciones entre Regiones. Decidir antes de enviar fotos reales. Preferir `us.*` sobre `global.*` |
| 16 | Modelo de clasificación: Nova 2 Lite funciona sin trámites. Claude requiere enviar el formulario de uso de Anthropic | **Pendiente** | Prueba inicial con 8 fotos de Wikimedia: 5/7 aciertos con etiqueta. Falta probar con fotos reales y con texto |
| 17 | Parámetros de agrupación: radio 100 m, ventana 4 h, umbral de 3 personas, precisión de geohash 7 | **Pendiente** | Valores de partida. El radio no puede superar el lado de la celda (ver `modelo-datos.md`). Confirmar con la municipalidad |
| 18 | Retención y privacidad de fotos (tiempo, acceso, visibilidad en el mapa público) | **Pendiente** | Las fotos pueden mostrar personas o matrículas |
| 19 | Una tabla `Conversaciones` por identidad (no por conexión), con TTL provisional de 24 h | **Pendiente** | Permite retomar la conversación al reconectar. Confirmar el tiempo |
| 20 | `Conexiones` solo para paneles de la municipalidad, con índice por rol y TTL de 3 h | **Pendiente** | El WebSocket dura como máximo 2 h. Las conexiones del chat ciudadano no se guardan aparte |
| 21 | Control de concurrencia con atributo `version` solo en la base de datos | Decidida | No forma parte del contrato con el frontend |
