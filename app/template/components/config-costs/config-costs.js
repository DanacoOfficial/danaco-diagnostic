// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { KARTY_KOSZTOW, adresKontModelu } from "../../common/routes.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { kontekstZapisuZasobu } from "../../common/config-resources-actions.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { changedValues, ensureForm } from "../../common/form-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { wykonajCzynnosc, zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu, pewnyPodglad, stanPodgladu, synchronizujPodglad, wyczyscPodglad } from "../config-resource-preview/config-resource-preview.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat } from "../message/message.js";
import { miernik } from "../gauge/gauge.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";

/* ---------- Koszty i limity: konta modelu, zużycie sesji i agentów, limity z formularzem ze schematu. Panel pokazuje i alarmuje; limity egzekwuje zespół agentów.
   Listy to `data-table` z `filter-list`, stany odczytów pokazuje `Resource`, a limity to `form` z paskiem `form-actions` i podglądem liczonym samym po zmianie pola. ---------- */
const SERWER_ZAPISU_LIMITOW = "danaco-server";
const GRUPY_ZUZYCIA = [["session", "Sesje"], ["day", "Dni"], ["agent", "Agenci w tle"], ["model", "Modele"], ["account", "Konta systemowe"], ["project", "Projekty"]];
const ZAKRESY_ZUZYCIA = [["1", "Dziś"], ["7", "7 dni"], ["30", "30 dni"]];
const ETYKIETY_POZIOMOW_LIMITU = { ok: "W normie", uwaga: "Od 80 %", krytyczne: "Limit przekroczony" };
const filtrKosztow = { grupa: "session", dni: "7" };
const podgladLimitow = stanPodgladu("koszty-limity");

function usd(wartosc) {
  return Number.isFinite(wartosc) ? "$" + liczba(wartosc, 2) : "—";
}

function dataIso(przesuniecieDni) {
  return new Date(Date.now() - przesuniecieDni * 86400000).toISOString().slice(0, 10);
}

function sciezkaZuzycia() {
  return "/api/costs/usage?group=" + encodeURIComponent(filtrKosztow.grupa) + "&from=" + dataIso(Number(filtrKosztow.dni) - 1) + "&to=" + dataIso(0);
}

export function pobierzKoszty(t) {
  if (!t || t.widok !== "koszty" || !serviceConnected()) return;
  const sciezka = t.karta === "zuzycie" ? sciezkaZuzycia() : (t.karta === "limity" ? "/api/costs/limits" : "/api/costs/accounts");
  // Dane starsze niż minuta są pobierane od nowa przy wejściu na kartę (agregacja kosztów odświeża się co 5 minut).
  pobierzZasob(sciezka, Date.now() - wpisZasobu(sciezka).pobrano > 60000);
}

function sciezkaKarty(karta) {
  return karta === "zuzycie" ? sciezkaZuzycia() : (karta === "limity" ? "/api/costs/limits" : "/api/costs/accounts");
}

function odswiezDane(karta) {
  return pobierzZasob(sciezkaKarty(karta), true);
}

/* Odczyt karty jako zasób: stany ładowania i błędu rysuje `resourceView`, a zawartość `budowa(dane)`. */
function zawartosc(sciezka, nazwa, co, budowa) {
  const zasob = zasobZWpisu(wpisZasobu(sciezka), () => pobierzZasob(sciezka, true));
  return resourceView(zasob, { key: "koszty-" + nazwa, what: co, height: 240, render: budowa });
}

/* ---------- Konta ---------- */
function poziomOkna(u) {
  return u >= 0.95 ? "krytyczne" : (u >= 0.8 ? "uwaga" : "neutralne");
}

function komorkaOknaKosztow(u, nazwa, konto) {
  return h("span", { klasa: "config-costs-okno" }, miernik({ wartosc: (u || 0) * 100, maks: 100, poziom: poziomOkna(u), etykieta: nazwa + " konta " + konto, progi: [80] }), h("span", { klasa: "config-costs-liczba" }, liczba((u || 0) * 100, 0) + " %"));
}

