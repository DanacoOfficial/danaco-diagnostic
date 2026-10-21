import { app } from "../../wspolne/stale.js";
import { ilosc } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";
import { OPISY } from "../../wspolne/opisy.js";
import {
  adresDanacoConfig,
  adresDodawaniaSerwera,
  adresDostepow,
  adresKonfiguracji,
  adresKosztow,
  adresZlecen,
  adresObszaru,
  adresPlikow,
  adresPomocy,
  adresProfilu,
  adresPulpitu,
  adresSerwera,
  printerAddress,
  adresStron,
  adresWydan,
} from "../../wspolne/trasy.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { przygotujSzukanie } from "../szukaj/szukaj.js";
import { obszarPoId } from "../../wspolne/rejestr-obszarow.js";
import { kolejnoscSerwerow, znacznikSerwera } from "../../wspolne/serwery.js";
import { znacznikStron } from "../strony/strony.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { adresPoczty } from "../poczta/poczta.js";
import { adresOdwiedzin } from "../odwiedziny/odwiedziny-adresy.js";
import {
  OPISY_OBSZAROW_PANELU,
  panelOtwarty,
  przygotujPanelNawigacji,
  rysujPanel,
  serwerPanelu,
  terminalDlaPanelu,
} from "../panel-nawigacji/panel-nawigacji.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";
import { asystDostepny } from "../asystent/asystent.js";
import { ustawieniaAsystentaOtworz } from "../ustawienia-asystenta/ustawienia-asystenta.js";

/* ---------- Nawigacja główna, panel ze wszystkimi stronami, stopka ---------- */
const TEMATY_NAWIGACJI = [
  { id: "pulpit", tekst: "Pulpit", opis: "Stan wszystkich serwerów." },
  { id: "serwery", tekst: "Serwery" },
  { id: "pliki", tekst: "Pliki" },
  { id: "witryny", tekst: "Witryny i ruch", krotki: "Witryny" },
  { id: "poczta", tekst: "Poczta", opis: "Domeny, konta i skrzynki." },
  { id: "bezpieczenstwo", tekst: "Bezpieczeństwo" },
  { id: "narzedzia", tekst: "Narzędzia" },
];

/* Temat obszaru serwera w pasku; obszary spoza tej mapy należą do tematu „Serwery”. */
const TEMAT_OBSZARU = { kosz: "pliki", kopie: "pliki", witryny: "witryny", dostep: "bezpieczenstwo", konta: "bezpieczenstwo", zapora: "bezpieczenstwo", dzienniki: "bezpieczenstwo" };

const PODGRUPY_SERWERA = [
  { tytul: "Stan", obszary: ["procesor", "pamiec", "dyski", "siec", "trend"] },
  { tytul: "Usługi", obszary: ["uslugi", "zadania", "kontenery", "maszyny", "procesy", "sesje"] },
  // „Agenci i konta modelu” (P5.c) w Utrzymaniu: siódma pozycja w Usługach wydłużała panel ponad okno 900 px.
  { tytul: "Utrzymanie", obszary: ["aktualizacje", "kopie", "naprawy", "alarmy", "agenci"] },
];

function tematTrasy(t) {
  const w = String(t.widok);
  if (w === "pulpit") return "pulpit";
  if (w === "brak") return null;
  if (w.startsWith("poczta")) return "poczta";
  if (w === "printer") return "pulpit";
  if (w === "strony" || w === "cel-strony" || w.startsWith("odwiedziny")) return "witryny";
  if (w === "pomoc" || w === "profil" || w === "konfiguracja" || w === "wydania" || w === "koszty" || w === "konta-modelu" || w === "dostepy" || w === "zlecenia" || w.startsWith("danaco-config")) return "narzedzia";
  if (w === "pliki" || w === "edycja") return "pliki";
  return TEMAT_OBSZARU[t.obszar] || "serwery";
}

