// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { h, ikona } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { pobierzZasob, podgladZasobu, uniewaznijZasoby, wpisZasobu } from "../../common/config-resources-data.js";
import { pokazWartosc } from "../../common/config-model.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { potwierdzAkcje, zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";

/* ---------- Dostępy: terminal panelu, asystent panelu, komputer właściciela i konta techniczne automatów ----------
   Model leży w danaco-config (danaco-server-config/diagnostic/access.json); strona zmienia tylko pola wyboru. Każda zmiana pola sama liczy podgląd
   (rodzaj `dostepy`) po chwili bezczynności, a jeden przycisk „Zastosuj…” (akcja `zastosuj-dostepy`, jedno hasło Danaco Official) zapisuje zmianę
   i wdraża ją po kolei na serwerach. Zastosowanie trwa w tle: odczyt zwraca jego stan (`zadanie`), a ekran odpytuje go, póki trwa, i sam pokazuje
   nowy stan po zakończeniu. Nazwy kont, kluczy i konsol pochodzą wyłącznie z odczytu. */
const SCIEZKA_DOSTEPOW = "/api/dostepy";
const KICKER_DOSTEPOW = "Dostępy";
const ZWLOKA_PODGLADU_MS = 600;
const ODSTEP_ODPYTYWANIA_MS = 2000;
const OCENY_RYZYKA_DOSTEPOW = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };
const DOSTEPY_KOMPUTERA = [["tak", "stały"], ["haslo", "po /haslo"], ["nie", "brak"]];
const STANY_ETAPU = {
  czeka: ["neutralne", "neutralna", "czeka"], trwa: ["info", "odswiez", "trwa"], ok: ["ok", "ok", "gotowe"], blad: ["krytyczne", "krytyczne", "błąd"],
  pominiety: ["neutralne", "neutralna", "bez zmian"],
};
const stanDostepow = {
  baza: null, poczatek: null, biezace: null, polecenia: [], poleceniaPoczatek: "[]", konta: {}, kontaPoczatek: {}, numer: 0,
  podglad: null, liczy: false, blad: null, wygasaO: 0, zegar: null, kolejny: 0, odpytywanie: null, sledzone: null, wynikWidziany: null,
  // Rozwinięte sekcje zostają rozwinięte po przerysowaniu (każda zmiana pola przerysowuje widok).
  otwarte: new Set(),
};

function dostepyOtwarte(klucz, domyslnie) {
  return { open: stanDostepow.otwarte.has(klucz) || (domyslnie && !stanDostepow.otwarte.has("-" + klucz)) ? true : null,
    ontoggle: (e) => { stanDostepow.otwarte.delete(klucz); stanDostepow.otwarte.delete("-" + klucz); stanDostepow.otwarte.add(e.target.open ? klucz : "-" + klucz); } };
}

export function pobierzDostepy(t) {
  if (!t || t.widok !== "dostepy" || !serviceConnected()) return;
  pobierzZasob(SCIEZKA_DOSTEPOW, Date.now() - wpisZasobu(SCIEZKA_DOSTEPOW).pobrano > 60000);
}

function dostepyOdswiez() {
  pobierzZasob(SCIEZKA_DOSTEPOW, true);
}

function dostepyKopia(x) {
  return JSON.parse(JSON.stringify(x));
}

function dostepyPrzygotuj(d) {
  if (stanDostepow.baza === d.baza && stanDostepow.poczatek) return;
  Object.assign(stanDostepow, { baza: d.baza, poczatek: dostepyKopia(d.wybory), biezace: dostepyKopia(d.wybory), polecenia: dostepyKopia(tablica(d.polecenia)),
    poleceniaPoczatek: JSON.stringify(tablica(d.polecenia)), konta: dostepyKontaKomputera(d), kontaPoczatek: dostepyKontaKomputera(d), numer: stanDostepow.numer + 1,
    podglad: null, blad: null, liczy: false });
}

function dostepyKontaKomputera(d) {
  const wynik = {};
  // Konto bez wiersza w pc-access.tsv z dostępem domyślnym (decyzja o dostępie domyślnym) ma „tak”: wiersz powstanie przy pierwszym zapisie; bez wiersza i bez domyślnego — „nie”.
  for (const k of tablica(d.konta_komputera && d.konta_komputera.konta)) if (!k.asystent) wynik[k.serwer + "/" + k.konto] = k.dostep || (k.domyslnie ? "tak" : "nie");
  return wynik;
}

function dostepyKontaZmienione() {
  const wynik = {};
  for (const [klucz, wartosc] of Object.entries(stanDostepow.konta)) if (stanDostepow.kontaPoczatek[klucz] !== wartosc) wynik[klucz] = wartosc;
  return wynik;
}

