import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, liczba, liczbaLub, procent, tablica, tekstLub, wiek } from "../../wspolne/formatowanie.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresPlikow } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { gorszy, progi, stopien } from "../../wspolne/oceny.js";
import { plakietka, plakietkaOceny } from "../plakietka/plakietka.js";
import { miernik, poziomMiernika } from "../miernik/miernik.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pasujeDoTekstu, pustyPoFiltrze } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../wspolne/dla-obszarow.js";
import { sciezkaRodzica } from "../sesje-claude/sesje-claude.js";
import {
  LIMIT_ZARZADZANIA_MS,
  formularzZarzadzania,
  poleTekstowe,
  wpisZarzadzania,
  wstepZarzadzania,
} from "../../wspolne/zarzadzanie.js";
import { ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";
import { zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";

/* ---------- Dyski ---------- */
/* Sekcja `dyski` to lista dysków albo — gdy zbieracz zawiódł — obiekt `{dostepne: false, powod, lista: []}` (A08-10). */
function listaDyskow(st) {
  const sekcja = st.dyski;
  return Array.isArray(sekcja) ? sekcja : (sekcja && typeof sekcja === "object" ? tablica(sekcja.lista) : []);
}

export function dyskiPosortowane(st) {
  return listaDyskow(st).filter((d) => d && typeof d === "object").slice().sort((a, b) => liczbaLub(b.uzycie_proc, -1) - liczbaLub(a.uzycie_proc, -1));
}

export function ocenaObszaruDyski(ctx) {
  const lista = dyskiPosortowane(ctx.st);
  const brak = niedostepna(ctx.st.dyski);
  if (brak) return { poziom: "uwaga", fakt: tekstLub(ctx.st.dyski.powod, "Brak danych o dyskach").replace(/\.$/, "") };
  if (!lista.length) return { poziom: "uwaga", fakt: "Brak danych o dyskach" };
  const pr = progi();
  const d = lista[0];
  const sprzet = poziomZdrowiaDyskow(ctx.st);
  const poziom = gorszy(lista.reduce((a, x) => gorszy(gorszy(a, stopien(x.uzycie_proc, pr.dysk_proc)), stopien(x.inody_proc, pr.inody_proc)), null), sprzet === "ok" ? null : sprzet) || "ok";
  return { poziom, fakt: sprzet === "krytyczne" ? "Macierz RAID albo dysk w złym stanie" : "Najpełniejszy: " + tekstLub(d.punkt, "—") + ", " + (procent(d.uzycie_proc, 0) || "—"), znacznik: poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] } };
}

export function trescDyski(ctx) {
  const pr = progi();
  const brak = niedostepna(ctx.st.dyski);
  if (brak) return { statystyki: [statystykaMacierzy(ctx.st)].filter(Boolean), tresc: [brak, ...blokiDyskowZarzadzania(ctx)] };
  const lista = dyskiPosortowane(ctx.st);
  const pierwszy = lista[0];
  const inody = lista.reduce((a, d) => (Number.isFinite(d.inody_proc) && (a === null || d.inody_proc > a.inody_proc) ? d : a), null);
  const wiersze = lista.map((d) => {
    const poziom = stopien(d.uzycie_proc, pr.dysk_proc) || "ok";
    const poziomInody = stopien(d.inody_proc, pr.inody_proc) || "ok";
    return {
      klucz: String(d.punkt), klasa: poziom === "krytyczne" ? "tabela-blad" : (poziom === "uwaga" ? "tabela-problem" : null),
      komorki: {
        punkt: { tresc: elementSciezki(ctx.nazwa, d.punkt, { zwarty: true, etykieta: "punkt montowania", klucz: "dyski" }) },
        zajete: { klasa: "tabela-komorka-miernik", tresc: [
          h("span", null, h("strong", null, procent(d.uzycie_proc) || "—"), poziom === "ok" ? null : [" ", plakietkaOceny(poziom)]),
          miernik({ wartosc: liczbaLub(d.uzycie_proc, 0), poziom: poziomMiernika(poziom), progi: pr.dysk_proc, gruby: true, etykieta: "Dysk " + d.punkt + " zajęty w " + (procent(d.uzycie_proc, 0) || "nieznanym stopniu") })] },
        wolne: [bajty(d.wolne_b) || "—", h("span", { klasa: "tabela-pod-wartoscia" }, "z " + (bajty(d.razem_b) || "—"))],
        pliki: { tresc: [procent(d.inody_proc) || "—", poziomInody === "ok" ? null : [" ", plakietkaOceny(poziomInody)]] },
        urzadzenie: { tresc: h("span", { klasa: "mono tabela-mono" }, tekstLub(d.urzadzenie, "—")) },
        system: d.system_plikow,
      },
    };
  });
  const dyskKosza = ctx.st.kosz && typeof ctx.st.kosz.dysk === "string" ? lista.find((d) => d.punkt === ctx.st.kosz.dysk) : null;
  const kosz = dyskKosza && ctx.st.kosz.dostepne !== false && Number.isFinite(ctx.st.kosz.rozmiar_b)
    ? linkStrzalka(["Kosz zajmuje ", h("span", { klasa: "link-strzalka-bez-wersalikow" }, bajty(ctx.st.kosz.rozmiar_b)), " na dysku ", h("span", { klasa: "link-strzalka-bez-wersalikow" }, dyskKosza.punkt)], adresObszaru(ctx.nazwa, "kosz"), "link-kosz") : null;
  return {
    statystyki: [
      { etykieta: "Najpełniejszy dysk", wartosc: pierwszy ? liczba(pierwszy.uzycie_proc, 0) : null, jednostka: pierwszy ? "%" : null, kontekst: pierwszy ? tekstLub(pierwszy.punkt, "") : null, plakietka: pierwszy && (stopien(pierwszy.uzycie_proc, pr.dysk_proc) || "ok") !== "ok" ? plakietkaOceny(stopien(pierwszy.uzycie_proc, pr.dysk_proc)) : null, opis: OPISY.kolumny.dyski.zajete },
      { etykieta: "Wolne na nim", wartosc: pierwszy ? bajty(pierwszy.wolne_b) : null, slowna: true, kontekst: pierwszy ? "z " + (bajty(pierwszy.razem_b) || "—") : null, opis: OPISY.kolumny.dyski.wolne },
      { etykieta: "Dysków", wartosc: String(lista.length) },
      { etykieta: "Limit plików najwyżej", wartosc: inody ? liczba(inody.inody_proc, 0) : null, jednostka: inody ? "%" : null, kontekst: inody ? tekstLub(inody.punkt, "") : null, opis: OPISY.kolumny.dyski.pliki },
      statystykaMacierzy(ctx.st),
    ].filter(Boolean),
    tresc: [blok({ klucz: "dyski" },
      tabela({
        id: "tabela-dyski", rejestr: "dyski", etykieta: "Dyski serwera",
        kolumny: [
          { id: "punkt", naglowek: "Dysk", glowna: true }, { id: "zajete", naglowek: "Zajęte", klasa: "tabela-komorka-miernik" }, { id: "wolne", naglowek: "Wolne", liczba: true, priorytet: 2 },
          { id: "pliki", naglowek: "Limit plików", liczba: true, priorytet: 2 }, { id: "urzadzenie", naglowek: "Urządzenie", priorytet: 3 }, { id: "system", naglowek: "System plików", priorytet: 4 },
        ],
        wiersze, pusty: "Brak danych o dyskach.",
      }), kosz), ...blokiDyskowZarzadzania(ctx)],
  };
}

