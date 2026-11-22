// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { dataGodzina, ilosc, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { zadanieJson, cyklTeraz } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { adresObszaru } from "../../common/routes.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../common/servers.js";
import { stanSerweraPoNazwie, notatkaNapraw, ryzykoPlakietka } from "../../common/for-areas.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { plakietka } from "../badge/badge.js";
import { pustyKomunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { powiadom } from "../notification/notification.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { bulkConfirm } from "../alerts/area-bulk.js";
import { kontekstPozycjiKolejki, sekcjaKolejki } from "../repair-center/repair-center-loading.js";
import {
  ETYKIETY_STANOW_KOLEJKI, KOLEJNOSC_RYZYKA, NAZWY_PRZYGOTOWAWCOW, OPISY_STANOW_KOLEJKI, POZIOMY_STANOW_KOLEJKI, STANY_KOLEJKI,
  etykietaRodzaju, najwyzszeRyzyko, opcjeWymiaru, opisCofniecia, opisKontroliPlanu, pozycjeSerwerow, powodBlokadyZatwierdzeniaZbiorczego, powodBrakuCofniecia, powodWycofania,
  podsumowanieWeryfikacji, ryzykoPozycji, sekcjaWlaczona, sortujPozycje, tekstPozycji, wynikiKontroli,
} from "./repair-queue-model.js";

/* ---------- Kolejka przygotowanych napraw w Centrum napraw (pakiet na żądanie „obszary”), przedrostek klas „repair-queue-” ----------
   System przygotowuje naprawy, ale żadnej nie wykonuje sam: wykonanie idzie zwykłą drogą (przygotuj → token → wykonaj) po kliknięciu „Zatwierdź” albo „Zatwierdź zaznaczone”
   (jedno okno `confirm`). Dane: sekcja `repair_queue` stanu każdego serwera. Widok stoi na klockach: `filter-list` (stan, serwer, ryzyko, rodzaj, szukanie w adresie), `data-table`
   (sortowanie, zaznaczanie, działania w wierszu), `detail-panel` (szczegóły pozycji w `?panel=`), `section` i `confirm`. */
const KEY_LIST = "kolejka-napraw";
const TABLE_READY = "kolejka-do-zatwierdzenia";
const TABLE_RUNS = "kolejka-przebiegi";

/* ---------- Czynności: zatwierdzenie, odrzucenie, cofnięcie, przełącznik ---------- */
/* Zatwierdzenie jednej pozycji bez własnego okna (zbiorcze „Zatwierdź zaznaczone”): ta sama droga co w oknie pojedynczym, z trybem zbiorczym w zapisie zatwierdzenia. */
async function zatwierdzPozycje(p) {
  if (!app.adres) return { ok: false, komunikat: "Brak połączenia z usługą diagnostyki." };
  const przygotowanie = await zadanieJson(app.adres, "/api/akcje/przygotuj", { metoda: "POST", cialo: { serwer: p.server, akcja: p.action, cel: p.target, queue_id: p.id }, limit: CZAS.limitStan });
  if (!przygotowanie.siec) return { ok: false, komunikat: "Usługa diagnostyki nie odpowiedziała." };
  if (!przygotowanie.dane || przygotowanie.dane.ok !== true || typeof przygotowanie.dane.token !== "string") return { ok: false, komunikat: (przygotowanie.dane && przygotowanie.dane.komunikat) || "Odmowa przygotowania." };
  const wykonanie = await zadanieJson(app.adres, "/api/akcje/wykonaj", { metoda: "POST", cialo: { token: przygotowanie.dane.token, tryb: "bulk" }, limit: CZAS.limitAkcja });
  if (!wykonanie.siec) return { ok: false, komunikat: "Utracono połączenie w trakcie — sprawdź stan pozycji." };
  if (wykonanie.dane && wykonanie.dane.ok === true) return { ok: true, komunikat: wykonanie.dane.komunikat || "" };
  return { ok: false, komunikat: (wykonanie.dane && wykonanie.dane.komunikat) || "Naprawa nie powiodła się." };
}

async function odrzucPozycje(p) {
  const wynik = await wykonajNaprawe(p.server, "repair-dismiss", { kolejka: p.id });
  powiadom(wynik.ok ? "Naprawa odrzucona: " + p.name + "." : wynik.komunikat || "Nie udało się odrzucić naprawy.", wynik.ok ? "ok" : "info");
  cyklTeraz();
  odswiezWidok();
}

function kontekstCofnieciaNaprawy(p) {
  return {
    serwer: p.server, akcja: "repair-undo", cel: { kolejka: p.id }, kicker: "Cofnięcie naprawy", tytul: "Cofnąć naprawę „" + p.name + "”?", przycisk: "Cofnij",
    tytulSukcesu: "Naprawa cofnięta", tytulBledu: "Nie cofnięto naprawy",
    fakty: [["Serwer", p.server], ["Problem", p.problem], ["Cofnięcie", opisCofniecia(p)]], coSieStanie: [opisCofniecia(p), "Po cofnięciu usługa sprawdza jego skutek."],
    ryzyko: { poziom: "srednie", powod: "Cofnięcie zmienia stan usługi, kontenera albo zadania." }, cofniecie: "Cofnięcia nie da się wycofać; naprawę można przygotować od nowa, jeśli problem trwa.", ostrzezenia: [],
  };
}

function kontekstPrzelacznika(serwer, id, wlaczony) {
  const nazwa = NAZWY_PRZYGOTOWAWCOW[id] || id;
  return {
    serwer, akcja: "repair-preparer-toggle", cel: { przygotowawca: id, wlaczony }, kicker: "Kolejka napraw", tytul: (wlaczony ? "Włączyć" : "Wyłączyć") + " przygotowywanie?", przycisk: wlaczony ? "Włącz" : "Wyłącz",
    tytulSukcesu: "Przełącznik zmieniony", tytulBledu: "Nie zmieniono przełącznika",
    fakty: [["Serwer", serwer], ["Przygotowawca", nazwa]],
    coSieStanie: [wlaczony ? "System zacznie wykrywać ten rodzaj problemów i przygotowywać naprawy do zatwierdzenia." : "System przestanie wykrywać ten rodzaj problemów i przygotowywać dla nich naprawy."],
    ryzyko: { poziom: "niskie", powod: "Przełącznik zmienia tylko przygotowywanie; żadna naprawa nie jest wykonywana bez zatwierdzenia." }, cofniecie: "Tak: przełącznik można przestawić w każdej chwili.", ostrzezenia: [],
  };
}

/* Zatwierdzenie kilku napraw jednym oknem `confirm`: naprawy o wysokim ryzyku są pominięte z powodem (zatwierdza się je osobno). */
function zatwierdzZbiorczo(rows) {
  const pozycje = rows.map((r) => r.p);
  const dozwolone = pozycje.filter((p) => powodBlokadyZatwierdzeniaZbiorczego(p) === true);
  bulkConfirm({
    verb: "Zatwierdź", title: "Zatwierdzić zaznaczone naprawy?", noun: "napraw", concurrency: 1,
    items: pozycje.map((p) => {
      const powod = powodBlokadyZatwierdzeniaZbiorczego(p);
      return {
        id: p.id, label: p.name + " — " + p.server, skip: powod === true ? null : powod,
        change: { before: "Problem: " + p.problem, after: "Polecenie: " + (p.plan.command || "—") + ". Kontrola: " + (opisKontroliPlanu(p).join("; ") || "brak") + ". Cofnięcie: " + opisCofniecia(p) + ". Ryzyko " + ryzykoPozycji(p) + "." },
        run: () => zatwierdzPozycje(p),
      };
    }),
    effects: ["Naprawy wykonują się po kolei. Każda przechodzi tę samą ponowną kontrolę celu co zatwierdzenie pojedyncze.", "Po wykonaniu usługa sprawdza skutek każdej naprawy i zapisuje wynik w historii napraw."],
    risk: { level: najwyzszeRyzyko(dozwolone), reason: "Najwyższe ryzyko wśród zatwierdzanych napraw." },
    reversible: { value: "partly", note: "Zależnie od naprawy: opis przy każdej pozycji; „Cofnij” jest przy naprawie w sekcji „W toku i ostatnie”." },
  });
}

/* ---------- Szczegóły pozycji (panel obok listy) ---------- */
function listaTekstow(teksty, klucz) {
  return teksty.length ? h("ul", { klasa: "repair-queue-lista" }, teksty.map((t, i) => h("li", { klucz: klucz + "|" + i }, t))) : null;
}

function plakietkaStanuKolejki(p) {
  return plakietka(POZIOMY_STANOW_KOLEJKI[p.state] || "neutralna", ETYKIETY_STANOW_KOLEJKI[p.state] || String(p.state), OPISY_STANOW_KOLEJKI[p.state] || null, "kolejka|" + p.id + "|stan");
}

function dzialaniaPozycji(p) {
  const blokada = kontekstSerwera(p.server).blokada;
  const wynik = [];
  if (p.state === "ready" && !blokada) {
    wynik.push({ id: "kolejka-panel-zatwierdz", label: "Zatwierdź", onclick: () => otworzOknoAkcji(kontekstPozycjiKolejki(p)) });
    wynik.push({ id: "kolejka-panel-odrzuc", label: "Odrzuć", onclick: () => odrzucPozycje(p) });
  }
  if ((p.state === "verified" || p.state === "failed") && !powodBrakuCofniecia(p) && !blokada) wynik.push({ id: "kolejka-panel-cofnij", label: "Cofnij", onclick: () => otworzOknoAkcji(kontekstCofnieciaNaprawy(p)) });
  return wynik;
}

function panelPozycji(p) {
  const plan = p.plan;
  const wyniki = wynikiKontroli(p);
  const zatwierdzenie = p.approval && typeof p.approval === "object" ? p.approval : null;
  const blokada = kontekstSerwera(p.server).blokada;
  const fakty = [
    { id: "stan", label: "Stan", value: powodWycofania(p), state: { level: POZIOMY_STANOW_KOLEJKI[p.state] || "neutralna", text: ETYKIETY_STANOW_KOLEJKI[p.state] || String(p.state) } },
    { id: "serwer", label: "Serwer", value: p.server + " · " + etykietaRodzaju(p.kind) },
    { id: "polecenie", label: "Polecenie", value: plan.command, mono: true },
    { id: "warunki", label: "Warunki", value: listaTekstow((Array.isArray(plan.preconditions) ? plan.preconditions : []).map(String), "warunki") },
    { id: "kontrola", label: "Kontrola skutku", value: listaTekstow(opisKontroliPlanu(p), "kontrole") },
    { id: "wynik-kontroli", label: "Wynik kontroli", value: listaTekstow(wyniki.map((k) => (k.ok ? "Spełniona" : "Niespełniona") + ": " + k.nazwa + " (oczekiwane: " + k.oczekiwane + ", jest: " + k.zaobserwowane + ")"), "wyniki") },
    { id: "cofniecie", label: "Cofnięcie", value: opisCofniecia(p) },
    { id: "ryzyko", label: "Ryzyko", value: [ryzykoPlakietka(ryzykoPozycji(p)), plan.risk_reason ? h("span", { klasa: "repair-queue-powod", klucz: "powod" }, " " + plan.risk_reason) : null] },
    { id: "przygotowano", label: "Przygotowano", value: p.prepared_at ? dataGodzina(p.prepared_at) : null },
    { id: "wygasa", label: "Wygasa", value: p.state === "ready" && p.expires_at ? dataGodzina(p.expires_at) : null },
    { id: "zatwierdzil", label: "Zatwierdził", value: zatwierdzenie ? String(zatwierdzenie.by) + (zatwierdzenie.mode === "bulk" ? " (zbiorczo)" : " (pojedynczo)") + (zatwierdzenie.at ? ", " + dataGodzina(zatwierdzenie.at) : "") : null },
    { id: "wynik-wykonania", label: "Wynik wykonania", value: p.run && p.run.message ? String(p.run.message) : null },
    { id: "porazka", label: "Powód porażki", value: p.run && p.run.failure ? String(p.run.failure) : null },
    { id: "wynik-cofniecia", label: "Wynik cofnięcia", value: p.undo_run && p.undo_run.message ? String(p.undo_run.message) : null },
    { id: "proba", label: "Próba", value: p.attempt > 1 ? "Kolejna (" + p.attempt + "): poprzednia naprawa tego celu się nie powiodła." : null },
    { id: "czynnosci", label: "Czynności", value: blokada ? "Niedostępne: " + blokada : null },
  ];
  return {
    title: p.name + " · " + p.server, kicker: "Kolejka napraw", actions: dzialaniaPozycji(p),
    facts: fakty.filter((f) => (f.value !== null && f.value !== undefined && f.value !== "" && !(Array.isArray(f.value) && !f.value.length)) || f.id === "stan"),
    related: typeof p.area === "string" && p.area ? [{ label: "Obszar serwera", href: adresObszaru(p.server, p.area) }] : [],
  };
}

/* ---------- Komórki wspólne ---------- */
function druga(tekst, mono) {
  return tekst ? h("span", { klasa: ["repair-queue-druga", mono && "mono"], klucz: "druga|" + tekst }, tekst) : null;
}

function komorkaProblemu(p) {
  return [h("strong", { klucz: "problem" }, p.problem), druga(p.server + " · " + etykietaRodzaju(p.kind), false)];
}

function komorkaNaprawy(p) {
  return [h("strong", { klucz: "naprawa" }, p.name), druga(p.plan.command, true)];
}

function komorkaWeryfikacji(p) {
  const w = podsumowanieWeryfikacji(p);
  if (p.state === "withdrawn") return h("span", { klasa: "repair-queue-powod", klucz: "wycofana" }, powodWycofania(p) || "Wycofana");
  if (w.tekst) return [h("span", { klasa: ["repair-queue-weryfikacja", w.poziom === "ok" && "tekst-ok", w.poziom === "krytyczne" && "tekst-krytyczne"], klucz: "wynik" }, w.tekst), w.termin ? druga("Do " + dataGodzina(w.termin), false) : null];
  const kontrole = opisKontroliPlanu(p);
  return [h("span", { klucz: "kontrole" }, kontrole.length ? ilosc(kontrole.length, "kontrola skutku", "kontrole skutku", "kontroli skutku") : "Bez kontroli"), kontrole[0] ? druga(kontrole[0], false) : null];
}

function opisWieku(iso) {
  return iso ? (wiekOd(iso) || "przed chwilą") + " temu" : "—";
}

/* ---------- Tabela „Do zatwierdzenia” ---------- */
function tabelaDoZatwierdzenia(rows) {
  return dataTable({
    key: TABLE_READY, label: "Naprawy do zatwierdzenia", rows, select: true, rowLabel: (x) => x.p.name + " (" + x.p.server + ")", emptyText: "Brak napraw do zatwierdzenia.",
    columns: [
      { id: "problem", label: "Problem", priority: 1, main: true, render: (x) => komorkaProblemu(x.p) },
      { id: "naprawa", label: "Naprawa", priority: 2, sortable: true, value: (x) => x.p.name, render: (x) => komorkaNaprawy(x.p) },
      { id: "weryfikacja", label: "Weryfikacja", priority: 3, render: (x) => komorkaWeryfikacji(x.p) },
      { id: "cofniecie", label: "Cofnięcie", priority: 4, render: (x) => h("span", { klasa: "repair-queue-powod", klucz: "cofniecie" }, opisCofniecia(x.p)) },
      { id: "ryzyko", label: "Ryzyko", priority: 2, sortable: true, value: (x) => -KOLEJNOSC_RYZYKA[ryzykoPozycji(x.p)], render: (x) => ryzykoPlakietka(ryzykoPozycji(x.p)) },
      { id: "serwer", label: "Serwer", priority: 3, sortable: true, value: (x) => x.p.server, render: (x) => x.p.server },
      { id: "przygotowano", label: "Przygotowano", priority: 3, sortable: true, value: (x) => x.p.prepared_at || "", render: (x) => opisWieku(x.p.prepared_at) },
    ],
    actions: (x) => {
      const p = x.p;
      const blokada = kontekstSerwera(p.server).blokada;
      const szczegoly = { id: "kolejka-szczegoly", label: "Szczegóły", onclick: () => openDetailPanel(p.id) };
      const odrzuc = { id: "kolejka-odrzuc", label: "Odrzuć", onclick: () => odrzucPozycje(p), disabled: !!blokada, reason: blokada || null };
      if (blokada) return { main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-akcja": "kolejka-szczegoly", "data-panel-opener": p.id }, onclick: szczegoly.onclick }, more: [odrzuc] };
      return {
        main: { label: "Zatwierdź", icon: "ok", attrs: { "data-akcja": "kolejka-zatwierdz", opis: "Otwiera okno z poleceniem, kontrolami skutku, cofnięciem i ryzykiem; nic nie dzieje się bez potwierdzenia." }, onclick: () => otworzOknoAkcji(kontekstPozycjiKolejki(p)) },
        more: [szczegoly, odrzuc],
      };
    },
    bulk: (wybrane) => [h("button", { type: "button", klasa: "button button-maly", klucz: "kolejka|zatwierdz-zaznaczone", "data-akcja": "kolejka-zatwierdz-zaznaczone",
      opis: "Otwiera jedno okno z poleceniem, kontrolami skutku, cofnięciem i ryzykiem każdej zaznaczonej naprawy; nic nie dzieje się bez potwierdzenia.", onclick: () => zatwierdzZbiorczo(wybrane) }, "Zatwierdź zaznaczone")],
  });
}

/* ---------- Tabela „W toku i ostatnie” ---------- */
function tabelaPrzebiegow(rows) {
  return dataTable({
    key: TABLE_RUNS, label: "Naprawy w toku i ostatnie", rows, rowLabel: (x) => x.p.name + " (" + x.p.server + ")", emptyText: "Brak napraw.",
    columns: [
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (x) => STANY_KOLEJKI.indexOf(x.p.state), render: (x) => plakietkaStanuKolejki(x.p) },
      { id: "problem", label: "Problem", priority: 1, main: true, render: (x) => komorkaProblemu(x.p) },
      { id: "naprawa", label: "Naprawa", priority: 2, render: (x) => komorkaNaprawy(x.p) },
      { id: "weryfikacja", label: "Weryfikacja", priority: 2, render: (x) => komorkaWeryfikacji(x.p) },
      { id: "zmiana", label: "Zmiana", priority: 3, sortable: true, value: (x) => x.p.updated_at || "", render: (x) => opisWieku(x.p.updated_at) },
    ],
    actions: (x) => {
      const p = x.p;
      const szczegoly = { id: "kolejka-szczegoly", label: "Szczegóły", onclick: () => openDetailPanel(p.id) };
      const blokada = kontekstSerwera(p.server).blokada;
      if ((p.state === "verified" || p.state === "failed") && !powodBrakuCofniecia(p) && !blokada) {
        return {
          main: { label: "Cofnij", icon: "arrow-wstecz", attrs: { "data-akcja": "kolejka-cofnij", opis: "Otwiera okno z opisem cofnięcia i jego ryzykiem; nic nie dzieje się bez potwierdzenia." }, onclick: () => otworzOknoAkcji(kontekstCofnieciaNaprawy(p)) },
          more: [szczegoly],
        };
      }
      return { main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-akcja": "kolejka-szczegoly", "data-panel-opener": p.id }, onclick: szczegoly.onclick } };
    },
  });
}

/* ---------- Przygotowawcy ---------- */
function sekcjaPrzygotowawcow(nazwa, sekcja, ctx) {
  const rows = (Array.isArray(sekcja.preparers) ? sekcja.preparers : []).map((x) => ({ id: String(x.id), x }));
  return section({
    key: "kolejka-przygotowawcy", title: "Przygotowywanie napraw", collapsible: true, collapsed: true,
    subtitle: "Rodzaje problemów, dla których serwer " + nazwa + " przygotowuje naprawy; wyłączenie niczego nie wykonuje i nie usuwa przygotowanych napraw.",
  }, dataTable({
    key: "kolejka-przygotowawcy", label: "Rodzaje przygotowywanych napraw na serwerze " + nazwa, rows, rowLabel: (r) => NAZWY_PRZYGOTOWAWCOW[r.x.id] || r.x.id, emptyText: "Serwer nie zgłosił listy przygotowawców.",
    columns: [
      { id: "przygotowawca", label: "Rodzaj naprawy", priority: 1, main: true, render: (r) => [h("strong", { klucz: "nazwa" }, NAZWY_PRZYGOTOWAWCOW[r.x.id] || r.x.id),
        r.x.overridden ? druga("Zmienione ręcznie (domyślnie: " + (r.x.default_enabled ? "włączone" : "wyłączone") + ")", false) : null] },
      { id: "stan", label: "Stan", priority: 1, render: (r) => (r.x.enabled === true ? plakietka("ok", "Włączony", null, "kolejka|przygotowawca|" + r.x.id) : plakietka("neutralna", "Wyłączony", null, "kolejka|przygotowawca|" + r.x.id)) },
    ],
    actions: (r) => {
      if (ctx.blokada) return {};
      const wlaczony = r.x.enabled === true;
      return { main: { label: wlaczony ? "Wyłącz" : "Włącz", icon: wlaczony ? "zamknij" : "start", attrs: { "data-akcja": "kolejka-przelacz", opis: "Otwiera okno z opisem zmiany; wyłączenie niczego nie wykonuje." }, onclick: () => otworzOknoAkcji(kontekstPrzelacznika(nazwa, r.x.id, !wlaczony)) } };
    },
  }));
}

/* ---------- Widok ---------- */
function sekcjeKolejki(doZatwierdzenia, przebiegi, liczby, ctx) {
  const ready = doZatwierdzenia.length
    ? tabelaDoZatwierdzenia(doZatwierdzenia)
    : (liczby.gotowe === 0 ? pustyKomunikat("Nic nie czeka na zatwierdzenie: system nie wykrył problemów z gotową naprawą.", "ok") : h("p", { klucz: "kolejka|pusto-filtr", klasa: "repair-queue-pusto" }, "Żadna gotowa naprawa nie pasuje do filtra."));
  const runs = przebiegi.length
    ? tabelaPrzebiegow(przebiegi)
    : pustyKomunikat(liczby.przebiegi === 0 ? "Nie było jeszcze żadnej zatwierdzonej naprawy." : "Żadna naprawa w toku ani ostatnia nie pasuje do filtra.", "info");
  return [
    section({ key: "kolejka-do-zatwierdzenia", title: "Do zatwierdzenia", subtitle: "System przygotował te naprawy, ale żadnej nie wykona sam. Zatwierdź jedną albo zaznacz kilka i zatwierdź je w jednym oknie." }, ready,
      h("p", { klasa: "repair-queue-dopisek", klucz: "kolejka|dopisek" }, "Wysokie ryzyko zatwierdza się osobno. Niezatwierdzona naprawa wygasa po dobie, a po zniknięciu problemu znika z listy.")),
    section({ key: "kolejka-przebiegi", title: "W toku i ostatnie", subtitle: "Naprawy po zatwierdzeniu: wykonywane, sprawdzane, zweryfikowane, nieudane, cofnięte i wycofane. „Cofnij” jest przy naprawach, które da się cofnąć." }, runs,
      h("p", { klasa: "header-strony-akcje-pasma", klucz: "kolejka|historia" }, linkStrzalka("Historia wykonanych napraw", adresObszaru(ctx.nazwa, "naprawy")))),
  ];
}

function listaKolejki(wszystkie, liczby, ctx) {
  const rows = sortujPozycje(wszystkie).map((p) => ({ id: p.id, p }));
  const list = filterList({
    key: KEY_LIST, label: "Filtr napraw", items: rows, step: 200, emptyText: "Brak napraw.", text: (x) => tekstPozycji(x.p),
    dimensions: [
      { id: "stan", label: "Stan", value: (x) => x.p.state, options: opcjeWymiaru(wszystkie, (p) => p.state, (w) => ETYKIETY_STANOW_KOLEJKI[w] || w, (a, b) => STANY_KOLEJKI.indexOf(a) - STANY_KOLEJKI.indexOf(b)) },
      { id: "serwer", label: "Serwer", value: (x) => x.p.server, options: opcjeWymiaru(wszystkie, (p) => p.server, (w) => w) },
      { id: "ryzyko", label: "Ryzyko", value: (x) => ryzykoPozycji(x.p), options: opcjeWymiaru(wszystkie, ryzykoPozycji, (w) => "Ryzyko " + w, (a, b) => KOLEJNOSC_RYZYKA[a] - KOLEJNOSC_RYZYKA[b]) },
      { id: "rodzaj", label: "Rodzaj", value: (x) => x.p.kind, options: opcjeWymiaru(wszystkie, (p) => p.kind, etykietaRodzaju) },
    ],
    render: (widoczne) => sekcjeKolejki(widoczne.filter((x) => x.p.state === "ready"), widoczne.filter((x) => x.p.state !== "ready"), liczby, ctx),
  });
  return detailLayout(list, detailPanel({ key: KEY_LIST, items: rows, getId: (x) => x.id, render: (x) => panelPozycji(x.p) }));
}

export function trescKolejkiNapraw(ctx) {
  const serwery = kolejnoscSerwerow().map((nazwa) => { const st = stanSerweraPoNazwie(nazwa); return { nazwa, sekcja: st ? sekcjaKolejki(st) : null }; });
  const wszystkie = pozycjeSerwerow(serwery);
  const ileGotowych = wszystkie.filter((p) => p.state === "ready").length;
  const wToku = wszystkie.filter((p) => p.state === "approved" || p.state === "running").length;
  const nieudane = wszystkie.filter((p) => p.state === "failed").length;
  const liczby = { gotowe: ileGotowych, przebiegi: wszystkie.length - ileGotowych };
  const sekcjaCtx = serwery.find((s) => s.nazwa === ctx.nazwa);
  const wlasna = sekcjaCtx && sekcjaWlaczona(sekcjaCtx.sekcja) ? sekcjaCtx.sekcja : null;
  return {
    statystyki: [
      { etykieta: "Do zatwierdzenia", wartosc: String(ileGotowych), opis: "Naprawy przygotowane przez system, które czekają na Twoje zatwierdzenie. Żadna nie wykona się sama." },
      { etykieta: "W toku", wartosc: String(wToku), opis: "Naprawy zatwierdzone: trwa ich wykonanie albo kontrola skutku." },
      { etykieta: "Nieudane", wartosc: String(nieudane), opis: "Naprawy, które nie przyniosły skutku albo się nie udały." },
    ],
    bloki: [
      notatkaNapraw(ctx),
      ...(wszystkie.length ? [listaKolejki(wszystkie, liczby, ctx)] : sekcjeKolejki([], [], liczby, ctx)),
      wlasna ? sekcjaPrzygotowawcow(ctx.nazwa, wlasna, ctx) : null,
    ],
  };
}
