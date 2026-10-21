import { CZAS, app } from "../../wspolne/stale.js";
import { dataGodzina, ilosc, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { zadanieJson, cyklTeraz } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { adresObszaru } from "../../wspolne/trasy.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../wspolne/serwery.js";
import { stanSerweraPoNazwie, notatkaNapraw, ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";
import { blok } from "../blok/blok.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { plakietka } from "../plakietka/plakietka.js";
import { filtry, filtrListy, pustyPoFiltrze } from "../filtry/filtry.js";
import { pustyKomunikat } from "../komunikat/komunikat.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { kontekstPozycjiKolejki, sekcjaKolejki } from "../centrum-napraw/centrum-napraw-ladowanie.js";
import {
  ETYKIETY_STANOW_KOLEJKI, NAZWY_PRZYGOTOWAWCOW, OPISY_STANOW_KOLEJKI, POZIOMY_STANOW_KOLEJKI, SORTOWANIA_KOLEJKI, STANY_KOLEJKI,
  etykietaRodzaju, filtrujPozycje, najwyzszeRyzyko, opcjeFiltra, opisCofniecia, opisKontroliPlanu, pozycjeSerwerow, powodBlokadyZatwierdzeniaZbiorczego, powodBrakuCofniecia, powodWycofania,
  podsumowanieWeryfikacji, ryzykoPozycji, sekcjaWlaczona, sortujPozycje, wynikiKontroli,
} from "./repair-queue-model.js";

/* ---------- Kolejka przygotowanych napraw w Centrum napraw (pakiet na żądanie „obszary”), przedrostek klas „repair-queue-” ----------
   System przygotowuje naprawy, ale żadnej nie wykonuje sam: wykonanie idzie zwykłą drogą (przygotuj → token → wykonaj) po kliknięciu „Zatwierdź” albo
   „Zatwierdź zaznaczone” (jedno okno z poleceniem, kontrolami, cofnięciem i ryzykiem). Dane: sekcja `repair_queue` stanu każdego serwera. */
Object.assign(OPISY.kolumny, {
  kolejkaNapraw: {
    stan: "Stan naprawy: gotowa (czeka na zatwierdzenie), zatwierdzona, w toku (trwa kontrola skutku), zweryfikowana, nieudana, cofnięta albo wycofana.",
    problem: "Problem wykryty na serwerze. Pod opisem widać serwer i rodzaj; „Szczegóły” pokazują polecenie, kontrole skutku i cofnięcie.",
    naprawa: "Nazwa naprawy i dokładne polecenie, które zostanie wykonane po zatwierdzeniu.",
    weryfikacja: "Jak usługa sprawdzi (albo sprawdziła), że naprawa przyniosła skutek. Naprawa bez potwierdzonego skutku jest nieudana.",
    cofniecie: "Czy naprawę da się cofnąć i jak.",
    ryzyko: "Ocena ryzyka zapisana przy przygotowaniu naprawy.",
    przygotowano: "Kiedy system przygotował tę naprawę. Niezatwierdzona naprawa wygasa po dobie.",
    zmiana: "Kiedy stan naprawy zmienił się ostatnio.",
    przygotowawca: "Rodzaj problemu, dla którego system przygotowuje naprawy.",
    wlaczony: "Czy system przygotowuje naprawy tego rodzaju. Wyłączenie niczego nie wykonuje i nie usuwa przygotowanych napraw.",
  },
});

const KLUCZ_FILTRA = "kolejka-napraw";
const ID_DO_ZATWIERDZENIA = "tabela-kolejka-do-zatwierdzenia";
const ID_PRZEBIEGOW = "tabela-kolejka-przebiegi";
const LISTY_FILTRA = [ID_DO_ZATWIERDZENIA, ID_PRZEBIEGOW];
const WYBRANA = { id: null };
const PANEL = "repair-queue-panel";
const PRZELACZNIKI = { otwarty: false };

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

/* ---------- Szczegóły pozycji ---------- */
function wierszSzczegolu(etykieta, tresc, mono) {
  if (tresc === null || tresc === undefined || tresc === "" || (Array.isArray(tresc) && !tresc.length)) return null;
  return [h("dt", { klucz: "szczegol|" + etykieta + "|t" }, etykieta), h("dd", { klasa: mono ? "mono repair-queue-mono" : null, klucz: "szczegol|" + etykieta + "|d" }, tresc)];
}

function listaTekstow(teksty, klucz) {
  return teksty.length ? h("ul", { klasa: "repair-queue-lista" }, teksty.map((t, i) => h("li", { klucz: klucz + "|" + i }, t))) : null;
}

function panelSzczegolow(p) {
  const plan = p.plan;
  const wyniki = wynikiKontroli(p);
  const zatwierdzenie = p.approval && typeof p.approval === "object" ? p.approval : null;
  const wiersze = [
    wierszSzczegolu("Polecenie", plan.command, true),
    wierszSzczegolu("Warunki", listaTekstow((Array.isArray(plan.preconditions) ? plan.preconditions : []).map(String), "warunki")),
    wierszSzczegolu("Kontrola skutku", listaTekstow(opisKontroliPlanu(p), "kontrole")),
    wierszSzczegolu("Wynik kontroli", listaTekstow(wyniki.map((k) => (k.ok ? "Spełniona" : "Niespełniona") + ": " + k.nazwa + " (oczekiwane: " + k.oczekiwane + ", jest: " + k.zaobserwowane + ")"), "wyniki")),
    wierszSzczegolu("Cofnięcie", opisCofniecia(p)),
    wierszSzczegolu("Ryzyko", [ryzykoPlakietka(ryzykoPozycji(p)), plan.risk_reason ? h("span", { klasa: "repair-queue-powod" }, " " + plan.risk_reason) : null]),
    wierszSzczegolu("Przygotowano", p.prepared_at ? dataGodzina(p.prepared_at) : null),
    wierszSzczegolu("Wygasa", p.state === "ready" && p.expires_at ? dataGodzina(p.expires_at) : null),
    wierszSzczegolu("Zatwierdził", zatwierdzenie ? String(zatwierdzenie.by) + (zatwierdzenie.mode === "bulk" ? " (zbiorczo)" : " (pojedynczo)") + (zatwierdzenie.at ? ", " + dataGodzina(zatwierdzenie.at) : "") : null),
    wierszSzczegolu("Wynik wykonania", p.run && p.run.message ? String(p.run.message) : null),
    wierszSzczegolu("Powód porażki", p.run && p.run.failure ? String(p.run.failure) : null),
    wierszSzczegolu("Wynik cofnięcia", p.undo_run && p.undo_run.message ? String(p.undo_run.message) : null),
    wierszSzczegolu("Próba", p.attempt > 1 ? "Kolejna (" + p.attempt + "): poprzednia naprawa tego celu się nie powiodła." : null),
  ].filter(Boolean);
  return h("section", { klasa: "repair-queue-panel", id: PANEL, klucz: "kolejka|panel", tabindex: "-1", "aria-label": "Szczegóły naprawy: " + p.name + ", serwer " + p.server },
    h("div", { klasa: "repair-queue-panel-gora" },
      h("h3", { klasa: "k-tytul-karty" }, p.name + " · " + p.server), plakietkaStanuKolejki(p),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "kolejka|panel|zamknij", opis: "Zamyka panel szczegółów.", onclick: () => przelaczSzczegoly(p.id) }, "Zamknij")),
    h("dl", { klasa: "repair-queue-panel-fakty" }, wiersze));
}