function dostepyZmiany() {
  const wynik = {};
  for (const sekcja of ["terminal", "asystent", "automaty"]) {
    const przed = stanDostepow.poczatek[sekcja];
    const po = stanDostepow.biezace[sekcja];
    const roznica = {};
    for (const pole of Object.keys(po)) if (JSON.stringify(po[pole]) !== JSON.stringify(przed[pole])) roznica[pole] = po[pole];
    if (Object.keys(roznica).length) wynik[sekcja] = roznica;
  }
  return wynik;
}

function dostepyPoleceniaZmienione() {
  return JSON.stringify(stanDostepow.polecenia) !== stanDostepow.poleceniaPoczatek;
}

function dostepyLiczbaZmian() {
  return Object.values(dostepyZmiany()).reduce((n, s) => n + Object.keys(s).length, 0) + (dostepyPoleceniaZmienione() ? 1 : 0) + Object.keys(dostepyKontaZmienione()).length;
}

/* ---------- podgląd liczony sam: po chwili bezczynności od ostatniej zmiany pola ---------- */
function dostepyZmieniono(odswiez = true) {
  Object.assign(stanDostepow, { podglad: null, blad: null });
  clearTimeout(stanDostepow.zegar);
  stanDostepow.zegar = dostepyLiczbaZmian() ? setTimeout(dostepyPodglad, ZWLOKA_PODGLADU_MS) : null;
  stanDostepow.liczy = !!stanDostepow.zegar;
  if (odswiez) odswiezWidok();
}

async function dostepyPodglad() {
  const numer = ++stanDostepow.kolejny;
  Object.assign(stanDostepow, { liczy: true, blad: null, zegar: null });
  odswiezWidok();
  const odp = await podgladZasobu(Object.assign({ rodzaj: "dostepy", baza: stanDostepow.baza, zmiany: dostepyZmiany() },
    dostepyPoleceniaZmienione() ? { polecenia: stanDostepow.polecenia } : {}, Object.keys(dostepyKontaZmienione()).length ? { konta_komputera: dostepyKontaZmienione() } : {}));
  // Odpowiedź na starszy stan pól (użytkownik zmienił coś w trakcie liczenia) nie nadpisuje nowszej.
  if (numer !== stanDostepow.kolejny) return;
  stanDostepow.liczy = false;
  if (odp.ok) Object.assign(stanDostepow, { podglad: odp.dane, wygasaO: Date.now() + (odp.dane.wygasa_s || 1800) * 1000 });
  else stanDostepow.blad = odp;
  odswiezWidok();
}

function dostepyOdrzuc() {
  clearTimeout(stanDostepow.zegar);
  Object.assign(stanDostepow, { poczatek: null, podglad: null, blad: null, liczy: false, zegar: null });
  stanDostepow.kolejny += 1;
  odswiezWidok();
}

/* ---------- zastosowanie: jedno okno z hasłem, potem postęp na ekranie ---------- */
function dostepyKolejnosc(d) {
  const nazwy = tablica(d.serwery).map((s) => s.nazwa);
  return d.serwer && nazwy.includes(d.serwer) ? [d.serwer, ...nazwy.filter((n) => n !== d.serwer)] : nazwy;
}

function kontekstZastosowaniaDostepow(d, p) {
  const serwery = dostepyKolejnosc(d);
  return {
    serwer: d.serwer_zapisu, akcja: "zastosuj-dostepy", cel: p ? { propozycja: p.propozycja } : {}, kicker: KICKER_DOSTEPOW,
    tytul: p ? "Zastosować zmiany dostępów?" : "Wdrożyć dostępy ponownie?", przycisk: p ? "Zastosuj" : "Wdróż ponownie",
    tytulSukcesu: "Zastosowanie ruszyło", tytulBledu: "Nie zastosowano dostępów",
    fakty: [["Kolejność", serwery.join(" → ")], ...(p ? tablica(p.roznice).slice(0, 10).map((r) => [r.etykieta, pokazWartosc(r.bylo) + " → " + pokazWartosc(r.jest)]) : [])],
    coSieStanie: [p ? "Zmiana trafi do danaco-config jednym zatwierdzeniem; brakujące klucze powstaną na swoich serwerach." : "Zapisany model zostanie wdrożony jeszcze raz.",
      "Potem wdrożenie po kolei: " + serwery.join(" → ") + ". Każdy serwer kończy się kontrolą kluczy; przy błędzie następne serwery zostają bez zmian.",
      "Postęp zobaczysz na tym ekranie; strona odświeży się sama."],
    ryzyko: (p && p.ryzyko) || { poziom: "wysokie", powod: "Zmienia konta, sudo i klucze SSH serwerów." },
    cofniecie: "Danaco Config › Historia zmian: „Cofnij” przy tej zmianie, potem „Wdróż ponownie”.", ostrzezenia: p ? tablica(p.uwagi) : [],
    poSukcesie: (dane) => {
      stanDostepow.sledzone = (dane && dane.szczegoly && dane.szczegoly.zadanie) || "?";
      Object.assign(stanDostepow, { poczatek: null, podglad: null });
      uniewaznijZasoby();
      dostepyOdswiez();
    },
  };
}

