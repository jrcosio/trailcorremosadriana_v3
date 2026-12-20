/**
 * Enlaces con token (feature 013, FR-029, R5): la página lee `?token=` una sola vez, lo retira de
 * la barra de direcciones con `history.replaceState` y lo envía por POST. Así no queda en el
 * historial ni sale en el `Referer` (además, Caddy envía `Referrer-Policy: no-referrer`).
 */
import { useEffect, useState } from 'react';

export function tokenDeUrl(search: string): string | null {
  return new URLSearchParams(search).get('token') || null;
}

/** Token de la URL al montar la pantalla; el efecto lo retira antes de cualquier envío. */
export function useTokenDeLaUrl(): string | null {
  const [token] = useState(() => (typeof window === 'undefined' ? null : tokenDeUrl(window.location.search)));
  useEffect(() => {
    if (token) window.history.replaceState(window.history.state, '', window.location.pathname);
  }, [token]);
  return token;
}
