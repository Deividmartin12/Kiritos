"""Area geografica en la que se aceptan reportes.

Por ahora es todo el Peru, aproximado con un cuadro delimitador (extremos del pais con un margen
de 0.01 grados). El cuadro incluye franjas de Ecuador, Colombia, Brasil y Bolivia: es un filtro
grueso contra errores de GPS (por ejemplo 0,0) y ubicaciones lejanas, no una frontera exacta. El
limite de la municipalidad se agregara despues, sustituyendo estos valores por configuracion.
"""

LAT_MIN, LAT_MAX = -18.36, -0.03
LON_MIN, LON_MAX = -81.34, -68.64


def dentro_de_peru(lat: float, lon: float) -> bool:
    return LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX
