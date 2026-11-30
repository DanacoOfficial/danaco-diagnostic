// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { dataGodzina, ilosc, liczbaLub, tablica, tekstLub, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { formularzZarzadzania, poleTekstowe } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { ETYKIETY_ZADANIA_AKTUALIZACJI, KOMUNIKAT_ZAJETEGO_APT, STANY_ZADANIA_AKTUALIZACJI, WYNIKI_AUTOMATYCZNYCH_AKTUALIZACJI, aktualizacjeSerwera, liczbyAktualizacji, restartAktualizacji, zadanieAktualizacji } from "./updates.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { kontekstAkcjiSerwera } from "../vms/vms.js";
import { odczytyNaZadanieDostepne, pobierzStroneOdczytu, stronaOdczytu } from "../backups/backups.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { przyciskAkcji } from "../button/button.js";
import { plakietka } from "../badge/badge.js";
import { komunikat, niedostepna, pustyKomunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { entryView } from "../alerts/area-entry.js";
import { areaBulkButton, areaExpand, areaKey, areaList, areaResource, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Obszar „Aktualizacje”: podsumowanie, działania na serwerze (przez okno naprawy), ostatnie zadanie, lista pakietów do aktualizacji (poprawki bezpieczeństwa najpierw,
   wstrzymanie pakietów zbiorczo jednym oknem), pakiety wstrzymane ręcznie, historia instalacji na żądanie i automatyczne aktualizacje ---------- */
const UPD_NAME_PATTERN = /^[a-z0-9][a-z0-9+.-]{1,100}$/;
const UPD_HISTORY_PAGE = 25;
const UPD_PACKAGES_IN_ROW = 6;
const UPD_HISTORY_ACTIONS = {
  instalacja: "Zainstalowano", aktualizacja: "Zaktualizowano", "ponowna-instalacja": "Zainstalowano ponownie", "obnizenie-wersji": "Obniżono wersję",
  usuniecie: "Usunięto", "usuniecie-z-ustawieniami": "Usunięto razem z ustawieniami",
};
const UPD_HOLD_CONTEXTS = {
  "wstrzymaj-pakiet": {
    tytul: "Wstrzymać aktualizacje pakietu?", przycisk: "Wstrzymaj pakiet",
    ryzyko: { poziom: "srednie", powod: "Pakiet przestaje dostawać poprawki, także bezpieczeństwa, dopóki wstrzymanie nie zostanie zdjęte." },
    cofniecie: "Przycisk „Zdejmij wstrzymanie” przy tym pakiecie przywraca aktualizacje.",
    coSieStanie: ["Pakiet zostanie w obecnej wersji: nie zaktualizuje go ani instalacja z tej strony, ani automatyczne aktualizacje."],
  },
  "zdejmij-wstrzymanie-pakietu": {
    tytul: "Zdjąć wstrzymanie pakietu?", przycisk: "Zdejmij wstrzymanie",
    ryzyko: { poziom: "srednie", powod: "Po aktualizacji pakiet może zachowywać się inaczej niż dotąd." },
    cofniecie: "Przycisk „Wstrzymaj” wstrzymuje pakiet ponownie, ale nie cofa już zainstalowanej aktualizacji.",
    coSieStanie: ["Pakiet znów będzie aktualizowany: przy najbliższej instalacji z tej strony albo w nocnych automatycznych aktualizacjach."],
  },
};

function updHoldContext(action, server, pkg) {
  return Object.assign({ serwer: server, akcja: action, cel: { pakiet: pkg }, kicker: "Aktualizacje", tytulSukcesu: "Gotowe", tytulBledu: "Nie wykonano", fakty: [["Serwer", server], ["Pakiet", pkg]], ostrzezenia: [] }, UPD_HOLD_CONTEXTS[action]);
}

function updChangeBlock(ctx, a) {
  const z = zadanieAktualizacji(a);
  if (ctx.blokada) return ctx.blokada;
  if (z.stan === "trwa") return "Trwa instalacja aktualizacji. Poczekaj, aż się skończy.";
  return a.apt && a.apt.zajety === true ? KOMUNIKAT_ZAJETEGO_APT : null;
}

function updPackageBadge(p) {
  if (p.reczne) return plakietka("uwaga", "Wstrzymana ręcznie", "Aktualizacje tego pakietu zostały wstrzymane. Zdejmij wstrzymanie, żeby znów go aktualizować.");
  if (p.wstrzymany) return plakietka("neutralna", "Wstrzymana", p.powod_wstrzymania === "zaleznosci" ? "Apt wstrzymał tę aktualizację z powodu zależności między pakietami." : "Ubuntu wydaje tę aktualizację stopniowo. Ten serwer dostanie ją później.");
  if (p.bezpieczenstwa) return plakietka("uwaga", "Bezpieczeństwo", "Poprawka bezpieczeństwa z archiwum " + tekstLub(p.archiwum, "security") + ".");
  if (p.nowy) return plakietka("info", "Nowy pakiet", "Pakiet potrzebny do aktualizacji, który nie jest jeszcze zainstalowany.");
  return plakietka("neutralna", "Zwykła", "Zwykła aktualizacja bez znaczenia dla bezpieczeństwa.");
}

function updPackageRow(p) {
  const level = p.reczne ? "uwaga" : (p.wstrzymany ? "neutralna" : (p.bezpieczenstwa ? "uwaga" : (p.nowy ? "info" : "neutralna")));
  const kind = p.reczne ? "Wstrzymana ręcznie" : (p.wstrzymany ? "Wstrzymana" : (p.bezpieczenstwa ? "Bezpieczeństwo" : (p.nowy ? "Nowy pakiet" : "Zwykła")));
  const rank = p.bezpieczenstwa && !p.wstrzymany && !p.reczne ? 0 : (p.reczne ? 1 : (p.nowy ? 2 : (p.wstrzymany ? 4 : 3)));
  return { id: p.nazwa, name: p.nazwa, p, level, kind, rank };
}

function updVersion(p) {
  if (!p.nowa) return "—";
  return h("span", { klasa: "mono table-mono" }, p.nowy || !p.obecna ? p.nowa : p.obecna + " → " + p.nowa);
}

function updActions(ctx, a) {
  return (row) => {
    const p = row.p;
    const block = updChangeBlock(ctx, a);
    const held = p.reczne === true;
    const items = p.nowy ? [] : [{
      id: "upd-hold", label: held ? "Zdejmij wstrzymanie" : "Wstrzymaj", disabled: !!block, reason: block,
      opis: held ? "Pakiet znów będzie aktualizowany. Wymaga potwierdzenia." : "Pakiet zostanie w obecnej wersji, także podczas automatycznych aktualizacji. Wymaga potwierdzenia.",
      onclick: () => otworzOknoAkcji(updHoldContext(held ? "zdejmij-wstrzymanie-pakietu" : "wstrzymaj-pakiet", ctx.nazwa, p.nazwa)),
    }];
    return { main: null, more: items };
  };
}

function updBulk(ctx, key, a, chosen) {
  const block = updChangeBlock(ctx, a);
  const spec = (action, label, level, reason, effects, reversibleNote, eligible) => areaBulkButton({
    id: action, label, verb: label, what: "pakietów", ctx: block ? Object.assign({}, ctx, { blokada: block }) : ctx, tableKey: key, parallel: 1,
    title: (n) => label + ": " + ilosc(n, "pakiet", "pakiety", "pakietów") + "?", name: (row) => row.name, effects, risk: { level, reason }, reversible: { value: "yes", note: reversibleNote },
    eligible, run: (row) => wykonajNaprawe(ctx.nazwa, action, { pakiet: row.p.nazwa }), doneText: (n) => label + ": " + ilosc(n, "pakiet", "pakiety", "pakietów"),
  }, chosen);
  return [
    spec("wstrzymaj-pakiet", "Wstrzymaj", "srednie", "Pakiety przestają dostawać poprawki, także bezpieczeństwa, dopóki wstrzymanie nie zostanie zdjęte.",
      ["Pakiety zostaną w obecnych wersjach: nie zaktualizuje ich ani instalacja z tej strony, ani automatyczne aktualizacje."], "„Zdejmij wstrzymanie”.",
      (row) => (row.p.nowy ? "Nowego pakietu nie ma jak wstrzymać." : (row.p.reczne ? "Pakiet jest już wstrzymany ręcznie." : true))),
    spec("zdejmij-wstrzymanie-pakietu", "Zdejmij wstrzymanie", "srednie", "Po aktualizacji pakiety mogą zachowywać się inaczej niż dotąd.",
      ["Pakiety znów będą aktualizowane: przy najbliższej instalacji z tej strony albo w nocnych automatycznych aktualizacjach."], "„Wstrzymaj”.",
      (row) => (row.p.reczne ? true : "Pakiet nie jest wstrzymany ręcznie.")),
  ];
}

function updPackageDetails(row) {
  const p = row.p;
  return [factList({
    key: "pakiet-" + p.nazwa, label: "Szczegóły pakietu " + p.nazwa,
    items: [
      { id: "rodzaj", label: "Rodzaj", value: row.kind },
      { id: "obecna", label: "Zainstalowana wersja", value: p.nowy ? null : p.obecna, mono: true, copy: true },
      { id: "nowa", label: "Nowa wersja", value: p.nowa, mono: true, copy: true },
      { id: "archiwum", label: "Archiwum", value: p.archiwum, mono: true },
      { id: "powod", label: "Powód wstrzymania", value: p.wstrzymany ? (p.powod_wstrzymania === "zaleznosci" ? "zależności między pakietami" : "stopniowe wydanie Ubuntu") : null },
    ],
  })];
}

function updActionRow(ctx, a) {
  const l = liczbyAktualizacji(a);
  const z = zadanieAktualizacji(a);
  const busy = !!(a.apt && a.apt.zajety === true);
  const installBlock = ctx.blokada || (z.stan === "trwa" ? "Trwa instalacja aktualizacji. Poczekaj, aż się skończy." : null) || (busy ? KOMUNIKAT_ZAJETEGO_APT : null);
  const unknown = l.znane ? null : "Nie udało się odczytać listy aktualizacji. Użyj „Sprawdź teraz”.";
  const button = (action, text, hint, block, variant) => przyciskAkcji({
    klucz: "aktualizacje|" + action, tekst: text, maly: false, wariant: variant, dostepna: !block, powodBlokady: block, opis: block ? "Niedostępne: " + block : hint,
    etykietaDostepna: text + " na serwerze " + ctx.nazwa, dziala: () => otworzOknoAkcji(kontekstAkcjiSerwera(action, ctx.nazwa)),
  });
  return h("div", { klasa: "button-rzad", klucz: "przyciski-aktualizacji" },
    button("aktualizuj-bezpieczenstwa", "Zainstaluj poprawki bezpieczeństwa", "Instaluje w tle tylko poprawki bezpieczeństwa, tak jak robi to co noc system.", installBlock || unknown || (l.bezpieczenstwa === 0 ? "Nie ma poprawek bezpieczeństwa do zainstalowania." : null), null),
    button("aktualizuj-wszystkie", "Zainstaluj wszystkie", "Instaluje w tle wszystkie czekające aktualizacje. Nic nie jest usuwane.", installBlock || unknown || (l.wszystkie === 0 ? "Nie ma aktualizacji do zainstalowania." : null), "przycisk-obrys"),
    button("sprawdz-aktualizacje", "Sprawdź teraz", "Pobiera aktualną listę pakietów i odświeża tę stronę. Niczego nie instaluje.", installBlock, "przycisk-obrys"),
    button("restart-serwera", "Uruchom ponownie serwer", OPISY.naprawyRodzaje["restart-serwera"], ctx.blokada || (z.stan === "trwa" ? "Trwa instalacja aktualizacji. Poczekaj, aż się skończy." : null) || (busy ? KOMUNIKAT_ZAJETEGO_APT : null), "przycisk-niebezpieczny"));
}

function updTaskSection(z) {
  if (z.stan === "brak") return null;
  const [level, text] = STANY_ZADANIA_AKTUALIZACJI[z.stan];
  const when = z.stan === "trwa" ? "od " + (wiekOd(z.start) || "chwili") : (dataGodzina(z.koniec) || null);
  return section({ key: "zadanie-aktualizacji", title: ETYKIETY_ZADANIA_AKTUALIZACJI[z.rodzaj] || "Ostatnie zadanie", collapsible: true, collapsed: z.stan === "gotowe" },
    h("p", { klasa: "aktualizacje-stan-zadania", klucz: "stan-zadania" }, plakietka(level, text), when ? h("span", { klasa: "przyciszone" }, when) : null),
    z.stan === "blad" && z.przyczyna ? komunikat("krytyczne", z.przyczyna) : null,
    z.wiersze.length ? h("pre", { klasa: "task-log mono table-mono", klucz: "dziennik-zadania", rola: "log", etykieta: "Ostatnie wiersze dziennika instalacji" }, z.wiersze.join("\n")) : h("p", { klasa: "przyciszone", klucz: "dziennik-zadania-pusty" }, "Dziennik instalacji jest jeszcze pusty."));
}

function updHoldButton(ctx, a, name, held) {
  const block = updChangeBlock(ctx, a);
  const text = held ? "Zdejmij wstrzymanie" : "Wstrzymaj";
  return przyciskAkcji({
    klucz: "aktualizacje|wstrzymanie|" + name, tekst: text, maly: true, wSiatce: false, dostepna: !block, powodBlokady: block, etykietaDostepna: text + " pakietu " + name + " na serwerze " + ctx.nazwa,
    opis: block ? "Niedostępne: " + block : (held ? "Pakiet znów będzie aktualizowany. Wymaga potwierdzenia." : "Pakiet zostanie w obecnej wersji, także podczas automatycznych aktualizacji. Wymaga potwierdzenia."),
    dziala: () => otworzOknoAkcji(updHoldContext(held ? "zdejmij-wstrzymanie-pakietu" : "wstrzymaj-pakiet", ctx.nazwa, name)),
  });
}

function updHeldSection(ctx, a) {
  const held = tablica(a.wstrzymane_recznie).filter((x) => typeof x === "string");
  const f = formularzZarzadzania("wstrzymanie-pakietu|" + ctx.nazwa, { nazwa: "" });
  const name = f.nazwa.trim();
  const block = updChangeBlock(ctx, a);
  const reason = block || (!name ? "Wpisz nazwę pakietu." : (!UPD_NAME_PATTERN.test(name) ? "Nazwa pakietu jest niepoprawna: małe litery, cyfry oraz znaki + . -." : (held.includes(name) ? "Ten pakiet jest już wstrzymany." : null)));
  return section({ key: "wstrzymane-pakiety", title: "Pakiety wstrzymane ręcznie", subtitle: "Wstrzymany pakiet zostaje w obecnej wersji: nie aktualizuje go ani ta strona, ani automatyczne aktualizacje.", collapsible: true, collapsed: held.length === 0 && a.wstrzymane_odczytane !== false },
    a.wstrzymane_odczytane === false ? komunikat("uwaga", "Nie udało się odczytać listy pakietów wstrzymanych ręcznie. Spróbuj „Sprawdź teraz”.") : null,
    held.length
      ? h("ul", { klasa: "aktualizacje-wstrzymane-pakiety-lista", klucz: "wstrzymane-pakiety-lista" }, held.map((n) => h("li", { klasa: "aktualizacje-wstrzymane-pakiety-element", klucz: "wstrzymane|" + n }, h("span", { klasa: "mono table-mono" }, n), updHoldButton(ctx, a, n, true))))
      : (a.wstrzymane_odczytane === false ? null : pustyKomunikat("Żaden pakiet nie jest wstrzymany ręcznie.", "info")),
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "wstrzymanie-pakietu|formularz", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "pakiet-do-wstrzymania", etykieta: "Wstrzymaj kolejny pakiet", wartosc: f.nazwa, maks: 101, opis: "Dokładna nazwa zainstalowanego pakietu, np. nginx. Małe litery, cyfry oraz znaki + . -.", zmiana: (v) => { f.nazwa = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "aktualizacje|wstrzymanie|nowe", tekst: "Wstrzymaj pakiet", maly: false, wariant: "przycisk-obrys", dostepna: !reason, powodBlokady: reason,
        etykietaDostepna: "Wstrzymaj pakiet " + name + " na serwerze " + ctx.nazwa, opis: reason ? "Niedostępne: " + reason : "Pakiet zostanie w obecnej wersji. Wymaga potwierdzenia.",
        dziala: () => otworzOknoAkcji(updHoldContext("wstrzymaj-pakiet", ctx.nazwa, name)),
      })));
}

