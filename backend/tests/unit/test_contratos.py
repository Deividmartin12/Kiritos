"""Verifica que los modelos Pydantic coinciden con los esquemas de /contracts."""
import json
from pathlib import Path

from common.models import Clasificacion, Incidencia, Reporte

CONTRATOS = Path(__file__).resolve().parents[3] / "contracts"


def _esquema(nombre: str) -> dict:
    return json.loads((CONTRATOS / nombre).read_text())


def _comparar(modelo, nombre: str) -> None:
    contrato = _esquema(nombre)
    generado = modelo.model_json_schema()
    assert set(generado["properties"]) == set(contrato["properties"])
    assert set(generado.get("required", [])) == set(contrato["required"])
    for campo, definicion in contrato["properties"].items():
        if "enum" in definicion:
            gen = generado["properties"][campo]
            valores = gen.get("enum") or gen.get("anyOf", [{}])[0].get("enum")
            assert set(valores) == set(definicion["enum"]), campo


def test_clasificacion_coincide_con_contrato():
    _comparar(Clasificacion, "clasificacion.schema.json")


def test_reporte_coincide_con_contrato():
    _comparar(Reporte, "reporte.schema.json")


def test_incidencia_coincide_con_contrato():
    _comparar(Incidencia, "incidencia.schema.json")
