"""Rehace una foto antes de guardarla (feature 023, research R3; FR-009).

Las de un móvil llevan dentro dónde y cuándo se hicieron. En vez de quitar los datos que se conocen,
se copian solo los píxeles a una imagen nueva: lo que no se pinta no pasa. De paso se endereza y se
reduce a un tamaño que un móvil descarga bien.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from app.services.archivos import ArchivoRechazado

LADO_MAXIMO = 1600
PIXELES_MAXIMOS = 50_000_000
FORMATOS = ("JPEG", "PNG", "WEBP")
CALIDAD = 85

ILEGIBLE = "No se puede leer la foto. Prueba con otra imagen JPG, PNG o WebP."
ENORME = "La foto tiene demasiados píxeles: 50 megapíxeles como máximo."


@dataclass(frozen=True)
class Foto:
    datos: bytes
    ancho: int
    alto: int


def _a_srgb(imagen: Image.Image, perfil: bytes | None) -> Image.Image:
    """Los colores de la original, en el espacio que cualquier pantalla entiende sin perfil."""
    if perfil and imagen.mode in ("RGB", "CMYK", "L"):
        try:
            origen = ImageCms.ImageCmsProfile(io.BytesIO(perfil))
            destino = ImageCms.createProfile("sRGB")
            return ImageCms.profileToProfile(imagen, origen, destino, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, TypeError, ValueError):
            pass  # un perfil roto no estropea la foto: se queda con sus números
    return imagen


def preparar(datos: bytes) -> Foto:
    """Derecha, de 1.600 px como máximo, sobre blanco y sin ningún dato de la original."""
    try:
        with Image.open(io.BytesIO(datos), formats=FORMATOS) as original:
            # Antes de descomprimir: un archivo pequeño puede ocupar gigas en memoria.
            if original.width * original.height > PIXELES_MAXIMOS:
                raise ArchivoRechazado(ENORME)
            perfil = original.info.get("icc_profile")
            # En un JPEG se puede leer ya reducida: gasta mucha menos memoria. Nunca por debajo.
            original.draft("RGB", (LADO_MAXIMO, LADO_MAXIMO))
            original.load()
            imagen = ImageOps.exif_transpose(original)
            if imagen.mode not in ("RGB", "RGBA", "L", "CMYK"):
                imagen = imagen.convert("RGBA")  # una paleta no se puede reducir con suavidad
            imagen.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.Resampling.LANCZOS)
            imagen = _a_srgb(imagen, perfil).convert("RGBA")
    except Image.DecompressionBombError as error:
        raise ArchivoRechazado(ENORME) from error
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError) as error:
        raise ArchivoRechazado(ILEGIBLE) from error
    limpia = Image.new("RGB", imagen.size, "white")
    limpia.paste(imagen, mask=imagen.getchannel("A"))
    salida = io.BytesIO()
    limpia.save(salida, "JPEG", quality=CALIDAD, optimize=True, progressive=True)
    return Foto(salida.getvalue(), limpia.width, limpia.height)