function znacznikSerwerow() {
  let alarmy = 0;
  let krytyczne = false;
  for (const n of kolejnoscSerwerow()) {
    const z = znacznikSerwera(n);
    if (!z) continue;
    alarmy += z.tekst === "!" ? 1 : Number(z.tekst);
    if (z.poziom === "krytyczne") krytyczne = true;
  }
  if (!alarmy) return null;
  return { tekst: String(alarmy), poziom: krytyczne ? "krytyczne" : "uwaga", etykieta: ilosc(alarmy, "alarm na serwerach", "alarmy na serwerach", "alarmów na serwerach") };
}

export function modelNawigacji() {
  const t = app.trasa || {};
  const biezacy = tematTrasy(t);
  const serwer = serwerPanelu();
  const naSerwerze = !!serwer && t.serwer === serwer;
  const poz = (tekst, opis, adres, biezaca, znacznik) => ({ tekst, opis, adres, biezaca: !!biezaca, znacznik: znacznik || null });
  const obszar = (idObszaru) => poz(obszarPoId(idObszaru).tytul, OPISY_OBSZAROW_PANELU[idObszaru], adresObszaru(serwer, idObszaru), naSerwerze && t.widok === "obszar" && t.obszar === idObszaru);
  const model = {};
  // Wydania i Koszty stoją w kolumnie Pulpitu: leży w rzędzie z szeroką kolumną Serwery, więc nie wydłuża panelu (kolumna Narzędzia wydłużałaby drugi rząd ponad okno 900 px).
  model.pulpit = {
    adres: adresPulpitu(), znacznik: null,
    pozycje: [
      poz("Wydania", "Wydanie, cofnięcie i push.", adresWydan(), t.widok === "wydania"),
      poz("Koszty", "Konta modelu i limity.", adresKosztow(), t.widok === "koszty" || t.widok === "konta-modelu"),
      poz("Zlecenia", "Agenci w tle i zespoły.", adresZlecen(), t.widok === "zlecenia"),
      poz("Drukarka", "Stan, kopie i drukowanie.", printerAddress(), t.widok === "printer"),
    ],
  };
  model.serwery = {
    adres: serwer ? adresSerwera(serwer) : adresPulpitu(), znacznik: znacznikSerwerow(),
    wybor: kolejnoscSerwerow().map((n) => ({ nazwa: n, znacznik: znacznikSerwera(n), wybrany: n === serwer })),
    przeglad: serwer ? poz("Przegląd serwera", "Stan i alarmy tego serwera.", adresSerwera(serwer), naSerwerze && t.widok === "serwer") : null,
    terminal: serwer ? terminalDlaPanelu(serwer, poz, naSerwerze && t.widok === "terminal") : null,
    dodaj: moznaZmieniacSerwery() ? poz("Dodaj serwer", "Podłącz kolejny serwer.", adresDodawaniaSerwera(), t.widok === "dodaj-serwer") : null,
    grupy: serwer ? PODGRUPY_SERWERA.map((g) => ({ tytul: g.tytul, pozycje: g.obszary.map(obszar) })) : [],
  };
  model.pliki = {
    adres: serwer ? adresPlikow(serwer) : adresPulpitu(), podpis: serwer ? "Serwer " + serwer : null,
    grupy: serwer ? [{ tytul: null, pozycje: [
      poz("Eksplorator", "Przeglądanie i edycja plików.", adresPlikow(serwer), naSerwerze && (t.widok === "pliki" || t.widok === "edycja")),
      obszar("kosz"), obszar("kopie")] }] : [],
  };
  model.witryny = {
    adres: adresStron(), znacznik: znacznikStron(),
    grupy: [{ tytul: null, pozycje: [
      poz("Strony", "Czy strony firmy działają.", adresStron(), t.widok === "strony" || t.widok === "cel-strony", znacznikStron()),
      poz("Odwiedziny", "Ilu gości i skąd przychodzą.", adresOdwiedzin("przeglad"), t.widok === "odwiedziny" && t.podwidok === "przeglad"),
      poz("Wizyty", "Pojedyncze wizyty i eksport.", adresOdwiedzin("wizyty"), (t.widok === "odwiedziny" && t.podwidok === "wizyty") || t.widok === "odwiedziny-wizyta"),
      poz("Google", "Wyniki wyszukiwania Google.", adresOdwiedzin("google"), t.widok === "odwiedziny" && t.podwidok === "google"),
      ...(serwer ? [Object.assign(obszar("witryny"), { tekst: "Witryny Caddy", opis: "Caddy i witryny serwera." })] : [])] }],
  };
  model.poczta = { adres: adresPoczty(), znacznik: null };
  model.bezpieczenstwo = {
    adres: serwer ? adresObszaru(serwer, "dostep") : adresPulpitu(), podpis: serwer ? "Serwer " + serwer : null,
    grupy: serwer ? [{ tytul: null, pozycje: ["dostep", "konta", "zapora", "dzienniki"].map(obszar) }] : [],
  };
  model.narzedzia = {
    adres: adresPomocy(),
    grupy: [{ tytul: null, pozycje: [
      poz("Pomoc", "Jak czytać tę stronę.", adresPomocy(), t.widok === "pomoc"),
      poz("Danaco Config", "Konfiguracja Code CLI, uruchomienia i wersje.", adresDanacoConfig(), String(t.widok).startsWith("danaco-config")),
      poz("Dostępy", "Terminal, asystent i konta automatów.", adresDostepow(), t.widok === "dostepy"),
      ...(serwer ? [poz("Repozytorium konfiguracji", "Pliki, historia i zmiany w danaco-config.", adresKonfiguracji(serwer), naSerwerze && t.widok === "konfiguracja")] : []),
      poz("Profil", "Hasło, e-mail i logowanie.", adresProfilu(), t.widok === "profil"),
      // Okno, nie strona: adres prowadzi do Pomocy tylko przy otwarciu w nowej karcie, a kliknięcie otwiera okno ustawień.
      ...(asystDostepny() ? [Object.assign(poz("Ustawienia asystenta", "Historia rozmów, głos i instrukcja.", adresPomocy() + "?ustawienia-asystenta", false), { akcja: () => ustawieniaAsystentaOtworz(null, id("przycisk-panelu")) })] : [])] }],
  };
  return TEMATY_NAWIGACJI.map((tm) => Object.assign({ grupy: [], znacznik: null, podpis: null }, tm, model[tm.id], { biezaca: biezacy === tm.id }));
}

