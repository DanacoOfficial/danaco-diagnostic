import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, wiekOd } from "../../wspolne/formatowanie.js";

/* ---------- Wspólne drobiazgi strony „Sesje”: czas, wiek, odnośniki. Filtry, tabela, panel i okna dają klocki widoków. ---------- */
export function sessionsTime(iso) {
  const when = dataGodzina(iso);
  if (!when) return null;
  const age = wiekOd(iso);
  return age ? when + " (" + age + " temu)" : when;
}

export function sessionsAge(iso) {
  const age = wiekOd(iso);
  return age ? age + " temu" : null;
}

/* Przycisk-odnośnik w sekcji „Powiązane”; `key` trafia do `data-link`, po którym szukają go testy. */
export function sessionsLink(text, address, hint, key) {
  return h("a", { klasa: ["przycisk", "przycisk-maly", "przycisk-obrys"], href: address, opis: hint || null, klucz: key || null, "data-link": key ? key.replace(/^link\|/, "") : null }, text);
}

export function sessionsTextLink(text, address, key) {
  return h("a", { klasa: "sessions-link", href: address, klucz: key || null }, text);
}