/* Panel szczegółów jest jeden, pod tabelą „Do zatwierdzenia”: wąska komórka tabeli nie mieści poleceń i opisów; przycisk „Szczegóły” w wierszu go przełącza. */
function przelaczSzczegoly(identyfikator) {
  WYBRANA.id = WYBRANA.id === identyfikator ? null : identyfikator;
  odswiezWidok();
  setTimeout(() => {
    const panel = document.getElementById(PANEL);
    if (panel) { panel.scrollIntoView({ block: "nearest" }); panel.focus({ preventScroll: true }); }
  }, 50);
}

function przyciskSzczegolow(p) {
  const otwarte = WYBRANA.id === p.id;
  return przyciskAkcji({
    klucz: "kolejka|" + p.id + "|szczegoly", tekst: otwarte ? "Ukryj szczegóły" : "Szczegóły", maly: true, wSiatce: true, dostepna: true, etykietaDostepna: (otwarte ? "Ukryj szczegóły naprawy: " : "Szczegóły naprawy: ") + p.name + " (" + p.server + ")",
    opis: "Pokazuje pod listą polecenie, warunki, kontrole skutku, cofnięcie i ostatni przebieg tej naprawy.", dziala: () => przelaczSzczegoly(p.id),
  });
}

/* ---------- Komórki wspólne ---------- */
function komorkaProblemu(p) {
  return {
    tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, p.problem), h("span", { klasa: "repair-queue-serwer" }, p.server + " · " + etykietaRodzaju(p.kind)), przyciskSzczegolow(p)],
  };
}

