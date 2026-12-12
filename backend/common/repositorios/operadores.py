"""Gestion de operadores sobre Cognito (grupo `operador`).

Solo toca cuentas del grupo `operador` que no sean tambien `gerente`: un gerente nunca puede
modificar ni borrar a otro gerente desde aqui.
"""
from datetime import datetime
from typing import Any

from botocore.exceptions import ClientError
from pydantic import BaseModel

from common.auth import GRUPO_GERENTE, GRUPO_OPERADOR


class OperadorYaExiste(Exception):
    """Ya hay una cuenta con ese correo."""


class OperadorNoEncontrado(Exception):
    """No existe un operador con ese correo."""


class OperadorEstadoInvalido(Exception):
    """La accion no aplica al estado actual de la cuenta."""


class Operador(BaseModel):
    correo: str
    nombre: str | None = None
    habilitado: bool
    # Estado de Cognito: FORCE_CHANGE_PASSWORD = invitado, aun no ha entrado; CONFIRMED = activo.
    estado: str
    creado: datetime


def _atributo(usuario: dict[str, Any], nombre: str) -> str | None:
    for a in usuario.get("Attributes") or usuario.get("UserAttributes") or []:
        if a["Name"] == nombre:
            return a["Value"]
    return None


def _a_operador(usuario: dict[str, Any]) -> Operador:
    return Operador(
        correo=_atributo(usuario, "email") or usuario["Username"],
        nombre=_atributo(usuario, "name"),
        habilitado=usuario.get("Enabled", True),
        estado=usuario.get("UserStatus", "UNKNOWN"),
        creado=usuario["UserCreateDate"],
    )


def _codigo(error: ClientError) -> str:
    return error.response.get("Error", {}).get("Code", "")


class RepositorioOperadores:
    def __init__(self, cliente, user_pool_id: str) -> None:
        self._c = cliente
        self._pool = user_pool_id

    def listar(self) -> list[Operador]:
        """Operadores (sin los que tambien son gerentes), ordenados por correo."""
        usuarios: list[dict[str, Any]] = []
        pagina = self._c.get_paginator("list_users_in_group")
        for r in pagina.paginate(UserPoolId=self._pool, GroupName=GRUPO_OPERADOR):
            usuarios.extend(r["Users"])
        operadores = [_a_operador(u) for u in usuarios if not self._es_gerente(u["Username"])]
        return sorted(operadores, key=lambda o: o.correo)

    def obtener(self, correo: str) -> Operador:
        usuario = self._usuario_operador(correo)
        return _a_operador(usuario)

    def crear(self, correo: str, nombre: str | None) -> Operador:
        """Crea la cuenta y la agrega al grupo. Cognito envia la clave temporal por correo."""
        atributos = [
            {"Name": "email", "Value": correo},
            {"Name": "email_verified", "Value": "true"},
        ]
        if nombre:
            atributos.append({"Name": "name", "Value": nombre})
        try:
            creado = self._c.admin_create_user(
                UserPoolId=self._pool,
                Username=correo,
                UserAttributes=atributos,
                DesiredDeliveryMediums=["EMAIL"],
            )["User"]
        except ClientError as e:
            if _codigo(e) == "UsernameExistsException":
                raise OperadorYaExiste(correo) from e
            raise
        try:
            self._c.admin_add_user_to_group(
                UserPoolId=self._pool, Username=correo, GroupName=GRUPO_OPERADOR
            )
        except ClientError:
            # No dejar una cuenta sin rol.
            self._c.admin_delete_user(UserPoolId=self._pool, Username=correo)
            raise
        return _a_operador(creado)

    def actualizar(
        self, correo: str, nombre: str | None, habilitado: bool | None
    ) -> Operador:
        self._usuario_operador(correo)
        if nombre is not None:
            self._c.admin_update_user_attributes(
                UserPoolId=self._pool,
                Username=correo,
                UserAttributes=[{"Name": "name", "Value": nombre}],
            )
        if habilitado is True:
            self._c.admin_enable_user(UserPoolId=self._pool, Username=correo)
        elif habilitado is False:
            self._c.admin_disable_user(UserPoolId=self._pool, Username=correo)
            # Cierra las sesiones abiertas: deshabilitar no invalida los tokens ya emitidos.
            self._c.admin_user_global_sign_out(UserPoolId=self._pool, Username=correo)
        return self.obtener(correo)

    def eliminar(self, correo: str) -> None:
        self._usuario_operador(correo)
        self._c.admin_delete_user(UserPoolId=self._pool, Username=correo)

    def reenviar_invitacion(self, correo: str) -> None:
        """Vuelve a enviar la clave temporal. Solo para cuentas que aun no han entrado."""
        usuario = self._usuario_operador(correo)
        if usuario.get("UserStatus") != "FORCE_CHANGE_PASSWORD":
            raise OperadorEstadoInvalido("La persona ya activo su cuenta")
        self._c.admin_create_user(
            UserPoolId=self._pool,
            Username=correo,
            MessageAction="RESEND",
            DesiredDeliveryMediums=["EMAIL"],
        )

    # -- internos ---------------------------------------------------------------------------

    def _grupos(self, correo: str) -> set[str]:
        r = self._c.admin_list_groups_for_user(UserPoolId=self._pool, Username=correo)
        return {g["GroupName"] for g in r["Groups"]}

    def _es_gerente(self, correo: str) -> bool:
        return GRUPO_GERENTE in self._grupos(correo)

    def _usuario_operador(self, correo: str) -> dict[str, Any]:
        """El usuario de Cognito, solo si es operador (y no gerente)."""
        try:
            usuario = self._c.admin_get_user(UserPoolId=self._pool, Username=correo)
        except ClientError as e:
            if _codigo(e) == "UserNotFoundException":
                raise OperadorNoEncontrado(correo) from e
            raise
        grupos = self._grupos(correo)
        if GRUPO_OPERADOR not in grupos or GRUPO_GERENTE in grupos:
            raise OperadorNoEncontrado(correo)
        usuario["Attributes"] = usuario.get("UserAttributes", [])
        return usuario