function dostepySledzZadanie(d) {
  const z = d.zadanie;
  const trwa = !!z && z.stan === "trwa";
  if (trwa && !stanDostepow.odpytywanie) {
    stanDostepow.odpytywanie = setTimeout(() => { stanDostepow.odpytywanie = null; if (app.trasa && app.trasa.widok === "dostepy") dostepyOdswiez(); }, ODSTEP_ODPYTYWANIA_MS);
  }
  // Zastosowanie skończyło się od ostatniego odczytu: model i pliki mogły się zmienić, więc pola wracają do nowego stanu z odczytu.
  if (z && !trwa && stanDostepow.wynikWidziany !== z.id) {
    if (stanDostepow.wynikWidziany !== null || stanDostepow.sledzone) Object.assign(stanDostepow, { poczatek: null, podglad: null, sledzone: null });
    stanDostepow.wynikWidziany = z.id;
  }
}

/* ---------- elementy ---------- */
function dostepyPrzelacznik(etykieta, opis, wartosc, ustaw, klucz) {
  return h("label", { klasa: "config-accesses-przelacznik", klucz },
    h("span", { klasa: "config-accesses-przelacznik-tekst" }, h("span", { klasa: "config-accesses-etykieta" }, etykieta), opis ? h("span", { klasa: "przyciszone k-maly" }, opis) : null),
    h("input", { type: "checkbox", role: "switch", checked: wartosc ? true : null, "aria-checked": wartosc ? "true" : "false", onchange: (e) => { ustaw(e.target.checked); dostepyZmieniono(); } }),
    h("span", { klasa: "config-accesses-tor", "aria-hidden": "true" }));
}

function dostepyPoleKonta(id, etykieta, wartosc, ustaw, podpowiedzi, opis) {
  return h("div", { klasa: "field config-accesses-pole", klucz: "pole|" + id + "|" + stanDostepow.numer },
    h("label", { for: id }, etykieta),
    h("input", { type: "text", id, wartosc, maxlength: "32", spellcheck: "false", autocomplete: "off", list: id + "-lista", oninput: (e) => { ustaw(e.target.value.trim()); dostepyZmieniono(false); } }),
    h("datalist", { id: id + "-lista" }, podpowiedzi.map((p) => h("option", { value: p, klucz: "opcja|" + p }))),
    opis ? h("span", { klasa: "przyciszone k-maly" }, opis) : null);
}

function dostepyKarta(o, ...tresc) {
  return h("div", { klasa: "config-accesses-karta" + (o.szeroka ? " config-accesses-karta-szeroka" : ""), klucz: "karta|" + o.klucz },
    section({ key: "dostepy-" + o.klucz, title: o.tytul, subtitle: o.podtytul || null, actions: o.stan || null }, ...tresc));
}

function dostepyRozwijane(klucz, tytul, liczba, ...tresc) {
  return h("details", Object.assign({ klasa: "config-accesses-rozwijane", klucz: "rozw|" + klucz }, dostepyOtwarte("rozw|" + klucz, false)),
    h("summary", null, h("span", null, tytul), liczba !== null && liczba !== undefined ? h("span", { klasa: "config-accesses-licznik" }, String(liczba)) : null, ikona("szewron", "config-dostepy-szewron")),
    h("div", { klasa: "config-accesses-rozwijane-tresc" }, ...tresc));
}

/* ---------- karty ---------- */
function dostepyKartaTerminala(d) {
  const t = stanDostepow.biezace.terminal;
  const wlaczone = tablica(d.konsole).filter((k) => t.konsole[k.id]);
  return dostepyKarta({ klucz: "terminal", ikona: "terminal", tytul: "Terminal panelu", podtytul: "Konsole w przeglądarce, na tym serwerze i na drugim.",
    stan: plakietka(t.lokalny || t.zdalny ? "ok" : "neutralne", t.lokalny && t.zdalny ? "oba serwery" : t.lokalny ? "ten serwer" : t.zdalny ? "drugi serwer" : "wyłączony", null) },
    dostepyPrzelacznik("Na tym serwerze", "Konsola w jednostce systemd na koncie terminala.", t.lokalny, (v) => { t.lokalny = v; }, "t|lokalny"),
    dostepyPrzelacznik("Na drugim serwerze", "ssh na to samo konto drugiego serwera kluczem konta terminala (tylko vRack).", t.zdalny, (v) => { t.zdalny = v; }, "t|zdalny"),
    h("div", { klasa: "config-accesses-pola", klucz: "terminal|pola|" + stanDostepow.numer },
      dostepyPoleKonta("config-dostepy-konto-terminala", "Konto terminala", t.konto, (v) => { t.konto = v; }, [d.wlasciciel.konto], d.wlasciciel.nazwa + " = " + d.wlasciciel.konto + "."),
      h("div", { klasa: "field config-accesses-pole" }, h("label", { for: "config-dostepy-konsola-domyslna" }, "Konsola domyślna"),
        h("select", { id: "config-dostepy-konsola-domyslna", onchange: (e) => { t.konsola_domyslna = e.target.value; dostepyZmieniono(); } },
          wlaczone.map((k) => h("option", { value: k.id, selected: k.id === t.konsola_domyslna ? true : null, klucz: "dom|" + k.id }, k.etykieta))))),
    h("div", { klasa: "config-accesses-konsole", role: "group", "aria-label": "Konsole", klucz: "terminal|konsole|" + stanDostepow.numer },
      tablica(d.konsole).map((k) => h("label", { klasa: "config-accesses-konsola" + (t.konsole[k.id] ? " config-accesses-wlaczona" : ""), klucz: "konsola|" + k.id, opis: k.polecenie.join(" ") },
        h("input", { type: "checkbox", "aria-label": "Konsola " + k.etykieta + " włączona", checked: t.konsole[k.id] ? true : null, onchange: (e) => { t.konsole[k.id] = e.target.checked; dostepyZmieniono(); } }),
        h("span", null, k.etykieta),
        k.dostepna_tutaj ? null : plakietka("uwaga", "brak programu", "Programu nie ma na tym serwerze; konsola nie wystartuje, dopóki go nie zainstalujesz.")))));
}

