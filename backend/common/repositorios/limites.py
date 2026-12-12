"""Limite de tasa por persona: cuantos mensajes puede enviar en una ventana de tiempo.

Es un contador por persona y ventana fija, en la tabla Limites. Cada mensaje suma 1 con una
escritura atomica (`ADD`), asi que varias Lambdas a la vez no se pisan. El TTL de DynamoDB borra
los contadores viejos.

Limites de esta capa: protege contra una persona que escribe sin parar. No detiene a quien crea
muchas identidades de invitado: para eso hace falta el limite de API Gateway y una regla de WAF
por IP (ver docs/decisiones.md).
"""
import hashlib
import logging
from datetime import datetime

from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

# (segundos de la ventana, mensajes permitidos). Valores provisionales: una conversacion normal
# usa unos 10 mensajes en total, asi que son muy holgados para una persona real.
VENTANAS_POR_DEFECTO: tuple[tuple[int, int], ...] = ((60, 20), (3600, 200))


class LimiteDeTasa:
    def __init__(self, tabla, ventanas: tuple[tuple[int, int], ...] = VENTANAS_POR_DEFECTO) -> None:
        if not ventanas or any(s <= 0 or m <= 0 for s, m in ventanas):
            raise ValueError("Las ventanas del limite deben ser positivas")
        self._tabla = tabla
        self._ventanas = ventanas

    def permitir(self, identidad: str, ahora: datetime) -> bool:
        """Cuenta un mensaje de esta persona. False si ya paso el maximo de alguna ventana.

        Si la tabla falla se deja pasar: es mejor atender a una persona de mas que dejar a
        todas sin chat porque el contador no responde.
        """
        if ahora.tzinfo is None:
            raise ValueError("Las fechas deben tener zona horaria (usar UTC)")
        persona = hashlib.sha256(identidad.encode()).hexdigest()[:32]  # Sin datos en claro
        for segundos, maximo in self._ventanas:
            ventana = int(ahora.timestamp() // segundos)
            try:
                respuesta = self._tabla.update_item(
                    Key={"clave": f"{persona}#{segundos}#{ventana}"},
                    UpdateExpression="ADD cuenta :uno SET #ttl = :ttl",
                    ExpressionAttributeNames={"#ttl": "ttl"},
                    # Vive hasta un poco despues de que termina la ventana
                    ExpressionAttributeValues={":uno": 1, ":ttl": (ventana + 2) * segundos},
                    ReturnValues="UPDATED_NEW",
                )
            except (ClientError, BotoCoreError) as e:
                logger.error("Fallo el contador del limite de tasa: %s", type(e).__name__)
                return True
            if int(respuesta["Attributes"]["cuenta"]) > maximo:
                return False
        return True
