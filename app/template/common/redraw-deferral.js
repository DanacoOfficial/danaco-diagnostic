// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Odroczenie rysowania w trakcie wciśnięcia przycisku myszy (D-1.1, klocek `form`) ----------
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Odroczenie rysowania w trakcie wciśnięcia przycisku myszy (klocek `form`) ----------
   Przerysowanie widoku między wciśnięciem a zwolnieniem przycisku myszy zmienia układ strony (nowy błąd pod polem, odświeżona sekcja, nowy stan) albo podmienia węzły,
   więc zwolnienie trafia w inne miejsce i kliknięcie ginie. Tak ginęło pierwsze kliknięcie „Zastosuj” zaraz po wpisaniu w pole: opuszczenie pola przerysowywało formularz
   w połowie kliknięcia. Bramka zbiera żądania przerysowania, gdy wskaźnik jest wciśnięty (`press`), i wykonuje je raz, po zakończeniu kliknięcia (`release` → zadanie po zdarzeniu `click`).
   Bez DOM, żeby dało się ją sprawdzić w Node: licznik czasu i funkcję przerysowania podaje wywołujący. Jeśli zwolnienie nie nadejdzie (okno straciło fokus, anulowany wskaźnik),
   po `limitMs` bramka sama puszcza zaległe przerysowanie. */
export function createRedrawGate(options) {
  const opts = options || {};
  const redraw = opts.redraw;
  const setTimer = opts.setTimer || setTimeout;
  const clearTimer = opts.clearTimer || clearTimeout;
  const limitMs = Number.isFinite(opts.limitMs) ? opts.limitMs : 2000;
  if (typeof redraw !== "function") throw new Error("Bramka przerysowania wymaga funkcji `redraw`.");
  const state = { pressed: false, pending: false, limitTimer: null, flushTimer: null };

  function flush() {
    state.flushTimer = null;
    if (state.pressed || !state.pending) return;
    state.pending = false;
    redraw();
  }

  function stopLimit() {
    if (state.limitTimer !== null) { clearTimer(state.limitTimer); state.limitTimer = null; }
  }

  return {
    /* Wskaźnik wciśnięty: kolejne `request` czekają na `release`. */
    press() {
      state.pressed = true;
      stopLimit();
      state.limitTimer = setTimer(() => { state.limitTimer = null; state.pressed = false; flush(); }, limitMs);
    },
    /* Wskaźnik zwolniony: zaległe przerysowanie idzie w osobnym zadaniu, po zdarzeniu `click` tego samego kliknięcia. */
    release() {
      if (!state.pressed) return;
      state.pressed = false;
      stopLimit();
      if (state.pending && state.flushTimer === null) state.flushTimer = setTimer(flush, 0);
    },
    /* Żądanie przerysowania: od razu, gdy wskaźnik nie jest wciśnięty; inaczej zapamiętane (wiele żądań to jedno przerysowanie). */
    request() {
      if (state.pressed) { state.pending = true; return false; }
      // Przerysowanie zrobione teraz obejmuje też zaległe żądanie.
      state.pending = false;
      redraw();
      return true;
    },
    isPressed: () => state.pressed,
    hasPending: () => state.pending,
  };
}