function dostepyKartaAsystenta(d) {
  const a = stanDostepow.biezace.asystent;
  return dostepyKarta({ klucz: "asystent", ikona: "panel", tytul: "Asystent panelu", podtytul: "Działa na własnym koncie; klucze czyta tylko to konto.",
    stan: h("code", { klasa: "config-accesses-konto" }, a.konto || "—") },
    dostepyPrzelacznik("Pełne uprawnienia bez /haslo", "Miejsce asystenta „zawsze odblokowane”.", a.bez_hasla, (v) => { a.bez_hasla = v; }, "a|bez-hasla"),
    dostepyPrzelacznik("Dostęp do drugiego serwera", "Klucz konta asystenta na to samo konto drugiego serwera (from = vRack).", a.drugi_serwer, (v) => { a.drugi_serwer = v; }, "a|drugi"),
    dostepyPrzelacznik("Stały dostęp do komputera właściciela", "Wspólny klucz komputera przez tunel danaco-vrack; wpis w pc-access.tsv.", a.komputer, (v) => { a.komputer = v; }, "a|komputer"),
    h("div", { klasa: "config-accesses-pola", klucz: "asystent|pola|" + stanDostepow.numer },
      dostepyPoleKonta("config-dostepy-konto-asystenta", "Konto asystenta", a.konto, (v) => { a.konto = v; }, [d.wlasciciel.konto], "Konto miejsca asystenta i ustawień panelu.")));
}

/* Konta z dostępem do komputera: `data-table` z `filter-list`; dostęp to trzy segmenty (stały, po /haslo, brak), zmiana wiersza jest oznaczona i liczy się do pasku zmian. */
function tabelaKontKomputera(konta) {
  const wiersze = konta.map((k) => Object.assign({ id: k.serwer + "/" + k.konto }, k));
  return filterList({
    key: "dostepy-komputer", items: wiersze, label: "Filtry kont komputera", step: 10, emptyText: "Brak kont z dostępem do komputera.", text: (k) => k.konto + " " + k.serwer + " " + k.rodzaj,
    dimensions: [{ id: "serwer", label: "Serwer", value: (k) => k.serwer, options: [...new Set(wiersze.map((k) => k.serwer))].map((value) => ({ value, label: value })) }],
    render: (widoczne) => dataTable({
      key: "dostepy-komputer-tabela", label: "Konta z dostępem do komputera", rows: widoczne, rowLabel: (k) => "Konto " + k.konto + " na " + k.serwer, emptyText: "Brak kont z dostępem do komputera.",
      columns: [
        { id: "konto", label: "Konto", priority: 1, main: true, sortable: true, value: (k) => k.konto, render: (k) => h("code", null, k.konto) },
        { id: "serwer", label: "Serwer", priority: 2, sortable: true, value: (k) => k.serwer }, { id: "rodzaj", label: "Rodzaj", priority: 3, value: (k) => k.rodzaj, render: (k) => h("span", { klasa: "k-maly" }, k.rodzaj) },
        { id: "dostep", label: "Dostęp", priority: 1, value: (k) => stanDostepow.konta[k.id] || "", render: (k) => (k.asystent ? h("span", { klasa: "k-maly" }, "z karty asystenta") : [
          h("div", { klasa: "config-accesses-segmenty", role: "radiogroup", "aria-label": "Dostęp do komputera: " + k.konto + " na " + k.serwer },
            DOSTEPY_KOMPUTERA.map(([w, n]) => h("label", { klasa: "config-accesses-segment" + (stanDostepow.konta[k.id] === w ? " config-accesses-wybrany" : ""), klucz: "seg|" + w },
              h("input", { type: "radio", name: "pc|" + k.id, value: w, checked: stanDostepow.konta[k.id] === w ? true : null, onchange: () => { stanDostepow.konta[k.id] = w; dostepyZmieniono(); } }), n))),
          stanDostepow.konta[k.id] !== stanDostepow.kontaPoczatek[k.id] ? plakietka("info", "zmieniono", null) : null,
          tablica(k.dorazne).map((x, i) => h("span", { klasa: "k-maly config-accesses-dorazne", klucz: "dor|" + i }, plakietka("info", "doraźnie", "Dostęp po /haslo w sesji " + x.sesja + (x.wygasa ? " do " + x.wygasa : "") + "."), " " + x.sesja + (x.wygasa ? " do " + x.wygasa : ""))),
        ]) },
        { id: "acl", label: "ACL", priority: 2, value: (k) => (k.acl === null || k.acl === undefined ? "" : String(k.acl)), render: (k) => {
          const rozbieznosc = k.acl !== null && k.acl !== undefined && k.acl !== (k.dostep === "tak" || k.dostep === "haslo");
          return k.acl === null || k.acl === undefined ? h("span", { klasa: "przyciszone k-maly" }, "—") : (rozbieznosc ? plakietka("uwaga", "rozbieżność", "ACL na dysku różni się od pc-access.tsv; wyrówna ją wdrożenie.") : plakietka("ok", k.acl ? "odczyt" : "brak", null));
        } },
      ],
    }),
  });
}

