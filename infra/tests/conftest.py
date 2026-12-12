import sys
import tempfile
from pathlib import Path

import pytest
from aws_cdk.assertions import Template

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app import crear_app  # noqa: E402


@pytest.fixture(scope="session")
def app():
    """Sintetiza todos los stacks una vez (empaqueta las Lambdas con uv, sin Docker)."""
    with tempfile.TemporaryDirectory() as salida:
        yield crear_app(outdir=salida, context={"permitir_localhost": "true"})


@pytest.fixture(scope="session")
def plantillas(app):
    return {
        stack.node.id: Template.from_stack(stack)
        for stack in app.node.children
        if hasattr(stack, "template_file")
    }
