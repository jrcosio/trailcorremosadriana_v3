"""Distancia, desnivel y perfil de un track GPX (feature 021 · US6, research R3).

Es una propuesta: distancia y desnivel son siempre aproximados y se pueden corregir. No sabe de
rutas ni de la base de datos, y lo que devuelve no lleva ninguna coordenada (FR-027).
"""

import math
from bisect import bisect_left
from itertools import accumulate
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

RADIO_TIERRA_KM = 6371.0088
# Los del formulario: lo que no cabe en él no se propone (FR-025).
DISTANCIA_MAX_KM = 300
DESNIVEL_MAX_M = 20_000
ALTITUD_MIN_M, ALTITUD_MAX_M = -500, 9000
# «Altitud suficiente»: la tienen al menos nueve de cada diez puntos.
PARTE_CON_ALTITUD = 0.9
# La altitud se promedia con los puntos a esta distancia o menos por el camino.
SUAVIZADO_KM = 0.03
# Un cambio menor no es una subida: supera el ruido habitual del GPS, de ±3 m.
UMBRAL_M = 7
# Entre dos tramos seguidos, a partir de aquí es otro sitio: ni la distancia ni lo que haya subido
# por medio son del recorrido. Más cerca, es una pausa del reloj y la subida continúa.
SALTO_KM = 0.1
PUNTOS_PERFIL = 200

# Kilómetro del recorrido y altitud, si la tiene.
Punto = tuple[float, float | None]


def _numero(texto: str | None, minimo: float, maximo: float) -> float | None:
    try:
        valor = float(texto or "")
    except ValueError:
        return None
    # Una comparación con NaN es falsa: también queda fuera.
    return valor if minimo <= valor <= maximo else None


def _nombre(elemento: Element) -> str:
    """Sin el espacio de nombres: los hay de GPX 1.0, de 1.1 y sin declarar."""
    return elemento.tag.rsplit("}", 1)[-1] if isinstance(elemento.tag, str) else ""


def _tramos(raiz: Element) -> list[list[Element]]:
    """Los puntos de cada tramo grabado o, si no hay ninguno, los de cada ruta planificada."""
    for contenedor, punto in (("trkseg", "trkpt"), ("rte", "rtept")):
        tramos = [
            [p for p in tramo if _nombre(p) == punto]
            for tramo in raiz.iter()
            if _nombre(tramo) == contenedor
        ]
        if any(tramos):
            return tramos
    return []


def _altitud(punto: Element) -> float | None:
    texto = next((hijo.text for hijo in punto if _nombre(hijo) == "ele"), None)
    return _numero(texto, ALTITUD_MIN_M, ALTITUD_MAX_M)


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Haversine. El mínimo con 1 evita un redondeo que saldría del dominio del arcoseno."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * RADIO_TIERRA_KM * math.asin(min(1.0, math.sqrt(h)))


def _camino(raiz: Element) -> list[list[Punto]]:
    """Trozos seguidos del recorrido, con los kilómetros acumulados de todos (FR-023)."""
    trozos: list[list[Punto]] = []
    total = 0.0
    ultimo = None
    for tramo in _tramos(raiz):
        anterior = None
        for punto in tramo:
            lat = _numero(punto.get("lat"), -90, 90)
            lon = _numero(punto.get("lon"), -180, 180)
            if lat is None or lon is None:
                continue
            aqui = (lat, lon)
            if anterior is not None:
                total += _km(anterior, aqui)
            elif ultimo is None or _km(ultimo, aqui) >= SALTO_KM:
                trozos.append([])
            anterior = ultimo = aqui
            trozos[-1].append((total, _altitud(punto)))
    return trozos


def _con_altitud(trozos: list[list[Punto]]) -> list[list[tuple[float, float]]] | None:
    """Los puntos con altitud, si bastan. Toda a cero es que no la sabía quien lo grabó."""
    con = [[(km, m) for km, m in trozo if m is not None] for trozo in trozos]
    cuantos = sum(map(len, con))
    if cuantos < 2 or cuantos < PARTE_CON_ALTITUD * sum(map(len, trozos)):
        return None
    if not any(m for trozo in con for _, m in trozo):
        return None
    return [trozo for trozo in con if trozo]