function dostepyKartaKomputera(d) {
  const kk = d.konta_komputera;
  const dopisz = tablica(d.komputer_dopisz);
  if (!kk && !dopisz.length) return null;
  const konta = tablica(kk && kk.konta);
  const stale = konta.filter((k) => (k.asystent ? k.dostep === "tak" : stanDostepow.konta[k.serwer + "/" + k.konto] === "tak")).length;
  return dostepyKarta({ klucz: "komputer", ikona: "blokada", tytul: "Komputer właściciela", szeroka: true,
    podtytul: kk ? "Wspólny klucz " + kk.klucz + ". Dostęp sprawdzany przed każdym połączeniem (pc-access.tsv)." : null, stan: plakietka("info", stale + " ze stałym dostępem", null) },
    konta.length ? tabelaKontKomputera(konta) : null,
    dopisz.length ? dostepyRozwijane("dopisz", "Wiersz klucza na komputerze (administrators_authorized_keys)", null,
      h("p", { klasa: "k-maly" }, "Dopisz na komputerze (PowerShell jako administrator) do C:\\ProgramData\\ssh\\administrators_authorized_keys:"),
      h("pre", { klasa: "config-accesses-dopisz", tabindex: "0" }, dopisz.join("\n"))) : null);
}

function dostepyKartaAutomatow(d) {
  const konta = tablica(d.konta_techniczne);
  const z = tablica(d.automaty).filter((a) => stanDostepow.biezace.automaty[a.id]).length;
  return dostepyKarta({ klucz: "automaty", ikona: "serwer", tytul: "Automaty", szeroka: true, podtytul: "Połączenia między serwerami kontami technicznymi (danaco-runtime) z poleceniem wymuszonym.",
    stan: plakietka("info", z + " z " + tablica(d.automaty).length + " z kontem", null) },
    h("div", { klasa: "config-accesses-automaty", klucz: "automaty|lista|" + stanDostepow.numer }, tablica(d.automaty).map((a) => h("div", { klasa: "config-accesses-automat", klucz: "automat|" + a.id },
      h("div", null, h("span", { klasa: "config-accesses-etykieta" }, a.etykieta),
        h("span", { klasa: "przyciszone k-maly" }, h("code", null, a.konto_zrodla), " · " + tablica(a.kierunki).map((k) => k.join(" → ")).join(", "))),
      h("div", { klasa: "field config-accesses-pole" }, h("select", { "aria-label": "Konto techniczne: " + a.etykieta, onchange: (e) => { stanDostepow.biezace.automaty[a.id] = e.target.value; dostepyZmieniono(); } },
        h("option", { value: "", selected: stanDostepow.biezace.automaty[a.id] ? null : true }, "bez konta"),
        konta.map((k) => h("option", { value: k.nazwa, selected: stanDostepow.biezace.automaty[a.id] === k.nazwa ? true : null, klucz: "konto|" + k.nazwa }, k.nazwa))))))),
    dostepyRozwijane("polecenia", "Polecenia kont technicznych", stanDostepow.polecenia.length, dostepyPolecenia(d)),
    dostepyRozwijane("konta", "Konta techniczne", konta.length,
      h("ul", { klasa: "config-accesses-lista" }, konta.map((k) => h("li", { klucz: "kt|" + k.nazwa }, h("code", null, k.nazwa), " — UID " + k.uid + ", " + k.serwery.join(", ") + ". " + k.opis,
        k.sudo.length ? h("span", { klasa: "przyciszone k-maly" }, " sudo: " + k.sudo.join(", ")) : null)))),
    dostepyRozwijane("klucze", "Klucze SSH", tablica(d.klucze).length, dostepyKlucze(d)));
}

