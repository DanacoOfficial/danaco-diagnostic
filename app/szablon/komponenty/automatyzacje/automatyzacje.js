import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, tablica } from "../../wspolne/formatowanie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru } from "../../wspolne/trasy.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { kolejnoscSerwerow, kontekstSerwera, wylaczony } from "../../wspolne/serwery.js";
import { pobierz } from "../../wspolne/formatowanie.js";
import { ladowanie } from "../../wspolne/elementy-config.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { blok } from "../blok/blok.js";
import { tabela } from "../tabela/tabela.js";
import { plakietka } from "../plakietka/plakietka.js";
import { komunikat } from "../komunikat/komunikat.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { kontekstUruchomZadanie, kontekstZmianyZadania, nazwaZadania, zadaniaZStanu } from "../zadania/zadania.js";
import { kluczSynchronizacji } from "./automatyzacje-ladowanie.js";

/* ---------- Automatyzacje i synchronizacje (pakiet na żądanie „obszary”): synchronizacja danaco-config serwer ↔ GitHub ↔ drugi serwer ze złożeniem miejsc
   Code CLI (odczyt „config-synchronizacja”, akcja „synchronizuj-konfiguracje”) oraz automatyczne naprawy i synchronizacje z harmonogramem
   (zadania Danaco odczytane ze stanu serwera: włącz, wyłącz, uruchom teraz — istniejące akcje zadań). Klasy z przedrostkiem „automatyzacje-”. ---------- */
const RODZAJE_AUTOMATYZACJI = [
  ["naprawa", "Naprawa", /orphans|cleanup|czysc|permissions|retention|directory-check|repair|napraw/],
  ["synchronizacja", "Synchronizacja", /sync|synchroniz|auto-update|model-accounts|secrets-index|certs|cron|update|aktualiz/],
  ["kopia", "Kopia", /backup|kopia/],
  ["kontrola", "Kontrola", /monitor|check|kontrol|report|raport|counter/],
];
const ODSWIEZANIE_SYNCHRONIZACJI_MS = 60000;

OPISY.kolumny.synchronizacja = {
  serwer: "Serwer i zatwierdzenie konfiguracji, na którym stoi jego klon danaco-config.",
  github: "Ile zatwierdzeń ten klon ma ponad GitHub (do wysłania) i ile mu brakuje (do pobrania).",
  miejsca: "Miejsca Code CLI, których pliki zmieniły się po ostatnim złożeniu (do złożenia).",
  stan: "Zgodny: nic do zrobienia. Do synchronizacji: plan kroków w oknie skutków. Wymaga decyzji: ręczne zmiany albo rozjechana historia.",
  akcja: "Synchronizuj: wysłanie, pobranie i złożenie miejsc po kolei, z oknem skutków i dziennikiem.",
};
OPISY.kolumny.automatyzacje = {
  zadanie: "Zadanie Danaco uruchamiane przez harmonogram serwera.", rodzaj: "Naprawa, synchronizacja, kopia albo kontrola.",
  harmonogram: "Kiedy zadanie uruchamia się samo.", wynik: "Wynik ostatniego przebiegu.", wlaczone: "Czy harmonogram jest włączony.",
  akcja: "Włącz albo wyłącz harmonogram (z cofnięciem tym samym przyciskiem) i uruchom zadanie teraz.",
};

function rodzajAutomatyzacji(z) {
  const nazwa = nazwaZadania(z);
  return RODZAJE_AUTOMATYZACJI.find(([, , wzor]) => wzor.test(nazwa)) || null;
}

function pobierzSynchronizacje(serwer, zZdalnym) {
  pobierzOdczytZarzadzania(serwer, "config-synchronizacja", zZdalnym ? { pobierz: true } : {}, kluczSynchronizacji(serwer));
}

function kontekstSynchronizacji(serwer, d) {
  return {
    serwer, akcja: "synchronizuj-konfiguracje", cel: {}, kicker: "Automatyzacje", tytul: "Zsynchronizować konfigurację na serwerze " + serwer + "?", przycisk: "Synchronizuj",
    fakty: [["Serwer", serwer], ["Zatwierdzenie", d && d.head ? d.head.commit + " " + d.head.temat : null]],
    coSieStanie: tablica(d && d.plan).length ? tablica(d.plan) : ["Usługa pobierze stan GitHuba i wykona tylko potrzebne kroki."],
    ryzyko: { poziom: "srednie", powod: "Zmienia konfigurację Code CLI używaną przez nowe sesje." },
    cofniecie: "Częściowo: zmiany cofa się w Danaco Config › Historia zmian; zatwierdzenie sprzed pobrania jest w wyniku.", ostrzezenia: [],
    poSukcesie: () => pobierzSynchronizacje(serwer, false),
  };
}

