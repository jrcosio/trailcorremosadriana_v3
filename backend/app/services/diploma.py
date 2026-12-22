"""Diploma en PDF de una prueba terminada (feature 019, US5; research R14).

Se dibuja en cada descarga y no se guarda (FR-035). Lleva solo lo que publica la clasificación y la
ficha de la prueba: sin firmas, cargos ni patrocinadores (FR-033). Las tipografías y el logotipo
están en `app/recursos/diploma/`.
"""

import io
import unicodedata
from functools import cache
from pathlib import Path
from threading import Lock

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.services.pasaporte import Participacion

RECURSOS = Path(__file__).resolve().parent.parent / "recursos" / "diploma"
ANCHO, ALTO = landscape(A4)
CENTRO = ANCHO / 2
MARCO = 24

BOSQUE = HexColor("#172e28")
NARANJA = HexColor("#b64b24")
LINEA = HexColor("#dde3df")
PAPEL = HexColor("#f3f6f4")
APAGADO = HexColor("#5b6660")

TITULAR, ROTULO = "BarlowCondensed-ExtraBold", "BarlowCondensed-Bold"
TEXTO, TEXTO_FUERTE = "Manrope-Medium", "Manrope-ExtraBold"

NOMBRE_ANCHO = 660
NOMBRE_CUERPO, NOMBRE_UNA_LINEA, NOMBRE_DOS_LINEAS, NOMBRE_MINIMO = 58, 34, 40, 8

# ReportLab guarda el estado de cada tipografía en el proceso: un diploma cada vez.
_turno = Lock()


@cache
def _preparar() -> ImageReader:
    """Registra las tipografías y lee el logotipo, una sola vez por proceso."""
    for nombre in (TITULAR, ROTULO, TEXTO, TEXTO_FUERTE):
        pdfmetrics.registerFont(TTFont(nombre, str(RECURSOS / f"{nombre}.ttf")))
    return ImageReader(str(RECURSOS / "logo.png"))


def _tiene(fuente: str, caracter: str) -> bool:
    return ord(caracter) in pdfmetrics.getFont(fuente).face.charToGlyph


def _escribible(texto: str, preferida: str, alternativa: str) -> tuple[str, str]:
    """El texto y la tipografía que lo tiene entero (FR-034).

    La alternativa añade griego y cirílico. Un carácter que no esté en ninguna pasa a su letra base,
    y si no la tiene, a un interrogante: el diploma nunca falla por un nombre.
    """
    limpio = " ".join(unicodedata.normalize("NFC", texto).split())
    for fuente in (preferida, alternativa):
        if all(_tiene(fuente, c) for c in limpio):
            return limpio, fuente
    salida = []
    for c in limpio:
        if _tiene(alternativa, c):
            salida.append(c)
            continue
        base = [b for b in unicodedata.normalize("NFKD", c) if _tiene(alternativa, b)]
        salida.append("".join(base) or "?")
    return "".join(salida), alternativa


def _dos_lineas(texto: str) -> list[str]:
    """Parte por el espacio más cercano al centro; sin espacios, por la mitad."""
    centro = len(texto) // 2
    espacios = [i for i, c in enumerate(texto) if c == " "]
    if not espacios:
        return [texto[:centro], texto[centro:]]
    corte = min(espacios, key=lambda i: abs(i - centro))
    return [texto[:corte], texto[corte + 1 :]]


def _ajustar(texto: str, fuente: str) -> tuple[list[str], int]:
    """Líneas y cuerpo con los que el nombre cabe entero, sin cortarlo."""

    def cabe(lineas: list[str], cuerpo: int) -> bool:
        return all(pdfmetrics.stringWidth(x, fuente, cuerpo) <= NOMBRE_ANCHO for x in lineas)

    for cuerpo in range(NOMBRE_CUERPO, NOMBRE_UNA_LINEA - 1, -1):
        if cabe([texto], cuerpo):
            return [texto], cuerpo
    lineas = _dos_lineas(texto)
    for cuerpo in range(NOMBRE_DOS_LINEAS, NOMBRE_MINIMO, -1):
        if cabe(lineas, cuerpo):
            return lineas, cuerpo
    return lineas, NOMBRE_MINIMO


def _km(km: float) -> str:
    return f"{km:g}".replace(".", ",") + " km"


def _espaciado(c: Canvas, x: float, y: float, texto: str, fuente: str, cuerpo: float) -> None:
    """Texto centrado con las letras separadas, como los rótulos de la web."""
    aire = cuerpo * 0.14
    ancho = pdfmetrics.stringWidth(texto, fuente, cuerpo) + aire * (len(texto) - 1)
    t = c.beginText(x - ancho / 2, y)
    t.setFont(fuente, cuerpo)
    t.setCharSpace(aire)
    t.textOut(texto)
    # Vuelve a cero: el espaciado se queda puesto para los textos siguientes.
    t.setCharSpace(0)
    c.drawText(t)