/* ---------- Dyski: montowania i największe katalogi ---------- */
ODCZYTY_OBSZAROW.dyski = "montowania";

const ODSTEP_SPRAWDZANIA_POMIARU_MS = 2500;

const MAKS_SPRAWDZEN_POMIARU = 60;

const FORMULARZ_POMIARU = { sciezka: "/" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  montowania: {
    punkt: "Katalog, w którym system plików jest dołączony do drzewa katalogów serwera.",
    zrodlo: "Urządzenie, plik albo usługa, z której pochodzi system plików.",
    typ: "Rodzaj systemu plików, np. ext4, xfs, tmpfs albo overlay.",
    opcje: "Opcje montowania. „Tylko odczyt” oznacza, że nie da się tu zapisywać plików.",
    miejsce: "Ile miejsca zajmuje system plików i ile z niego zostało. Systemy wirtualne nie mają rozmiaru.",
  },
  pomiar: {
    katalog: "Podkatalog wskazanego katalogu, w obrębie tego samego systemu plików.",
    rozmiar: "Miejsce zajęte na dysku przez katalog razem z jego zawartością.",
    udzial: "Jaką część zmierzonego katalogu zajmuje ten podkatalog.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  zmierzKatalog: "Uruchamia w tle pomiar rozmiaru podkatalogów wskazanego katalogu, z niskim priorytetem i limitem 90 sekund. Niczego nie zmienia na serwerze; wynik pojawi się na tej stronie.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  sciezkaPomiaru: "Katalog, którego podkatalogi mają zostać zmierzone. Pomiar nie wychodzi poza jego system plików. Podpowiedzi to punkty montowania serwera.",
});

function daneMontowan(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|montowania");
  return { w, d: w.dane, montowania: w.dane ? tablica(w.dane.montowania).filter((m) => m && typeof m.cel === "string") : [] };
}

function plakietkiOpcjiMontowania(m) {
  const opcje = String(m.opcje || "").split(",");
  const znaczniki = [];
  if (m.tylko_odczyt) znaczniki.push(plakietka("uwaga", "Tylko odczyt", "System plików jest dołączony tylko do odczytu: nie da się na nim zapisywać plików."));
  if (opcje.includes("noexec")) znaczniki.push(plakietka("neutralna", "Bez uruchamiania", "Opcja noexec: programy z tego systemu plików nie mogą być uruchamiane."));
  return znaczniki.length ? h("span", { klasa: "przycisk-grupa tabela-grupa-akcji" }, znaczniki.map((z, i) => h("span", { klucz: "montowanie|znacznik|" + i }, z))) : "—";
}

