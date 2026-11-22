// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { pokazWartosc } from "../../common/config-model.js";
import { plikiRoznicZlozonych } from "../../common/differences-model.js";
import { kontekstZapisuZasobu } from "../../common/config-resources-actions.js";
import { errorReason } from "../../common/resource-model.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { section } from "../section/section.js";
import { widokRoznic } from "../differences/differences.js";
import { potwierdzAkcje } from "../confirm-adapter/confirm-adapter.js";

/* Podgląd zmiany wspólny dla Danaco Config i narzędzi (edytory instrukcji, MCP, polityki, zmiennych, podagentów, nowego miejsca, formularz miejsca, limity kosztów, reguły kont):
   ryzyko, „było → będzie”, różnice złożonych plików, kontroler podglądu liczonego samego po zmianie pola i blok z przyciskiem „Zapisz zmianę…”. */
const OCENY_RYZYKA_PODGLADU = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };

function listaRoznic(podglad) {
  const roznice = tablica(podglad.roznice);
  if (!roznice.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-roznic" }, "Zmiana nie ma opisu różnic.");
  return factList({ key: "podglad-zasobu-roznice", label: "Różnice zmiany", items: roznice.map((r, i) => ({
    id: "r" + i, label: r.etykieta, value: h("span", { klasa: "config-resource-preview-wartosc" }, h("span", { klasa: "config-resource-preview-bylo" }, pokazWartosc(r.bylo)), " → ", h("strong", null, pokazWartosc(r.jest))),
  })) });
}

function roznicePlikow(podglad) {
  const miejsca = Object.entries(podglad.roznice_zlozone || {});
  if (!miejsca.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-skladania" }, "Żadne miejsce tej zmiany nie działa na tym serwerze, więc złożenie nastąpi przy wdrożeniu na drugim.");
  return miejsca.map(([miejsce, lista]) => {
    const pliki = plikiRoznicZlozonych(lista);
    return rozwijanyBlok("config-podglad-zasobu-miejsce|" + miejsce, [miejsce, plakietka(pliki.length ? "info" : "neutralna", pliki.length ? "zmienia " + pliki.length + " plików" : "bez zmian", null)],
      pliki.length ? pliki.map((p, i) => rozwijanyBlok("config-podglad-zasobu-plik|" + miejsce + "|" + p.plik, [p.plik, plakietka(p.rodzaj === "zmieniony" ? "info" : "neutralna", p.rodzaj, null)],
        widokRoznic({ klucz: "podglad-zasobu-" + miejsce + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik + " (" + miejsce + ")", wiersze: p.wiersze }), i === 0))
        : h("p", { klasa: "przyciszone" }, "Złożone pliki nie różnią się od obecnych."), false);
  });
}

function trescPodgladuZmiany(podglad, wygaslo, opcje) {
  const klucz = opcje.klucz || "zasoby";
  return [
    h("div", { klasa: "config-resource-preview-ryzyko", klucz: "podglad-zasobu|ryzyko|" + klucz }, plakietka(OCENY_RYZYKA_PODGLADU[podglad.ryzyko.poziom] || "uwaga", "Ryzyko: " + podglad.ryzyko.poziom, null), h("span", null, podglad.ryzyko.powod)),
    listaRoznic(podglad),
    tablica(podglad.uwagi).length ? h("ul", { klasa: "config-resource-preview-lista", klucz: "podglad-zasobu|uwagi|" + klucz }, podglad.uwagi.map((u, i) => h("li", { klucz: "uwaga|" + i }, u))) : null,
    podglad.wdrozenie_probne ? komunikat("info", "Wdrożenie próbne polityki przeszło: " + podglad.wdrozenie_probne, null) : null,
    h("h3", { klasa: "k-etykieta" }, "Jak zmienią się miejsca, których dotyczy zmiana"),
    roznicePlikow(podglad),
    podglad.podglad_instrukcji ? rozwijanyBlok("config-podglad-zasobu-instrukcja|" + klucz, "Instrukcja po złożeniu (cała)", h("pre", { klasa: "config-resource-preview-plik", tabindex: "0", "aria-label": "Instrukcja po złożeniu" }, podglad.podglad_instrukcji), false) : null,
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : h("p", { klasa: "k-maly" }, "Podgląd jest ważny 30 minut. Zapis wymaga potwierdzenia w oknie."),
    opcje.bezZapisu ? null : h("div", { klasa: "config-resource-preview-przyciski", klucz: "podglad-zasobu|zapisz|" + klucz },
      h("button", {
        type: "button", klasa: "button", disabled: wygaslo || !opcje.serwerZapisu ? true : null, klucz: "podglad-zasobu|zapisz|przycisk|" + klucz, "data-akcja": "save-resource",
        opis: "Otwiera okno potwierdzenia zapisu. Zmiana zostanie zatwierdzona w historii konfiguracji i sprawdzona prawdziwym złożeniem miejsc.",
        onclick: () => potwierdzAkcje(kontekstZapisuZasobu(opcje.serwerZapisu, podglad, opcje.poSukcesie)),
      }, "Zapisz zmianę…")),
  ];
}

/* ----- podgląd zmian formularza liczony sam ----- */
const ZWLOKA_PODGLADU_ZMIANY_MS = 600;
const PODGLADY = new Map();

/* Stan podglądu formularza o danym kluczu: `{ podglad, trwa, blad, wygasaO }` oraz podpis sprawdzonych zmian. */
export function stanPodgladu(klucz) {
  if (!PODGLADY.has(klucz)) PODGLADY.set(klucz, { podglad: null, trwa: false, blad: null, wygasaO: 0, zegar: null, numer: 0, podpis: "{}" });
  return PODGLADY.get(klucz);
}

export function wyczyscPodglad(stan) {
  clearTimeout(stan.zegar);
  Object.assign(stan, { podglad: null, trwa: false, blad: null, zegar: null, numer: stan.numer + 1, podpis: "{}" });
}

/* Wołane przy każdym rysowaniu formularza z jego zmienionymi wartościami: nowy zestaw zmian planuje podgląd po chwili bezczynności, brak zmian czyści stan.
   `pobierz(zmienione)` zwraca `{ ok, dane }` albo `{ ok: false, blad, kod }`. */
export function synchronizujPodglad(stan, zmienione, pobierz) {
  const podpis = JSON.stringify(zmienione);
  if (podpis === stan.podpis) return;
  wyczyscPodglad(stan);
  stan.podpis = podpis;
  if (podpis === "{}") return;
  const numer = stan.numer;
  stan.trwa = true;
  stan.zegar = setTimeout(async () => {
    stan.zegar = null;
    const odp = await pobierz(zmienione);
    if (numer !== stan.numer) return;
    stan.trwa = false;
    if (odp.ok) Object.assign(stan, { podglad: odp.dane, wygasaO: Date.now() + (odp.dane.wygasa_s || 1800) * 1000 });
    else stan.blad = odp;
    odswiezWidok();
  }, ZWLOKA_PODGLADU_ZMIANY_MS);
}

/* „Zastosuj” nie czeka na bezczynność: zwraca ważny podgląd tych zmian (albo liczy go od razu); błąd usługi wraca jako wyjątek i zostaje w oknie potwierdzenia. */
export async function pewnyPodglad(stan, zmienione, pobierz) {
  const podpis = JSON.stringify(zmienione);
  if (stan.podglad && stan.podpis === podpis && Date.now() <= stan.wygasaO) return stan.podglad;
  clearTimeout(stan.zegar);
  stan.numer += 1;
  const odp = await pobierz(zmienione);
  if (!odp.ok) { Object.assign(stan, { trwa: false, blad: odp, podpis }); throw new Error(odp.blad); }
  Object.assign(stan, { podglad: odp.dane, wygasaO: Date.now() + (odp.dane.wygasa_s || 1800) * 1000, trwa: false, blad: null, podpis });
  return odp.dane;
}

/* `stan`: `{podglad, trwa, blad, wygasaO}` edytora; `opcje`: `{serwerZapisu, poSukcesie, tytul, klucz}`. */
export function blokPodgladuZasobu(stan, opcje) {
  if (!stan.trwa && !stan.blad && !stan.podglad) return null;
  const klucz = opcje.klucz || "zasoby";
  const wygaslo = !!(stan.wygasaO && Date.now() > stan.wygasaO);
  const zasob = { state: stan.trwa ? "loading" : (stan.blad ? "error" : "ready"), data: stan.podglad || null, error: stan.blad ? { message: errorReason(stan.blad.blad), code: stan.blad.kod || null } : null, fetchedAt: null, source: "manual", reload: null };
  return section({ key: "config-podglad-zasobu-" + klucz, title: opcje.tytul || "Podgląd zmiany", subtitle: "Nic nie zostało jeszcze zapisane. Tak będzie po zapisie." },
    resourceView(zasob, { key: "podglad-" + klucz, what: "podgląd zmiany", height: 160, render: (podglad) => trescPodgladuZmiany(podglad, wygaslo, opcje) }));
}
