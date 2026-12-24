/** Dejar de recibir las novedades desde un correo (feature 024 · US4), sin red. */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup as pintar } from 'react-dom/server';
import { clavePantalla } from '@/area/Area';
import { faseInicial, PantallaBaja, type FaseBaja } from '@/area/pantallas/BajaComunicaciones';
import { TEXTOS } from '@/area/lib/textos';

const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const pantalla = (fase: FaseBaja) => pintar(<PantallaBaja fase={fase} />);
const leida = (recibe: boolean, cambios = {}): FaseBaja => ({ tipo: 'leida', datos: { correo: 'a***@e***.test', recibe }, enviando: false, fallo: '', ...cambios });

describe('página de baja de las novedades (FR-029 a FR-031)', () => {
  it('sin código no pregunta nada, y con el de una prueba tampoco', () => {
    expect(faseInicial(null)).toEqual({ tipo: 'no_sirve' });
    expect(faseInicial('prueba')).toEqual({ tipo: 'prueba' });
    expect(faseInicial('7.abc')).toEqual({ tipo: 'comprobando' });
    expect(clavePantalla('/area-penasagra/comunicaciones/baja')).toBe('comunicaciones/baja');
  });

  it('dice de qué cuenta es, sin la dirección entera, y qué seguirá recibiendo', () => {
    const html = pantalla(leida(true));
    expect(texto(html)).toContain('¿Quieres dejar de recibir las novedades? Dejaremos de enviar las novedades de la asociación a a***@e***.test .');
    expect(html).toContain(TEXTOS.sinNovedadesSigue);
    // Un único botón: abrir la página no cambia nada.
    expect(html.match(/<button/g)).toHaveLength(1);
    expect(html).toContain('>Dejar de recibirlas</button>');
    expect(html).toContain('href="/area-penasagra/perfil"');
  });

  it('mientras se guarda no se puede repetir, y un fallo deja intentarlo otra vez', () => {
    expect(pantalla(leida(true, { enviando: true }))).toMatch(/<button[^>]*disabled=""[^>]*>Guardando…/);
    const html = pantalla(leida(true, { fallo: 'No se ha podido conectar.' }));
    expect(html).toContain('role="alert">No se ha podido conectar.</p>');
    expect(html).toContain('>Dejar de recibirlas</button>');
  });

  it('hecha, o si ya estaba, lo confirma y no ofrece nada más que el perfil', () => {
    const html = pantalla(leida(false));
    expect(texto(html)).toContain('Ya no recibirás las novedades No enviaremos más novedades de la asociación a a***@e***.test .');
    expect(html).toContain('role="status"');
    expect(html).not.toContain('<button');
  });

  it('una cuenta dada de baja de la web, un enlace que no vale y uno de prueba', () => {
    expect(texto(pantalla({ tipo: 'leida', datos: { correo: null, recibe: false }, enviando: false, fallo: '' }))).toContain('No recibes nada La cuenta de este enlace ya se dio de baja de la web');
    const malo = pantalla({ tipo: 'no_sirve' });
    expect(malo).toContain('Este enlace no sirve');
    expect(malo).toContain('href="/area-penasagra/perfil"');
    expect(texto(pantalla({ tipo: 'prueba' }))).toContain('Este enlace es de una prueba');
  });

  it('comprobando, y un fallo de conexión con Reintentar', () => {
    expect(pantalla({ tipo: 'comprobando' })).toContain('Comprobando el enlace…');
    const html = pintar(<PantallaBaja fase={{ tipo: 'fallo', mensaje: 'Sin conexión.' }} onReintentar={() => {}} />);
    expect(html).toContain('Sin conexión.');
    expect(html).toContain('>Reintentar</button>');
  });
});

/** Caddy anota la dirección pedida cuando la API se corta a mitad de una respuesta (FR-037). */
describe('registros de Caddy', () => {
  const [, patron] = readFileSync(new URL('../../infra/caddy/Caddyfile', import.meta.url), 'utf8').match(/request>uri regexp "(.+?)" "\$\{1\}…"/) ?? [];
  const tapada = (uri: string) => uri.replace(new RegExp(patron, 'g'), '$1…');

  it('no llevan el código de la baja, el del carnet ni lo que se busca', () => {
    expect(patron).toBeTruthy();
    expect(tapada('/api/area/comunicaciones/baja?token=7.abc_-9')).toBe('/api/area/comunicaciones/baja?token=…');
    expect(tapada('/api/area/comunicaciones/baja/un-clic?token=7.abc&x=1')).toBe('/api/area/comunicaciones/baja/un-clic?token=…&x=1');
    expect(tapada('/api/area/verificar/abc_-9')).toBe('/api/area/verificar/…');
    expect(tapada('/api/admin/area/cuentas?limite=5&q=ana%40ejemplo.test')).toBe('/api/admin/area/cuentas?limite=5&q=…');
    expect(tapada('/api/content?admin=1')).toBe('/api/content?admin=1');
  });
});