function wierszSynchronizacji(serwer, ctx) {
  const w = wpisZarzadzania(kluczSynchronizacji(serwer));
  if (!w.pobrano && !w.trwa && app.sesja && app.tryb === "na-zywo") pobierzSynchronizacje(serwer, false);
  else if (w.pobrano && !w.trwa && Date.now() - w.pobrano > ODSWIEZANIE_SYNCHRONIZACJI_MS) pobierzSynchronizacje(serwer, false);
  const d = w.dane;
  const pub = (d && d.publikacja) || {};
  const przeszkody = tablica(d && d.przeszkody);
  const doZrobienia = !!d && tablica(d.plan).length > 0;
  const [poziom, tekst] = !d ? ["neutralna", w.blad ? "Błąd odczytu" : "Sprawdzam…"] : (doZrobienia ? ["info", "Do synchronizacji"] : (przeszkody.length ? ["uwaga", "Wymaga decyzji"] : ["ok", "Zgodny"]));
  const blokada = kontekstSerwera(serwer).blokada;
  return { klucz: serwer, komorki: {
    serwer: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, serwer), d && d.head ? h("code", { klasa: "automatyzacje-commit" }, d.head.commit + " · " + d.head.temat) : null] },
    github: d ? (pub.przed === null || pub.za === null ? "brak porównania" : "+" + pub.przed + " / −" + pub.za) : null,
    miejsca: d ? { tresc: String(tablica(d.do_zlozenia).length) + " z " + d.miejsca_zlozone, opis: tablica(d.do_zlozenia).map((m) => m.miejsce + ": " + m.powod).join("; ") || "Wszystkie miejsca złożone z aktualnych plików." } : null,
    stan: { tresc: [plakietka(poziom, tekst, przeszkody.join(" ") || (w.blad || null)), przeszkody.map((p, i) => h("span", { klasa: "automatyzacje-przeszkoda", klucz: "przeszkoda|" + i }, p))] },
    akcja: przyciskAkcji({
      klucz: "automatyzacje|synchronizuj|" + serwer, tekst: "Synchronizuj", maly: true, wSiatce: true, dostepna: doZrobienia && !blokada,
      powodBlokady: blokada || (!d ? "Stan jeszcze się wczytuje." : (przeszkody[0] || "Konfiguracja jest zgodna — nie ma czego synchronizować.")),
      etykietaDostepna: "Synchronizuj konfigurację na serwerze " + serwer, opis: "Wysłanie, pobranie i złożenie miejsc po kolei; najpierw okno skutków z planem.",
      dziala: () => otworzOknoAkcji(kontekstSynchronizacji(serwer, d)),
    }),
  } };
}