function wierszeMontowan(serwer, montowania) {
  return montowania.map((m) => ({
    klucz: m.cel + "|" + m.zrodlo,
    komorki: {
      punkt: { tresc: m.wirtualny ? h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, m.cel) : elementSciezki(serwer, m.cel, { zwarty: true, etykieta: "punkt montowania", klucz: "montowania" }) },
      zrodlo: { tresc: h("span", { klasa: "mono tabela-mono tabela-druga-linia" }, tekstLub(m.zrodlo, "—")), opis: m.zrodlo || null },
      typ: tekstLub(m.typ, "—"),
      opcje: { tresc: plakietkiOpcjiMontowania(m), opis: m.opcje || null },
      miejsce: Number.isFinite(m.rozmiar_b) && m.rozmiar_b > 0
        ? [bajty(m.uzyte_b) + " z " + bajty(m.rozmiar_b), Number.isFinite(m.uzycie_proc) ? drugaLinia("zajęte w " + procent(m.uzycie_proc, 0), false, "Procent zajętego miejsca.") : null]
        : "—",
    },
  }));
}

function blokMontowan(ctx) {
  const { d, montowania } = daneMontowan(ctx);
  const { wstep } = wstepZarzadzania(ctx, "montowania", { bezPolaczenia: "Lista montowań jest dostępna, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram montowania…" });
  if (!d) return blok({ klucz: "dyski-montowania", kicker: "Montowania", tytul: "Systemy plików i udziały" }, wstep);
  const klucz = ctx.nazwa + "|montowania";
  const f = filtrListy(klucz);
  const grupy = { wszystkie: (m) => !m.wirtualny, wirtualne: (m) => m.wirtualny };
  const widoczne = montowania.filter(grupy[f.grupa] || grupy.wszystkie).filter((m) => pasujeDoTekstu(m.cel + " " + m.zrodlo + " " + m.typ, f.tekst));
  const listy = ["tabela-montowania"];
  return blok({ klucz: "dyski-montowania", kicker: "Montowania", tytul: "Systemy plików i udziały" },
    wstep,
    filtry({
      klucz, listy, etykieta: "Filtr montowań", szukaj: "Szukaj montowania",
      grupy: [
        { wartosc: "wszystkie", tekst: "Dyski i udziały", liczba: montowania.filter(grupy.wszystkie).length, opis: "Pokazuje dyski, partycje, udziały i systemy w pamięci, bez systemów wirtualnych jądra." },
        { wartosc: "wirtualne", tekst: "Wirtualne", liczba: montowania.filter(grupy.wirtualne).length, opis: "Pokazuje systemy wirtualne jądra (proc, sysfs, cgroup i podobne), które nie zajmują miejsca na dysku." },
      ],
    }),
    h("div", { klucz: "lista|tabela-montowania", "data-lista": "tabela-montowania" }, tabelaStopniowa({
      id: "tabela-montowania", rejestr: "zarzadzanie", etykieta: "Montowania serwera " + ctx.nazwa, start: 15, krok: 25,
      kolumny: [
        { id: "punkt", naglowek: "Punkt montowania", glowna: true, opisRef: "zarzadzanie.kolumny.montowania.punkt" }, { id: "zrodlo", naglowek: "Źródło", priorytet: 3, opisRef: "zarzadzanie.kolumny.montowania.zrodlo" },
        { id: "typ", naglowek: "System plików", priorytet: 2, opisRef: "zarzadzanie.kolumny.montowania.typ" }, { id: "opcje", naglowek: "Opcje", opisRef: "zarzadzanie.kolumny.montowania.opcje" },
        { id: "miejsce", naglowek: "Miejsce", liczba: true, priorytet: 2, opisRef: "zarzadzanie.kolumny.montowania.miejsce" },
      ],
      wiersze: wierszeMontowan(ctx.nazwa, widoczne), pusty: montowania.length ? pustyPoFiltrze(klucz, listy, "Żadne montowanie nie pasuje do filtra.") : "Nie udało się znaleźć żadnych montowań.",
    })),
    d.pominiete ? h("p", { klasa: "przyciszone", klucz: "montowania|pominiete" }, ilosc(d.pominiete, "montowanie kontenerów i sesji jest pominięte", "montowania kontenerów i sesji są pominięte", "montowań kontenerów i sesji jest pominiętych") + ".") : null);
}

function wpisPomiaru(serwer) {
  return wpisZarzadzania(serwer + "|pomiar");
}

async function sprawdzPomiar(serwer, id0, numer) {
  const w = wpisPomiaru(serwer);
  if (w.id !== id0) return;
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt: "pomiar-wynik", parametry: { id: id0 } }, LIMIT_ZARZADZANIA_MS);
  if (w.id !== id0) return;
  if (!r.ok) { w.trwa = false; w.blad = r.blad || "Nie udało się odczytać wyniku pomiaru."; odswiezWidok(); return; }
  w.dane = r.dane;
  w.blad = null;
  w.trwa = r.dane.trwa === true;
  if (w.trwa && numer < MAKS_SPRAWDZEN_POMIARU) setTimeout(() => sprawdzPomiar(serwer, id0, numer + 1), ODSTEP_SPRAWDZANIA_POMIARU_MS);
  else if (w.trwa) { w.trwa = false; w.blad = "Pomiar trwa dłużej, niż się spodziewano. Spróbuj ponownie."; }
  if (!w.trwa) w.pobrano = Date.now();
  odswiezWidok();
}

