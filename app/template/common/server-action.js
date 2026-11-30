// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Czynność serwera: przygotuj → wykonaj, bez DOM ----------
   Wspólna pętla kart Drukarka i Skaner (`printerRunAction`, `scannerRunAction`) i opis okna potwierdzenia. Okno otwiera `confirmServerAction` (`confirm-server-action.js`),
   a tu jest część bez DOM, którą sprawdzają testy w Node.
   Klient (`client`) to obiekt `{ actionPrepare(action), actionExecute(token) }`; obie metody zwracają obietnicę `{ ok: true, data }` albo `{ ok: false, error: { code, text } }`
   (tak działają `printerApiClient` i `scannerApiClient`). Czynność to `{ akcja, cel }` z kontraktu usługi (`/api/akcje/przygotuj`). */
export const SERVER_ACTION_TEXTS = {
  notPrepared: "Usługa nie przygotowała tej czynności.",
  needsPassword: "Ta czynność dotyczy chronionego obszaru serwera i wymaga hasła Danaco Official. Wykonaj ją w oknie napraw.",
  failed: "Czynność nie powiodła się.",
  done: "Czynność została wykonana.",
};

const SERVER_ACTION_LABELS = { effects: "Co się stanie", warnings: "Uwaga" };

/* Błąd usługi jako wyjątek z kodem; `texts` (kod → tekst, np. `KOMUNIKATY_BLEDOW`) ma pierwszeństwo przed tekstem z odpowiedzi. */
export function serverActionError(error, texts) {
  const code = error && error.code ? error.code : undefined;
  const known = code && texts && Object.prototype.hasOwnProperty.call(texts, code) && texts[code] ? texts[code] : null;
  const text = known || (error && typeof error.text === "string" && error.text) || SERVER_ACTION_TEXTS.failed;
  return Object.assign(new Error(text), { code });
}

/* Przygotowanie i wykonanie jednej czynności; zwraca odpowiedź usługi (`komunikat`, `szczegoly`).
   `options`: `server` (nazwa serwera dodawana do czynności jako `serwer`), `errorTexts` (jak `texts` wyżej), `onError(error)` (wołane przed rzuceniem błędu usługi). */
export async function runServerAction(client, action, options = {}) {
  if (!client || typeof client.actionPrepare !== "function" || typeof client.actionExecute !== "function") throw new Error("Czynność serwera wymaga klienta z metodami actionPrepare i actionExecute.");
  const fail = (error) => {
    if (typeof options.onError === "function") options.onError(error);
    throw serverActionError(error, options.errorTexts);
  };
  const prepared = await client.actionPrepare(options.server ? Object.assign({ serwer: options.server }, action) : action);
  if (!prepared.ok) fail(prepared.error);
  const data = prepared.data;
  if (!data || typeof data.token !== "string") throw new Error(SERVER_ACTION_TEXTS.notPrepared);
  if (data.wymaga_hasla === true) throw new Error(SERVER_ACTION_TEXTS.needsPassword);
  const done = await client.actionExecute(data.token);
  if (!done.ok) fail(done.error);
  return done.data;
}

/* Wynik czynności z okna: usługa oddaje go wprost albo w `szczegoly` (pola `szczegoly` wygrywają). */
export function serverActionDetails(data) {
  if (!data || typeof data !== "object") return {};
  return data.szczegoly && typeof data.szczegoly === "object" && !Array.isArray(data.szczegoly) ? Object.assign({}, data, data.szczegoly) : data;
}

/* Lista czynności okna: `actions` albo pojedyncza `action`. */
export function serverActionList(spec) {
  const list = spec && Array.isArray(spec.actions) ? spec.actions : (spec && spec.action ? [spec.action] : []);
  if (!list.length) throw new Error("Czynność serwera wymaga co najmniej jednej czynności (action albo actions).");
  return list;
}

/* Fakty okna: `facts` (pary [etykieta, wartość, "mono"?]), potem „Co się stanie” z `effects` i „Uwaga” z `warnings`. */
export function serverActionFacts(spec) {
  const facts = Array.isArray(spec.facts) ? spec.facts.slice() : [];
  if (Array.isArray(spec.effects) && spec.effects.length) facts.push([SERVER_ACTION_LABELS.effects, spec.effects.join(" ")]);
  if (Array.isArray(spec.warnings) && spec.warnings.length) facts.push([SERVER_ACTION_LABELS.warnings, spec.warnings.join(" ")]);
  return facts;
}

/* Tekst powiadomienia po sukcesie: komunikat usługi przy jednej czynności, inaczej `successMessage`, inaczej tekst domyślny. */
export function serverActionNotice(spec, results) {
  const fromService = results.length === 1 && results[0] && typeof results[0].komunikat === "string" && results[0].komunikat ? results[0].komunikat : null;
  return fromService || spec.successMessage || SERVER_ACTION_TEXTS.done;
}

/* Opis okna ze starego kontekstu kart Drukarka i Skaner (klucze polskie: tytul, przycisk, fakty, coSieStanie, ostrzezenia, ryzyko, odwracalne, cofniecie, podglad, akcje…)
   na opis `confirmServerAction` (klucze angielskie). Klienta i `onError` dodaje wywołujący. */
export function serverActionFromContext(context) {
  const c = context || {};
  return {
    actions: Array.isArray(c.akcje) ? c.akcje : [{ akcja: c.akcja, cel: c.cel }],
    verb: c.przycisk, title: c.tytul, target: c.cel_opis || null,
    facts: c.fakty, effects: c.coSieStanie, warnings: c.ostrzezenia,
    risk: c.ryzyko ? { level: c.ryzyko.poziom, reason: c.ryzyko.powod } : undefined,
    reversible: { value: c.odwracalne, note: c.cofniecie },
    preview: c.podglad, danger: c.danger === true,
    successMessage: c.tytulSukcesu, onSuccess: c.poSukcesie,
  };
}