export function wezelZnacznika(z) {
  return z ? h("span", { klasa: ["naglowek-znacznik-liczby", z.poziom && "naglowek-znacznik-liczby-" + z.poziom], etykieta: z.etykieta }, z.tekst) : null;
}

export function rysujNawigacje() {
  const model = modelNawigacji();
  uzgodnijZawartosc(id("nawigacja-glowna"), [h("ul", { klucz: "nawigacja" }, model.map((tm) => h("li", { klucz: "nav|" + tm.id },
    h("a", { klasa: "naglowek-nawigacja-link", href: tm.adres, "data-temat": tm.id, "aria-current": tm.biezaca ? "page" : null },
      tm.krotki ? [h("span", { klasa: "naglowek-temat-pelny" }, tm.tekst), h("span", { klasa: "naglowek-temat-krotki" }, tm.krotki)] : tm.tekst, wezelZnacznika(tm.znacznik)))))]);
  if (panelOtwarty()) rysujPanel(model);
}

export function przygotujPrzyciskiGorne() {
  const odswiez = id("przycisk-odswiez");
  odswiez.replaceChildren(ikona("odswiez"));
  odswiez.setAttribute("aria-label", "Odśwież");
  odswiez.setAttribute("data-opis", OPISY.przyciski.odswiez);
  odswiez.onclick = () => { powiadom("Pobieram najnowszy stan…", "info"); app.dziennik.pobrano = 0; cyklTeraz(); };
  przygotujPanelNawigacji();
  przygotujSzukanie();
}
