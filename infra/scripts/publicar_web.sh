#!/usr/bin/env bash
# Compila el frontend con las salidas de los stacks desplegados y lo publica en Amplify Hosting.
#
#   infra/scripts/publicar_web.sh
#
# Requiere: AWS CLI con credenciales del proyecto, Node, y los stacks ya desplegados
# (HostingStack, AuthStack, ApiStack y ChatStack). Los valores VITE_* son publicos: terminan en
# el JavaScript del navegador. No se escribe ningun archivo .env.
set -euo pipefail

REGION="${AWS_REGION:-us-east-2}"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FRONTEND="$RAIZ/frontend"

salida() {  # salida <stack> <nombre de la salida>
  aws cloudformation describe-stacks --region "$REGION" --stack-name "$1" \
    --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue | [0]" --output text
}

APP_ID="$(salida HostingStack AmplifyAppId)"
RAMA="$(salida HostingStack AmplifyRama)"
export VITE_AWS_REGION="$REGION"
export VITE_API_URL="$(salida ApiStack ApiUrl)"
export VITE_WS_URL="$(salida ChatStack WsUrl)"
export VITE_COGNITO_USER_POOL_ID="$(salida AuthStack UserPoolId)"
export VITE_COGNITO_CLIENT_ID="$(salida AuthStack UserPoolClientId)"

for v in APP_ID RAMA VITE_API_URL VITE_WS_URL VITE_COGNITO_USER_POOL_ID VITE_COGNITO_CLIENT_ID; do
  if [[ -z "${!v}" || "${!v}" == "None" ]]; then
    echo "Falta $v: despliega antes los stacks (ver infra/README.md)." >&2
    exit 1
  fi
done

echo "Compilando el frontend..."
(cd "$FRONTEND" && npm ci --silent && npm run build --silent)

# Carpeta temporal: `zip` no acepta un archivo vacio ya creado (lo que deja `mktemp`).
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
ZIP="$TMP/web.zip"
(cd "$FRONTEND/dist" && zip -qr "$ZIP" .)

echo "Subiendo a Amplify ($APP_ID, rama $RAMA)..."
read -r JOB URL < <(aws amplify create-deployment --region "$REGION" --app-id "$APP_ID" \
  --branch-name "$RAMA" --query '[jobId, zipUploadUrl]' --output text)
curl --fail --silent --show-error -X PUT -H "Content-Type: application/zip" \
  --upload-file "$ZIP" "$URL"
aws amplify start-deployment --region "$REGION" --app-id "$APP_ID" --branch-name "$RAMA" \
  --job-id "$JOB" --output text --query 'jobSummary.status' >/dev/null

echo -n "Publicando"
while :; do
  ESTADO="$(aws amplify get-job --region "$REGION" --app-id "$APP_ID" --branch-name "$RAMA" \
    --job-id "$JOB" --query 'job.summary.status' --output text)"
  case "$ESTADO" in
    SUCCEED) echo; echo "Listo: $(salida HostingStack UrlWeb)"; exit 0 ;;
    FAILED|CANCELLED) echo; echo "La publicacion termino en $ESTADO (job $JOB)." >&2; exit 1 ;;
    *) echo -n "."; sleep 5 ;;
  esac
done