function stanKonta(k) {
  return k.wolne ? ["ok", "Wolne"] : [k.stan === "limited" ? "krytyczne" : "uwaga", k.stan === "limited" ? "Na limicie" : String(k.stan)];
}

function tabelaKontKosztow(d) {
  const konta = tablica(d.konta).map((k) => Object.assign({}, k, { stanOpis: stanKonta(k)[1] }));
  return filterList({
    key: "koszty-konta", items: konta, label: "Filtry kont", step: 10, emptyText: "Brak kont modelu.", text: (k) => k.id + " " + k.stanOpis,
    dimensions: [{ id: "stan", label: "Stan", value: (k) => k.stanOpis, options: [...new Set(konta.map((k) => k.stanOpis))].map((value) => ({ value, label: value })) }],
    render: (widoczne) => dataTable({
      key: "koszty-konta-tabela", label: "Konta modelu", rows: widoczne, rowLabel: (k) => "Konto " + k.id, emptyText: "Brak kont modelu.",
      columns: [
        { id: "id", label: "Konto", priority: 1, main: true, sortable: true, value: (k) => k.id },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (k) => k.stanOpis, render: (k) => plakietka(stanKonta(k)[0], k.stanOpis, null) },
        { id: "okno5", label: "Okno 5 h", priority: 2, sortable: true, value: (k) => k.util_5h || 0, render: (k) => komorkaOknaKosztow(k.util_5h, "Okno 5 godzin", k.id) },
        { id: "okno7", label: "Tydzień", priority: 2, sortable: true, value: (k) => k.util_7d || 0, render: (k) => komorkaOknaKosztow(k.util_7d, "Okno 7 dni", k.id) },
        { id: "odnowienie", label: "Odnowienie", priority: 3, value: (k) => k.reset_5h || "", render: (k) => [k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", h("br", null), k.reset_7d ? czasZWiekiem(k.reset_7d) : "—"] },
        { id: "agenci", label: "Agenci w tle", priority: 3, sortable: true, numeric: true, value: (k) => k.agenci_usd || 0, render: (k) => (k.agenci_usd ? usd(k.agenci_usd) : "—") },
      ],
      actions: () => ({ main: { label: "Zarządzaj", icon: "szewron", navigation: true, rowClick: true, href: adresKontModelu(), opis: "Tokeny, organizacje i reguły przełączania kont." } }),
    }),
  });
}

function trescKontKosztow() {
  return zawartosc("/api/costs/accounts", "konta", "stan kont modelu", (d) => {
    if (!d.dostepne) return [komunikat("info", d.powod, null)];
    return [
      ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
      d.stare ? komunikat("uwaga", "Stan kont modelu jest starszy niż pół godziny.", null) : null,
      section({ key: "koszty-konta", title: "Konta modelu", subtitle: ilosc(d.dostepne_konta, "wolne konto", "wolne konta", "wolnych kont") + " z " + tablica(d.konta).length + ". Odczyt " + (d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : "—") + " z serwera " + (d.host || "—") + "." }, tabelaKontKosztow(d)),
      h("p", { klasa: "k-maly", klucz: "konta|zarzadzanie" }, h("a", { href: adresKontModelu() }, "Zarządzaj kontami"), " — stan, organizacje, etykiety i tokeny kont."),
    ];
  });
}

/* ---------- Zużycie ---------- */
function paskiFiltrow() {
  return h("div", { klasa: "config-costs-filtry", klucz: "zuzycie|filtry" },
    h("div", { klasa: "field" }, h("label", { for: "config-costs-grupa" }, "Grupuj według"),
      h("select", { id: "config-costs-grupa", "data-akcja": "usage-group", onchange: (e) => { filtrKosztow.grupa = e.target.value; pobierzZasob(sciezkaZuzycia(), false); odswiezWidok(); } },
        GRUPY_ZUZYCIA.map(([v, e]) => h("option", { value: v, selected: v === filtrKosztow.grupa ? true : null, klucz: "grupa|" + v }, e)))),
    h("div", { klasa: "field" }, h("label", { for: "config-costs-zakres" }, "Zakres"),
      h("select", { id: "config-costs-zakres", "data-akcja": "usage-range", onchange: (e) => { filtrKosztow.dni = e.target.value; pobierzZasob(sciezkaZuzycia(), false); odswiezWidok(); } },
        ZAKRESY_ZUZYCIA.map(([v, e]) => h("option", { value: v, selected: v === filtrKosztow.dni ? true : null, klucz: "zakres|" + v }, e)))));
}

function tabelaZuzycia(d) {
  const pozycje = tablica(d.pozycje).map((p) => Object.assign({}, p, { opis: [p.etykieta, p.stan, p.projekt].filter(Boolean).join(" · ") }));
  const maks = Math.max(0.0001, ...pozycje.map((p) => p.usd || 0));
  return filterList({
    key: "koszty-zuzycie", items: pozycje, label: "Filtry zużycia", step: 15, emptyText: "Brak zużycia w tym zakresie.", text: (p) => p.opis, dimensions: [],
    render: (widoczne) => dataTable({
      key: "koszty-zuzycie-tabela", label: "Zużycie kosztów", rows: widoczne, rowLabel: (p) => p.etykieta, defaultSort: "-usd", emptyText: "Brak zużycia w tym zakresie.",
      columns: [
        { id: "pozycja", label: "Pozycja", priority: 1, main: true, sortable: true, value: (p) => p.etykieta, render: (p) => [p.etykieta, p.stan ? h("span", { klasa: "przyciszone" }, " · " + p.stan) : null, p.projekt ? h("span", { klasa: "przyciszone" }, " · " + p.projekt) : null] },
        { id: "udzial", label: "Udział", priority: 3, value: (p) => p.usd || 0, render: (p) => miernik({ wartosc: ((p.usd || 0) / maks) * 100, maks: 100, poziom: "neutralne", etykieta: "Udział w największej pozycji" }) },
        { id: "usd", label: "USD", priority: 1, sortable: true, numeric: true, value: (p) => p.usd || 0, render: (p) => usd(p.usd) },
        { id: "tury", label: "Tury", priority: 2, sortable: true, numeric: true, value: (p) => (p.tury === undefined || p.tury === null ? -1 : p.tury), render: (p) => (p.tury === undefined || p.tury === null ? "—" : liczba(p.tury, 0)) },
      ],
    }),
  });
}

function trescZuzycia() {
  return [paskiFiltrow(), zawartosc(sciezkaZuzycia(), "zuzycie", "zużycie kosztów", (d) => {
    if (d.brak_danych) return [komunikat("info", "Agregacja kosztów jeszcze nie zapisała wyniku. Pierwszy wynik pojawi się w ciągu kilku minut.", null)];
    return [
      d.stare ? komunikat("uwaga", "Dane kosztów są starsze niż 5 minut; odświeżenie zostało zlecone.", null) : null,
      section({ key: "koszty-zuzycie", title: "Zużycie " + d.od + " – " + d.do, subtitle: "Razem " + usd(d.razem_usd) + " · cennik: " + (d.cennik ? d.cennik.zrodlo : "—") + " · liczone z usage bez powtórzeń po message.id" }, tabelaZuzycia(d)),
    ];
  })];
}

/* ---------- Limity ---------- */
function polaGrupyLimitow(pola) {
  const ma = (v) => v !== null && v !== undefined;
  return pola.map((p) => {
    const dolna = ma(p.min) ? (p.minWylacznie ? "więcej niż " : "od ") + p.min : "";
    const gorna = ma(p.max) ? (p.maxWylacznie ? "mniej niż " : "do ") + p.max : "";
    const zakres = [dolna, gorna].filter(Boolean).join(" ") || "bez granic";
    return {
      id: p.pole, type: "number", label: p.tytul, required: !p.dopuszczaNull, min: ma(p.min) && !p.minWylacznie ? p.min : undefined, max: ma(p.max) && !p.maxWylacznie ? p.max : undefined,
      hint: p.opis + " Zakres: " + zakres + "." + (p.dopuszczaNull ? " Puste pole = bez limitu." : "") + (ma(p.domyslna) ? " Domyślnie " + p.domyslna + "." : "") + (p.jawna ? "" : " Wartość domyślna ze schematu."),
      validate: (v) => {
        if (v === null || v === undefined || v === "") return null;
        const n = Number(v);
        if (p.typ === "integer" && !Number.isInteger(n)) return "Podaj liczbę całkowitą.";
        if (p.minWylacznie && ma(p.min) && n <= p.min) return "Wartość musi być większa niż " + p.min + ".";
        if (p.maxWylacznie && ma(p.max) && n >= p.max) return "Wartość musi być mniejsza niż " + p.max + ".";
        return null;
      },
    };
  });
}

function formularzLimitow(konf) {
  if (konf.blad) return komunikat("uwaga", "Limitów nie da się edytować: " + konf.blad, null);
  const grupy = new Map();
  for (const p of tablica(konf.pola)) grupy.set(p.grupa, [...(grupy.get(p.grupa) || []), p]);
  const sekcje = [...grupy.entries()].map(([grupa, pola], i) => ({ id: "grupa-" + i, title: grupa, fields: polaGrupyLimitow(pola) }));
  const wartosci = {};
  for (const p of tablica(konf.pola)) wartosci[p.pole] = p.wartosc;
  const form = ensureForm("koszty-limity", sekcje, wartosci);
  const pobierz = (zmienione) => podgladZasobu(Object.assign({ rodzaj: "limits", baza: konf.baza, autor: "danaco_official" }, zmienione));
  synchronizujPodglad(podgladLimitow, changedValues(form), pobierz);
  const ryzyko = podgladLimitow.podglad ? podgladLimitow.podglad.ryzyko : null;
  const opcje = {
    target: "Limity pracy", confirmTitle: "Zapisać zmiany limitów?", successMessage: "Limity zapisane.",
    risk: ryzyko ? { level: ryzyko.poziom, reason: ryzyko.powod } : { level: "srednie", reason: "Nowe wartości limitów dostanie następna sesja." }, reversible: { value: "yes", note: "Zmianę cofniesz w Danaco Config › Historia zmian albo wpisując poprzednie wartości." },
    onApply: async (zmienioneWartosci) => {
      const podglad = await pewnyPodglad(podgladLimitow, zmienioneWartosci, pobierz);
      await wykonajCzynnosc(kontekstZapisuZasobu(SERWER_ZAPISU_LIMITOW, podglad, () => wyczyscPodglad(podgladLimitow)));
    },
  };
  return section({ key: "koszty-limity-formularz", title: "Limity pracy", subtitle: "Schemat pól i granice pochodzą z kontraktu limitów (" + (konf.schemat === "danaco-config" ? "danaco-config" : "kopia robocza do czasu dostarczenia schematu") + ")." },
    komunikat("info", "Panel nie egzekwuje limitów. Po przekroczeniu zespół agentów zatrzymuje pracę, zapisuje limit-raport.md i zgłasza sprawę l1; odczyt dalej jest dozwolony. Nowe wartości dostanie następna sesja.", null),
    formView(form, { label: "Limity pracy", onApply: () => applyForm(form, opcje) }),
    blokPodgladuZasobu(podgladLimitow, { serwerZapisu: SERWER_ZAPISU_LIMITOW, klucz: "limity", tytul: "Podgląd zmiany limitów", bezZapisu: true }),
    formActions(form, opcje));
}

function tabelaWobecLimitow(d) {
  const pozycje = tablica(d.pozycje);
  return filterList({
    key: "koszty-wobec-limitow", items: pozycje, label: "Filtry zużycia wobec limitów", step: 10, emptyText: "Brak pozycji do pokazania (nic nie zbliża się do limitu albo agregacja jeszcze nie zapisała wyniku).", text: (p) => p.etykieta,
    dimensions: [{ id: "poziom", label: "Poziom", value: (p) => p.poziom, options: Object.entries(ETYKIETY_POZIOMOW_LIMITU).filter(([w]) => pozycje.some((p) => p.poziom === w)).map(([value, label]) => ({ value, label })) }],
    render: (widoczne) => dataTable({
      key: "koszty-wobec-limitow-tabela", label: "Zużycie wobec limitów", rows: widoczne, rowLabel: (p) => p.etykieta, defaultSort: "-udzial", emptyText: "Brak pozycji do pokazania.",
      columns: [
        { id: "etykieta", label: "Pozycja", priority: 1, main: true, sortable: true, value: (p) => p.etykieta },
        { id: "udzial", label: "Zużycie", priority: 2, sortable: true, value: (p) => p.udzial, render: (p) => miernik({ wartosc: Math.min(p.udzial, 1) * 100, maks: 100, poziom: p.poziom === "ok" ? "neutralne" : p.poziom, etykieta: p.etykieta, progi: [80] }) },
        { id: "kwoty", label: "Zużycie / limit", priority: 2, numeric: true, value: (p) => p.zuzycie_usd, render: (p) => usd(p.zuzycie_usd) + " / " + usd(p.limit_usd) },
        { id: "poziom", label: "Stan", priority: 1, sortable: true, value: (p) => p.udzial, render: (p) => plakietka(p.poziom === "ok" ? "ok" : p.poziom, ETYKIETY_POZIOMOW_LIMITU[p.poziom] + " · " + liczba(p.udzial * 100, 0) + " %", null) },
      ],
    }),
  });
}

function tabelaSpraw(d) {
  const sprawy = tablica(d.sprawy).map((s, i) => Object.assign({ id: "sprawa-" + i }, s));
  return dataTable({
    key: "koszty-sprawy-tabela", label: "Sprawy l1", rows: sprawy, rowLabel: (s) => s.tytul, emptyText: "Brak otwartych spraw o przekroczeniu limitu.",
    columns: [
      { id: "tytul", label: "Sprawa", priority: 1, main: true, value: (s) => s.tytul }, { id: "stan", label: "Stan", priority: 1, value: (s) => s.stan, render: (s) => plakietka("uwaga", s.stan, null) },
      { id: "plik", label: "Plik", priority: 3, value: (s) => s.plik, render: (s) => h("span", { klasa: "przyciszone k-maly" }, s.plik) },
    ],
  });
}

function trescLimitow() {
  return zawartosc("/api/costs/limits", "limity", "limity pracy", (d) => [
    ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
    section({ key: "koszty-wobec-limitow", title: "Zużycie wobec limitów", subtitle: "Sesje z ostatniej doby, zespoły ról i agenci w tle. Alarm od 80 %, krytyczny od 100 %." }, tabelaWobecLimitow(d)),
    section({ key: "koszty-sprawy", title: "Sprawy l1 (przekroczony limit)", subtitle: "Sprawy z /nadzor-decyzje; w wersji 1 panel je pokazuje, rozstrzygnięcie jest w oknie sesji." }, tabelaSpraw(d)),
    formularzLimitow(d.konfiguracja || { blad: "Brak odczytu limitów.", pola: [] }),
  ]);
}

/* ---------- widok ---------- */
export function widokKoszty(t) {
  const karta = KARTY_KOSZTOW.includes(t.karta) ? t.karta : "konta";
  // Karty Konta, Zużycie i Limity rysuje szkielet strony z rejestru tras (karta w adresie); ⟳ szkieletu odczytuje dane tej karty od nowa.
  const wpis = wpisZasobu(sciezkaKarty(karta));
  const naglowek = {
    tytul: "Koszty i limity", kicker: topicLabelOfRoute("costs"), h1: "Koszty i limity",
    lead: "Zużycie kont modelu i sesji, limity pracy agentów i alarmy 80 % / 100 %.",
    refresh: () => odswiezDane(karta), freshness: { at: wpis.pobrano || null, source: "manual", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Koszty są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const konta = wpisZasobu("/api/costs/accounts").dane;
  const wolne = konta && konta.dostepne ? konta.dostepne_konta : null;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta modelu", wolne === null ? null : wolne + " z " + tablica(konta.konta).length], ["Odczyt kont", konta && konta.zaktualizowano ? czasZWiekiem(konta.zaktualizowano) : null]], "Konta"),
    tresc: [h("div", { klasa: "config-costs-tresc", klucz: "tresc|" + karta }, karta === "konta" ? trescKontKosztow() : (karta === "zuzycie" ? trescZuzycia() : trescLimitow()))],
  });
}