async function rozpocznijPomiar(serwer, sciezka) {
  const w = wpisPomiaru(serwer);
  if (w.trwa) return;
  Object.assign(w, { trwa: true, blad: null, dane: null, id: null, sciezka });
  odswiezWidok();
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt: "pomiar-start", parametry: { sciezka } }, LIMIT_ZARZADZANIA_MS);
  if (!r.ok) { w.trwa = false; w.blad = r.blad || "Nie udało się uruchomić pomiaru."; odswiezWidok(); return; }
  w.id = r.dane.id;
  sprawdzPomiar(serwer, r.dane.id, 0);
}

Object.assign(OPISY.zarzadzanie.kolumny.pomiar, {
  dzialania: "Zmierz podkatalogi tego katalogu, otwórz go w eksploratorze albo przenieś do kosza.",
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  zmierzGlebiej: "Mierzy podkatalogi tego katalogu tym samym pomiarem (niski priorytet, limit 90 sekund). Niczego nie zmienia na serwerze.",
  zmierzWyzej: "Mierzy katalog nadrzędny zmierzonego katalogu. Niczego nie zmienia na serwerze.",
  otworzZmierzony: "Otwiera ten katalog w eksploratorze plików serwera.",
  usunZmierzony: "Przenosi katalog razem z zawartością do kosza serwera. Wymaga potwierdzenia w oknie. Do czasu czyszczenia kosza można go przywrócić.",
});

function powodBlokadyPomiaru(ctx, w) {
  if (ctx.blokada) return ctx.blokada;
  if (app.tryb !== "na-zywo") return "Pomiar jest dostępny, gdy strona ma połączenie z usługą diagnostyki.";
  return w.trwa ? "Pomiar już trwa." : null;
}

function zmierzKatalog(serwer, sciezka) {
  formularzZarzadzania("pomiar|" + serwer, FORMULARZ_POMIARU).sciezka = sciezka;
  const pole0 = id("zarz-sciezka-pomiaru");
  if (pole0) pole0.value = sciezka;
  rozpocznijPomiar(serwer, sciezka);
}

function kontekstUsunKatalog(serwer, x) {
  const rozmiar = bajty(x.rozmiar_b);
  return {
    serwer, akcja: "usun-katalog", cel: { sciezka: x.sciezka }, kicker: "Dyski", tytul: "Przenieść katalog do kosza?", przycisk: "Przenieś do kosza",
    tytulSukcesu: "Katalog jest w koszu", tytulBledu: "Nie przeniesiono katalogu",
    fakty: [["Serwer", serwer], ["Katalog", x.sciezka, "mono"], ["Rozmiar", rozmiar]],
    coSieStanie: ["Katalog razem z całą zawartością trafi do kosza serwera.", "Miejsce na dysku zwolni się dopiero po opróżnieniu kosza."],
    ryzyko: { poziom: "wysokie", powod: "W katalogu mogą być dane i konfiguracja używane przez działające programy." },
    cofniecie: "Tak, do czasu czyszczenia kosza: przywróć katalog w eksploratorze plików (Kosz).", ostrzezenia: [],
    dodatkowe: rozmiar ? ["Zmierzony rozmiar katalogu: " + rozmiar + "."] : [],
  };
}

function dzialaniaWierszaPomiaru(ctx, w, x) {
  const powod = powodBlokadyPomiaru(ctx, w);
  const sciezka = x.sciezka;
  return h("span", { klasa: "przycisk-grupa tabela-grupa-akcji dyski-pomiar-dzialania", klucz: "pomiar|dzialania|" + sciezka },
    przyciskAkcji({
      klucz: "pomiar|glebiej|" + sciezka, tekst: "Zmierz głębiej", wSiatce: true, dostepna: !powod, powodBlokady: powod,
      etykietaDostepna: "Zmierz podkatalogi katalogu " + sciezka, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zmierzGlebiej, dziala: () => zmierzKatalog(ctx.nazwa, sciezka),
    }),
    h("a", {
      klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(ctx.nazwa, sciezka), tabindex: "-1", klucz: "pomiar|otworz|" + sciezka,
      opis: OPISY.zarzadzanie.przyciski.otworzZmierzony, "aria-label": "Otwórz katalog " + sciezka + " w eksploratorze",
    }, "Otwórz"),
    przyciskAkcji({
      klucz: "pomiar|usun|" + sciezka, tekst: "Usuń do kosza", wSiatce: true, wariant: "przycisk-niebezpieczny", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
      etykietaDostepna: "Usuń do kosza katalog " + sciezka, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.usunZmierzony,
      dziala: () => otworzOknoAkcji(kontekstUsunKatalog(ctx.nazwa, x)),
    }));
}

