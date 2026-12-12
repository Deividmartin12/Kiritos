"""Utilidades para armar prompts con texto de la persona."""


def neutralizar(texto: str) -> str:
    """Evita que el texto cierre los delimitadores del prompt (por ejemplo `</mensaje_ciudadano>`).

    Sustituye `<` y `>` por caracteres parecidos. El texto sigue siendo legible para el modelo,
    pero ya no puede imitar una etiqueta de cierre para salir de la zona de datos.
    """
    return texto.replace("<", "‹").replace(">", "›")