function komorkaNaprawy(p) {
  return { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, p.name), drugaLinia(p.plan.command, true)] };
}

function plakietkaStanuKolejki(p) {
  return plakietka(POZIOMY_STANOW_KOLEJKI[p.state] || "neutralna", ETYKIETY_STANOW_KOLEJKI[p.state] || String(p.state), OPISY_STANOW_KOLEJKI[p.state] || null, "kolejka|" + p.id + "|stan");
}

function komorkaWeryfikacji(p) {
  const w = podsumowanieWeryfikacji(p);
  if (p.state === "withdrawn") return { tresc: h("span", { klasa: "repair-queue-powod" }, powodWycofania(p) || "Wycofana") };
  if (w.tekst) return { tresc: [h("span", { klasa: ["repair-queue-weryfikacja", w.poziom === "ok" && "tekst-ok", w.poziom === "krytyczne" && "tekst-krytyczne"] }, w.tekst), w.termin ? drugaLinia("Do " + dataGodzina(w.termin), false) : null] };
  const kontrole = opisKontroliPlanu(p);
  return { tresc: [h("span", null, kontrole.length ? ilosc(kontrole.length, "kontrola skutku", "kontrole skutku", "kontroli skutku") : "Bez kontroli"), kontrole[0] ? drugaLinia(kontrole[0], false) : null] };
}

function opisWieku(iso) {
  return iso ? (wiekOd(iso) || "przed chwilą") + " temu" : "—";
}

/* ---------- Tabela „Do zatwierdzenia” ---------- */
function przyciskiPozycji(p) {
  const blokada = kontekstSerwera(p.server).blokada;
  return h("span", { klasa: "repair-queue-przyciski", klucz: "kolejka|" + p.id + "|przyciski" },
    przyciskAkcji({
      klucz: "kolejka|" + p.id + "|zatwierdz", tekst: "Zatwierdź", maly: true, wSiatce: true, dostepna: !blokada, powodBlokady: blokada,
      etykietaDostepna: "Zatwierdź naprawę: " + p.name + " (" + p.server + ")", opis: blokada ? "Niedostępne: " + blokada : "Otwiera okno z poleceniem, kontrolami skutku, cofnięciem i ryzykiem; nic nie dzieje się bez potwierdzenia.",
      dziala: () => otworzOknoAkcji(kontekstPozycjiKolejki(p)),
    }),
    przyciskAkcji({
      klucz: "kolejka|" + p.id + "|odrzuc", tekst: "Odrzuć", maly: true, wSiatce: true, dostepna: !blokada, powodBlokady: blokada, etykietaDostepna: "Odrzuć naprawę: " + p.name + " (" + p.server + ")",
      opis: blokada ? "Niedostępne: " + blokada : "Usuwa tę naprawę z listy bez wykonania. Wróci dopiero, gdy problem zniknie i pojawi się od nowa.", dziala: () => odrzucPozycje(p),
    }));
}

function wierszDoZatwierdzenia(p) {
  return {
    klucz: p.id, dane: p,
    komorki: {
      problem: komorkaProblemu(p), naprawa: komorkaNaprawy(p), weryfikacja: komorkaWeryfikacji(p), cofniecie: { tresc: h("span", { klasa: "repair-queue-powod" }, opisCofniecia(p)) },
      ryzyko: { tresc: ryzykoPlakietka(ryzykoPozycji(p)) }, przygotowano: opisWieku(p.prepared_at), akcja: przyciskiPozycji(p),
    },
  };
}