/* ---------- Historia instalacji (dzienniki apt, odczyt na żądanie) ---------- */
function updHistoryLine(d) {
  const names = tablica(d.pakiety).map((p) => p && p.nazwa).filter((n) => typeof n === "string");
  const count = liczbaLub(d.liczba, names.length);
  const rest = count - Math.min(names.length, UPD_PACKAGES_IN_ROW);
  return (UPD_HISTORY_ACTIONS[d.rodzaj] || "Zmieniono") + " " + ilosc(count, "pakiet", "pakiety", "pakietów") + ": " + names.slice(0, UPD_PACKAGES_IN_ROW).join(", ") + (rest > 0 ? " i " + rest + " innych" : "");
}

function updLoadHistory(server, append) {
  const f = formularzZarzadzania("historia-apt|" + server, { szukaj: "", zastosowany: null });
  const page = stronaOdczytu(server + "|historia-apt");
  if (page.trwa) return;
  if (!append) { page.wpisy = []; page.razem = null; }
  pobierzStroneOdczytu(server, "aktualizacje-historia", page, { pakiet: f.zastosowany || "", ilosc: UPD_HISTORY_PAGE, przesuniecie: append ? page.wpisy.length : 0 }, { pole: "wpisy", klucz: (x) => JSON.stringify(x) });
}

