"""Empaquetado de las Lambdas desde `backend/`, sin Docker.

Cada Lambda lleva `common/`, su(s) carpeta(s) de `functions/` y sus dependencias. Las
dependencias salen de `backend/uv.lock` (versiones fijas) y se instalan con `uv` para Linux
ARM64 y Python 3.14, sin importar el sistema de quien hace el deploy. Solo se aceptan wheels
(`--only-binary`): nunca se compila nada en la maquina local.

`boto3` no se incluye: la Lambda usa el que trae el runtime. Si el backend pasa a necesitar una
version mas nueva, agregarlo a las dependencias de `backend/pyproject.toml`.

Requiere `uv` en el PATH. El hash del asset se calcula sobre los fuentes, el lock y este archivo,
asi que el paquete solo cambia (y la Lambda solo se actualiza) cuando algo de eso cambia.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

import jsii
from aws_cdk import AssetHashType, BundlingOptions, DockerImage, Duration, ILocalBundling, RemovalPolicy
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

RAIZ_BACKEND = Path(__file__).resolve().parent.parent / "backend"

PLATAFORMA = "aarch64-manylinux2014"  # Lambda ARM64 (Graviton): mas barata que x86
VERSION_PYTHON = "3.14"
RUNTIME = lambda_.Runtime.PYTHON_3_14
ARQUITECTURA = lambda_.Architecture.ARM_64

# Siempre se incluyen: codigo comun y el paquete `functions` (su __init__).
_BASE = ("common",)
_IGNORAR = shutil.ignore_patterns("__pycache__", "*.pyc")


def _archivos(carpeta: Path) -> list[Path]:
    return sorted(
        p for p in carpeta.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )


def _huella(paquetes: Sequence[str], extras: Sequence[str]) -> str:
    h = hashlib.sha256()
    for dato in (PLATAFORMA, VERSION_PYTHON, ",".join(sorted(extras))):
        h.update(dato.encode())
    h.update((RAIZ_BACKEND / "uv.lock").read_bytes())
    h.update(Path(__file__).read_bytes())
    for relativo in (*_BASE, *sorted(paquetes)):
        for archivo in _archivos(RAIZ_BACKEND / relativo):
            h.update(str(archivo.relative_to(RAIZ_BACKEND)).encode())
            h.update(archivo.read_bytes())
    h.update((RAIZ_BACKEND / "functions" / "__init__.py").read_bytes())
    return h.hexdigest()


@jsii.implements(ILocalBundling)
class _Empaquetador:
    def __init__(self, paquetes: Sequence[str], extras: Sequence[str]) -> None:
        self._paquetes = tuple(paquetes)
        self._extras = tuple(extras)

    def try_bundle(self, output_dir: str, options: BundlingOptions) -> bool:
        uv = shutil.which("uv")
        if uv is None:
            raise RuntimeError(
                "Falta `uv` en el PATH: se usa para empaquetar las Lambdas sin Docker "
                "(https://docs.astral.sh/uv/)."
            )
        salida = Path(output_dir)
        # La CLI de CDK define FORCE_COLOR=0 y uv lo toma como "con color": sin esto, `uv export`
        # mete codigos ANSI en la lista de dependencias y `uv pip install` no la entiende.
        entorno = {k: v for k, v in os.environ.items() if k not in ("FORCE_COLOR", "CLICOLOR_FORCE")}
        entorno["NO_COLOR"] = "1"
        exportar = [uv, "export", "--project", str(RAIZ_BACKEND), "--locked", "--no-dev",
                    "--no-hashes", "--no-emit-project", "--quiet"]
        exportar += [f"--extra={e}" for e in self._extras]
        requisitos = subprocess.run(
            exportar, check=True, capture_output=True, text=True, cwd=RAIZ_BACKEND, env=entorno
        ).stdout
        if requisitos.strip():
            # Por archivo y no por stdin: la CLI de CDK ejecuta la app con stdin cerrado.
            with tempfile.NamedTemporaryFile("w", suffix=".txt") as archivo:
                archivo.write(requisitos)
                archivo.flush()
                subprocess.run(
                    [uv, "pip", "install", "--quiet", "--python-platform", PLATAFORMA,
                     "--python-version", VERSION_PYTHON, "--only-binary", ":all:", "--no-deps",
                     "--target", str(salida), "-r", archivo.name],
                    check=True, stdin=subprocess.DEVNULL, env=entorno,
                )
        for relativo in (*_BASE, *self._paquetes):
            shutil.copytree(RAIZ_BACKEND / relativo, salida / relativo, ignore=_IGNORAR, dirs_exist_ok=True)
        shutil.copy2(RAIZ_BACKEND / "functions" / "__init__.py", salida / "functions" / "__init__.py")
        return True


def crear_funcion(
    scope: Construct,
    id: str,
    *,
    handler: str,
    paquetes: Sequence[str],
    extras: Sequence[str] = (),
    memoria: int = 512,
    timeout: Duration = Duration.seconds(15),
    entorno: dict[str, str] | None = None,
    descripcion: str | None = None,
) -> lambda_.Function:
    """Una Lambda de Python 3.14 en ARM64 con el codigo de `backend/` y logs a 1 mes.

    `paquetes` son las carpetas de `backend/` que necesita (por ejemplo `functions/chat_ws`);
    `common/` va siempre. `extras` son los grupos opcionales de `pyproject.toml` (`api`,
    `autorizador`).
    """
    codigo = lambda_.Code.from_asset(
        str(RAIZ_BACKEND),
        asset_hash_type=AssetHashType.CUSTOM,
        asset_hash=_huella(paquetes, extras),
        bundling=BundlingOptions(
            # Solo se usaria sin `uv`, y en ese caso se falla antes con un mensaje claro.
            image=DockerImage.from_registry("public.ecr.aws/sam/build-python3.14"),
            local=_Empaquetador(paquetes, extras),
        ),
    )
    logs_funcion = logs.LogGroup(
        scope, f"{id}Logs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
    )
    return lambda_.Function(
        scope,
        id,
        runtime=RUNTIME,
        architecture=ARQUITECTURA,
        handler=handler,
        code=codigo,
        memory_size=memoria,
        timeout=timeout,
        environment={"LOG_LEVEL": "INFO", **(entorno or {})},
        description=descripcion,
        log_group=logs_funcion,
    )


def preparar_rutas() -> None:
    """Hace importable `backend/common` para leer los esquemas de las tablas."""
    ruta = str(RAIZ_BACKEND)
    if ruta not in sys.path:
        sys.path.insert(0, ruta)