function tabelaPomiaru(ctx, w, d) {
  const razem = Number.isFinite(d.razem_b) ? d.razem_b : null;
  const wiersze = tablica(d.wpisy).map((x) => {
    const udzial = razem > 0 ? (x.rozmiar_b / razem) * 100 : null;
    return {
      klucz: x.sciezka,
      komorki: {
        katalog: { tresc: elementSciezki(ctx.nazwa, x.sciezka, { zwarty: true, etykieta: "zmierzony katalog", klucz: "pomiar" }) },
        rozmiar: bajty(x.rozmiar_b),
        udzial: Number.isFinite(udzial) ? { klasa: "tabela-komorka-miernik", tresc: [h("span", null, procent(udzial, 1)), miernik({ wartosc: udzial, poziom: "neutralne", gruby: true, etykieta: "Udział katalogu " + x.sciezka + ": " + procent(udzial, 1) })] } : "—",
        dzialania: { tresc: dzialaniaWierszaPomiaru(ctx, w, x) },
      },
    };
  });
  return tabela({
    id: "tabela-pomiar", rejestr: "zarzadzanie", etykieta: "Największe podkatalogi katalogu " + d.sciezka,
    kolumny: [
      { id: "katalog", naglowek: "Katalog", glowna: true, opisRef: "zarzadzanie.kolumny.pomiar.katalog" }, { id: "rozmiar", naglowek: "Rozmiar", liczba: true, opisRef: "zarzadzanie.kolumny.pomiar.rozmiar" },
      { id: "udzial", naglowek: "Udział", priorytet: 2, opisRef: "zarzadzanie.kolumny.pomiar.udzial" },
      { id: "dzialania", naglowek: "Działania", akcja: true, opisRef: "zarzadzanie.kolumny.pomiar.dzialania" },
    ],
    wiersze, pusty: "W tym katalogu nie ma podkatalogów.",
  });
}

function nawigacjaPomiaru(ctx, w, d) {
  const powod = powodBlokadyPomiaru(ctx, w);
  const wyzej = d.sciezka !== "/" ? sciezkaRodzica(d.sciezka) : null;
  return h("div", { klasa: "przycisk-grupa tabela-grupa-akcji dyski-pomiar-nawigacja", klucz: "dyski|pomiar|nawigacja" },
    wyzej ? przyciskAkcji({
      klucz: "dyski|pomiar|wyzej", tekst: "Wyżej: " + wyzej, maly: true, dostepna: !powod, powodBlokady: powod, etykietaDostepna: "Zmierz katalog nadrzędny " + wyzej,
      opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zmierzWyzej, dziala: () => zmierzKatalog(ctx.nazwa, wyzej),
    }) : null,
    h("a", { klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", href: adresPlikow(ctx.nazwa, d.sciezka), klucz: "dyski|pomiar|otworz", opis: OPISY.zarzadzanie.przyciski.otworzZmierzony, "aria-label": "Otwórz katalog " + d.sciezka + " w eksploratorze" }, "Otwórz ten katalog"));
}

/* Po naprawie (np. przeniesieniu katalogu do kosza) strona zeruje czas pobrania wpisów zarządzania: zmierzony katalog mógł się zmienić, więc pomiar rusza ponownie. */
function zmierzPonowniePoNaprawie(ctx, w, powod) {
  if (w.dane && !w.trwa && w.pobrano === 0 && w.sciezka && !powod) setTimeout(() => rozpocznijPomiar(ctx.nazwa, w.sciezka), 0);
}

function blokPomiaruKatalogow(ctx, montowania) {
  const w = wpisPomiaru(ctx.nazwa);
  const f = formularzZarzadzania("pomiar|" + ctx.nazwa, FORMULARZ_POMIARU);
  const sciezka = f.sciezka.trim();
  let powod = powodBlokadyPomiaru(ctx, w);
  if (!powod && !sciezka.startsWith("/")) powod = "Podaj ścieżkę bezwzględną, np. /var/log.";
  const punkty = montowania.filter((m) => !m.wirtualny).map((m) => m.cel);
  const d = w.dane;
  zmierzPonowniePoNaprawie(ctx, w, powodBlokadyPomiaru(ctx, w));
  return blok({ klucz: "dyski-pomiar", kicker: "Zajęte miejsce", tytul: "Największe katalogi" },
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "dyski|formularz-pomiaru", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "sciezka-pomiaru", etykieta: "Katalog", wartosc: f.sciezka, lista: "zarz-lista-punktow", maks: 400, opis: OPISY.zarzadzanie.pola.sciezkaPomiaru, zmiana: (v) => { f.sciezka = v; odswiezWidok(); } }),
      h("datalist", { id: "zarz-lista-punktow", klucz: "dyski|punkty" }, punkty.map((p) => h("option", { value: p, klucz: "dyski|punkt|" + p }))),
      przyciskAkcji({
        klucz: "dyski|zmierz", tekst: w.trwa ? "Mierzę…" : "Zmierz katalog", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Zmierz podkatalogi katalogu " + sciezka + " na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zmierzKatalog,
        dziala: () => rozpocznijPomiar(ctx.nazwa, sciezka),
      })),
    w.blad ? komunikat("uwaga", w.blad) : null,
    w.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "dyski|pomiar|trwa" }, h("span", { klasa: "ladowanie-kolko" }), "Mierzę katalog " + tekstLub(w.sciezka, sciezka) + " (do 90 sekund)…") : null,
    d && !w.trwa ? [
      d.przerwany ? komunikat("uwaga", "Pomiar przerwano po przekroczeniu limitu czasu, więc wynik jest niepełny.") : null,
      h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "dyski|pomiar|razem" }, "Katalog " + d.sciezka + " zajmuje " + (bajty(d.razem_b) || "—") + (Number.isFinite(d.bezposrednio_b) ? ", z czego " + bajty(d.bezposrednio_b) + " to pliki leżące bezpośrednio w nim" : "") + ". Pomiar z " + (dataGodzina(d.pobrano) || "—") + "."),
      nawigacjaPomiaru(ctx, w, d),
      tabelaPomiaru(ctx, w, d),
    ] : null);
}

