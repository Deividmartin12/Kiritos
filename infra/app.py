import os

import aws_cdk as cdk
from stacks.auth_stack import AuthStack

# Region del proyecto (confirmar en AWS Settings). Cuenta tomada de las credenciales activas.
env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region="us-east-2",
)


app = cdk.App()

# TODO: instanciar los demas stacks en este orden logico (datos primero):
# DataStack, ApiStack, ChatStack, EventosStack, HostingStack
AuthStack(app, "AuthStack", env=env)

app.synth()