function podgladZbiorczy(pozycje) {
  return h("ul", { klasa: "repair-queue-podglad" }, pozycje.map((e, i) => {
    const p = e.dane;
    return h("li", { klucz: "podglad|" + i, klasa: "repair-queue-podglad-pozycja" },
      h("p", null, h("strong", null, p.name), " — ", p.server, " ", ryzykoPlakietka(ryzykoPozycji(p))),
      h("p", { klasa: "repair-queue-powod" }, p.problem),
      h("p", { klasa: "mono repair-queue-mono" }, p.plan.command || ""),
      h("p", { klasa: "repair-queue-powod" }, h("strong", null, "Kontrola: "), opisKontroliPlanu(p).join("; ") || "brak"),
      h("p", { klasa: "repair-queue-powod" }, h("strong", null, "Cofnięcie: "), opisCofniecia(p)));
  }));
}

const AKCJE_ZBIORCZE = [{
  id: "zatwierdz", tekst: "Zatwierdź zaznaczone", niszczaca: false, rownolegle: 1, tytul: "Zatwierdzić zaznaczone naprawy?", przycisk: "Zatwierdź", pytanie: "Naprawy z kolejki",
  opis: "Otwiera jedno okno z poleceniem, kontrolami skutku, cofnięciem i ryzykiem każdej zaznaczonej naprawy; nic nie dzieje się bez potwierdzenia.",
  ryzyko: (poz) => najwyzszeRyzyko(poz.map((e) => e.dane)),
  coSieStanie: ["Naprawy wykonują się po kolei. Każda przechodzi tę samą ponowną kontrolę celu co zatwierdzenie pojedyncze.", "Po wykonaniu usługa sprawdza skutek każdej naprawy i zapisuje wynik w historii napraw."],
  cofniecie: "Zależnie od naprawy: opis przy każdej pozycji; „Cofnij” jest przy naprawie w sekcji „W toku i ostatnie”.",
  podglad: podgladZbiorczy, wykonaj: (el) => zatwierdzPozycje(el.dane),
}];

/* ---------- Tabela „W toku i ostatnie” ---------- */
function przyciskCofnieciaNaprawy(p) {
  const powod = powodBrakuCofniecia(p);
  if (p.state !== "verified" && p.state !== "failed") return null;
  const blokada = kontekstSerwera(p.server).blokada;
  const dostepna = !powod && !blokada;
  return przyciskAkcji({
    klucz: "kolejka|" + p.id + "|cofnij", tekst: "Cofnij", maly: true, wSiatce: true, dostepna, powodBlokady: powod || blokada, etykietaDostepna: "Cofnij naprawę: " + p.name + " (" + p.server + ")",
    opis: dostepna ? "Otwiera okno z opisem cofnięcia i jego ryzykiem; nic nie dzieje się bez potwierdzenia." : "Niedostępne: " + (powod || blokada), dziala: () => otworzOknoAkcji(kontekstCofnieciaNaprawy(p)),
  });
}

function wierszPrzebiegu(p) {
  return {
    klucz: p.id, dane: p,
    komorki: {
      stan: { tresc: plakietkaStanuKolejki(p) }, problem: komorkaProblemu(p), naprawa: komorkaNaprawy(p), weryfikacja: komorkaWeryfikacji(p),
      zmiana: opisWieku(p.updated_at), akcja: { tresc: przyciskCofnieciaNaprawy(p) },
    },
  };
}

