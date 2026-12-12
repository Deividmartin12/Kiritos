"""Prueba el clasificador con los casos de scripts/casos_prueba.json.

Uso (desde backend/):  uv run python ../scripts/probar_clasificacion.py
Variables: MODELO_ID, AWS_REGION (por defecto us-east-2), AWS_PROFILE,
SOLO (texto: ejecuta unicamente los casos cuyo id lo contenga).
Cada caso tiene: foto (archivo en imagenes_prueba o null), descripcion, tipo esperado
(null = sin etiqueta) y, opcionalmente, conflicto esperado.
"""
import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend"))

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from functions.chat_ws.clasificador import ClasificacionInvalida, clasificar

MODELO_ID = os.environ.get("MODELO_ID", "us.amazon.nova-2-lite-v1:0")
REGION = os.environ.get("AWS_REGION", "us-east-2")


def main() -> None:
    cliente = boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        config=Config(retries={"mode": "adaptive", "max_attempts": 8}),
    )
    casos = json.loads((RAIZ / "scripts" / "casos_prueba.json").read_text())
    if filtro := os.environ.get("SOLO"):
        casos = [c for c in casos if filtro in c["id"]]
    print(f"Modelo: {MODELO_ID} | Region: {REGION} | Casos: {len(casos)}\n")
    aciertos = total = tok_in = tok_out = 0
    for caso in casos:
        foto = None
        if caso["foto"]:
            foto = (RAIZ / "scripts" / "imagenes_prueba" / caso["foto"]).read_bytes()
        t0 = time.time()
        try:
            c, uso = clasificar(foto, caso["descripcion"], modelo_id=MODELO_ID, cliente=cliente)
        except ClasificacionInvalida as e:
            print(f"ERR  {caso['id']}: formato invalido: {e}")
            continue
        except ClientError as e:
            err = e.response["Error"]
            print(f"ERR  {caso['id']}: {err['Code']}: {err['Message'][:140]}")
            continue
        tok_in += uso.get("inputTokens", 0)
        tok_out += uso.get("outputTokens", 0)
        marca = "    "
        if caso.get("tipo"):
            total += 1
            ok = c.tipo == caso["tipo"]
            if "conflicto" in caso:
                ok = ok and c.conflicto == caso["conflicto"]
            aciertos += ok
            marca = "OK  " if ok else "MAL "
        print(
            f"{marca}{caso['id']}\n      esperado={caso.get('tipo')} "
            f"obtenido={c.tipo} sev={c.severidad} conf={c.confianza:.2f} "
            f"conflicto={c.conflicto} {time.time() - t0:.1f}s\n      {c.resumen}"
        )
    print(f"\nAciertos: {aciertos}/{total} | Tokens entrada={tok_in} salida={tok_out}")


if __name__ == "__main__":
    main()
