"""Feature 023 · T007: una foto se guarda rehecha, sin nada de la original (R3; FR-009, SC-006)."""

import io

import pytest
from PIL import Image, ImageCms, PngImagePlugin

from app.services import fotos
from app.services.archivos import ArchivoRechazado

LUGAR = b"43.2205"
SECRETO = "Hecha en un sitio secreto"
ROJO, VERDE = (200, 30, 30), (30, 160, 60)


def imagen(ancho: int = 400, alto: int = 200, modo: str = "RGB") -> Image.Image:
    """Mitad izquierda roja y mitad derecha verde: se sabe cómo ha quedado puesta."""
    lienzo = Image.new("RGB", (ancho, alto), ROJO)
    lienzo.paste(VERDE, (ancho // 2, 0, ancho, alto))
    return lienzo.convert(modo)


def codificar(im: Image.Image, formato: str = "JPEG", **opciones) -> bytes:
    salida = io.BytesIO()
    im.save(salida, formato, **opciones)
    return salida.getvalue()


def _exif(orientacion: int = 1) -> bytes:
    exif = Image.Exif()
    exif[0x0112] = orientacion
    exif[0x010E] = SECRETO
    exif[0x9003] = "2026:01:02 03:04:05"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = "N", (43.0, 13.0, 13.8)
    gps[3], gps[4] = "W", (4.0, 26.0, 0.0)
    return exif.tobytes()


def _abrir(foto: fotos.Foto) -> Image.Image:
    im = Image.open(io.BytesIO(foto.datos))
    im.load()
    return im


def _cerca(a: tuple, b: tuple) -> bool:
    return all(abs(x - y) <= 12 for x, y in zip(a, b, strict=True))


@pytest.mark.parametrize("formato", ["JPEG", "WEBP", "PNG"])
def test_no_queda_nada_de_la_original(formato):
    perfil = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    opciones: dict = {"exif": _exif(), "icc_profile": perfil}
    if formato == "JPEG":
        opciones["comment"] = SECRETO
    if formato == "WEBP":
        opciones["xmp"] = f"<x>{SECRETO}</x>".encode()
    if formato == "PNG":
        opciones["pnginfo"] = PngImagePlugin.PngInfo()
        opciones["pnginfo"].add_text("Comment", SECRETO)
    datos = codificar(imagen(), formato, **opciones)
    assert SECRETO.encode() in datos  # la original sí lo lleva

    foto = fotos.preparar(datos)
    im = _abrir(foto)
    assert im.format == "JPEG" and (foto.ancho, foto.alto) == im.size == (400, 200)
    assert dict(im.getexif()) == {} and not im.getexif().get_ifd(0x8825)
    assert set(im.info) <= {"jfif", "jfif_version", "jfif_unit", "jfif_density", "progressive"} | {
        "progression"
    }
    for resto in (SECRETO.encode(), b"Exif", b"http://ns.adobe.com", b"ICC_PROFILE", b"2026:01"):
        assert resto not in foto.datos, resto


@pytest.mark.parametrize("orientacion", range(1, 9))
def test_se_endereza(orientacion):
    """Las ocho formas de guardar la misma foto: siempre sale el rojo donde se veía."""
    vista = imagen()
    deshacer = {
        2: Image.Transpose.FLIP_LEFT_RIGHT,
        3: Image.Transpose.ROTATE_180,
        4: Image.Transpose.FLIP_TOP_BOTTOM,
        5: Image.Transpose.TRANSPOSE,
        6: Image.Transpose.ROTATE_90,
        7: Image.Transpose.TRANSVERSE,
        8: Image.Transpose.ROTATE_270,
    }
    guardada = vista.transpose(deshacer[orientacion]) if orientacion > 1 else vista
    foto = fotos.preparar(codificar(guardada, exif=_exif(orientacion), quality=95))
    im = _abrir(foto)
    assert im.size == (400, 200)
    assert _cerca(im.getpixel((20, 100)), ROJO) and _cerca(im.getpixel((380, 100)), VERDE)


@pytest.mark.parametrize(
    ("medidas", "esperadas"),
    [((4000, 3000), (1600, 1200)), ((900, 3600), (400, 1600)), ((300, 200), (300, 200))],
)
@pytest.mark.parametrize("formato", ["JPEG", "PNG"])
def test_se_reduce_y_nunca_se_amplia(medidas, esperadas, formato):
    foto = fotos.preparar(codificar(imagen(*medidas), formato))
    assert (foto.ancho, foto.alto) == esperadas


@pytest.mark.parametrize(
    ("modo", "formato"),
    [("L", "JPEG"), ("CMYK", "JPEG"), ("P", "PNG"), ("1", "PNG"), ("LA", "PNG"), ("RGBA", "WEBP")],
)
def test_cualquier_forma_de_guardar_el_color(modo, formato):
    foto = fotos.preparar(codificar(imagen(modo=modo), formato))
    assert _abrir(foto).mode == "RGB" and (foto.ancho, foto.alto) == (400, 200)


def test_lo_transparente_queda_blanco():
    im = _abrir(fotos.preparar(codificar(Image.new("RGBA", (50, 50), (0, 0, 0, 0)), "PNG")))
    assert im.getpixel((25, 25)) == (255, 255, 255)


def test_un_perfil_de_color_se_aplica_y_no_se_guarda():
    """Las de un iPhone vienen en Display P3: sin convertirlas salen apagadas."""
    perfil = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    con = fotos.preparar(codificar(imagen(), icc_profile=perfil, quality=95))
    assert _cerca(_abrir(con).getpixel((20, 100)), ROJO)
    roto = fotos.preparar(codificar(imagen(), icc_profile=b"esto no es un perfil", quality=95))
    assert _cerca(_abrir(roto).getpixel((20, 100)), ROJO)


def test_de_una_animacion_el_primer_fotograma():
    datos = codificar(
        Image.new("RGB", (40, 40), ROJO),
        "WEBP",
        save_all=True,
        append_images=[Image.new("RGB", (40, 40), VERDE)],
        lossless=True,
    )
    assert _cerca(_abrir(fotos.preparar(datos)).getpixel((20, 20)), ROJO)


def test_ilegibles():
    buena = codificar(imagen())
    malas = (
        b"",
        b"\xff\xd8\xff\xe0" + b"\x00" * 64,
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
        b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 64,
        buena[: len(buena) // 2],
        codificar(imagen(), "GIF"),
        codificar(imagen(), "BMP"),
    )
    for datos in malas:
        with pytest.raises(ArchivoRechazado) as error:
            fotos.preparar(datos)
        assert (error.value.mensaje, error.value.estado) == (fotos.ILEGIBLE, 400), datos[:20]


@pytest.mark.parametrize("medidas", [(8000, 6251), (20000, 20000)])
def test_demasiados_pixeles_sin_descomprimirla(medidas, monkeypatch):
    """Una imagen lisa ocupa muy poco y, abierta, cientos de megas: no se llega a leer."""
    datos = codificar(Image.new("1", medidas), "PNG")
    assert len(datos) < 200_000
    monkeypatch.setattr(
        PngImagePlugin.PngImageFile, "load", lambda *_: pytest.fail("se ha descomprimido")
    )
    with pytest.raises(ArchivoRechazado) as error:
        fotos.preparar(datos)
    assert error.value.mensaje == fotos.ENORME


def test_justo_el_maximo_de_pixeles():
    foto = fotos.preparar(codificar(Image.new("L", (10000, 5000)), "PNG"))
    assert (foto.ancho, foto.alto) == (1600, 800)