function updHistorySection(ctx) {
  const f = formularzZarzadzania("historia-apt|" + ctx.nazwa, { szukaj: "", zastosowany: null });
  const page = stronaOdczytu(ctx.nazwa + "|historia-apt");
  const hint = "Co i kiedy zainstalowano, zaktualizowano albo usunięto na tym serwerze, według dzienników apt.";
  const frame = { key: "historia-apt", title: "Historia instalacji", subtitle: hint, collapsible: true, collapsed: false };
  if (!odczytyNaZadanieDostepne()) return section(frame, pustyKomunikat("Historia instalacji jest dostępna po połączeniu z usługą diagnostyki.", "info"));
  if (f.zastosowany === null) return section(frame, h("button", { type: "button", klasa: "button tabela-przycisk button-obrys button-maly", klucz: "historia-apt-pokaz", "data-akcja": "history-show", onclick: () => { f.zastosowany = ""; updLoadHistory(ctx.nazwa, false); } }, "Pokaż historię instalacji"));
  const filter = h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "historia-apt|filtr", "aria-label": "Szukanie w historii instalacji", onsubmit: (e) => { e.preventDefault(); if (page.trwa) return; f.zastosowany = f.szukaj.trim(); updLoadHistory(ctx.nazwa, false); } },
    poleTekstowe({ klucz: "historia-apt-szukaj", etykieta: "Szukaj pakietu", wartosc: f.szukaj, maks: 100, podpowiedz: "Część nazwy pakietu. Puste pole pokazuje całą historię.", zmiana: (v) => { f.szukaj = v; } }),
    h("div", { klasa: "button-rzad", klucz: "historia-apt|filtr-przyciski" },
      h("button", { type: "submit", klasa: "button tabela-przycisk button-obrys button-maly", "aria-disabled": page.trwa ? "true" : null }, "Szukaj"),
      f.zastosowany ? h("button", { type: "button", klasa: "button tabela-przycisk button-obrys button-maly", onclick: () => { if (page.trwa) return; f.szukaj = ""; f.zastosowany = ""; updLoadHistory(ctx.nazwa, false); } }, "Wyczyść szukanie") : null));
  let body;
  const failed = page.blad && !page.wpisy.length;
  if (failed || page.razem === null) body = entryView("historia-apt", { dane: null, blad: failed ? page.blad : null, trwa: true, pobrano: 0 }, { what: "historię instalacji", height: 120, reload: () => updLoadHistory(ctx.nazwa, false) });
  else if (!page.wpisy.length) body = pustyKomunikat(f.zastosowany ? "Żaden wpis historii nie dotyczy pakietu o tej nazwie." : "Dziennik apt nie ma jeszcze żadnych wpisów.", "info");
  else {
    const rows = page.wpisy.map((w, i) => ({ id: "h" + i, w }));
    body = [
      dataTable({
        key: areaKey(ctx, "aktualizacje-historia"), label: "Historia instalacji", rows, rowLabel: (r) => dataGodzina(r.w.start) || "wpis", emptyText: "Brak wpisów.",
        columns: [
          { id: "hkiedy", label: "Kiedy", priority: 1, main: true, value: (r) => r.w.start, render: (r) => dataGodzina(r.w.start) || "—" },
          { id: "hkto", label: "Kto", priority: 2, value: (r) => r.w.konto, render: (r) => [r.w.automatyczne ? "Automatyczna aktualizacja" : (typeof r.w.konto === "string" && r.w.konto ? r.w.konto.replace(/\s*\(\d+\)$/, "") : "System"), r.w.polecenie ? h("span", { klasa: "table-druga-linia mono table-mono aktualizacje-historia-apt-polecenie" }, r.w.polecenie) : null] },
          { id: "hzmiana", label: "Co się zmieniło", priority: 1, value: (r) => "", render: (r) => { const list = tablica(r.w.dzialania).filter((d) => d && typeof d === "object"); return list.length ? list.map((d, j) => h("span", { klasa: "aktualizacje-historia-apt-zmiana", klucz: "historia-apt|" + r.id + "|d|" + j }, updHistoryLine(d))) : "Bez zmian w pakietach"; } },
          { id: "hwynik", label: "Wynik", priority: 1, value: (r) => (r.w.blad ? 1 : 0), render: (r) => (r.w.blad ? plakietka("krytyczne", "Błąd", r.w.blad) : plakietka("ok", "Wykonano")) },
        ],
      }),
      h("p", { klasa: "przyciszone", klucz: "historia-apt|licznik" }, "Pokazano " + page.wpisy.length + " z " + page.razem + (f.zastosowany ? " wpisów z tym pakietem." : " wpisów.")),
      page.blad ? komunikat("uwaga", page.blad) : null,
      page.wpisy.length < page.razem ? h("button", { type: "button", klasa: "button tabela-przycisk button-obrys button-maly", klucz: "historia-apt-starsze", disabled: page.trwa ? true : null, onclick: () => updLoadHistory(ctx.nazwa, true) }, page.trwa ? "Wczytuję…" : "Pokaż starsze wpisy") : null,
    ];
  }
  return section(Object.assign({}, frame, { collapsed: false }), filter, body);
}

