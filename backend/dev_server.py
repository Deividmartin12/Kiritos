"""Servidor LOCAL para desarrollo. No se despliega.

Usa DynamoDB simulado (moto) con datos de ejemplo y trata a todas las llamadas como trabajador de
la municipalidad, asi que no hay AWS ni login. Los datos se pierden al detenerlo.

    uv run uvicorn dev_server:app --port 8000
"""
import os
from datetime import UTC, datetime, timedelta

# Credenciales falsas: moto nunca toca AWS, pero boto3 exige que existan.
os.environ.update(
    AWS_ACCESS_KEY_ID="local", AWS_SECRET_ACCESS_KEY="local", AWS_DEFAULT_REGION="us-east-2"
)
os.environ.pop("AWS_PROFILE", None)

import boto3
from fastapi.middleware.cors import CORSMiddleware
from moto import mock_aws

from common import geohash
from common.auth import Usuario
from common.models import Atencion, Clasificacion, Incidencia, Reporte
from common.repositorios.esquemas import TABLAS
from common.repositorios.incidencias import RepositorioIncidencias
from common.repositorios.reportes import RepositorioReportes
from functions.api_rest import dependencias
from functions.api_rest.main import app

_moto = mock_aws()
_moto.start()
_db = boto3.resource("dynamodb", region_name="us-east-2")
for _nombre, _definicion in TABLAS.items():
    _db.create_table(TableName=_nombre, **_definicion)

_incidencias = RepositorioIncidencias(_db.Table("Incidencias"))
_reportes = RepositorioReportes(_db.Table("Reportes"))

_ahora = datetime.now(UTC)
_EJEMPLOS = [
    # id, tipo, severidad, entidad que la atiende (None = pendiente; "municipalidad" o un
    # tercero), lat, lon, personas, minutos desde el ultimo reporte
    ("inc-001", "inundacion", "alta", "Bomberos Cía. N.º 27", -12.0431, -77.0282, 5, 5),
    ("inc-002", "atoro", "media", None, -12.1211, -77.0282, 2, 20),
    ("inc-003", "inundacion", "baja", "municipalidad", -11.9820, -77.0056, 1, 45),
    ("inc-004", "otro", "media", None, -12.0565, -77.1182, 3, 12),
    ("inc-005", "inundacion", "alta", "INDECI Lambayeque", -12.1690, -77.0211, 4, 300),
]
for _id, _tipo, _sev, _quien, _lat, _lon, _n, _min in _EJEMPLOS:
    _ultimo = _ahora - timedelta(minutes=_min)
    _est = "pendiente" if _quien is None else "atendido"
    _atencion = None if _quien is None else Atencion(
        responsable="municipalidad" if _quien == "municipalidad" else "tercero",
        entidad=None if _quien == "municipalidad" else _quien,
        por="dev-personal", fecha=_ultimo,
    )
    _incidencias.crear(
        Incidencia(
            id=_id, tipo=_tipo, severidad=_sev, prioridad=_sev, num_reportes=_n, num_personas=_n,
            con_foto=_n > 1, lat=_lat, lon=_lon, geohash=geohash.encode(_lat, _lon), estado=_est,
            creada=_ultimo - timedelta(minutes=30), ultimo_reporte=_ultimo, atencion=_atencion,
        )
    )
    for _k in range(_n):
        _reportes.guardar(
            Reporte(
                id=f"{_id}-r{_k}", incidencia_id=_id, identidad=f"persona-{_k}",
                tipo_identidad="invitado", descripcion=f"Reporte {_k + 1} de ejemplo ({_tipo})",
                lat=_lat, lon=_lon, geohash=geohash.encode(_lat, _lon), fecha=_ultimo - timedelta(minutes=_k),
                clasificacion=Clasificacion(tipo=_tipo, severidad=_sev, confianza=0.9),
            )
        )

from dev_simulados import LugaresSimulados

_lugares = LugaresSimulados()
app.dependency_overrides[dependencias.cliente_lugares] = lambda: _lugares


class _FotosLocales:
    """El S3 de moto vive dentro de este proceso y el navegador no puede pedirle nada: en local la
    foto viaja dentro de la respuesta (URL `data:`). En AWS es una URL prefirmada de S3."""

    def url(self, clave: str | None) -> str | None:
        import base64

        from functions.api_rest.fotos import FirmadorFotos

        bucket = os.environ.get("BUCKET_FOTOS")  # Lo fija dev_chat; uvicorn solo no tiene fotos
        if not bucket or FirmadorFotos(bucket).url(clave) is None:
            return None
        try:
            objeto = boto3.client("s3", region_name="us-east-2").get_object(Bucket=bucket, Key=clave)
        except Exception:  # noqa: BLE001 - foto ausente en el S3 simulado
            return None
        datos = base64.b64encode(objeto["Body"].read()).decode()
        return f"data:{objeto.get('ContentType', 'image/jpeg')};base64,{datos}"


app.dependency_overrides[dependencias.firmador_fotos] = _FotosLocales
app.dependency_overrides[dependencias.repo_incidencias] = lambda: _incidencias
app.dependency_overrides[dependencias.repo_reportes] = lambda: _reportes
app.dependency_overrides[dependencias.usuario_actual] = lambda: Usuario(
    "dev-personal", frozenset({"municipalidad"})
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
