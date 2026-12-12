# Infraestructura (AWS CDK en Python)

Todo en la Región del proyecto, **us-east-2**. Confírmala en AWS Settings > View all projects > Overview > Additional Info > Region.

| Stack | Qué crea |
|---|---|
| `HostingStack` | App de Amplify Hosting (web estática, rama `main`, despliegue manual) |
| `AuthStack` | User Pool de Cognito del personal, cliente web y grupo `municipalidad` |
| `DataStack` | Tablas DynamoDB (`Incidencias` con Stream, `Reportes`, `Conversaciones`, `Conexiones`, `Limites`) y bucket de fotos |
| `ApiStack` | HTTP API + Lambda FastAPI. `/publico` abierto (incluye `/publico/lugares`, la búsqueda de calles con Amazon Location, con su propio límite de peticiones); `/admin` y `/ciudadano` con el ID token de Cognito |
| `ChatStack` | WebSocket API + Lambda del chat + Lambda autorizadora |
| `EventosStack` | Stream de `Incidencias` → Lambda Notificar → WebSocket, con cola de avisos fallidos |

Las claves e índices de las tablas salen de `backend/common/repositorios/esquemas.py`, igual que en las pruebas del backend. Si cambias un esquema, el infra cambia con él.

## Requisitos

- Credenciales del proyecto: `aws login` (o `AWS_PROFILE=<perfil>`).
- Node (para la CLI de CDK, con `npx`).
- [`uv`](https://docs.astral.sh/uv/). Empaqueta las Lambdas sin Docker: instala wheels de Linux ARM64 para Python 3.14 a partir de `backend/uv.lock`.

```bash
cd infra
uv venv && uv pip install -r requirements.txt -r requirements-dev.txt
source .venv/bin/activate
```

## Antes del primer despliegue

1. **Modelo de Bedrock.** `cdk.json` usa `amazon.nova-lite-v1:0`, bajo demanda en us-east-2: no sale de la Región, como exige el proyecto (`docs/decisiones.md` #15). Acepta imágenes y no requiere formulario de uso. Para cambiarlo: `-c modelo_id=<id>`. Un perfil `us.*` o `global.*` puede procesar en otras Regiones y el plan del proyecto no admite funciones entre Regiones.
2. **`AuthStack` ya desplegado.** Si ya lo desplegaste antes, este despliegue borra los grupos `operador` y `gerente`. Antes, guarda quién estaba en cada uno (ver "Migrar desde los grupos" en el README principal).
3. **Rol de API Gateway para CloudWatch.** `ChatStack` configura en la cuenta el rol con el que API Gateway escribe los logs de acceso del WebSocket (`AWS::ApiGateway::Account`). Sin él la etapa WebSocket no se crea. Es un ajuste único por cuenta y Región: borrar el stack no lo quita.

## Desplegar

```bash
npx aws-cdk@2 bootstrap aws://<cuenta>/us-east-2   # solo la primera vez
npx aws-cdk@2 synth --strict                       # falla con cualquier aviso
npx aws-cdk@2 diff                                 # revisa antes de desplegar
npx aws-cdk@2 deploy --all
```

`DataStack` tiene protección contra eliminación, y sus tablas de datos (`Incidencias`, `Reportes`) y el bucket se conservan aunque se borre el stack.

Para probar el frontend en local (`npm run dev`) contra AWS, añade `-c permitir_localhost=true` al `deploy`. Eso agrega `http://localhost:5173` al CORS de la API y del bucket. Un dominio propio va en `-c origenes_extra=https://mi.dominio`.

## Publicar la web

```bash
infra/scripts/publicar_web.sh
```

Lee las salidas de los stacks (`VITE_API_URL`, `VITE_WS_URL`, Cognito), compila el frontend y lo sube a Amplify. No escribe ningún `.env`. Al terminar imprime la URL.

## Pruebas

```bash
cd infra && .venv/bin/python -m pytest -q tests
```

Sintetizan los seis stacks (sin desplegar) y comprueban, entre otras cosas, que las tablas coinciden con el backend, que solo `/publico` es abierto, que los permisos IAM son los que el código usa, que el WebSocket no registra la URL (donde viaja el token del panel) y que las tablas con datos tienen recuperación a un punto en el tiempo.

## Costos

Todo es de pago por uso. Sin tráfico, el costo fijo es casi cero: no hay servidores ni capacidad reservada. Lo que crece con el uso:

- **Bedrock**: cada reporte clasificado es una llamada multimodal. Es lo más caro por reporte.
- **Location Service**: cada dirección escrita en el chat y cada búsqueda en la pantalla de ubicación se geocodifican con `IntendedUse=Storage`, que cuesta más que una consulta simple (`docs/decisiones.md` #22). La dirección del GPS usa `ReverseGeocode` con `SingleUse`. La ruta `/publico/lugares/*` es abierta (el invitado no tiene token) y la limita la etapa a 10 peticiones por segundo (ráfaga de 20) para acotar el gasto. No hay WAF: si se necesita un límite por IP, hay que añadirlo.
- **API Gateway, Lambda y DynamoDB**: por petición. La recuperación a un punto en el tiempo de `Incidencias` y `Reportes` cobra por GB guardado.
- **CloudWatch Logs**: 30 días de retención en todos los grupos.

Si tienes un límite de gasto en AWS Settings > Billing y se alcanza, el proyecto se pausa. Un "Access Denied" repentino en algo que antes funcionaba suele venir de ahí.

## Limpiar

```bash
npx aws-cdk@2 destroy EventosStack ChatStack ApiStack HostingStack
```

`DataStack` y `AuthStack` tienen datos y protección contra borrado: no se eliminan con `destroy`. Si de verdad quieres borrarlos, desactiva la protección en la consola (stack, tablas y User Pool) y vacía el bucket antes.

## Seguridad: decisiones y pendientes

- **El token del panel viaja en la URL del WebSocket**, porque el navegador no puede mandar cabeceras al abrirlo. Los logs de acceso no guardan la URL ni el id de conexión. El autorizador nunca registra el token. El token dura 1 h.
- **Invitados.** El id de invitado lo genera el navegador y no prueba nada. Sirve para retomar la conversación, no para autenticar. Quien inventa ids esquiva el límite por persona. Lo frenan el límite de mensajes de la etapa y el de la Lambda. API Gateway WebSocket no admite WAF.
- **Pendiente: límite de concurrencia de la Lambda del chat.** Sin él, un ataque puede consumir la concurrencia de toda la cuenta. Se define con `reserved_concurrent_executions` cuando haya datos de uso. Las cuentas nuevas tienen una cuota baja que lo impide.
- **Pendiente: retención de las fotos** (`docs/decisiones.md` #18).