function blokiDyskowZarzadzania(ctx) {
  const { montowania } = daneMontowan(ctx);
  return [blokZdrowiaDyskow(ctx), blokMontowan(ctx), blokPomiaruKatalogow(ctx, montowania)];
}

/* ---------- Dyski: macierze RAID i zdrowie dysków (tylko odczyt), przedrostek „zdrowie-dyskow” ---------- */
/* Dane idą ze stanu serwera (sekcja zdrowie_dyskow), więc blok nie wymaga osobnego pobierania. Strona niczego nie zmienia na dyskach ani w macierzach; wymianę dysku i odbudowę macierzy wykonuje administrator na serwerze. */
const NAZWY_POZIOMOW_MACIERZY = {
  raid0: "RAID 0", raid1: "RAID 1", raid4: "RAID 4", raid5: "RAID 5", raid6: "RAID 6", raid10: "RAID 10", linear: "macierz liniowa", multipath: "wiele ścieżek", faulty: "macierz testowa",
};

const POZIOMY_ZDROWIA_DYSKOW = { ok: "ok", uwaga: "uwaga", krytyczne: "krytyczne", krytyczny: "krytyczne" };

const NAZWY_OPERACJI_MACIERZY = { recovery: "odbudowa", resync: "synchronizacja", reshape: "przebudowa", check: "sprawdzanie", repair: "naprawa" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  macierze: {
    macierz: "Macierz RAID: kilka dysków połączonych w jedno urządzenie. RAID 0 daje szybkość i pojemność, ale nie daje żadnej nadmiarowości.",
    stan: "Czy macierz działa w komplecie. Zdegradowana macierz straciła dysk i jest o krok od utraty danych.",
    rozmiar: "Pojemność macierzy.",
    dyski: "Dyski (albo partycje dysków), z których składa się macierz.",
    gdzie: "Punkty montowania, w których macierz jest widoczna. Z menu można otworzyć katalog w eksploratorze plików.",
  },
  zdrowieDyskow: {
    dysk: "Dysk fizyczny z modelem. Dane pochodzą z odczytu stanu dysku (SMART).",
    stan: "Ocena zdrowia dysku na podstawie odczytu stanu, zużycia, błędów nośnika i temperatury.",
    zuzycie: "Jaką część deklarowanej trwałości zużył dysk. Od 80% warto planować wymianę.",
    temperatura: "Aktualna temperatura dysku.",
    bledy: "Liczba nieusuwalnych błędów danych zgłoszonych przez dysk. Każda wartość większa od zera jest sygnałem ostrzegawczym.",
    praca: "Jak długo dysk był włączony.",
  },
});

function sekcjaZdrowiaDyskow(st) {
  const z = st && st.zdrowie_dyskow;
  return z && typeof z === "object" ? z : null;
}

function poziomZdrowiaDyskow(st) {
  const z = sekcjaZdrowiaDyskow(st);
  if (!z) return "ok";
  const oceny = tablica(z.macierze && z.macierze.lista).map((m) => m && m.ocena).concat(tablica(z.dyski && z.dyski.lista).map((d) => d && d.stan));
  return oceny.reduce((a, o) => gorszy(a, POZIOMY_ZDROWIA_DYSKOW[o] || null), null) || "ok";
}

function statystykaMacierzy(st) {
  const z = sekcjaZdrowiaDyskow(st);
  const lista = z && z.macierze && z.macierze.dostepne !== false ? tablica(z.macierze.lista) : [];
  if (!lista.length) return null;
  const zle = lista.filter((m) => m.ocena === "krytyczne").length;
  const w = lista.filter((m) => m.ocena === "uwaga").length;
  const poziom = zle ? "krytyczne" : (w ? "uwaga" : "ok");
  return {
    etykieta: "Macierze RAID", wartosc: String(lista.length), plakietka: poziom === "ok" ? null : plakietkaOceny(poziom),
    kontekst: zle ? ilosc(zle, "macierz w złym stanie", "macierze w złym stanie", "macierzy w złym stanie") : (w ? "trwa synchronizacja" : "wszystkie sprawne"),
    opis: OPISY.zarzadzanie.kolumny.macierze.stan,
  };
}

function stanMacierzy(m) {
  if (m.stan !== "active") return { poziom: "krytyczne", tekst: "Nieaktywna", opis: "Macierz nie jest uruchomiona, więc dane na niej są niedostępne." };
  if (m.zdegradowana) return { poziom: "krytyczne", tekst: "Zdegradowana", opis: "Macierz działa bez jednego z dysków. Uszkodzenie kolejnego dysku może zniszczyć dane." };
  if (m.uszkodzone) return { poziom: "krytyczne", tekst: "Uszkodzony dysk", opis: "System oznaczył dysk macierzy jako uszkodzony." };
  if (m.ocena === "uwaga") return { poziom: "uwaga", tekst: m.operacja === "reshape" ? "Przebudowa" : "Synchronizacja", opis: "Dyski macierzy są właśnie synchronizowane. Macierz działa w tym czasie normalnie." };
  return { poziom: "ok", tekst: "Sprawna", opis: "Wszystkie dyski macierzy działają." };
}

