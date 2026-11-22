// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import {
  ilosc,
  liczba,
  liczbaLub,
  mnoga,
  ms,
  odniesienie,
  pobierz,
  tablica,
} from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { adresStron } from "../../common/routes.js";
import { stanSerwera } from "../../common/for-areas.js";
import { kolejnoscSerwerow, wylaczony } from "../../common/servers.js";
import { widokZPakietuNaZadanie } from "../../common/on-demand-package.js";

/* ---------- Strony i usługi firmy (sprawdzane z zewnątrz przez oba serwery): dane i kafelek Pulpitu ----------
   Widoki listy (`#/strony`) i szczegółów celu (`#/strony/<id>`) są w pakiecie na żądanie „platforms” (`pages/pages-view.js`); tu zostają dane celów, ocena i kafelek. */
const NIEAKTUALNE_PO_CYKLACH = 5;

export const WAGA_STANU_STRONY = { blad: 0, uwaga: 1, nieznany: 2, ok: 3 };

export function sekcjeStron() {
  const wynik = [];
  for (const nazwa of kolejnoscSerwerow()) {
    const wpis = pobierz(app.stan, "serwery", nazwa);
    if (!wpis || wylaczony(wpis)) continue;
    const st = stanSerwera(wpis);
    const sekcja = st && st.strony;
    if (!sekcja || typeof sekcja !== "object" || sekcja.dostepne === false) continue;
    const zmierzono = ms(sekcja.zmierzono);
    const cykl = liczbaLub(sekcja.co_ile_s, 120) * 1000;
    wynik.push({ serwer: nazwa, sekcja, nieaktualna: wpis.osiagalny === false || zmierzono === null || odniesienie() - zmierzono > NIEAKTUALNE_PO_CYKLACH * cykl });
  }
  return wynik;
}

/* Cele ze wszystkich sekcji; wynik „z zewnątrz” (sprawdzenie przez drugi serwer) jest główny, a gdy go nie ma albo jest nieświeży — własne. */
export function celeStron() {
  const mapa = new Map();
  for (const { serwer, sekcja, nieaktualna } of sekcjeStron()) {
    for (const c of tablica(sekcja.cele)) {
      if (!c || typeof c !== "object" || typeof c.id !== "string") continue;
      const wpis = mapa.get(c.id) || { id: c.id, cel: c, wyniki: [] };
      if (c.serwer === serwer) wpis.cel = c;
      mapa.set(c.id, wpis);
    }
    for (const w of tablica(sekcja.wyniki)) {
      const wpis = w && typeof w === "object" ? mapa.get(w.id) : null;
      if (wpis) wpis.wyniki.push(Object.assign({}, w, { sprawdzajacy: serwer, nieaktualny: nieaktualna }));
    }
  }
  for (const e of mapa.values()) {
    const swieze = e.wyniki.filter((w) => !w.nieaktualny);
    e.zewnatrz = swieze.find((w) => w.droga === "zewnatrz") || null;
    e.lokalnie = swieze.find((w) => w.droga === "lokalnie") || null;
    e.glowny = e.zewnatrz || e.lokalnie || e.wyniki[0] || null;
    e.nieaktualny = e.glowny ? e.glowny.nieaktualny === true : false;
    e.stan = e.glowny && WAGA_STANU_STRONY[e.glowny.stan] !== undefined ? e.glowny.stan : "nieznany";
    e.krytyczny = e.stan === "blad" && e.cel.poziom_maks !== "informacja";
  }
  return Array.from(mapa.values());
}

export function stanCeluStrony(e) {
  if (e.stan === "ok") return ["ok", "Działa"];
  if (e.stan === "uwaga") return ["uwaga", "Wymaga uwagi"];
  if (e.stan === "blad") return e.krytyczny ? ["krytyczne", "Nie działa"] : ["info", "Nie odpowiada"];
  return ["neutralna", "Brak wyniku"];
}

function podsumowanieStron(lista) {
  const wazne = lista.filter((e) => e.cel.grupa !== "testowe");
  return {
    razem: lista.length, wazne: wazne.length,
    niedziala: lista.filter((e) => e.krytyczny),
    uwaga: wazne.filter((e) => e.stan === "uwaga" || (e.stan === "blad" && !e.krytyczny)),
    brak: wazne.filter((e) => e.stan === "nieznany"),
    testowe: lista.filter((e) => e.cel.grupa === "testowe"),
  };
}

export function czasOdpowiedziTekst(w) {
  return w && Number.isFinite(w.czas_ms) ? liczba(w.czas_ms, 0) + " ms" : null;
}

