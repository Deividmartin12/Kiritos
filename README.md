# Reporte de incidencias (inundacion, atoro)

Monorepo: `frontend/` (React + Vite + TypeScript), `backend/` (Python, Lambda), `infra/` (AWS CDK en Python), `contracts/` (esquemas compartidos), `diagrams/` y `docs/`.

Region del proyecto: us-east-2 (confirmar en AWS Settings).

## Levantar el proyecto en local

Requisitos: Node 22+, [uv](https://docs.astral.sh/uv/) y Python 3.14 (uv lo descarga si falta).

### Backend (API REST local)

```bash
cd backend
uv sync --extra api --extra dev
uv run uvicorn dev_server:app --port 8000
```

La API queda en <http://localhost:8000> (documentación interactiva en `/docs`).

`dev_server.py` es solo para desarrollo: usa DynamoDB simulado (moto) con 5 incidencias de ejemplo, trata a todos como personal de la municipalidad (sin login) y no toca AWS. Los datos se pierden al detenerlo. Los cambios que haces desde el panel se guardan mientras el servidor siga corriendo.

### Chat en local (WebSocket)
```bash
cd backend
uv run python dev_chat.py            # chat en ws://127.0.0.1:8765 y la API en http://localhost:8000
uv run python dev_chat.py --demo     # cuatro conversaciones de ejemplo y sale
```
Ejecuta el chat real con DynamoDB y S3 simulados (moto) y con un modelo y un servicio de lugares simulados. Comparte la base con la API, así que lo que se reporta por el chat aparece en el mapa. La identidad la elige quien conecta (`?identidad=ana&tipo=cuenta`). Si ya corre `uvicorn dev_server:app` en el puerto 8000, `dev_chat.py` lo avisa y no levanta su API: ese servidor tiene su propia base, y los reportes del chat no aparecerían en él. Detén uno de los dos, o usa `--puerto-api` para otro puerto (o `--sin-api` si solo quieres el chat). Los datos se pierden al detenerlo. La foto se sube por HTTP a `POST /subir` del mismo servidor, que imita la política de S3 (tipo, tamaño, expiración; no verifica la firma). El WebSocket está escrito con la librería estándar, solo para desarrollo.

**Con Bedrock real.** Por defecto el modelo es simulado. Para que el interpretador y el clasificador llamen a Bedrock en AWS:

```bash
uv run python dev_chat.py --bedrock-real                 # usa amazon.nova-lite-v1:0 (el mismo modelo del despliegue)
uv run python dev_chat.py --bedrock-real <MODELO_O_PERFIL_ID>
```

Usa las credenciales de AWS de tu equipo (`AWS_PROFILE` o el perfil `default`) y la región `us-east-2`. Al arrancar hace una llamada mínima para fallar de inmediato si no hay acceso. Cada mensaje del chat llama al modelo y **tiene costo**; el texto y las fotos que envíes salen a AWS. DynamoDB, S3 y el servicio de lugares siguen simulados, así que la dirección escrita no se geocodifica de verdad.

**Con Amazon Location real.** La pantalla de ubicación del chat busca calles y números con Amazon Location Service a través de la API (`/publico/lugares/buscar` y `/inversa`). Por defecto en local responde con unas pocas direcciones de Lima. Con `--lugares-real` consulta el servicio de verdad (con costo) y también lo usa el chat para afinar la dirección. Se combina con `--bedrock-real`.

Para que el chat de la página use este servidor, pon en `frontend/.env` `VITE_WS_URL=ws://127.0.0.1:8765`. Con `VITE_WS_URL` vacío el chat es una simulación dentro del navegador, sin backend. La identidad local se guarda en `localStorage` (`kiritos_identidad`).

**Avisos en vivo al panel.** El mismo servidor atiende al panel de la municipalidad con `?canal=panel`. Un hilo lee el Stream simulado de `Incidencias` con la lógica de la Lambda Notificar, así que un reporte enviado por el chat aparece en `/municipalidad/gestion` sin recargar, con una notificación. En `frontend/.env.local` define `VITE_API_URL=http://127.0.0.1:8000` y `VITE_WS_URL=ws://127.0.0.1:8765`.

### Frontend

```bash
cd frontend
npm ci
cp .env.example .env
```

Para que el frontend use la API local, edita `frontend/.env` y deja:

```
VITE_API_URL=http://localhost:8000
```

Deja vacías las variables `VITE_COGNITO_*` (sin Cognito no hay login). Luego:

```bash
npm run dev
```

Abre <http://localhost:5173>:

Las pantallas se separan por tipo de usuario:

| Ruta | Quién | Pantalla |
|---|---|---|
| `/` | Ciudadano (sin login) | Mapa con los riesgos cercanos ("Usar mi ubicación") |
| `/reportar` | Ciudadano (sin login) | Chat de reporte |
| `/municipalidad/login` | Trabajador de la municipalidad | Acceso: clave, código MFA y validación del grupo |
| `/municipalidad/gestion` | Trabajador de la municipalidad | Gestión: lista y mapa, estado y prioridad |
| `/municipalidad/dashboard` | Trabajador de la municipalidad | Dashboard de toda la gestión |

Hay un solo rol: el grupo de Cognito `municipalidad`. Al iniciar sesión, una cuenta sin ese grupo se rechaza. Todos los trabajadores ven la gestión y el dashboard. La API vuelve a comprobar el grupo en cada ruta `/admin`. Las rutas antiguas (`/municipalidad/operador` y `/municipalidad/gerente`) redirigen a las nuevas. Las cuentas no se gestionan desde la app: se crean en la consola o la CLI de Cognito (ver abajo).

En local el servidor de desarrollo trata a todos como trabajadores de la municipalidad y no hay login.

Si dejas `VITE_API_URL` vacío, el frontend funciona solo con datos de demostración, sin backend.

### Pruebas y revisión

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm run lint && npm run build
```

### Contra AWS

`dev_server.py` y `dev_chat.py` no se despliegan. La infraestructura de AWS (Cognito, DynamoDB, S3, las APIs REST y WebSocket, las Lambdas y Amplify Hosting) está en `infra/`, con CDK en Python. Ver [`infra/README.md`](infra/README.md) para desplegar y publicar la web.

### Mapa

Todos los mapas usan MapLibre GL con teselas vectoriales de [OpenFreeMap](https://openfreemap.org) (gratis, sin clave). Para usar otro proveedor, por ejemplo Amazon Location Service, define en `frontend/.env` la URL de su estilo en `VITE_MAP_STYLE_URL` y, si su tipografía es distinta, `VITE_MAP_FONT`. Los mapas muestran la atribución que exige el proveedor.

MapLibre carga su worker desde `public/maplibre/`. `npm run dev` y `npm run build` copian esos archivos solos (`scripts/copiar-worker-maplibre.mjs`); si arrancas Vite de otra forma, ejecuta antes `node scripts/copiar-worker-maplibre.mjs`.

## Login con Cognito (personal de la municipalidad)

`infra/stacks/auth_stack.py` define el User Pool de Cognito: sin auto-registro, MFA obligatorio con app autenticadora (TOTP, sin SMS), contraseña de 12+ caracteres y un solo grupo, `municipalidad`. El pool tiene protección contra borrado.

### Crear el pool

Requiere credenciales de AWS (`aws login --profile <perfil>`) y Node para la CLI de CDK.

```bash
cd infra
uv venv && uv pip install -r requirements.txt
export AWS_PROFILE=<perfil>
npx aws-cdk@2 bootstrap          # solo la primera vez en la cuenta y Región
npx aws-cdk@2 deploy AuthStack   # usa .venv: ver nota abajo
```

`cdk.json` ejecuta `python3 app.py`; actívalo con `source .venv/bin/activate` antes de `deploy`. Al terminar, `deploy` imprime `UserPoolId` y `UserPoolClientId`. Cópialos en `frontend/.env`:

```
VITE_COGNITO_USER_POOL_ID=<UserPoolId>
VITE_COGNITO_CLIENT_ID=<UserPoolClientId>
```

### Crear la cuenta de un trabajador

```bash
POOL=<UserPoolId>
aws cognito-idp admin-create-user --user-pool-id $POOL --username persona@correo.com \
  --user-attributes Name=email,Value=persona@correo.com Name=email_verified,Value=true
aws cognito-idp admin-add-user-to-group --user-pool-id $POOL --username persona@correo.com --group-name municipalidad
```

Cognito envía una clave temporal al correo. En `/municipalidad/login` la persona entra con ella, elige su clave, registra la app autenticadora con la clave que se muestra y desde entonces entra con clave y código. Una cuenta sin el grupo `municipalidad` se rechaza. Para quitar el acceso a alguien: `aws cognito-idp admin-disable-user` (no puede entrar) seguido de `admin-user-global-sign-out` (cierra sus sesiones), o `admin-delete-user`.

### Migrar desde los grupos `operador` y `gerente`
Al desplegar este `AuthStack`, CloudFormation borra los grupos `operador` y `gerente` y crea `municipalidad`. Las cuentas no se borran, pero quedan sin grupo y no pueden entrar hasta que las agregues al nuevo:
```bash
POOL=<UserPoolId>
# Antes de desplegar: guarda quién estaba en cada grupo
for g in operador gerente; do
  aws cognito-idp list-users-in-group --user-pool-id $POOL --group-name $g \
    --query 'Users[].Username' --output text
done > personal.txt
# Despues de desplegar: agrega a cada una al grupo nuevo
for u in $(cat personal.txt); do
  aws cognito-idp admin-add-user-to-group --user-pool-id $POOL --username "$u" --group-name municipalidad
done
```
Las sesiones abiertas conservan el token con los grupos antiguos hasta que vence (1 h). Con ese token la API responde 403: basta con volver a iniciar sesión.