function dostepyPolecenia(d) {
  if (!d.plik_polecen) return h("p", { klasa: "k-maly" }, "Model nie wskazuje pliku poleceń.");
  const konta = tablica(d.konta_techniczne).map((k) => k.nazwa);
  const serwery = ["oba", ...tablica(d.serwery).map((s) => s.nazwa)];
  const lista = stanDostepow.polecenia;
  const zmien = (i, pole, wartosc, odswiez) => { lista[i][pole] = wartosc; dostepyZmieniono(odswiez); };
  return [
    h("p", { klasa: "k-maly przyciszone", klucz: "pol|opis" }, "ForceCommand (" + d.plik_polecen + "): co konto techniczne może wykonać po zalogowaniu. Wiersze „sudo -n …” tworzą sudoers konta. „*” na końcu = dowolne dalsze argumenty; „re:<wyrażenie>” = jedno słowo."),
    h("div", { klasa: "config-accesses-przewijanie", klucz: "pol|tabela" }, h("table", { klasa: "config-accesses-tabela", klucz: "polecenia|tabela|" + stanDostepow.numer },
      h("thead", null, h("tr", null, ...["Serwer", "Konto", "Wzorzec", "Opis", "Akcje"].map((n, i) => h("th", { scope: "col", klucz: "p|" + i }, n)))),
      h("tbody", null, lista.map((w, i) => h("tr", { klucz: "polecenie|" + i + "|" + lista.length },
        h("td", null, h("select", { "aria-label": "Serwer polecenia " + (i + 1), onchange: (e) => zmien(i, "serwer", e.target.value, true) },
          serwery.map((s) => h("option", { value: s, selected: s === w.serwer ? true : null, klucz: "s|" + s }, s)))),
        h("td", null, h("select", { "aria-label": "Konto polecenia " + (i + 1), onchange: (e) => zmien(i, "konto", e.target.value, true) },
          konta.map((k) => h("option", { value: k, selected: k === w.konto ? true : null, klucz: "k|" + k }, k)))),
        h("td", null, h("input", { type: "text", "aria-label": "Wzorzec polecenia " + (i + 1), wartosc: w.wzorzec, spellcheck: "false", maxlength: "400", oninput: (e) => zmien(i, "wzorzec", e.target.value, false) })),
        h("td", null, h("input", { type: "text", "aria-label": "Opis polecenia " + (i + 1), wartosc: w.opis, maxlength: "200", oninput: (e) => zmien(i, "opis", e.target.value, false) })),
        h("td", null, h("button", { type: "button", klasa: "button button-maly button-obrys", "aria-label": "Usuń polecenie " + (i + 1),
          onclick: () => { lista.splice(i, 1); dostepyZmieniono(); } }, "Usuń"))))))),
    h("div", { klasa: "config-accesses-przyciski", klucz: "pol|dodaj" }, h("button", { type: "button", klasa: "button button-maly", disabled: konta.length ? null : true,
      onclick: () => { lista.push({ serwer: "oba", konto: konta[0], wzorzec: "", opis: "" }); odswiezWidok(); } }, "Dodaj polecenie")),
  ];
}

function dostepyKlucze(d) {
  return filterList({
    key: "dostepy-klucze", items: tablica(d.klucze), label: "Filtry kluczy SSH", step: 10, emptyText: "Brak kluczy SSH.", text: (k) => [k.id, k.zrodlo, k.cel, k.konto].join(" "),
    dimensions: [{ id: "stan", label: "Stan", value: (k) => k.stan, options: [{ value: "jest", label: "W rejestrze" }, { value: "do-wygenerowania", label: "Do wygenerowania" }] }],
    render: (widoczne) => dataTable({
      key: "dostepy-klucze-tabela", label: "Klucze SSH", rows: widoczne, rowLabel: (k) => "Klucz " + k.id, emptyText: "Brak kluczy SSH.",
      columns: [
        { id: "id", label: "Klucz", priority: 1, main: true, sortable: true, value: (k) => k.id, render: (k) => h("code", null, k.id) },
        { id: "droga", label: "Z → do", priority: 2, value: (k) => k.zrodlo + " → " + k.cel, render: (k) => h("span", { klasa: "k-maly" }, k.zrodlo + " → " + k.cel) },
        { id: "konto", label: "Konto celu", priority: 3, sortable: true, value: (k) => k.konto, render: (k) => h("code", null, k.konto) },
        { id: "stan", label: "Stan", priority: 1, sortable: true, value: (k) => k.stan, render: (k) => (k.stan === "jest" ? plakietka("ok", "w rejestrze", null) : plakietka("info", "do wygenerowania", "Powstanie przy zastosowaniu na " + k.zrodlo + ".")) },
      ],
    }),
  });
}