function opisPracyMacierzy(m) {
  const czesci = [];
  if (Number.isFinite(m.oczekiwane) && Number.isFinite(m.dzialajace)) czesci.push("działa " + m.dzialajace + " z " + ilosc(m.oczekiwane, "dysku", "dysków", "dysków"));
  else czesci.push(ilosc(tablica(m.czlonkowie).length, "dysk", "dyski", "dysków"));
  if (m.operacja && Number.isFinite(m.postep_proc)) {
    czesci.push(NAZWY_OPERACJI_MACIERZY[m.operacja] + " " + procent(m.postep_proc, 1) + (Number.isFinite(m.pozostalo_min) ? ", do końca ok. " + wiek(m.pozostalo_min * 60) : ""));
  }
  return czesci.join(" · ");
}

function punktyMacierzy(st, m) {
  return tablica(st.dyski).filter((d) => d && d.urzadzenie === m.urzadzenie && typeof d.punkt === "string").map((d) => d.punkt);
}

function wierszeMacierzy(ctx, lista) {
  return lista.filter((m) => m && typeof m.nazwa === "string").map((m) => {
    const stan = stanMacierzy(m);
    const punkty = punktyMacierzy(ctx.st, m);
    return {
      klucz: m.nazwa, klasa: stan.poziom === "krytyczne" ? "tabela-blad" : (stan.poziom === "uwaga" ? "tabela-problem" : null),
      komorki: {
        macierz: { tresc: [
          h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, m.nazwa),
          drugaLinia((NAZWY_POZIOMOW_MACIERZY[m.poziom] || "bez poziomu") + (m.bez_nadmiarowosci ? " · bez nadmiarowości" : ""), false, m.bez_nadmiarowosci ? "RAID 0 nie ma nadmiarowości: uszkodzenie któregokolwiek dysku niszczy dane całej macierzy." : null),
        ] },
        stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis), h("span", { klasa: "tabela-pod-wartoscia" }, opisPracyMacierzy(m))] },
        rozmiar: Number.isFinite(m.rozmiar_b) ? bajty(m.rozmiar_b) : null,
        dyski: { tresc: h("span", { klasa: "dyski-zdrowie-lista" }, tablica(m.czlonkowie).map((c) => h("span", { klasa: "mono tabela-mono", klucz: "macierz|" + m.nazwa + "|" + c.urzadzenie },
          c.urzadzenie, c.uszkodzony || c.zapasowy ? [" ", h("span", { klasa: "dyski-zdrowie-znacznik" }, c.uszkodzony ? "(uszkodzony)" : "(zapasowy)")] : null))) },
        gdzie: punkty.length ? { tresc: h("span", { klasa: "dyski-zdrowie-lista" }, punkty.slice(0, 3).map((p) => elementSciezki(ctx.nazwa, p, { zwarty: true, etykieta: "punkt montowania macierzy " + m.nazwa, klucz: "macierz" }))) } : null,
      },
    };
  });
}

function tabelaMacierzy(ctx, lista) {
  return tabela({
    id: "tabela-macierze", rejestr: "zarzadzanie", etykieta: "Macierze RAID serwera " + ctx.nazwa,
    kolumny: [
      { id: "macierz", naglowek: "Macierz", glowna: true, opisRef: "zarzadzanie.kolumny.macierze.macierz" },
      { id: "stan", naglowek: "Stan", opisRef: "zarzadzanie.kolumny.macierze.stan" },
      { id: "rozmiar", naglowek: "Rozmiar", liczba: true, priorytet: 2, opisRef: "zarzadzanie.kolumny.macierze.rozmiar" },
      { id: "dyski", naglowek: "Dyski", priorytet: 3, opisRef: "zarzadzanie.kolumny.macierze.dyski" },
      { id: "gdzie", naglowek: "Gdzie jest widoczna", priorytet: 2, opisRef: "zarzadzanie.kolumny.macierze.gdzie" },
    ],
    wiersze: wierszeMacierzy(ctx, lista), pusty: "Ten serwer nie ma macierzy RAID.",
  });
}

const OCENY_DYSKU = {
  krytyczny: { poziom: "krytyczne", tekst: "Krytyczny", opis: "Dysk zgłasza stan krytyczny. Zrób kopię danych i zaplanuj wymianę." },
  uwaga: { poziom: "uwaga", tekst: "Uwaga", opis: "Dysk zgłasza zastrzeżenia, które warto sprawdzić." },
  ok: { poziom: "ok", tekst: "Sprawny", opis: "Dysk nie zgłasza żadnych zastrzeżeń." },
};

function stanDysku(d) {
  if (d.dostepny !== false) return OCENY_DYSKU[d.stan] || OCENY_DYSKU.ok;
  const ocena = OCENY_DYSKU[d.stan];
  if (!ocena) return { poziom: "neutralna", tekst: "Nie odczytano", opis: tekstLub(d.powod, "Stan tego dysku nie został odczytany.") };
  const kiedy = dataGodzina(d.ocena_z);
  return { ...ocena, opis: tekstLub(d.powod, "Dysk nie został odczytany.") + " " + ocena.opis, zPoprzedniegoOdczytu: kiedy ? "Ocena z poprzedniego odczytu (" + kiedy + ")" : "Ocena z poprzedniego odczytu" };
}

