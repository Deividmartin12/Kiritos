"""Cognito para los trabajadores de la municipalidad.

- Sin auto-registro: las cuentas las crea un administrador.
- MFA obligatorio con app autenticadora (TOTP). No usa SMS: no requiere configurar SNS.
- Un solo grupo, `municipalidad`: da acceso a todo el panel. La API y el frontend leen
  `cognito:groups`. Las cuentas se crean desde la consola o la CLI de Cognito, no desde la app.
- El cliente web no usa secreto (es una app de navegador) y solo permite inicio SRP.
"""
from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_cognito as cognito
from constructs import Construct

GRUPOS_PERSONAL = {
    "municipalidad": "Trabajador de la municipalidad: gestión de incidencias y dashboard",
}


class AuthStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.user_pool = cognito.UserPool(
            self,
            "PersonalMunicipalidad",
            user_pool_name="kiritos-personal",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            standard_attributes=cognito.StandardAttributes(
                email=cognito.StandardAttribute(required=True, mutable=True)
            ),
            mfa=cognito.Mfa.REQUIRED,
            mfa_second_factor=cognito.MfaSecondFactor(sms=False, otp=True),
            enable_sms_role=False,
            password_policy=cognito.PasswordPolicy(
                min_length=12,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=True,
            ),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            deletion_protection=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.cliente_web = self.user_pool.add_client(
            "ClienteWeb",
            user_pool_client_name="kiritos-web",
            generate_secret=False,
            auth_flows=cognito.AuthFlow(user_srp=True),
            prevent_user_existence_errors=True,
            access_token_validity=Duration.hours(1),
            id_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.hours(12),
        )

        for nombre, descripcion in GRUPOS_PERSONAL.items():
            cognito.CfnUserPoolGroup(
                self,
                f"Grupo-{nombre}",
                user_pool_id=self.user_pool.user_pool_id,
                group_name=nombre,
                description=descripcion,
            )

        # Valores para frontend/.env (son públicos).
        CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id,
                  description="VITE_COGNITO_USER_POOL_ID")
        CfnOutput(self, "UserPoolClientId", value=self.cliente_web.user_pool_client_id,
                  description="VITE_COGNITO_CLIENT_ID")