def _suavizar(puntos: list[tuple[float, float]]) -> list[float]:
    """Media de las altitudes cercanas por el camino, con dos índices que solo avanzan."""
    sumas = [0.0, *accumulate(m for _, m in puntos)]
    suaves: list[float] = []
    desde = hasta = 0
    for km, _ in puntos:
        while puntos[desde][0] < km - SUAVIZADO_KM:
            desde += 1
        while hasta < len(puntos) and puntos[hasta][0] <= km + SUAVIZADO_KM:
            hasta += 1
        suaves.append((sumas[hasta] - sumas[desde]) / (hasta - desde))
    return suaves


def _subida(altitudes: list[float]) -> float:
    """Suma cada subida entera, de su punto más bajo al más alto.

    Una subida o una bajada solo termina cuando la altitud se da la vuelta `UMBRAL_M` o más: el
    ruido no llega, y lo que se ha subido de verdad no se recorta.
    """
    total = 0.0
    bajo = alto = altitudes[0]
    subiendo = False
    for m in altitudes:
        if subiendo:
            alto = max(alto, m)
            if alto - m >= UMBRAL_M:
                total += alto - bajo
                bajo, subiendo = m, False
        else:
            bajo = min(bajo, m)
            if m - bajo >= UMBRAL_M:
                alto, subiendo = m, True
    return total + (alto - bajo if subiendo else 0)


def _perfil(puntos: list[tuple[float, float]]) -> dict[str, Any]:
    """Los puntos para dibujarlo: los que hay o, si son muchos, a distancias iguales (FR-026)."""
    if len(puntos) > PUNTOS_PERFIL:
        kms = [km for km, _ in puntos]
        largo = kms[-1] - kms[0]
        puntos = [
            _en_km(puntos, kms, kms[0] + largo * n / (PUNTOS_PERFIL - 1))
            for n in range(PUNTOS_PERFIL)
        ]
    enteros = [[round(km, 2), round(m)] for km, m in puntos]
    altitudes = [m for _, m in enteros]
    return {"minima": min(altitudes), "maxima": max(altitudes), "puntos": enteros}


def _en_km(puntos: list[tuple[float, float]], kms: list[float], km: float) -> tuple[float, float]:
    """La altitud en ese kilómetro, entre el punto anterior y el siguiente."""
    i = min(max(bisect_left(kms, km), 1), len(kms) - 1)
    (antes, m1), (despues, m2) = puntos[i - 1], puntos[i]
    paso = despues - antes
    parte = min(1.0, (km - antes) / paso) if paso else 1.0
    return km, m1 + (m2 - m1) * parte


def _redondeo(valor: float, paso: float) -> float:
    """Al múltiplo más cercano; los medios, hacia arriba."""
    return math.floor(valor / paso + 0.5) * paso


def analizar(datos: bytes) -> dict[str, Any] | None:
    """Lo que se puede proponer de un GPX ya validado; nulo si no se puede calcular nada."""
    raiz = fromstring(datos, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    trozos = _camino(raiz)
    total = trozos[-1][-1][0] if trozos else 0.0
    distancia = round(_redondeo(total, 0.1), 1)
    if not 0 < distancia <= DISTANCIA_MAX_KM:
        return None
    analisis: dict[str, Any] = {"distancia_km": distancia, "desnivel_m": None, "perfil": None}
    con_altitud = _con_altitud(trozos)
    if con_altitud is not None:
        suaves = [_suavizar(trozo) for trozo in con_altitud]
        analisis["perfil"] = _perfil(
            [
                (km, m)
                for trozo, altitudes in zip(con_altitud, suaves, strict=True)
                for (km, _), m in zip(trozo, altitudes, strict=True)
            ]
        )
        desnivel = int(_redondeo(sum(map(_subida, suaves)), 10))
        if desnivel <= DESNIVEL_MAX_M:
            analisis["desnivel_m"] = desnivel
    return analisis