/* ---------- postęp i wynik zastosowania ---------- */
function dostepyEtap(nazwa, stan, opis, kroki, klucz) {
  const [poziom, znak, tekst] = STANY_ETAPU[stan] || STANY_ETAPU.czeka;
  return h("li", { klasa: "config-accesses-etap config-accesses-etap-" + stan, klucz: "etap|" + klucz },
    h("span", { klasa: "config-accesses-etap-znak", "aria-hidden": "true" }, ikona(znak, "config-dostepy-ikona")),
    h("div", null,
      h("div", { klasa: "config-accesses-etap-tytul" }, h("span", { klasa: "config-accesses-etykieta" }, nazwa), " ", plakietka(poziom, tekst, null)),
      opis ? h("p", { klasa: "k-maly" + (stan === "blad" ? "" : " przyciszone") }, opis) : null,
      tablica(kroki).length ? h("details", Object.assign({ klasa: "config-accesses-kroki" }, dostepyOtwarte("kroki|" + klucz, stan === "blad")), h("summary", { klasa: "k-maly" }, "Kroki (" + kroki.length + ")"),
        h("ol", { klasa: "k-maly" }, kroki.map((x, i) => h("li", { klucz: "k|" + i, klasa: x.wynik === "blad" ? "config-accesses-blad" : null },
          (x.wynik === "ok" ? "✓ " : "✗ ") + x.opis + (x.czas_s !== undefined ? " · " + x.czas_s + " s" : ""), x.wynik === "blad" && x.wyjscie ? h("pre", null, x.wyjscie) : null)))) : null));
}

function dostepyPostep(d) {
  const z = d.zadanie;
  if (!z) return null;
  const trwa = z.stan === "trwa";
  const etapy = [];
  if (z.zapis) etapy.push(dostepyEtap("Zapis w danaco-config", z.zapis.stan, z.zapis.stan === "ok" ? "Jedno zatwierdzenie, klucze założone." : null, [], "zapis"));
  const serwery = tablica(z.serwery).length ? tablica(z.serwery) : dostepyKolejnosc(d).map((s) => ({ serwer: s, stan: "czeka", kroki: [] }));
  for (const s of serwery) etapy.push(dostepyEtap(s.serwer, s.stan, s.stan === "trwa" ? s.biezacy : s.komunikat, s.kroki, "serwer|" + s.serwer));
  return h("div", { klasa: "config-accesses-postep config-accesses-postep-" + z.stan, klucz: "postep|" + z.id, "aria-live": "polite" },
    section({ key: "dostepy-postep", title: trwa ? "Zastosowanie trwa…" : z.stan === "ok" ? "Dostępy zastosowane" : "Zastosowanie przerwane",
      subtitle: trwa ? "Strona odświeża postęp sama. Możesz ją zamknąć; wynik zostanie na tym ekranie." : (z.komunikat || "") + (z.do ? " · " + z.do.replace("T", " ").replace("Z", " UTC") : ""),
      actions: plakietka(trwa ? "info" : z.stan === "ok" ? "ok" : "krytyczne", trwa ? "trwa" : z.stan === "ok" ? "gotowe" : "przerwane", null) },
    h("ol", { klasa: "config-accesses-etapy" }, etapy)));
}

