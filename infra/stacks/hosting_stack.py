"""Hosting de la web (React + Vite, estatica) en AWS Amplify Hosting (docs/decisiones.md #3).

Despliegue manual, sin repositorio conectado: no hay tokens de GitHub que guardar ni que
rotar. Se compila en local con los valores que imprimen los stacks y se sube el zip con
`infra/scripts/publicar_web.sh`. Si mas adelante se conecta el repositorio, se hace desde la
consola de Amplify sin tocar este stack.

Este stack no depende de ningun otro: su URL se necesita antes (CORS de la API y del bucket).
"""

from aws_cdk import CfnOutput, Stack
from aws_cdk import aws_amplify as amplify
from constructs import Construct

RAMA = "main"

# Rutas del SPA (/reportar, /municipalidad/...) vuelven a index.html; los archivos no.
_REGLA_SPA = r"</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|webp|mjs|wasm|xml|webmanifest)$)([^.]+$)/>"

_CABECERAS = """customHeaders:
  - pattern: '**'
    headers:
      - key: Strict-Transport-Security
        value: max-age=31536000; includeSubDomains
      - key: X-Content-Type-Options
        value: nosniff
      - key: X-Frame-Options
        value: DENY
      - key: Referrer-Policy
        value: strict-origin-when-cross-origin
      - key: Permissions-Policy
        value: geolocation=(self), camera=(self), microphone=()
"""


class HostingStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.app = amplify.CfnApp(
            self,
            "Web",
            name="kiritos-web",
            platform="WEB",
            description="Kiritos: mapa y chat ciudadano, y panel de la municipalidad",
            custom_rules=[
                amplify.CfnApp.CustomRuleProperty(source=_REGLA_SPA, target="/index.html", status="200"),
            ],
            custom_headers=_CABECERAS,
        )
        self.rama = amplify.CfnBranch(
            self,
            "Rama",
            app_id=self.app.attr_app_id,
            branch_name=RAMA,
            stage="PRODUCTION",
            enable_auto_build=False,
        )

        # Origen de la web, para el CORS de la API y del bucket de fotos.
        self.url = f"https://{RAMA}.{self.app.attr_default_domain}"

        CfnOutput(self, "AmplifyAppId", value=self.app.attr_app_id, description="Para publicar_web.sh")
        CfnOutput(self, "AmplifyRama", value=RAMA, description="Rama de produccion")
        CfnOutput(self, "UrlWeb", value=self.url, description="Direccion de la web")
