import os

import aws_cdk as cdk

# Region del proyecto (confirmar en AWS Settings). Cuenta tomada de las credenciales activas.
env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region="us-east-2",
)

app = cdk.App()

# TODO: instanciar los stacks en este orden logico (datos primero):
# DataStack, AuthStack, ApiStack, ChatStack, EventosStack, HostingStack

app.synth()
