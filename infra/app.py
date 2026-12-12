import os

import aws_cdk as cdk

from stacks.api_stack import ApiStack
from stacks.auth_stack import AuthStack
from stacks.chat_stack import ChatStack
from stacks.data_stack import DataStack
from stacks.eventos_stack import EventosStack
from stacks.hosting_stack import HostingStack

# Region del proyecto (confirmar en AWS Settings). Cuenta tomada de las credenciales activas.
env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region="us-east-2",
)


def _lista(valor) -> list[str]:
    """Una lista del contexto, que puede venir de cdk.json (lista) o de `-c clave=a,b` (texto)."""
    if not valor:
        return []
    if isinstance(valor, str):
        return [v.strip() for v in valor.split(",") if v.strip()]
    return [str(v) for v in valor]


def _booleano(valor) -> bool:
    return str(valor).strip().lower() in ("1", "true", "si", "yes")


def crear_app(**opciones) -> cdk.App:
    """Todos los stacks. `opciones` son los de `cdk.App` (por ejemplo `outdir` o `context`)."""
    app = cdk.App(**opciones)

    # Configuracion (cdk.json "context" o `cdk deploy -c clave=valor`):
    #   modelo_id           Modelo de Bedrock. Por defecto Nova Lite bajo demanda en la Region del proyecto,
    #                       sin perfil entre Regiones (docs/decisiones.md #15-16)
    #   permitir_localhost  Permite que `npm run dev` (localhost:5173) llame a la API y suba fotos
    #   origenes_extra      Otros origenes web (por ejemplo un dominio propio), separados por comas
    modelo_id = str(app.node.try_get_context("modelo_id") or "amazon.nova-lite-v1:0")
    permitir_localhost = _booleano(app.node.try_get_context("permitir_localhost"))
    origenes_extra = _lista(app.node.try_get_context("origenes_extra"))

    # Orden logico: web y datos primero. La web no depende de nada: su URL es el origen permitido.
    hosting = HostingStack(app, "HostingStack", env=env)
    origenes_web = [
        hosting.url,
        *(["http://localhost:5173"] if permitir_localhost else []),
        *origenes_extra,
    ]

    auth = AuthStack(app, "AuthStack", env=env)
    data = DataStack(app, "DataStack", env=env, origenes_web=origenes_web)
    ApiStack(app, "ApiStack", env=env, data=data, auth=auth, origenes_web=origenes_web)
    chat = ChatStack(app, "ChatStack", env=env, data=data, auth=auth, modelo_id=modelo_id)
    EventosStack(app, "EventosStack", env=env, data=data, chat=chat)

    cdk.Tags.of(app).add("proyecto", "kiritos")
    return app


if __name__ == "__main__":
    crear_app().synth()