def _monte(c: Canvas) -> None:
    """El perfil del logotipo, al pie del marco y muy tenue; por debajo de los datos."""
    perfil = [(MARCO, 58), (110, 96), (158, 72), (212, 108), (270, 80), (430, 132), (516, 108)]
    perfil += [(590, 88), (640, 112), (700, 86), (758, 108), (ANCHO - MARCO, 76)]
    p = c.beginPath()
    p.moveTo(MARCO, MARCO)
    for x, y in perfil:
        p.lineTo(x, y)
    p.lineTo(ANCHO - MARCO, MARCO)
    p.close()
    c.setFillColor(PAPEL)
    c.drawPath(p, stroke=0, fill=1)


def _datos(c: Canvas, datos: list[tuple[str, str]], y: float) -> None:
    """Distancia, tiempo y puesto, en columnas iguales. Lo desconocido no llega aquí (FR-033)."""
    columna = 190
    x = CENTRO - columna * (len(datos) - 1) / 2
    for i, (rotulo, valor) in enumerate(datos):
        c.setFillColor(APAGADO)
        _espaciado(c, x, y + 38, rotulo, TEXTO_FUERTE, 8)
        c.setFillColor(BOSQUE)
        c.setFont(ROTULO, 34)
        c.drawCentredString(x, y, valor)
        if i:
            c.setStrokeColor(LINEA)
            c.setLineWidth(1)
            c.line(x - columna / 2, y - 6, x - columna / 2, y + 46)
        x += columna


def generar(p: Participacion) -> bytes:
    """El PDF de una participación terminada (`pasaporte.para_diploma` ya lo ha comprobado)."""
    with _turno:
        logo = _preparar()
        salida = io.BytesIO()
        c = Canvas(salida, pagesize=(ANCHO, ALTO), lang="es-ES", pageCompression=1)
        # Sin el nombre ni otro dato de la persona en las propiedades (FR-035).
        c.setTitle(f"Diploma · Edición {p.anio}")
        c.setAuthor("Trail Peñasagra")
        c.setCreator("Trail Peñasagra")

        # Fondo blanco explícito: sin él, algunos visores pintan la página en negro.
        c.setFillColor(white)
        c.rect(0, 0, ANCHO, ALTO, stroke=0, fill=1)
        _monte(c)
        c.setStrokeColor(BOSQUE)
        c.setLineWidth(1.2)
        c.rect(MARCO, MARCO, ANCHO - 2 * MARCO, ALTO - 2 * MARCO, stroke=1, fill=0)
        c.setFillColor(NARANJA)
        c.rect(MARCO, ALTO - MARCO - 6, ANCHO - 2 * MARCO, 6, stroke=0, fill=1)

        logo_ancho = 225
        logo_alto = logo_ancho * logo.getSize()[1] / logo.getSize()[0]
        c.drawImage(logo, CENTRO - logo_ancho / 2, 440, logo_ancho, logo_alto, mask="auto")

        c.setFillColor(NARANJA)
        _espaciado(c, CENTRO, 398, f"DIPLOMA · EDICIÓN {p.anio}", TEXTO_FUERTE, 11)

        nombre, fuente = _escribible(p.nombre, TITULAR, TEXTO_FUERTE)
        lineas, cuerpo = _ajustar(nombre, fuente)
        c.setFillColor(BOSQUE)
        c.setFont(fuente, cuerpo)
        # El bloque queda centrado en la misma altura con una o con dos líneas.
        y = 336 + (cuerpo * 0.5 if len(lineas) == 2 else 0) - cuerpo * 0.12
        for linea in lineas:
            c.drawCentredString(CENTRO, y, linea)
            y -= cuerpo * 1.02

        c.setFillColor(APAGADO)
        c.setFont(TEXTO, 13)
        c.drawCentredString(CENTRO, 274, "ha completado la prueba")
        prueba, fuente = _escribible(p.prueba, ROTULO, TEXTO_FUERTE)
        cuerpo = 28
        while cuerpo > NOMBRE_MINIMO and pdfmetrics.stringWidth(prueba, fuente, cuerpo) > 700:
            cuerpo -= 1
        c.setFillColor(BOSQUE)
        c.setFont(fuente, cuerpo)
        c.drawCentredString(CENTRO, 240, prueba)

        datos = [("TIEMPO OFICIAL", p.tiempo), ("PUESTO", f"{p.puesto}.º")]
        if p.km is not None:
            datos.insert(0, ("DISTANCIA", _km(p.km)))
        _datos(c, [(r, _escribible(v, ROTULO, TEXTO_FUERTE)[0]) for r, v in datos if v], 160)

        c.setFillColor(APAGADO)
        c.setFont(TEXTO, 9)
        c.drawCentredString(
            CENTRO, 62, "Según la clasificación oficial publicada por la organización."
        )
        c.setFont(TEXTO_FUERTE, 9)
        c.drawCentredString(CENTRO, 46, "Cosío, Rionansa (Cantabria)")
        c.showPage()
        c.save()
        return salida.getvalue()