/* ---------- Przygotowawcy ---------- */
function tabelaPrzygotowawcow(nazwa, sekcja, ctx) {
  const wiersze = (Array.isArray(sekcja.preparers) ? sekcja.preparers : []).map((x) => {
    const wlaczony = x.enabled === true;
    return {
      klucz: x.id,
      komorki: {
        przygotowawca: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, NAZWY_PRZYGOTOWAWCOW[x.id] || x.id), x.overridden ? drugaLinia("Zmienione ręcznie (domyślnie: " + (x.default_enabled ? "włączone" : "wyłączone") + ")", false) : null] },
        wlaczony: { tresc: plakietka(wlaczony ? "ok" : "neutralna", wlaczony ? "Włączony" : "Wyłączony", null, "kolejka|przygotowawca|" + x.id) },
        akcja: przyciskAkcji({
          klucz: "kolejka|przygotowawca|" + x.id + "|przelacz", tekst: wlaczony ? "Wyłącz" : "Włącz", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
          etykietaDostepna: (wlaczony ? "Wyłącz" : "Włącz") + " przygotowywanie: " + (NAZWY_PRZYGOTOWAWCOW[x.id] || x.id), opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Otwiera okno z opisem zmiany; wyłączenie niczego nie wykonuje.",
          dziala: () => otworzOknoAkcji(kontekstPrzelacznika(nazwa, x.id, !wlaczony)),
        }),
      },
    };
  });
  return h("details", {
    klasa: "repair-queue-szczegoly", klucz: "kolejka|przygotowawcy", open: PRZELACZNIKI.otwarty ? true : null,
    ontoggle: (e) => { PRZELACZNIKI.otwarty = e.currentTarget.open; },
  }, h("summary", { klasa: "repair-queue-przelacznik", opis: "Pokazuje, dla jakich problemów system przygotowuje naprawy na tym serwerze, i pozwala to włączać i wyłączać." }, "Co jest przygotowywane (" + wiersze.length + ")"),
  tabela({
    id: "tabela-kolejka-przygotowawcy", rejestr: "kolejkaNapraw", etykieta: "Rodzaje przygotowywanych napraw na serwerze " + nazwa, zaznaczanie: false,
    kolumny: [{ id: "przygotowawca", naglowek: "Rodzaj naprawy", glowna: true }, { id: "wlaczony", naglowek: "Stan" }, { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze, pusty: "Serwer nie zgłosił listy przygotowawców.",
  }));
}

/* ---------- Widok ---------- */
function filtryKolejki(wszystkie) {
  const f = filtrListy(KLUCZ_FILTRA);
  return filtry({
    klucz: KLUCZ_FILTRA, listy: LISTY_FILTRA, etykieta: "Filtr napraw", szukaj: "Szukaj naprawy", grupy: [],
    wymiary: [
      { pole: "stan", etykieta: "Stan", opcje: opcjeFiltra(wszystkie, (p) => p.state, (w) => ETYKIETY_STANOW_KOLEJKI[w] || w, (a, b) => STANY_KOLEJKI.indexOf(a) - STANY_KOLEJKI.indexOf(b)) },
      { pole: "serwer", etykieta: "Serwer", opcje: opcjeFiltra(wszystkie, (p) => p.server, (w) => w) },
      { pole: "ryzyko", krotka: "Ryzyko", etykieta: "Ryzyko", opcje: opcjeFiltra(wszystkie, ryzykoPozycji, (w) => "Ryzyko " + w, (a, b) => (a === b ? 0 : (a === "niskie" || b === "wysokie" ? -1 : 1))) },
      { pole: "rodzaj", etykieta: "Rodzaj", opcje: opcjeFiltra(wszystkie, (p) => p.kind, etykietaRodzaju) },
      { pole: "sortuj", krotka: "Sortuj", etykieta: "Sortowanie", opcje: SORTOWANIA_KOLEJKI.map(([wartosc, tekst]) => ({ wartosc, tekst })) },
    ],
  });
}

export function trescKolejkiNapraw(ctx) {
  const serwery = kolejnoscSerwerow().map((nazwa) => { const st = stanSerweraPoNazwie(nazwa); return { nazwa, sekcja: st ? sekcjaKolejki(st) : null }; });
  const wszystkie = pozycjeSerwerow(serwery);
  const f = filtrListy(KLUCZ_FILTRA);
  const widoczne = sortujPozycje(filtrujPozycje(wszystkie, f), f.sortuj);
  const doZatwierdzenia = widoczne.filter((p) => p.state === "ready");
  const przebiegi = widoczne.filter((p) => p.state !== "ready");
  const ileGotowych = wszystkie.filter((p) => p.state === "ready").length;
  const wToku = wszystkie.filter((p) => p.state === "approved" || p.state === "running").length;
  const nieudane = wszystkie.filter((p) => p.state === "failed").length;
  const bezFiltra = !wszystkie.length || (f.tekst === "" && ["stan", "serwer", "ryzyko", "rodzaj"].every((k) => !f[k] || f[k] === "wszystkie"));
  const pusteFiltry = (tekst) => pustyPoFiltrze(KLUCZ_FILTRA, LISTY_FILTRA, tekst);
  const wybrana = wszystkie.find((p) => p.id === WYBRANA.id) || null;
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
      blok({ klucz: "kolejka-do-zatwierdzenia", tytul: "Do zatwierdzenia", klasaTytulu: "k-tytul-karty",
        podtytul: "System przygotował te naprawy, ale żadnej nie wykona sam. Zatwierdź jedną albo zaznacz kilka i zatwierdź je w jednym oknie." },
      wszystkie.length ? filtryKolejki(wszystkie) : null,
      doZatwierdzenia.length ? tabela({
        id: ID_DO_ZATWIERDZENIA, rejestr: "kolejkaNapraw", etykieta: "Naprawy do zatwierdzenia", zaznaczanie: { akcje: AKCJE_ZBIORCZE, dostepny: powodBlokadyZatwierdzeniaZbiorczego, etykieta: (p) => p.name + " — " + p.server, nazwa: "naprawy z kolejki" },
        kolumny: [{ id: "problem", naglowek: "Problem", glowna: true }, { id: "naprawa", naglowek: "Naprawa", priorytet: 2 }, { id: "weryfikacja", naglowek: "Weryfikacja", priorytet: 3 },
          { id: "cofniecie", naglowek: "Cofnięcie", priorytet: 4 }, { id: "ryzyko", naglowek: "Ryzyko", priorytet: 2 }, { id: "przygotowano", naglowek: "Przygotowano", priorytet: 3 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
        wiersze: doZatwierdzenia.map(wierszDoZatwierdzenia),
      }) : (bezFiltra ? pustyKomunikat("Nic nie czeka na zatwierdzenie: system nie wykrył problemów z gotową naprawą.", "ok") : h("p", { klucz: "kolejka|pusto-filtr", klasa: "tabela-pusty-tresc" }, pusteFiltry("Żadna gotowa naprawa nie pasuje do filtra."))),
      h("p", { klasa: "repair-queue-dopisek", klucz: "kolejka|dopisek" }, "Wysokie ryzyko zatwierdza się osobno. Niezatwierdzona naprawa wygasa po dobie, a po zniknięciu problemu znika z listy."),
      wybrana ? panelSzczegolow(wybrana) : null),
      blok({ klucz: "kolejka-przebiegi", tytul: "W toku i ostatnie", klasaTytulu: "k-tytul-karty",
        podtytul: "Naprawy po zatwierdzeniu: wykonywane, sprawdzane, zweryfikowane, nieudane, cofnięte i wycofane. „Cofnij” jest przy naprawach, które da się cofnąć." },
      przebiegi.length ? tabela({
        id: ID_PRZEBIEGOW, rejestr: "kolejkaNapraw", etykieta: "Naprawy w toku i ostatnie", zaznaczanie: false,
        kolumny: [{ id: "stan", naglowek: "Stan" }, { id: "problem", naglowek: "Problem", glowna: true }, { id: "naprawa", naglowek: "Naprawa", priorytet: 2 },
          { id: "weryfikacja", naglowek: "Weryfikacja", priorytet: 2 }, { id: "zmiana", naglowek: "Zmiana", priorytet: 3 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
        wiersze: przebiegi.map(wierszPrzebiegu),
      }) : pustyKomunikat(bezFiltra ? "Nie było jeszcze żadnej zatwierdzonej naprawy." : "Żadna naprawa w toku ani ostatnia nie pasuje do filtra.", "info"),
      h("p", { klasa: "naglowek-strony-akcje-pasma", klucz: "kolejka|historia" }, linkStrzalka("Historia wykonanych napraw", adresObszaru(ctx.nazwa, "naprawy")))),
      wlasna ? blok({ klucz: "kolejka-przygotowawcy", tytul: "Przygotowywanie napraw", klasaTytulu: "k-tytul-karty", podtytul: "Rodzaje problemów, dla których serwer " + ctx.nazwa + " przygotowuje naprawy." },
        tabelaPrzygotowawcow(ctx.nazwa, wlasna, ctx)) : null,
    ],
  };
}
