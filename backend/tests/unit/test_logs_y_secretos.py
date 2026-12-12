"""Logs sin datos personales y repositorio sin secretos."""
import logging
import re
from pathlib import Path

import pytest

from common.logging import configurar_logs

RAIZ = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def restaurar_logs():
    """Deja el logging como estaba: estos tests cambian niveles globales."""
    nombres = ["", "boto3", "botocore", "urllib3", "s3transfer"]
    antes = {n: logging.getLogger(n).level for n in nombres}
    yield
    for n, nivel in antes.items():
        logging.getLogger(n).setLevel(nivel)


def nivel(nombre=""):
    return logging.getLogger(nombre).level


def test_nivel_por_defecto_es_info(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    configurar_logs()
    assert nivel() == logging.INFO


@pytest.mark.parametrize("valor", ["", "ruidoso", "42", "trace"])
def test_un_nivel_invalido_cae_a_info(monkeypatch, valor):
    monkeypatch.setenv("LOG_LEVEL", valor)
    configurar_logs()
    assert nivel() == logging.INFO


@pytest.mark.parametrize("valor", ["debug", "DEBUG", "Warning", "error"])
def test_acepta_niveles_en_cualquier_mayuscula(monkeypatch, valor):
    monkeypatch.setenv("LOG_LEVEL", valor)
    configurar_logs()
    assert nivel() == getattr(logging, valor.upper())


def test_las_librerias_de_aws_nunca_bajan_de_warning_ni_con_debug(monkeypatch):
    """En DEBUG escriben el contenido de cada peticion: direcciones, textos, claves."""
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    configurar_logs()
    assert nivel() == logging.DEBUG
    for nombre in ("boto3", "botocore", "urllib3", "s3transfer"):
        assert nivel(nombre) == logging.WARNING


def test_si_se_pide_un_nivel_mas_alto_las_librerias_lo_siguen(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    configurar_logs()
    assert nivel("botocore") == logging.ERROR


def test_es_seguro_llamarla_varias_veces(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    configurar_logs()
    configurar_logs()
    assert nivel() == logging.INFO


# --- Secretos ---------------------------------------------------------------------------

PATRONES_DE_SECRETO = {
    "clave de acceso de AWS": r"\b(AKIA|ASIA)[0-9A-Z]{12,}\b",
    "clave secreta asignada": r"""(?i)secret[_-]?access[_-]?key["']?\s*[:=]\s*["'][^"']+["']""",
    "contrasena asignada": r"""(?i)\bpassword["']?\s*[:=]\s*["'][^"']{3,}["']""",
    "token o api key asignado": r"""(?i)\b(api[_-]?key|token)["']?\s*[:=]\s*["'][A-Za-z0-9_\-]{16,}["']""",
    "llave privada": r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----",
    "token de GitHub o Slack": r"\b(ghp_[A-Za-z0-9]{20,}|xox[bp]-[A-Za-z0-9-]{10,})\b",
}
CARPETAS_DE_CODIGO = ["backend/functions", "backend/common", "scripts", "infra", ".github"]
EXTENSIONES = {".py", ".json", ".yml", ".yaml", ".toml", ".md", ".sh", ".txt", ".ts", ".tsx"}


def archivos_de_codigo():
    for carpeta in CARPETAS_DE_CODIGO:
        base = RAIZ / carpeta
        if not base.exists():
            continue
        for archivo in base.rglob("*"):
            partes = set(archivo.parts)
            if partes & {"__pycache__", ".venv", "node_modules", "cdk.out"}:
                continue
            if archivo.is_file() and archivo.suffix in EXTENSIONES:
                yield archivo


def test_hay_codigo_que_revisar():
    assert sum(1 for _ in archivos_de_codigo()) > 20  # El escaneo no es vacio


@pytest.mark.parametrize("nombre", PATRONES_DE_SECRETO)
def test_el_codigo_no_contiene_secretos(nombre):
    patron = re.compile(PATRONES_DE_SECRETO[nombre])
    hallazgos = [
        str(a.relative_to(RAIZ))
        for a in archivos_de_codigo()
        if patron.search(a.read_text(errors="ignore"))
    ]
    assert hallazgos == [], f"Posible {nombre} en: {hallazgos}"


def test_el_patron_de_claves_de_aws_si_detecta_una_clave():
    """Comprueba que el escaneo funciona: una clave con el formato real se detectaria."""
    falsa = "AKIA" + "ABCDEFGHIJKLMNOP"
    assert re.search(PATRONES_DE_SECRETO["clave de acceso de AWS"], f'clave = "{falsa}"')
    assert re.search(PATRONES_DE_SECRETO["contrasena asignada"], 'password = "hunter22"')


def test_los_archivos_env_reales_se_ignoran_y_solo_se_versiona_el_ejemplo():
    gitignore = (RAIZ / ".gitignore").read_text().splitlines()
    assert ".env" in gitignore and ".env.*" in gitignore and "!.env.example" in gitignore


def test_el_ejemplo_de_variables_del_frontend_no_trae_valores_reales():
    ejemplo = (RAIZ / "frontend" / ".env.example").read_text()
    asignaciones = [
        linea for linea in ejemplo.splitlines() if "=" in linea and not linea.startswith("#")
    ]
    con_valor = {
        linea.split("=", 1)[0]: linea.split("=", 1)[1]
        for linea in asignaciones
        if linea.split("=", 1)[1].strip()
    }
    # Solo la Region, que es publica. Todo lo demas se deja vacio.
    assert set(con_valor) <= {"VITE_AWS_REGION"}


def test_las_credenciales_de_las_pruebas_son_valores_de_relleno():
    conftest = (RAIZ / "backend" / "tests" / "conftest.py").read_text()
    valores = re.findall(r'setenv\("AWS_(?:ACCESS_KEY_ID|SECRET_ACCESS_KEY)", "([^"]+)"\)', conftest)
    assert valores and set(valores) == {"testing"}