function blokSynchronizacji(ctx) {
  const serwery = kolejnoscSerwerow().filter((n) => !wylaczony(pobierz(app.stan, "serwery", n)));
  const trwa = serwery.some((n) => wpisZarzadzania(kluczSynchronizacji(n)).trwa);
  const bledy = serwery.map((n) => [n, wpisZarzadzania(kluczSynchronizacji(n)).blad]).filter(([, b]) => b);
  return blok({ klucz: "automatyzacje-synchronizacja", tytul: "Synchronizacja konfiguracji (danaco-config)", klasaTytulu: "k-tytul-karty",
    podtytul: "Klon na każdym serwerze względem GitHuba: zatwierdzenia do wysłania (+) i do pobrania (−), miejsca Code CLI do złożenia. „Synchronizuj” robi tylko potrzebne kroki, bez scalania.",
    akcja: przyciskAkcji({
      klucz: "automatyzacje|pobierz-zdalny", tekst: trwa ? "Sprawdzam…" : "Sprawdź GitHub", ikona: "odswiez", maly: false, wariant: "przycisk-obrys", dostepna: !trwa, powodBlokady: "Sprawdzanie trwa.",
      opis: "Odświeża kopię gałęzi z GitHuba na każdym serwerze (git fetch: tylko odnośniki, pliki się nie zmieniają) i liczy różnice od nowa.",
      dziala: () => { for (const n of serwery) pobierzSynchronizacje(n, true); },
    }) },
  bledy.length ? komunikat("uwaga", "Nie udało się odczytać: " + bledy.map(([n, b]) => n + ": " + b).join("; ")) : null,
  tabela({
    id: "tabela-synchronizacji", rejestr: "synchronizacja", etykieta: "Synchronizacja konfiguracji serwerów",
    kolumny: [{ id: "serwer", naglowek: "Serwer", glowna: true }, { id: "github", naglowek: "GitHub +/−" }, { id: "miejsca", naglowek: "Do złożenia", priorytet: 2 },
      { id: "stan", naglowek: "Stan" }, { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze: serwery.map((n) => wierszSynchronizacji(n, ctx)),
  }),
  h("p", { klasa: "automatyzacje-dalej", klucz: "automatyzacje|historia" }, linkStrzalka("Historia zmian konfiguracji i cofanie", "#/danaco-config/zmiany")));
}

function przyciskiAutomatyzacji(z, ctx) {
  const wylacz = z.wlaczone === true;
  return h("span", { klasa: "przycisk-grupa tabela-grupa-akcji", klucz: "automatyzacje|akcje|" + z.zadanie },
    przyciskAkcji({
      klucz: "automatyzacje|przelacz|" + z.zadanie, tekst: wylacz ? "Wyłącz" : "Włącz", maly: true, wSiatce: true, dostepna: !ctx.blokada && z.zmiana_mozliwa === true,
      powodBlokady: ctx.blokada || "Tego harmonogramu nie da się przełączyć z panelu.", etykietaDostepna: (wylacz ? "Wyłącz " : "Włącz ") + nazwaZadania(z),
      opis: wylacz ? "Wyłącza harmonogram: zadanie przestanie uruchamiać się samo. Cofnięcie: „Włącz”." : "Włącza harmonogram zadania. Cofnięcie: „Wyłącz”.",
      dziala: () => otworzOknoAkcji(kontekstZmianyZadania(z, ctx.nazwa, wylacz ? "wylacz-zadanie" : "wlacz-zadanie")),
    }),
    przyciskAkcji({
      klucz: "automatyzacje|uruchom|" + z.zadanie, tekst: "Uruchom teraz", maly: true, wSiatce: true, dostepna: !ctx.blokada && z.uruchom_mozliwe === true && !z.dziala_teraz,
      powodBlokady: ctx.blokada || (z.dziala_teraz ? "Zadanie właśnie trwa." : "Tego zadania nie da się uruchomić z panelu."), etykietaDostepna: "Uruchom teraz " + nazwaZadania(z),
      opis: "Uruchamia zadanie poza harmonogramem; najpierw okno skutków.", dziala: () => otworzOknoAkcji(kontekstUruchomZadanie(z, ctx.nazwa)),
    }));
}

function blokHarmonogramu(ctx) {
  const lista = zadaniaZStanu(ctx.st).filter((z) => z.grupa === "danaco").map((z) => [z, rodzajAutomatyzacji(z)]).filter(([, r]) => r)
    .sort((a, b) => a[1][1].localeCompare(b[1][1]) || nazwaZadania(a[0]).localeCompare(nazwaZadania(b[0])));
  return blok({ klucz: "automatyzacje-harmonogram", tytul: "Automatyczne naprawy i synchronizacje", klasaTytulu: "k-tytul-karty",
    podtytul: "Zadania Danaco z harmonogramem na serwerze " + ctx.nazwa + ": włączanie i wyłączanie harmonogramu oraz uruchomienie poza kolejką, zawsze przez okno skutków." },
  lista.length ? tabela({
    id: "tabela-automatyzacji", rejestr: "automatyzacje", etykieta: "Automatyczne naprawy i synchronizacje serwera " + ctx.nazwa,
    kolumny: [{ id: "zadanie", naglowek: "Zadanie", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "harmonogram", naglowek: "Harmonogram", priorytet: 3 },
      { id: "wynik", naglowek: "Ostatnio" }, { id: "wlaczone", naglowek: "Harmonogram", priorytet: 2 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze: lista.map(([z, r]) => ({ klucz: z.zadanie, komorki: {
      zadanie: { tresc: [h("a", { href: adresObszaru(ctx.nazwa, "zadania") + "/" + encodeURIComponent(z.zadanie), klasa: "tabela-nazwa-wiersza" }, nazwaZadania(z)), z.opis ? h("span", { klasa: "automatyzacje-opis" }, z.opis) : null] },
      rodzaj: r[1], harmonogram: z.harmonogram || "—",
      wynik: { tresc: [plakietka(z.wynik === "blad" ? "krytyczne" : (z.wynik === "sukces" ? "ok" : "neutralna"), z.wynik === "blad" ? "Błąd" : (z.wynik === "sukces" ? "Udane" : (z.dziala_teraz ? "Trwa" : "Brak danych"))), z.ostatnie ? h("span", { klasa: "automatyzacje-opis" }, dataGodzina(z.ostatnie)) : null] },
      wlaczone: plakietka(z.wlaczone ? "ok" : "neutralna", z.wlaczone ? "Włączony" : "Wyłączony"),
      akcja: przyciskiAutomatyzacji(z, ctx),
    } })),
  }) : komunikat("info", "Ten serwer nie przekazał zadań Danaco z harmonogramem."));
}

export function trescAutomatyzacje(ctx) {
  const auto = zadaniaZStanu(ctx.st).filter((z) => z.grupa === "danaco" && rodzajAutomatyzacji(z));
  const d = wpisZarzadzania(kluczSynchronizacji(ctx.nazwa)).dane;
  return {
    statystyki: [
      { etykieta: "Automatyzacje", wartosc: String(auto.length), opis: "Zadania Danaco z harmonogramem: naprawy, synchronizacje, kopie i kontrole." },
      { etykieta: "Wyłączone", wartosc: String(auto.filter((z) => !z.wlaczone).length) },
      { etykieta: "Z błędem", wartosc: String(auto.filter((z) => z.wynik === "blad").length) },
      { etykieta: "Konfiguracja", wartosc: !d ? "—" : (tablica(d.plan).length ? "do synchronizacji" : (tablica(d.przeszkody).length ? "decyzja" : "zgodna")), slowna: true },
    ],
    tresc: [notatkaNapraw(ctx), blokSynchronizacji(ctx), blokHarmonogramu(ctx), !app.sesja ? ladowanie("Zaloguj się, żeby zobaczyć synchronizację.", "automatyzacje|sesja") : null],
  };
}
