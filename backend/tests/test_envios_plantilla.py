"""Feature 024 · El correo de un envío: texto, pie y cabeceras (FR-003, FR-004, FR-028; T010)."""

import re
from dataclasses import replace
from email import message_from_bytes, policy
from email.generator import BytesGenerator
from email.message import EmailMessage
from io import BytesIO

import pytest

from app.core.config import Settings
from app.correo import ejemplos, plantillas
from app.correo.plantillas import Enlace, Parrafo
from app.correo.transporte import TransporteSmtp

AREA = "https://ejemplo.test/area-penasagra"
DATOS = {
    "nombre": "Ana",
    "asunto": "Asunto inventado",
    "cuerpo": "Un texto inventado.",
    "categoria": "novedades",
    "publicacion": None,
    "baja": f"{AREA}/comunicaciones/baja?token=7.abc",
    "area": AREA,
}


def _mensaje(**cambios):
    return plantillas.renderizar("envio", "ana@example.test", {**DATOS, **cambios})


def _enlaces(texto: str) -> list[str]:
    return [p.url for b in plantillas.parrafos(texto) for p in b.partes if isinstance(p, Enlace)]


# ── El texto ─────────────────────────────────────────────────────────────────────────────────


def test_una_linea_en_blanco_separa_parrafos_y_los_saltos_se_conservan():
    texto = "\n\nUno\nsigue uno\n\n  \n\nDos\n \t\nTres\n"
    assert plantillas.parrafos(texto) == [
        Parrafo(("Uno\nsigue uno",)),
        Parrafo(("Dos",)),
        Parrafo(("Tres",)),
    ]
    m = _mensaje(cuerpo=texto)
    assert "<p>Uno<br>\nsigue uno</p>\n<p>Dos</p>\n<p>Tres</p>" in m.html
    assert "Hola, Ana:\n\nUno\nsigue uno\n\nDos\n\nTres\n\n--\n" in m.texto


@pytest.mark.parametrize(
    ("texto", "enlaces"),
    [
        ("Mira https://ejemplo.test/a.", ["https://ejemplo.test/a"]),
        ("¿Has visto http://ejemplo.test/a?b=1&c=2?", ["http://ejemplo.test/a?b=1&c=2"]),
        ("(https://ejemplo.test/a)", ["https://ejemplo.test/a"]),
        ("https://ejemplo.test/a_(b)", ["https://ejemplo.test/a_(b)"]),
        ("(ver https://ejemplo.test/a_(b)).", ["https://ejemplo.test/a_(b)"]),
        ("«https://ejemplo.test/a»", ["https://ejemplo.test/a"]),
        ('"https://ejemplo.test/a", y más', ["https://ejemplo.test/a"]),
        ("https://ejemplo.test/a, https://ejemplo.test/b", None),
        ("https://trailpeñasagra.com/año", ["https://trailpeñasagra.com/año"]),
        ("HTTPS://EJEMPLO.TEST", ["HTTPS://EJEMPLO.TEST"]),
        ("https://ejemplo.test/a/", ["https://ejemplo.test/a/"]),
        # Lo que no es una dirección web se queda como texto (R12).
        ("www.ejemplo.test y ana@ejemplo.test", []),
        ("javascript:alert(1) ftp://ejemplo.test xhttps://ejemplo.test", []),
        ("https:// y https://. y https://)", []),
    ],
)
def test_solo_las_direcciones_web_se_pueden_pulsar(texto, enlaces):
    if enlaces is None:
        enlaces = ["https://ejemplo.test/a", "https://ejemplo.test/b"]
    assert _enlaces(texto) == enlaces
    # Nada del texto se pierde ni se repite.
    partes = [
        p if isinstance(p, str) else p.url for b in plantillas.parrafos(texto) for p in b.partes
    ]
    assert "".join(partes) == texto


def test_no_interpreta_marcas_ni_codigo():
    m = _mensaje(
        asunto="<b>Hola</b> & adiós",
        cuerpo='<script>alert(1)</script> **negrita** [x](y) https://e.test/"><img src=x>',
        publicacion={"titulo": "<i>Boletín</i>", "url": f"{AREA}/asociacion/3"},
        nombre="<u>Ana</u>",
    )
    assert not re.search(r"<(script|b|i|u|img)\b", m.html)
    assert "&lt;script&gt;alert(1)&lt;/script&gt; **negrita** [x](y) " in m.html
    assert 'href="https://e.test/"' in m.html
    assert "<title>&lt;b&gt;Hola&lt;/b&gt; &amp; adiós</title>" in m.html
    assert m.asunto == "<b>Hola</b> & adiós" and "<script>alert(1)</script>" in m.texto