/* ---------- pasek zmian: przypięty na dole, jeden przycisk ---------- */
function dostepyPasek(d) {
  const liczba = dostepyLiczbaZmian();
  const p = stanDostepow.podglad;
  const trwa = d.zadanie && d.zadanie.stan === "trwa";
  if (!liczba) {
    if (!d.zapisany || trwa) return null;
    return h("div", { klasa: "config-accesses-ponow", klucz: "ponow" },
      h("span", { klasa: "przyciszone k-maly" }, "Bez zmian. Model jest zapisany w danaco-config."),
      h("button", { type: "button", klasa: "button button-maly button-obrys", disabled: d.ten_serwer_zapisuje ? null : true,
        onclick: () => potwierdzAkcje(kontekstZastosowaniaDostepow(d, null)) }, "Wdróż ponownie na " + dostepyKolejnosc(d).join(" → ") + "…"));
  }
  const wygaslo = p && Date.now() > stanDostepow.wygasaO;
  const ryzyko = p && p.ryzyko && p.ryzyko.poziom;
  let stan;
  if (stanDostepow.blad) stan = h("span", { klasa: "config-accesses-pasek-blad" }, ikona("krytyczne", "config-dostepy-ikona"), " " + (stanDostepow.blad.blad || "Nie da się zastosować tej zmiany."));
  else if (stanDostepow.liczy || !p) stan = h("span", { klasa: "przyciszone" }, "Liczę skutki…");
  else {
    const n = tablica(p.pliki_zmienione).length;
    stan = [plakietka(OCENY_RYZYKA_DOSTEPOW[ryzyko] || "uwaga", "ryzyko " + (ryzyko || "nieznane"), (p.ryzyko && p.ryzyko.powod) || null), " ",
      h("span", { klasa: "k-maly przyciszone" }, n + (n === 1 ? " plik" : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? " pliki" : " plików") + " w danaco-config")];
  }
  const gotowe = p && !wygaslo && !stanDostepow.blad && !stanDostepow.liczy && d.ten_serwer_zapisuje && !trwa;
  return h("div", { klasa: "config-accesses-pasek", role: "region", "aria-label": "Zmiany dostępów", klucz: "pasek" },
    h("div", { klasa: "config-accesses-pasek-opis" },
      h("div", { klasa: "config-accesses-pasek-stan" }, h("strong", null, liczba === 1 ? "1 zmiana" : liczba + (liczba % 10 >= 2 && liczba % 10 <= 4 && (liczba % 100 < 12 || liczba % 100 > 14) ? " zmiany" : " zmian")), stan),
      p && !stanDostepow.liczy ? dostepyRozwijane("roznice", "Co się zmieni", tablica(p.roznice).length,
        h("dl", { klasa: "config-accesses-roznice" }, tablica(p.roznice).map((r, i) => [
          h("dt", { klucz: "dt|" + i }, r.etykieta), h("dd", { klucz: "dd|" + i }, pokazWartosc(r.bylo), " → ", h("strong", null, pokazWartosc(r.jest)))])),
        tablica(p.uwagi).length ? h("ul", { klasa: "k-maly" }, tablica(p.uwagi).map((u, i) => h("li", { klucz: "u|" + i }, u))) : null,
        h("p", { klasa: "k-maly przyciszone" }, "Pliki: ", tablica(p.pliki_zmienione).map((s, i) => [i ? ", " : "", h("code", { klucz: "pl|" + s }, s)]))) : null,
      !d.ten_serwer_zapisuje ? h("p", { klasa: "k-maly" }, "Zapisuje panel serwera " + d.serwer_zapisu + " (historia konfiguracji).") : null),
    h("div", { klasa: "config-accesses-przyciski" },
      h("button", { type: "button", klasa: "button button-obrys", onclick: dostepyOdrzuc }, "Odrzuć"),
      wygaslo ? h("button", { type: "button", klasa: "button", onclick: dostepyPodglad }, "Przelicz ponownie")
        : h("button", { type: "button", klasa: "button", disabled: gotowe ? null : true, opis: "Jedno okno z hasłem: zapis i wdrożenie po kolei na " + dostepyKolejnosc(d).join(" → ") + ".",
          // Pole tekstowe zmienia stan bez przerysowania (fokus zostaje), więc przycisk sprawdza aktualny podgląd w chwili kliknięcia.
          onclick: () => { if (stanDostepow.podglad && !stanDostepow.liczy) potwierdzAkcje(kontekstZastosowaniaDostepow(d, stanDostepow.podglad)); } }, "Zastosuj…")));
}

function dostepyTresc(d) {
  dostepyPrzygotuj(d);
  dostepySledzZadanie(d);
  return [
    d.zrodlo === "wartosci-startowe" ? komunikat("info", "W danaco-config nie ma jeszcze modelu dostępów (" + d.plik + "). Ekran pokazuje wartości startowe programu; pierwsze „Zastosuj” utworzy model.", null) : null,
    dostepyPostep(d),
    h("div", { klasa: "config-accesses-siatka", klucz: "siatka|" + stanDostepow.numer },
      dostepyKartaTerminala(d), dostepyKartaAsystenta(d), dostepyKartaKomputera(d), dostepyKartaAutomatow(d)),
    dostepyPasek(d),
  ];
}

export function widokDostepow() {
  const naglowek = {
    tytul: "Dostępy", kicker: topicLabelOfRoute("access"), h1: "Dostępy",
    lead: "Kto i czym łączy się z serwerami i z komputerem właściciela. Zmień pola, sprawdź skutki i zastosuj jednym przyciskiem.",
    refresh: dostepyOdswiez, freshness: { at: wpisZasobu(SCIEZKA_DOSTEPOW).pobrano || null, source: "manual", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Dostępy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = wpisZasobu(SCIEZKA_DOSTEPOW);
  const zasob = zasobZWpisu(wpis, dostepyOdswiez);
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [resourceView(zasob, { key: "dostepy", what: "model dostępów", emptyWhat: "modelu dostępów", height: 240 })] });
  const d = wpis.dane;
  const brak = tablica(d.klucze).filter((k) => k.stan !== "jest").length;
  const z = d.zadanie;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Model", d.zrodlo === "repozytorium" ? "w danaco-config" : "wartości startowe"], ["Klucze do wygenerowania", String(brak)],
      ["Ostatnie zastosowanie", !z ? "—" : z.stan === "trwa" ? "trwa" : z.stan === "ok" ? "udane" : "przerwane"]], "Dostępy"),
    tresc: [resourceView(zasob, { key: "dostepy", what: "model dostępów", height: 240, render: () => h("div", { klasa: "config-accesses-tresc", klucz: "dostepy|tresc" }, dostepyTresc(d)) })],
  });
}