export function certyfikatTekst(w) {
  if (!w || !Number.isFinite(w.certyfikat_dni)) return null;
  return w.certyfikat_dni < 0 ? "wygasł" : ilosc(w.certyfikat_dni, "dzień", "dni", "dni");
}

export function znacznikStron() {
  const sum = podsumowanieStron(celeStron());
  if (sum.niedziala.length) return { tekst: String(sum.niedziala.length), poziom: "krytyczne", etykieta: sum.niedziala.length + " " + mnoga(sum.niedziala.length, "strona lub usługa nie działa", "strony lub usługi nie działają", "stron lub usług nie działa") };
  if (sum.uwaga.length) return { tekst: String(sum.uwaga.length), poziom: "uwaga", etykieta: ilosc(sum.uwaga.length, "pozycja wymaga uwagi", "pozycje wymagają uwagi", "pozycji wymaga uwagi") };
  return null;
}

/* Ocena całości (tekst, opis, poziom) dla kafelka Pulpitu i nagłówka listy; `sum` to podsumowanie z podziałem na stany. */
export function werdyktStron(lista) {
  const sum = podsumowanieStron(lista);
  if (!lista.length) return { poziom: "neutralna", tekst: "Brak danych", opis: "Sprawdzanie stron nie jest włączone albo trwa pierwsze sprawdzenie.", sum };
  if (sum.niedziala.length) {
    const n = sum.niedziala.length;
    return { poziom: "krytyczne", tekst: n + " " + mnoga(n, "nie działa", "nie działają", "nie działa"), opis: sum.niedziala.slice(0, 3).map((e) => e.cel.nazwa).join(", ") + (n > 3 ? " i jeszcze " + (n - 3) : ""), sum };
  }
  if (sum.uwaga.length) {
    const n = sum.uwaga.length;
    return { poziom: "uwaga", tekst: n + " " + mnoga(n, "wymaga uwagi", "wymagają uwagi", "wymaga uwagi"), opis: sum.uwaga.slice(0, 3).map((e) => e.cel.nazwa).join(", ") + (n > 3 ? " i jeszcze " + (n - 3) : ""), sum };
  }
  return { poziom: "ok", tekst: "Wszystko działa", opis: ilosc(sum.wazne, "strona lub usługa", "strony i usługi", "stron i usług") + " bez zastrzeżeń", sum };
}

export function kafelekStron() {
  const lista = celeStron();
  const w = werdyktStron(lista);
  return h("a", {
    klasa: ["tile", "tile-stron", w.poziom === "neutralna" ? null : "tile-" + w.poziom], href: adresStron(), klucz: "kafelek-stron",
    "aria-label": "Strony i usługi: " + w.tekst + (w.opis ? ", " + w.opis : "") + ". Otwórz listę.",
  },
    h("div", { klasa: "tile-gora" }, h("div", null,
      h("h2", { klasa: "k-tytul-karty tile-nazwa-serwera" }, ikona("serwer"), "Strony i usługi"),
      h("p", { klasa: "k-maly" }, "Sprawdzane z zewnątrz przez oba serwery"))),
    h("div", null, h("p", { klasa: ["tile-werdykt", "tekst-" + w.poziom] }, ikona(w.poziom === "neutralna" ? "neutralna" : w.poziom), w.tekst), h("p", { klasa: "k-maly" }, w.opis)),
    h("div", { klasa: "tile-stopka" }, h("span", { klasa: "tile-link-tekst" }, "Otwórz listę"), ikona("szewron-podwojny", "szewron kafelek-szewron")));
}

/* ---------- Wejścia widoków z pakietu na żądanie „platforms” (routes `sites` i `site`; opis do czasu załadowania pakietu) ---------- */
const OPIS_LISTY_STRON = { h1: "Strony i usługi", lead: "Strony i usługi firmy sprawdzane z zewnątrz przez oba serwery.", noConnection: "Strony i usługi są dostępne, gdy strona ma połączenie z usługą diagnostyki." };

const OPIS_CELU_STRONY = { h1: "Strona lub usługa", lead: "Stan, dostępność i przerwy jednej pozycji.", noConnection: "Strony i usługi są dostępne, gdy strona ma połączenie z usługą diagnostyki." };

export function widokStrony() {
  return widokZPakietuNaZadanie(app.trasa, "stronyListaView", OPIS_LISTY_STRON, "platforms");
}

export function widokCelStrony(t) {
  return widokZPakietuNaZadanie(t, "stronyCelView", OPIS_CELU_STRONY, "platforms");
}