function updAutoSection(a) {
  const auto = a.automatyczne && typeof a.automatyczne === "object" ? a.automatyczne : {};
  return section({ key: "automatyczne-aktualizacje", title: "Automatyczne aktualizacje", collapsible: true, collapsed: true }, factList({
    key: "automatyczne", label: "Automatyczne aktualizacje",
    items: [
      { id: "przebieg", label: "Ostatni przebieg", value: auto.ostatni_przebieg ? dataGodzina(auto.ostatni_przebieg) : "Brak wpisów" },
      { id: "wynik", label: "Wynik", value: WYNIKI_AUTOMATYCZNYCH_AKTUALIZACJI[auto.wynik] || null },
      { id: "instalacja", label: "Ostatnia instalacja", value: auto.ostatnia_instalacja ? dataGodzina(auto.ostatnia_instalacja) + ", " + ilosc(liczbaLub(auto.ostatnia_instalacja_pakietow, 0), "pakiet", "pakiety", "pakietów") : null },
      { id: "lista", label: "Lista pakietów sprawdzona", value: a.listy_sprawdzono ? dataGodzina(a.listy_sprawdzono) : null },
    ],
  }));
}

export function trescAktualizacjiWidok(ctx) {
  const a = aktualizacjeSerwera(ctx.st);
  if (!a) return { statystyki: [], tresc: [pustyKomunikat("Brak danych o aktualizacjach.", "info")] };
  const missing = niedostepna(a);
  if (!missing && !a.zmierzono) return { statystyki: [], tresc: [entryView("aktualizacje", { dane: null, blad: null, trwa: true, pobrano: 0 }, { what: "dane o aktualizacjach", height: 160 })] };
  const l = liczbyAktualizacji(a);
  const r = restartAktualizacji(a);
  const z = zadanieAktualizacji(a);
  const alarms = alarmyPosortowane(ctx.st).filter((x) => x.obszar === "aktualizacje");
  const packages = missing ? [] : tablica(a.pakiety).filter((p) => p && typeof p === "object" && typeof p.nazwa === "string");
  const rows = packages.map(updPackageRow);
  const key = areaKey(ctx, "aktualizacje");
  const resource = areaResource(ctx, rows, null);
  const columns = [
    { id: "pakiet", label: "Pakiet", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => [h("span", { klasa: "table-nazwa-wiersza" }, r.name), r.p.archiwum ? h("span", { klasa: "table-druga-linia mono table-mono" }, r.p.archiwum) : null] },
    { id: "rodzaj", label: "Rodzaj", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => updPackageBadge(r.p) },
    { id: "wersja", label: "Wersja", priority: 2, value: (r) => r.p.nowa || "", render: (r) => updVersion(r.p) },
  ];
  const dimensions = [{ id: "rodzaj", label: "Rodzaj", value: (r) => areaToken(r.kind), options: areaStateOptions(rows, (r) => r.level, (r) => r.kind) }];
  const list = () => areaList({
    key, ctx, items: rows, label: "Pakiety do aktualizacji", defaultSort: "rodzaj", columns, dimensions, emptyText: "Wszystko jest zaktualizowane.", step: 25, text: (r) => r.name + " " + (r.p.archiwum || "") + " " + r.kind,
    rowLabel: (r) => r.name, select: true, bulk: (chosen) => updBulk(ctx, key, a, chosen), actions: updActions(ctx, a), expand: areaExpand("szczegóły pakietu", (r) => updPackageDetails(r), 160),
    order: (x, y) => x.rank - y.rank || String(x.name).localeCompare(String(y.name), "pl"),
  });
  const headline = [l.bezpieczenstwa ? ilosc(l.bezpieczenstwa, "poprawka bezpieczeństwa", "poprawki bezpieczeństwa", "poprawek bezpieczeństwa") : "brak poprawek bezpieczeństwa", ilosc(l.wszystkie, "aktualizacja", "aktualizacje", "aktualizacji"), r.potrzebny ? "czeka restart" : null].filter(Boolean).join(" · ");
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      alarms.length ? h("ul", { klasa: "alerts", klucz: "alarmy-aktualizacji" }, alarms.map((x, i) => kartaAlarmu(x, ctx.nazwa, ctx.st, { pozycja: i }))) : null,
      missing,
      r.potrzebny ? komunikat("uwaga", "Serwer czeka na ponowne uruchomienie" + (r.od ? " od " + dataGodzina(r.od) : "") + ".", r.pakiety.length ? h("p", { klasa: "k-maly management-form-k-maly" }, "Powód: " + r.pakiety.join(", ") + ".") : null) : null,
      missing ? null : areaSummary("aktualizacje", [
        { id: "bezpieczenstwa", label: "Bezpieczeństwa", value: l.bezpieczenstwa, hint: "Poprawki bezpieczeństwa czekające na instalację.", state: l.bezpieczenstwa ? { level: "uwaga", text: "Do zainstalowania" } : null },
        { id: "wszystkie", label: "Wszystkie", value: l.wszystkie + (l.wstrzymane ? " i " + ilosc(l.wstrzymane, "wstrzymana", "wstrzymane", "wstrzymanych") : ""), hint: "Wszystkie aktualizacje gotowe do instalacji. Wstrzymane przez Ubuntu nie są liczone." },
        { id: "restart", label: "Restart", value: r.potrzebny ? "Potrzebny" + (r.od ? " od " + dataGodzina(r.od) : "") : "Nie", hint: "Po aktualizacji jądra i niektórych bibliotek serwer musi zostać uruchomiony ponownie, żeby zacząć używać nowych wersji.", state: r.potrzebny ? { level: "uwaga", text: "Do wykonania" } : null },
      ], "Stan aktualizacji", headline),
      section({ key: "dzialania-aktualizacji", title: "Działania na serwerze", subtitle: "Instalacja i restart przechodzą przez okno naprawy z opisem skutków." }, updActionRow(ctx, a)),
      updTaskSection(z),
      missing ? null : areaSection({ key: "aktualizacje", title: "Pakiety do aktualizacji", subtitle: "Najpierw poprawki bezpieczeństwa. Zaznacz pakiety, żeby wstrzymać je albo zdjąć wstrzymanie jednym potwierdzeniem." },
        resource, { what: "listę pakietów", emptyWhat: "pakietów do aktualizacji", height: 240 }, list),
      a.obcieto ? h("p", { klasa: "przyciszone", klucz: "obcieto-aktualizacji" }, "Lista jest skrócona do " + packages.length + " pakietów.") : null,
      Array.isArray(a.wstrzymane_recznie) ? updHeldSection(ctx, a) : null,
      updHistorySection(ctx),
      updAutoSection(a),
    ],
  };
}