function wierszeDyskow(lista) {
  return lista.filter((d) => d && typeof d.urzadzenie === "string").map((d) => {
    const stan = stanDysku(d);
    const zuzycie = Number.isFinite(d.zuzycie_proc) ? d.zuzycie_proc : null;
    return {
      klucz: d.urzadzenie, klasa: stan.poziom === "krytyczne" ? "tabela-blad" : (stan.poziom === "uwaga" ? "tabela-problem" : null),
      komorki: {
        dysk: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, d.urzadzenie), drugaLinia(tekstLub(d.model, null), false, null)] },
        stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis), stan.zPoprzedniegoOdczytu ? h("span", { klasa: "tabela-pod-wartoscia" }, stan.zPoprzedniegoOdczytu) : null, tablica(d.powody).length ? h("ul", { klasa: "dyski-zdrowie-powody" }, d.powody.map((p, i) => h("li", { klucz: "powod|" + d.urzadzenie + "|" + i }, p))) : null] },
        zuzycie: zuzycie === null ? null : { klasa: "tabela-komorka-miernik", tresc: [h("span", null, procent(zuzycie, 0)), miernik({ wartosc: zuzycie, poziom: poziomMiernika(zuzycie >= 100 ? "krytyczne" : (zuzycie >= 80 ? "uwaga" : "ok")), gruby: true, etykieta: "Zużycie dysku " + d.urzadzenie + ": " + procent(zuzycie, 0) })] },
        temperatura: Number.isFinite(d.temperatura_c) ? d.temperatura_c + " °C" : null,
        bledy: Number.isFinite(d.bledy_nosnika) ? String(d.bledy_nosnika) : null,
        praca: Number.isFinite(d.godziny_pracy) ? wiek(d.godziny_pracy * 3600) : null,
      },
    };
  });
}

function tabelaDyskowFizycznych(ctx, lista) {
  return tabela({
    id: "tabela-zdrowie-dyskow", rejestr: "zarzadzanie", etykieta: "Zdrowie dysków serwera " + ctx.nazwa,
    kolumny: [
      { id: "dysk", naglowek: "Dysk", glowna: true, opisRef: "zarzadzanie.kolumny.zdrowieDyskow.dysk" },
      { id: "stan", naglowek: "Stan", opisRef: "zarzadzanie.kolumny.zdrowieDyskow.stan" },
      { id: "zuzycie", naglowek: "Zużycie", klasa: "tabela-komorka-miernik", priorytet: 2, opisRef: "zarzadzanie.kolumny.zdrowieDyskow.zuzycie" },
      { id: "temperatura", naglowek: "Temperatura", liczba: true, priorytet: 2, opisRef: "zarzadzanie.kolumny.zdrowieDyskow.temperatura" },
      { id: "bledy", naglowek: "Błędy nośnika", liczba: true, priorytet: 3, opisRef: "zarzadzanie.kolumny.zdrowieDyskow.bledy" },
      { id: "praca", naglowek: "Czas pracy", liczba: true, priorytet: 4, opisRef: "zarzadzanie.kolumny.zdrowieDyskow.praca" },
    ],
    wiersze: wierszeDyskow(lista), pusty: "Nie znaleziono dysków do odczytu.",
  });
}

function blokZdrowiaDyskow(ctx) {
  const z = sekcjaZdrowiaDyskow(ctx.st);
  const opis = { klucz: "dyski-zdrowie", kicker: "Dyski", tytul: "Macierze i dyski", podtytul: "Stan macierzy RAID i zdrowie dysków. Tylko odczyt: strona niczego tu nie zmienia." };
  if (!z) return blok(opis, pustyKomunikat("Ten serwer nie przysłał jeszcze stanu macierzy i dysków.", "info"));
  const macierze = z.macierze && typeof z.macierze === "object" ? z.macierze : { dostepne: false, lista: [] };
  const dyski = z.dyski && typeof z.dyski === "object" ? z.dyski : { dostepne: false, lista: [] };
  const listaMacierzy = tablica(macierze.lista);
  const listaDyskow = tablica(dyski.lista);
  const bezNadmiarowosci = listaMacierzy.filter((m) => m && m.bez_nadmiarowosci).map((m) => m.nazwa);
  return blok(opis,
    bezNadmiarowosci.length ? komunikat("info", "Macierze " + bezNadmiarowosci.join(", ") + " to RAID 0 bez nadmiarowości: uszkodzenie któregokolwiek dysku niszczy ich dane. Dlatego warto pilnować zdrowia dysków."
      + " Kopia zapasowa serwera jest jedynym zabezpieczeniem tych danych.") : null,
    macierze.dostepne === false ? niedostepna(macierze) : h("div", { klucz: "dyski-zdrowie|macierze" }, tabelaMacierzy(ctx, listaMacierzy)),
    dyski.dostepne === false ? niedostepna(dyski) : [
      dyski.powod ? komunikat("info", dyski.powod) : null,
      h("div", { klucz: "dyski-zdrowie|dyski" }, tabelaDyskowFizycznych(ctx, listaDyskow)),
      dyski.odczytano ? h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "dyski-zdrowie|odczytano" }, "Stan dysków odczytano " + (dataGodzina(dyski.odczytano) || "przed chwilą") + " i odświeża się co kilka minut.") : null,
    ]);
}
