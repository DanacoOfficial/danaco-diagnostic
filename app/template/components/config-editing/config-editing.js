// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { adresMiejscaConfig } from "../../common/routes.js";
import {
  TYPY_WPISOW, bladPola, bladWpisu, grupujPola, liczbaZmian, miejscaRejestru, pokazWartosc, poczatkoweWartosci, pozycjaEtykieta, wartosciSpozaListy, wysilkiModelu, zmianyFormularza,
} from "../../common/config-model.js";
import { plikiRoznicZlozonych } from "../../common/differences-model.js";
import { ensureForm } from "../../common/form-model.js";
import { katalogConfig, miejsceConfig, pobierzKatalog, pobierzMiejsce, przygotujPodglad, raportConfig, uniewaznijDaneConfig } from "../../common/config-data.js";
import { kontekstZapisu } from "../../common/config-actions.js";
import { plakietkaStatusu } from "../../common/elements-config.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { formView } from "../form/form.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { wykonajCzynnosc, zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { pewnyPodglad, stanPodgladu, synchronizujPodglad, wyczyscPodglad } from "../config-resource-preview/config-resource-preview.js";
import { resourceView } from "../resource-state/resource-state.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { section } from "../section/section.js";
import { widokRoznic } from "../differences/differences.js";
import { composeMenuItems, naglowekConfig } from "../config-tab/config-tab.js";
import { errorReason } from "../../common/resource-model.js";
import { serviceConnected } from "../../common/service-connection.js";

/* ---------- Zmiana konfiguracji miejsca: formularz `form` z paskiem `form-actions` (pola z katalogu opcji), podgląd liczony sam po zmianie pola (ryzyko, „było → będzie”, różnice złożonych plików)
   i zapis jednym oknem potwierdzenia (`confirm`); lista miejsc do zmiany to `data-table` z `filter-list`. ---------- */
const ETYKIETA_SPOZA_LISTY = " (spoza listy opcji)";
const PUSTE_USTAWIENIE = "(ustawienie z profilu)";

const stan = { id: null, baza: null, poczatek: null };

function resetujEdycje() {
  stan.id = null;
}

function kluczFormularza(id) {
  return "config-edycja-" + String(id).replace(/[^a-z0-9]+/gi, "-");
}

function przygotujStan(id, dane, katalog) {
  if (stan.id === id && stan.baza === dane.wersja) return;
  Object.assign(stan, { id, baza: dane.wersja, poczatek: poczatkoweWartosci(dane, katalog) });
}

/* ---------- przekład wartości pól katalogu na pola formularza i z powrotem ---------- */
const idPrzelacznika = (pole, wartosc) => pole + "::" + wartosc;

function opcjePola(opis, wartosciPola, katalog) {
  let opcje = tablica(opis.opcje);
  if (opis.pole === "wysilek") {
    const dozwolone = wysilkiModelu(katalog, wartosciPola.model);
    if (dozwolone) opcje = opcje.filter((o) => dozwolone.includes(o.wartosc));
  }
  return opcje;
}

function wartoscFormularza(opis, wartosc) {
  if (opis.typ === "logiczny") return wartosc === true ? "tak" : (wartosc === false ? "nie" : "");
  if (opis.typ === "wybor") return wartosc === null || wartosc === undefined ? "" : String(wartosc);
  if (opis.typ === "wielokrotny" && opis.kolejnosc) return tablica(wartosc).join("\n");
  if (TYPY_WPISOW.includes(opis.typ)) return tablica(wartosc).join("\n");
  return wartosc === undefined ? null : wartosc;
}

function wartosciFormularza(poczatek, katalog) {
  const wartosci = {};
  for (const opis of tablica(katalog.pola)) {
    if (opis.edytowalne === false) continue;
    const w = poczatek.pola[opis.pole];
    if (opis.typ === "wielokrotny" && !opis.kolejnosc) {
      const wybrane = tablica(w);
      for (const o of tablica(opis.opcje)) wartosci[idPrzelacznika(opis.pole, o.wartosc)] = wybrane.includes(o.wartosc);
      for (const x of new Set(wartosciSpozaListy(opis.opcje, wybrane))) wartosci[idPrzelacznika(opis.pole, x)] = true;
    } else {
      wartosci[opis.pole] = wartoscFormularza(opis, w);
    }
  }
  for (const [sekcja, tresc] of Object.entries(poczatek.tresc)) wartosci["tresc:" + sekcja] = tresc;
  return wartosci;
}

const linie = (tekst) => String(tekst || "").split("\n").map((l) => l.trim()).filter(Boolean);

function poleZFormularza(opis, wartosci) {
  if (opis.typ === "logiczny") return wartosci[opis.pole] === "tak" ? true : (wartosci[opis.pole] === "nie" ? false : null);
  if (opis.typ === "wybor") return wartosci[opis.pole] === "" || wartosci[opis.pole] === undefined ? null : wartosci[opis.pole];
  if (opis.typ === "wielokrotny" && opis.kolejnosc) return linie(wartosci[opis.pole]);
  if (TYPY_WPISOW.includes(opis.typ)) return linie(wartosci[opis.pole]);
  if (opis.typ === "wielokrotny") {
    const wybrane = tablica(opis.opcje).map((o) => o.wartosc).filter((w) => wartosci[idPrzelacznika(opis.pole, w)] === true);
    const spoza = Object.keys(wartosci).filter((k) => k.startsWith(opis.pole + "::") && wartosci[k] === true).map((k) => k.slice(opis.pole.length + 2)).filter((w) => !tablica(opis.opcje).some((o) => o.wartosc === w));
    return wybrane.concat(spoza);
  }
  return wartosci[opis.pole] === undefined ? null : wartosci[opis.pole];
}

/* Stan w postaci modelu katalogu (`pola`, `tresc`) z bieżących wartości formularza: na nim liczą się zmiany, błędy i żądanie podglądu. */
function biezaceZFormularza(wartosci, katalog) {
  const pola = {};
  for (const opis of tablica(katalog.pola)) if (opis.edytowalne !== false) pola[opis.pole] = poleZFormularza(opis, wartosci);
  const tresc = {};
  for (const [klucz, w] of Object.entries(wartosci)) if (klucz.startsWith("tresc:")) tresc[klucz.slice(6)] = w;
  return { pola, tresc, wpisy: {} };
}

/* ---------- opis formularza z katalogu opcji ---------- */
function bladLinii(opis, wartosci) {
  const lista = linie(wartosci[opis.pole]);
  for (let i = 0; i < lista.length; i += 1) {
    const powod = bladWpisu(opis.typ, lista[i], lista.slice(0, i));
    if (powod) return "Wiersz „" + lista[i] + "”: " + powod;
  }
  return null;
}

function poleFormularza(opis, katalog, wartosci, poczatkowe) {
  const walidacja = (wartosc, wszystkie) => {
    if (TYPY_WPISOW.includes(opis.typ)) return bladLinii(opis, wszystkie) || bladPola(opis, poleZFormularza(opis, wszystkie), biezaceZFormularza(wszystkie, katalog.dane), katalog.dane);
    return bladPola(opis, poleZFormularza(opis, wszystkie), biezaceZFormularza(wszystkie, katalog.dane), katalog.dane);
  };
  const wspolne = { label: opis.etykieta, hint: opis.opis || undefined, validate: walidacja };
  if (opis.typ === "logiczny") {
    const poczatkowa = poczatkowe[opis.pole];
    return [Object.assign({ id: opis.pole, type: "select", options: (poczatkowa === "" ? [{ value: "", label: PUSTE_USTAWIENIE }] : []).concat([{ value: "tak", label: "tak" }, { value: "nie", label: "nie" }]) }, wspolne)];
  }
  if (opis.typ === "wybor") {
    const opcje = opcjePola(opis, wartosci, katalog.dane).map((o) => ({ value: String(o.wartosc), label: pozycjaEtykieta(o) }));
    const aktualna = wartosci[opis.pole];
    if (aktualna && !opcje.some((o) => o.value === aktualna)) opcje.push({ value: aktualna, label: aktualna + ETYKIETA_SPOZA_LISTY });
    const puste = opis.pusty_dozwolony === true || poczatkowe[opis.pole] === "" || poczatkowe[opis.pole] === undefined;
    return [Object.assign({ id: opis.pole, type: "select", options: (puste ? [{ value: "", label: PUSTE_USTAWIENIE }] : []).concat(opcje) }, wspolne)];
  }
  if (opis.typ === "liczba") return [Object.assign({ id: opis.pole, type: "number", min: opis.min, max: opis.max }, wspolne)];
  if (opis.typ === "wielokrotny" && !opis.kolejnosc) {
    const opcje = tablica(opis.opcje).concat([...new Set(wartosciSpozaListy(opis.opcje, Object.keys(wartosci).filter((k) => k.startsWith(opis.pole + "::")).map((k) => k.slice(opis.pole.length + 2))))].map((w) => ({ wartosc: w, etykieta: w + ETYKIETA_SPOZA_LISTY })));
    return opcje.map((o, i) => ({ id: idPrzelacznika(opis.pole, o.wartosc), type: "switch", label: opis.etykieta + ": " + pozycjaEtykieta(o), hint: i === 0 ? opis.opis || undefined : undefined, validate: i === 0 ? walidacja : null }));
  }
  if (opis.typ === "wielokrotny" || TYPY_WPISOW.includes(opis.typ)) {
    const dostepne = tablica(opis.opcje).map((o) => o.wartosc);
    const podpowiedz = opis.kolejnosc ? " Jedna pozycja w wierszu, w kolejności użycia." + (dostepne.length ? " Dostępne: " + dostepne.join(", ") + "." : "") : " Jeden wpis w wierszu.";
    return [Object.assign({ id: opis.pole, type: "textarea", rows: Math.max(3, Math.min(8, tablica(wartosci[opis.pole] && String(wartosci[opis.pole]).split("\n")).length + 1)), mono: true }, wspolne, { hint: (opis.opis || "") + podpowiedz })];
  }
  return [Object.assign({ id: opis.pole, type: opis.wielowierszowy ? "textarea" : "text", rows: opis.wielowierszowy ? 5 : undefined, maxLength: opis.typ === "tekst" ? opis.maks || undefined : undefined, required: opis.pole === "nazwa" }, wspolne)];
}

function sekcjeFormularza(katalog, dane, wartosci, poczatkowe) {
  const { grupy } = grupujPola(katalog.dane);
  // Pierwsza grupa jest rozwinięta, pozostałe zwijają się pod nazwą grupy i liczbą pól (formularz nie przekracza 3500 px); grupa z błędem otwiera się sama.
  const sekcje = grupy.map((g, i) => ({ id: g.id, title: g.tytul, advanced: i > 0, fields: g.pola.flatMap((p) => poleFormularza(p, katalog, wartosci, poczatkowe)) }));
  if (dane.uklad === "dawny") {
    const limit = (katalog.dane.limity || {}).sekcja_znakow || 40000;
    sekcje.push({ id: "tresc", title: "Treść sekcji", description: "Treść wpisuje właściciel. Wiersze zaczynające się od „# ” i od „>” należą do szkieletu sekcji i nie trafiają do instrukcji modelu; nagłówki w treści zaczynaj od „## ”.", advanced: true,
      fields: tablica(dane.sekcje).map((s) => ({ id: "tresc:" + s.sekcja, type: "textarea", label: s.etykieta, hint: s.opis, rows: 10, maxLength: limit })) });
  }
  return sekcje;
}

/* ---------- podgląd zmiany ---------- */
function tabelaZmianPol(podglad) {
  return dataTable({
    key: "config-podglad-pola", label: "Zmiany pól miejsca", rows: tablica(podglad.roznice_pol).map((r) => Object.assign({ id: r.pole }, r)), rowLabel: (r) => r.etykieta, emptyText: "Zmiana nie dotyka pól miejsca, tylko treść sekcji.",
    columns: [
      { id: "pole", label: "Pole", priority: 1, main: true, value: (r) => r.etykieta, render: (r) => [r.etykieta, h("br", null), h("span", { klasa: "przyciszone k-maly" }, r.pole)] },
      { id: "bylo", label: "Było", priority: 1, value: (r) => pokazWartosc(r.bylo) }, { id: "jest", label: "Będzie", priority: 1, value: (r) => pokazWartosc(r.jest) },
    ],
  });
}

function trescPodgladuMiejsca(podglad) {
  const pliki = plikiRoznicZlozonych(podglad.roznice_zlozone);
  const zlozone = Object.entries(podglad.zlozone || {});
  const elementy = Object.entries(podglad.elementy || {});
  const doUzupelnienia = tablica(podglad.do_uzupelnienia);
  return [
    h("div", { klasa: "config-editing-ryzyko", klucz: "edycja|ryzyko" }, plakietka(podglad.ryzyko.poziom === "niskie" ? "ok" : "uwaga", "Ryzyko: " + podglad.ryzyko.poziom, null), h("span", null, podglad.ryzyko.powod)),
    tabelaZmianPol(podglad),
    tablica(podglad.roznice_tresci).length ? h("ul", { klasa: "config-editing-odczyt", klucz: "edycja|zmiany-tresci" }, podglad.roznice_tresci.map((r) => h("li", { klucz: "edycja|zt|" + r.sekcja }, h("strong", null, "Treść: " + r.etykieta), ": " + r.znaki_bylo + " → " + r.znaki_jest + " znaków"))) : null,
    doUzupelnienia.length ? komunikat("uwaga", "Do uzupełnienia przed uruchomieniem miejsca: " + doUzupelnienia.join(", ") + ".", null) : null,
    h("h3", { klasa: "k-etykieta" }, "Jak zmieni się konfiguracja, którą uruchomi Code CLI"),
    pliki.length ? pliki.map((p, i) => rozwijanyBlok("config-edycja-roznica|" + p.plik, [p.plik, plakietka(p.rodzaj === "zmieniony" ? "info" : "neutralna", p.rodzaj, null)],
      widokRoznic({ klucz: "podglad-" + p.plik, etykieta: "Różnice w pliku " + p.plik, wiersze: p.wiersze }), i === 0)) : h("p", { klasa: "przyciszone" }, "Złożone pliki nie różnią się od obecnych."),
    elementy.length ? rozwijanyBlok("config-edycja-elementy", "Elementy konfiguracji po zapisie (" + elementy.length + ")", h("ul", { klasa: "config-editing-odczyt" }, elementy.map(([nazwa, opis]) => h("li", { klucz: "edycja|el|" + nazwa }, h("strong", null, nazwa), ": " + opis))), false) : null,
    zlozone.length ? rozwijanyBlok("config-edycja-zlozone", "Pliki konfiguracji w całości (" + zlozone.length + ")", zlozone.map(([plik, tresc]) => rozwijanyBlok("config-edycja-plik|" + plik, plik, h("pre", { klasa: "config-editing-plik", tabindex: "0", "aria-label": "Plik " + plik }, tresc), false)), false) : null,
  ];
}

function sekcjaPodgladuMiejsca(sp) {
  if (!sp.trwa && !sp.blad && !sp.podglad) return null;
  const wygaslo = !!(sp.wygasaO && Date.now() > sp.wygasaO);
  const zasob = { state: sp.trwa ? "loading" : (sp.blad ? "error" : "ready"), data: sp.podglad || null, error: sp.blad ? { message: errorReason(sp.blad.blad), code: sp.blad.kod || null } : null, fetchedAt: null, source: "manual", reload: null };
  return section({ key: "config-edycja-podglad", title: "Podgląd zmiany", subtitle: "Tak będzie wyglądać konfiguracja po zapisie. Nic nie zostało jeszcze zapisane; podgląd liczy się sam po zmianie pola i jest ważny 30 minut." },
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Zmień pole albo wybierz „Zastosuj”, a policzy się od nowa.", null) : null,
    resourceView(zasob, { key: "edycja-podglad", what: "podgląd zmiany", height: 160, render: (p) => trescPodgladuMiejsca(p) }));
}

/* ---------- widok ---------- */
function katalogDlaUkladu(dane, uklad) {
  const wybrany = uklad === "dawny" ? "dawny" : "nowy";
  return Object.assign({}, dane, { pola: tablica(dane.pola).filter((p) => !p.uklady || p.uklady.includes(wybrany)) });
}

function liczbaPozycjiCodeCli(katalog) {
  const s = katalog && katalog.code_cli;
  return s && Array.isArray(s.pola) ? s.pola.length : 0;
}

function sekcjaTylkoDoOdczytu(tylko) {
  if (!tylko.length) return null;
  return section({ key: "config-edycja-tylko-odczyt", title: "Pola tylko do odczytu", subtitle: "Tych pól nie zmienia się z tej strony. Powód jest przy każdym." },
    rozwijanyBlok("config-edycja-odczyt", ilosc(tylko.length, "pole", "pola", "pól"), h("ul", { klasa: "config-editing-odczyt" }, tylko.map((p) => h("li", { klucz: "edycja|odczyt|" + p.pole }, h("strong", null, p.etykieta === p.pole ? p.pole : p.etykieta), ": ", p.powod || "Pole wyłączone."))), false));
}

export function widokEdycjiConfig(t) {
  const baza = naglowekConfig("Zmiana konfiguracji", null);
  if (!serviceConnected()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const m = miejsceConfig(t.id);
  const katalogCalosci = katalogConfig();
  if (!m.dane || !katalogCalosci.dane) {
    const wpis = !m.dane ? m : katalogCalosci;
    const zasob = zasobZWpisu(wpis, () => { if (m.blad) pobierzMiejsce(t.id, true); if (katalogCalosci.blad) pobierzKatalog(true); });
    zasob.data = null;
    return Object.assign(baza, { tresc: [resourceView(zasob, { key: "config-edycja", what: "miejsce i katalog opcji", height: 240 })] });
  }
  const katalog = Object.assign({}, katalogCalosci, { dane: katalogDlaUkladu(katalogCalosci.dane, m.dane.uklad) });
  const nowyUklad = m.dane.uklad !== "dawny";
  przygotujStan(t.id, m.dane, katalog.dane);
  const serwerZapisu = (raportConfig().dane || {}).serwer_zapisu;
  const nazwa = (m.dane.pola || {}).nazwa || t.id;
  baza.h1 = "Zmiana: " + nazwa;
  baza.tytul = "Zmiana: " + nazwa;
  baza.lead = "Wybierasz wartości z gotowych list; usługa sprawdza je z katalogiem opcji i składa konfigurację na próbę, zanim cokolwiek zapisze.";
  baza.actions = { main: { id: "place-page", label: "Strona miejsca", variant: "button-obrys", href: adresMiejscaConfig(t.id), opis: "Wraca do strony miejsca ze zgodnością i historią." },
    more: composeMenuItems(tablica((m.dane.pola || {}).serwery)) };
  const wartosci = wartosciFormularza(stan.poczatek, katalog.dane);
  const klucz = kluczFormularza(t.id);
  // Pola zależne od innych (wysiłek od modelu) potrzebują bieżących wartości, więc opis pól składa się drugi raz na stanie formularza.
  const form = ensureForm(klucz, sekcjeFormularza(katalog, m.dane, wartosci, wartosci), wartosci);
  ensureForm(klucz, sekcjeFormularza(katalog, m.dane, form.values, wartosci), wartosci);
  const biezace = biezaceZFormularza(form.values, katalog.dane);
  const zmiany = zmianyFormularza(stan.poczatek, biezace, katalog.dane);
  const bledy = Object.keys(form.errors).length;
  const sp = stanPodgladu("config-edycja|" + t.id);
  const pobierz = (zm) => przygotujPodglad({ miejsce: m.dane.id, pola: zm.pola, tresc: zm.tresc, autor: "danaco_official", baza: m.dane.wersja });
  synchronizujPodglad(sp, liczbaZmian(zmiany) && !bledy ? zmiany : {}, pobierz);
  const ryzyko = sp.podglad ? sp.podglad.ryzyko : null;
  const opcje = {
    target: nazwa, confirmTitle: "Zapisać zmianę konfiguracji miejsca?", successMessage: "Konfiguracja miejsca zapisana.",
    risk: ryzyko ? { level: ryzyko.poziom, reason: ryzyko.powod } : { level: "srednie", reason: "Zmiana działa od następnego uruchomienia miejsca." }, reversible: { value: "yes", note: "W zakładce Historia zmian przycisk „Cofnij” przy tej zmianie." },
    onApply: async (_zmienione, f) => {
      if (!serwerZapisu) throw new Error("Raport nie wskazał serwera zapisu konfiguracji, więc zapis jest wyłączony.");
      const zm = zmianyFormularza(stan.poczatek, biezaceZFormularza(f.values, katalog.dane), katalog.dane);
      const podglad = await pewnyPodglad(sp, zm, pobierz);
      await wykonajCzynnosc(Object.assign(kontekstZapisu(serwerZapisu, podglad), { poSukcesie: () => { resetujEdycje(); wyczyscPodglad(sp); uniewaznijDaneConfig(); } }));
    },
  };
  const { tylkoDoOdczytu } = grupujPola(katalog.dane);
  return Object.assign(baza, {
    tresc: [
      m.dane.nieaktualne ? komunikat("uwaga", "Konfiguracja złożona tego miejsca jest nieaktualna: " + m.dane.nieaktualne, null) : null,
      !serwerZapisu ? komunikat("uwaga", "Raport nie wskazał serwera zapisu konfiguracji, więc zapis jest wyłączony.", null) : null,
      nowyUklad ? komunikat("info", "Tu zmieniasz podstawowe pola miejsca. Resztę (uprawnienia, narzędzia, hooki, zmienne, ustawienia, flagi, instrukcję: " + liczbaPozycjiCodeCli(katalogCalosci.dane) + " pozycji) ustawisz w sekcji Code CLI na stronie miejsca.",
        h("a", { klasa: "button button-obrys button-maly", href: adresMiejscaConfig(t.id), klucz: "config-edycja|do-code-cli", "data-akcja": "to-code-cli", opis: "Otwiera stronę miejsca z sekcją Code CLI." }, "Przejdź do sekcji Code CLI")) : null,
      section({ key: "config-edycja-pola", title: "Pola miejsca" }, formView(form, { label: "Zmiana konfiguracji miejsca " + nazwa, onApply: () => applyForm(form, opcje) })),
      sekcjaTylkoDoOdczytu(tylkoDoOdczytu),
      sekcjaPodgladuMiejsca(sp),
      formActions(form, opcje),
    ],
  });
}

export function trescKonfiguracji(raport) {
  const miejsca = miejscaRejestru(raport.miejsca).map((m) => Object.assign({}, m, { miejsce: m.id, id: m.id }));
  return section({ key: "config-konfiguracja", title: "Konfiguracja miejsc", subtitle: "Wartości wybierasz z gotowych list, treść wpisujesz sam. Zmiana jest zatwierdzana w historii z informacją, kto ją przygotował, i składana z próbą Code CLI; drugi serwer dostaje ją osobnym krokiem „Wdróż”." },
    komunikat("info", "Zapis konfiguracji działa na serwerze " + (raport.serwer_zapisu || "zapisu") + ", który prowadzi jej historię.", null),
    filterList({
      key: "config-konfiguracja", items: miejsca, label: "Filtry miejsc", step: 15, emptyText: "Rejestr miejsc jest pusty.", text: (m) => [m.funkcja, m.id, m.model, m.serwery.join(" ")].join(" "), dimensions: [],
      render: (widoczne) => dataTable({
        key: "config-konfiguracja-tabela", label: "Miejsca do zmiany konfiguracji", rows: widoczne, rowLabel: (m) => m.funkcja, emptyText: "Rejestr miejsc jest pusty.",
        columns: [
          { id: "miejsce", label: "Miejsce", priority: 1, main: true, sortable: true, value: (m) => m.funkcja, render: (m) => [h("a", { href: adresMiejscaConfig(m.id) }, m.funkcja), h("br", null), h("span", { klasa: "przyciszone k-maly" }, m.id)] },
          { id: "serwery", label: "Serwery", priority: 2, value: (m) => m.serwery.join(", ") }, { id: "model", label: "Model", priority: 2, value: (m) => m.model || "", render: (m) => (m.model ? [m.model, h("br", null), m.wysilek ? h("span", { klasa: "przyciszone k-maly" }, "wysiłek: " + m.wysilek) : null] : null) },
          { id: "tresc", label: "Treść", priority: 3, value: (m) => Object.values(m.sekcje).length, render: (m) => { const s = Object.values(m.sekcje); return s.length ? s.filter((x) => x.wypelniona).length + " z " + s.length + " sekcji" : null; } },
          { id: "status", label: "Zgodność", priority: 2, value: (m) => m.status, render: (m) => plakietkaStatusu(m.status) },
        ],
        actions: (m) => ({ main: { label: "Zmień konfigurację", icon: "szewron", navigation: true, rowClick: true, href: adresMiejscaConfig(m.id, true), opis: "Otwiera formularz zmiany konfiguracji tego miejsca." } }),
      }),
    }));
}
