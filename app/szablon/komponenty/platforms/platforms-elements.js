import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc } from "../../wspolne/formatowanie.js";
import { plakietka } from "../plakietka/plakietka.js";
import { COMPONENT_BADGE_LEVELS } from "./platforms-model.js";

/* ---------- Platformy: drobne elementy wspólne dla listy, szczegółów i usług firmy ---------- */
export const UNIT_STATE_LABELS = { dziala: "Działa", awaria: "Awaria", zatrzymana: "Zatrzymana", uruchamia: "Uruchamia się", zatrzymuje: "Zatrzymuje się" };

export const CONTAINER_STATE_LABELS = { dziala: "Działa", zatrzymany: "Zatrzymany", restartuje: "Restartuje się", wstrzymany: "Wstrzymany", inny: "Inny stan" };

export const RATING_LABELS = { ok: "Działa", warning: "Wymaga uwagi", critical: "Nie działa", unknown: "Brak danych", neutral: "Wyłączona celowo" };

export function certificateText(dni) {
  if (!Number.isFinite(dni)) return null;
  if (dni < 0) return "wygasł";
  return ilosc(Math.floor(dni), "dzień", "dni", "dni");
}

/* Liczba dni do końca certyfikatu; przy ocenie ostrzeżenia albo krytycznej jako plakietka z hostem w opisie. */
export function certificateBadge(certyfikat) {
  if (!certyfikat) return null;
  const poziom = certyfikat.ocena === "critical" ? "krytyczne" : (certyfikat.ocena === "warning" ? "uwaga" : null);
  const tekst = certificateText(certyfikat.min_dni);
  return poziom ? plakietka(poziom, tekst, "Certyfikat wygasa wkrótce: " + certyfikat.host) : tekst;
}

/* Ocena składnika (critical, warning, unknown, ok, neutral) jako plakietka; `tekst` zastępuje domyślną nazwę oceny. */
export function ratingBadge(ocena, tekst, opis) {
  return plakietka(COMPONENT_BADGE_LEVELS[ocena] || "neutralna", tekst || RATING_LABELS[ocena] || RATING_LABELS.unknown, opis || null);
}

/* Szkielet tabeli „klucz → wartość” w bloku (dl); puste wartości są pomijane. */
export function factsList(klucz, wiersze) {
  const pozycje = wiersze.filter((w) => w && w[1] !== null && w[1] !== undefined && w[1] !== "");
  if (!pozycje.length) return null;
  return h("dl", { klasa: "platforms-facts", klucz }, pozycje.map((w) => h("div", { klucz: klucz + "|" + w[0], opis: w[2] || null }, h("dt", null, w[0]), h("dd", null, w[1]))));
}