def test_un_texto_enorme_no_se_atasca():
    for texto in (")" * 10_000, "https://e.test/" + ")" * 9_000, "\n " * 5_000, "https://" * 1_250):
        plantillas.parrafos(texto)


# ── Lo que rodea al texto ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("categoria", ["novedades", "informacion"])
def test_dice_quien_lo_manda_por_que_llega_y_como_dejarlo(categoria):
    m = _mensaje(categoria=categoria)
    for cuerpo in (m.texto, m.html):
        assert "Hola, Ana:" in cuerpo
        assert plantillas.IDENTIDAD in cuerpo and plantillas.LUGAR in cuerpo
        assert plantillas.POR_QUE[categoria] in cuerpo
        assert set(re.findall(r"https?://[^\s\"<]+", cuerpo)) == {AREA, DATOS["baja"]}
        assert "Dejar de recibir las novedades" in cuerpo
    otra = "informacion" if categoria == "novedades" else "novedades"
    assert plantillas.POR_QUE[otra] not in m.texto
    # El código solo se ve en el texto plano, donde no hay otra forma de abrirlo.
    assert m.html.count("token=7.abc") == 1


def test_la_publicacion_lleva_solo_su_titulo_y_su_enlace():
    url = f"{AREA}/asociacion/3"
    m = _mensaje(publicacion={"titulo": "Boletín inventado", "url": url})
    assert f"Un texto inventado.\n\nBoletín inventado: {url}\n\n--\n" in m.texto
    assert f'<a href="{url}"' in m.html


def test_una_prueba_se_reconoce_por_el_asunto():
    assert _mensaje(prueba=True).asunto == "[Prueba] Asunto inventado"
    assert _mensaje().asunto == "Asunto inventado"


# ── El mensaje tal como viaja ────────────────────────────────────────────────────────────────


def _viaja(msg: EmailMessage) -> bytes:
    """Como lo escribe `smtplib.send_message`."""
    salida = BytesIO()
    BytesGenerator(salida).flatten(msg, linesep="\r\n")
    return salida.getvalue()


def _construir(base: str, m: plantillas.Mensaje) -> EmailMessage:
    s = Settings(
        database_url=base, smtp_host="x", correo_remitente="Trail Peñasagra <area@ejemplo.test>"
    )
    return TransporteSmtp(s)._construir(m)


def test_la_baja_de_un_clic_viaja_en_una_linea(base_migrada):
    direccion = f"<{AREA}/comunicaciones/baja/un-clic?token=123456.{'a' * 43}>"
    m = replace(
        _mensaje(asunto="Ñandúes y más " * 10, cuerpo="Línea larga. " * 700),
        cabeceras=(
            ("List-Unsubscribe", direccion),
            ("List-Unsubscribe-Post", "List-Unsubscribe=One-Click"),
        ),
    )
    crudo = _viaja(_construir(base_migrada, m))
    lineas = crudo.split(b"\r\n")
    assert f"List-Unsubscribe: {direccion}".encode() in lineas
    assert b"List-Unsubscribe-Post: List-Unsubscribe=One-Click" in lineas
    assert max(map(len, lineas)) < 998
    leido = message_from_bytes(crudo, policy=policy.default)
    assert leido["List-Unsubscribe"] == direccion
    assert leido["Subject"] == m.asunto.strip() or leido["Subject"] == m.asunto
    assert leido.get_body(("plain",)).get_content().split() == m.texto.split()


def test_los_demas_correos_no_llevan_cabeceras_nuevas(base_migrada):
    for nombre, ejemplo in ejemplos.EJEMPLOS.items():
        msg = _construir(base_migrada, plantillas.renderizar(nombre, "a@b.test", ejemplo.datos))
        assert msg.policy is EmailMessage().policy
        assert sorted(msg.keys()) == sorted(
            ["Subject", "From", "To", "Date", "Message-ID", "Auto-Submitted", "MIME-Version"]
            + ["Content-Type"]
        )


def test_una_cabecera_no_admite_saltos(base_migrada):
    m = replace(_mensaje(), cabeceras=(("List-Unsubscribe", "<https://e.test>\r\nBcc: x@y.z"),))
    with pytest.raises(ValueError):
        _construir(base_migrada, m)
