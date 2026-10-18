import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, godzina, ilosc, liczbaLub, pobierz, tablica, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresKontenera, sciezkaPoprawna } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pasujeDoTekstu, pustyPoFiltrze, wartoscWymiaru } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import {
  formularzZarzadzania,
  kontekstZarzadzania,
  pobierzOdczytZarzadzania,
  poleTekstowe,
  poleWyboru,
  wpisZarzadzania,
  wstepZarzadzania,
} from "../../wspolne/zarzadzanie.js";
import { KONTEKSTY_ZARZADZANIA, ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";
import { sekcjaSzczegolow } from "../szczegoly/szczegoly.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Kontenery ---------- */
export const STANY_KONTENEROW = {
  dziala: ["ok", "Działa"], zatrzymany: ["neutralna", "Zatrzymany"], restartuje: ["krytyczne", "Ciągłe restarty"], wstrzymany: ["uwaga", "Wstrzymany"], inny: ["neutralna", "Inny stan"],
};

export const ZDROWIE_KONTENEROW = { zdrowy: ["ok", "Przechodzi"], chory: ["krytyczne", "Nie przechodzi"], uruchamia: ["info", "Trwa"] };

export function kontenery(st) {
  return tablica(pobierz(st, "kontenery", "lista")).filter((c) => c && typeof c === "object" && typeof c.nazwa === "string");
}

export function zlyKodKontenera(c) {
  // 137 i 143 to zwykłe zatrzymanie przez Dockera (sygnał), chyba że kontenerowi zabrakło pamięci.
  return c.stan === "zatrzymany" && Number.isFinite(c.kod_wyjscia) && c.kod_wyjscia !== 0 && (![137, 143].includes(c.kod_wyjscia) || c.oom === true);
}

export function problemKontenera(c) {
  return c.zdrowie === "chory" || c.stan === "restartuje" || c.stan === "inny" || zlyKodKontenera(c);
}

export function plakietkaStanuKontenera(c) {
  const m = STANY_KONTENEROW[c.stan] || ["neutralna", String(c.stan)];
  const tekst = zlyKodKontenera(c) ? "Zakończony z błędem" : m[1];
  return plakietka(zlyKodKontenera(c) ? "krytyczne" : m[0], tekst, OPISY.stany.kontener[c.stan] || OPISY.stany.kontener.inny);
}

function plakietkaZdrowia(c) {
  const mz = c.zdrowie ? ZDROWIE_KONTENEROW[c.zdrowie] : null;
  return mz ? plakietka(mz[0], mz[1], OPISY.stany.zdrowie[c.zdrowie]) : h("span", { klasa: "brak", opis: OPISY.stany.zdrowie.brak }, "Brak");
}

export function ocenaObszaruKontenery(ctx) {
  const k = ctx.st.kontenery;
  if (!k || typeof k !== "object" || k.dostepne === false) return { poziom: "neutralna", fakt: tekstLub(k && k.powod, "Brak danych o kontenerach").replace(/\.$/, "") };
  const w = kontenery(ctx.st);
  // Serwer bez Dockera: zaplecze oddaje pustą listę z polem `uwaga` — to informacja, nie brak danych ani błąd.
  if (!w.length && typeof k.uwaga === "string" && k.uwaga) return { poziom: "info", fakt: k.uwaga.replace(/\.$/, "") };
  const dziala = w.filter((c) => c.stan === "dziala").length;
  const problemy = w.filter(problemKontenera).length;
  return {
    poziom: problemy ? "krytyczne" : "ok",
    fakt: w.length ? ilosc(dziala, "kontener działa", "kontenery działają", "kontenerów działa") + (problemy ? ", " + ilosc(problemy, "wymaga", "wymagają", "wymaga") + " uwagi" : "") : "Na tym serwerze nie ma kontenerów",
    znacznik: problemy ? { tekst: String(problemy), poziom: "krytyczne", etykieta: ilosc(problemy, "kontener wymaga uwagi", "kontenery wymagają uwagi", "kontenerów wymaga uwagi") } : null,
  };
}

const WIDOK_KONTENEROW = {
  pole: "widok", etykieta: "Układ listy kontenerów",
  opcje: [
    { wartosc: "wszystkie", tekst: "Lista", opis: "Wszystkie kontenery w jednej tabeli." },
    { wartosc: "projekty", tekst: "Według projektów", opis: "Kontenery pogrupowane według projektu Docker Compose, do którego należą. Kontenery bez projektu są na końcu." },
  ],
};

const KOLUMNY_KONTENEROW = [
  { id: "nazwa", naglowek: "Kontener", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "zdrowie", naglowek: "Kontrola działania", priorytet: 2 },
  { id: "od", naglowek: "Od kiedy", priorytet: 3 }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 3 }, { id: "obraz", naglowek: "Obraz", priorytet: 4 },
  { id: "akcja", naglowek: "Działanie", akcja: true },
];

function wierszKontenera(c, ctx, bezProjektu) {
  return {
    klucz: c.nazwa, dane: c, klasa: problemKontenera(c) ? (c.zdrowie === "chory" || c.stan === "restartuje" ? "tabela-blad" : "tabela-problem") : null,
    komorki: {
      nazwa: { tresc: [linkWiersza(c.nazwa, adresKontenera(ctx.nazwa, c.nazwa)), bezProjektu ? null : drugaLinia(c.projekt ? "projekt " + c.projekt : null, false, "Projekt (zestaw kontenerów), do którego należy kontener.")] },
      stan: { tresc: [plakietkaStanuKontenera(c), liczbaLub(c.restarty, 0) > 0 ? h("span", { klasa: "tabela-pod-wartoscia", opis: "Ile razy Docker sam uruchomił ten kontener ponownie." }, "ponownych uruchomień: " + c.restarty) : null] },
      zdrowie: { tresc: plakietkaZdrowia(c) },
      od: { tresc: wiekOd(c.od), opis: c.od ? "Od " + dataGodzina(c.od) + "." : null },
      pamiec: bajty(c.pamiec_b),
      obraz: { tresc: h("span", { klasa: "mono tabela-mono tabela-druga-linia" }, tekstLub(c.obraz, "—")), opis: c.obraz ? "Pełna nazwa obrazu: " + c.obraz : null },
      akcja: przyciskiKontenera(c, ctx),
    },
  };
}

function grupyProjektowKontenerow(lista) {
  const zProjektem = new Map();
  for (const c of lista) {
    const projekt = typeof c.projekt === "string" && c.projekt ? c.projekt : null;
    if (!zProjektem.has(projekt)) zProjektem.set(projekt, []);
    zProjektem.get(projekt).push(c);
  }
  return Array.from(zProjektem.entries())
    .sort(([a], [b]) => (a === null) - (b === null) || String(a).localeCompare(String(b)))
    .map(([projekt, kontenery]) => ({ projekt, kontenery }));
}

function opisGrupyKontenerow(g) {
  const dziala = g.kontenery.filter((c) => c.stan === "dziala").length;
  const zatrzymane = g.kontenery.filter((c) => c.stan === "zatrzymany").length;
  const uwagi = g.kontenery.filter(problemKontenera).length;
  return [ilosc(g.kontenery.length, "kontener", "kontenery", "kontenerów"), dziala ? ilosc(dziala, "działa", "działają", "działa") : null,
    zatrzymane ? ilosc(zatrzymane, "zatrzymany", "zatrzymane", "zatrzymanych") : null, uwagi ? ilosc(uwagi, "wymaga uwagi", "wymagają uwagi", "wymaga uwagi") : null].filter(Boolean).join(" · ");
}

/* Widok „Według projektów”: każdy projekt Docker Compose w osobnej karcie z własną tabelą; kontenery bez projektu na końcu. */
function blokiProjektowKontenerow(widoczne, ctx) {
  const uzyte = new Set();
  return grupyProjektowKontenerow(widoczne).map((g) => {
    const podstawa = (g.projekt || "bez-projektu").replace(/[^a-z0-9-]/gi, "-");
    let slug = podstawa;
    for (let n = 2; uzyte.has(slug); n += 1) slug = podstawa + "-" + n;
    uzyte.add(slug);
    return blok({
      klucz: "kontenery-projekt-" + slug, tytul: g.projekt ? "Projekt " + g.projekt : "Kontenery bez projektu", klasaTytulu: "k-tytul-karty", podtytul: opisGrupyKontenerow(g),
      opis: g.projekt ? "Projekt Docker Compose: zestaw kontenerów uruchamianych razem z jednego pliku konfiguracji." : "Kontenery utworzone poza Docker Compose.",
    }, h("div", { klucz: "lista|tabela-kontenery-" + slug, "data-lista": "tabela-kontenery-" + slug }, tabela({
      id: "tabela-kontenery-" + slug, rejestr: "kontenery", etykieta: g.projekt ? "Kontenery projektu " + g.projekt : "Kontenery bez projektu", kolumny: KOLUMNY_KONTENEROW, zaznaczanie: zaznaczanieKontenerow(ctx.nazwa),
      wiersze: g.kontenery.map((c) => wierszKontenera(c, ctx, true)), pusty: "Brak kontenerów.",
    })));
  });
}

export function trescKontenery(ctx) {
  const k = ctx.st.kontenery;
  const brak = niedostepna(k);
  if (brak) return { statystyki: [], tresc: [brak] };
  const uwaga = typeof k.uwaga === "string" && k.uwaga ? komunikat("info", k.uwaga) : null;
  const wszystkie = kontenery(ctx.st);
  const klucz = ctx.nazwa + "|kontenery";
  const f = filtrListy(klucz);
  const dziala = wszystkie.filter((c) => c.stan === "dziala").length;
  const zakonczone = wszystkie.filter((c) => c.stan === "zatrzymany").length;
  const problemy = wszystkie.filter(problemKontenera).length;
  const wGrupie = wszystkie.filter((c) => (f.grupa === "problemy" ? problemKontenera(c) : (f.grupa === "dzialajace" ? c.stan === "dziala" : (f.grupa === "zakonczone" ? c.stan === "zatrzymany" : true))));
  const widoczne = wGrupie
    .filter((c) => pasujeDoTekstu(c.nazwa + " " + (c.obraz || "") + " " + (c.projekt || ""), f.tekst))
    .sort((a, b) => (problemKontenera(b) ? 1 : 0) - (problemKontenera(a) ? 1 : 0) || String(a.nazwa).localeCompare(String(b.nazwa)));
  const poProjektach = wartoscWymiaru(f, WIDOK_KONTENEROW.pole) === "projekty";
  const pustyPoFiltrzeTekst = wszystkie.length ? pustyPoFiltrze(klucz, ["tabela-kontenery"], "Żaden kontener nie pasuje do filtra.") : "Na tym serwerze nie ma kontenerów.";
  const listy = ["tabela-kontenery"];
  const filtryKontenerow = filtry({
    klucz, listy, etykieta: "Filtr kontenerów", szukaj: "Szukaj kontenera",
    grupy: [
      { wartosc: "wszystkie", tekst: "Wszystkie", liczba: wszystkie.length },
      { wartosc: "problemy", tekst: "Wymagają uwagi", liczba: problemy, opis: "Pokazuje kontenery, które nie przechodzą kontroli działania, ciągle uruchamiają się od nowa albo zatrzymały się z błędem." },
      { wartosc: "dzialajace", tekst: "Działające", liczba: dziala },
      { wartosc: "zakonczone", tekst: "Zatrzymane", liczba: zakonczone },
    ],
    wymiary: [WIDOK_KONTENEROW],
  });
  const projekty = poProjektach && widoczne.length ? blokiProjektowKontenerow(widoczne, ctx) : null;
  return {
    statystyki: [
      { etykieta: "Działa", wartosc: String(dziala), opis: OPISY.stany.kontener.dziala },
      { etykieta: "Zatrzymane", wartosc: String(zakonczone), opis: OPISY.stany.kontener.zatrzymany },
      { etykieta: "Wymagają uwagi", wartosc: String(problemy), plakietka: problemy ? plakietka("krytyczne", "Do sprawdzenia") : null },
      { etykieta: "Bez kontroli działania", wartosc: String(wszystkie.filter((c) => c.stan === "dziala" && !c.zdrowie).length), opis: OPISY.stany.zdrowie.brak },
    ],
    tresc: [notatkaNapraw(ctx), ...(uwaga ? [uwaga] : []), blok({ klucz: "kontenery" }, filtryKontenerow,
      projekty ? null : h("div", { klucz: "lista|tabela-kontenery", "data-lista": "tabela-kontenery" }, tabelaStopniowa({
        id: "tabela-kontenery", rejestr: "kontenery", etykieta: "Kontenery Docker", start: 15, krok: 25, kolumny: KOLUMNY_KONTENEROW, zaznaczanie: zaznaczanieKontenerow(ctx.nazwa),
        wiersze: widoczne.map((c) => wierszKontenera(c, ctx, false)), pusty: pustyPoFiltrzeTekst,
      }))),
    ...(projekty || []), blokMontowanKontenerow(ctx, new Set(wGrupie.map((c) => c.nazwa)), f.tekst)],
  };
}

/* ---------- Kontenery: uruchamianie, zatrzymywanie, restart i dziennik ---------- */
const WIERSZE_DZIENNIKA_KONTENERA = [["50", "50 wierszy"], ["200", "200 wierszy"], ["500", "500 wierszy"], ["1000", "1000 wierszy"]];

const FORMULARZ_DZIENNIKA_KONTENERA = { wiersze: "200", szukaj: "" };

const DZIALANIA_KONTENEROW = {
  "uruchom-kontener": { tekst: "Uruchom", etykieta: "Uruchom kontener ", opisRef: "uruchomKontener", ikona: "start" },
  "zatrzymaj-kontener": { tekst: "Zatrzymaj", etykieta: "Zatrzymaj kontener ", opisRef: "zatrzymajKontener", ikona: "stop" },
  "restartuj-kontener": { tekst: "Uruchom ponownie", etykieta: "Uruchom ponownie kontener ", opisRef: "restartujKontener", ikona: "odswiez" },
  "usun-kontener": { tekst: "Usuń", etykieta: "Usuń kontener ", opisRef: "usunKontener", ikona: "kosz", niebezpieczne: true },
  "wstrzymaj-kontener": { tekst: "Wstrzymaj", etykieta: "Wstrzymaj kontener ", opisRef: "wstrzymajKontener", ikona: "pauza" },
  "wznow-kontener": { tekst: "Wznów", etykieta: "Wznów kontener ", opisRef: "wznowKontener", ikona: "start" },
};

Object.assign(OPISY.kolumny.kontenery, {
  akcja: "Uruchomienie, zatrzymanie, restart, wstrzymanie, wznowienie albo usunięcie kontenera (działający jest przed usunięciem zatrzymywany). Każda zmiana wymaga potwierdzenia.",
  montowanieKontener: "Kontener, do którego podłączony jest wolumin albo katalog serwera.",
  montowaniePodlaczone: "Wolumin Docker albo katalog serwera podłączony do kontenera. Ścieżkę możesz otworzyć w eksploratorze.",
  montowanieMiejsce: "Gdzie podłączony wolumin albo katalog widzi program w kontenerze.",
  montowanieZapis: "Czy program w kontenerze może zapisywać w tym woluminie albo katalogu.",
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  uruchomKontener: "Uruchamia zatrzymany kontener z tą samą konfiguracją. Wymaga potwierdzenia.",
  zatrzymajKontener: "Prosi program w kontenerze o zakończenie i po 10 sekundach wymusza koniec. Kontener nie wstanie sam, dopóki go nie uruchomisz. Wymaga potwierdzenia. Zatrzymanie kontenera krytycznego (baza danych, poczta, serwer HTTPS) ma w oknie potwierdzenia opis skutku.",
  restartujKontener: "Zatrzymuje kontener i uruchamia go od nowa. Połączenia z nim na chwilę się przerwą. Wymaga potwierdzenia. Restart kontenera krytycznego (baza danych, poczta, serwer HTTPS) ma w oknie potwierdzenia opis skutku.",
  usunKontener: "Usuwa kontener z Dockera razem z plikami zapisanymi wewnątrz niego. Działający kontener jest najpierw zatrzymywany (prośba o zakończenie, po 10 sekundach wymuszenie). Woluminy i podłączone katalogi zostają na dysku. Wymaga potwierdzenia, a okno potwierdzenia opisuje skutki.",
  wstrzymajKontener: "Zamraża programy w kontenerze bez ich zamykania; zajęta pamięć zostaje. Przycisk „Wznów” przywraca pracę od miejsca wstrzymania. Wymaga potwierdzenia.",
  wznowKontener: "Odmraża wstrzymany kontener: programy w nim ruszają od miejsca, w którym zostały wstrzymane. Wymaga potwierdzenia.",
  odswiezMontowania: "Pobiera od Dockera listę woluminów i katalogów podłączonych do kontenerów jeszcze raz. Niczego nie zmienia.",
  pobierzDziennikKontenera: "Pobiera końcowe wiersze dziennika kontenera od Dockera. Hasła i tokeny są zasłonięte. Niczego nie zmienia.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  wierszeDziennikaKontenera: "Ile ostatnich wierszy dziennika pobrać.",
  szukajDziennikaKontenera: "Zostawia tylko wiersze zawierające ten tekst (z ostatnich 3000 wierszy).",
});

Object.assign(KONTEKSTY_ZARZADZANIA, {
  "uruchom-kontener": {
    tytul: "Uruchomić kontener?", przycisk: "Uruchom kontener", ryzyko: { poziom: "niskie", powod: "Uruchamia kontener zatrzymany wcześniej." },
    cofniecie: "Przycisk „Zatrzymaj” kończy jego pracę.", coSieStanie: ["Kontener ruszy z tą samą konfiguracją, z jaką został utworzony."],
  },
  "zatrzymaj-kontener": {
    tytul: "Zatrzymać kontener?", przycisk: "Zatrzymaj kontener", ryzyko: { poziom: "srednie", powod: "Zatrzymanie przerywa pracę usługi w kontenerze." },
    cofniecie: "Przycisk „Uruchom” startuje kontener ponownie; dane w woluminach zostają.", coSieStanie: ["Program w kontenerze dostanie prośbę o zakończenie, a po 10 sekundach zostanie zakończony siłą."],
  },
  "restartuj-kontener": {
    tytul: "Uruchomić kontener ponownie?", przycisk: "Uruchom ponownie", ryzyko: { poziom: "srednie", powod: "Restart na chwilę przerywa pracę usługi w kontenerze." },
    cofniecie: "Kontener wraca do pracy sam po restarcie; przepada tylko to, co trzymał w pamięci.", coSieStanie: ["Kontener zostanie zatrzymany i uruchomiony od nowa."],
  },
  "usun-kontener": {
    tytul: "Usunąć kontener?", przycisk: "Usuń kontener", ryzyko: { poziom: "srednie", powod: "Usuniętego kontenera nie ma jak uruchomić, a pliki zapisane tylko w nim przepadają." },
    cofniecie: "Kontener można utworzyć od nowa z jego obrazu, ale pliki zapisane wewnątrz niego przepadają. Woluminy zostają.", coSieStanie: ["Działający kontener zostanie najpierw zatrzymany.", "Kontener zniknie z Dockera razem z plikami zapisanymi wewnątrz niego.", "Woluminy i podłączone katalogi zostają na dysku."],
  },
  "wstrzymaj-kontener": {
    tytul: "Wstrzymać kontener?", przycisk: "Wstrzymaj kontener", ryzyko: { poziom: "srednie", powod: "Wstrzymanie zamraża pracę usługi w kontenerze." },
    cofniecie: "Przycisk „Wznów” przywraca pracę kontenera dokładnie od miejsca wstrzymania.", coSieStanie: ["Programy w kontenerze zostaną zamrożone bez zamykania, a pamięć zostanie zajęta."],
  },
  "wznow-kontener": {
    tytul: "Wznowić kontener?", przycisk: "Wznów kontener", ryzyko: { poziom: "niskie", powod: "Wznawia kontener wstrzymany wcześniej." },
    cofniecie: "Przycisk „Wstrzymaj” znów go wstrzyma.", coSieStanie: ["Programy w kontenerze ruszą od miejsca, w którym zostały wstrzymane."],
  },
});

ODCZYTY_OBSZAROW.kontenery = "kontenery-montowania";

const RODZAJE_MONTOWAN_KONTENEROW = { wolumin: "Wolumin", katalog: "Katalog serwera", pamiec: "Pamięć", inne: "Inne" };

const WZORZEC_NAZWY_ANONIMOWEGO_WOLUMINU = /^[0-9a-f]{64}$/;

function montowaniaKontenerow(serwer) {
  const d = wpisZarzadzania(serwer + "|kontenery-montowania").dane;
  return d && Array.isArray(d.kontenery) ? d.kontenery.filter((x) => x && typeof x.nazwa === "string" && Array.isArray(x.montowania)) : null;
}

export function pobierzMontowania(serwer) {
  return pobierzOdczytZarzadzania(serwer, "kontenery-montowania", {}, serwer + "|kontenery-montowania");
}

function opisMontowania(m) {
  if (m.rodzaj === "wolumin") return m.nazwa && !WZORZEC_NAZWY_ANONIMOWEGO_WOLUMINU.test(m.nazwa) ? "Wolumin „" + m.nazwa + "”" : "Wolumin anonimowy";
  if (m.rodzaj === "katalog" && m.plik === true) return "Plik serwera";
  return RODZAJE_MONTOWAN_KONTENEROW[m.rodzaj] || RODZAJE_MONTOWAN_KONTENEROW.inne;
}

function podlaczonyZasob(serwer, m, kluczKontenera) {
  const sciezka = sciezkaPoprawna(m.zrodlo)
    ? elementSciezki(serwer, m.zrodlo, { zwarty: true, rodzaj: m.plik === true ? "plik" : "katalog", etykieta: (m.rodzaj === "wolumin" ? "wolumin " : (m.plik === true ? "plik " : "katalog ")) + kluczKontenera, klucz: "montowanie|" + kluczKontenera + "|" + m.cel })
    : null;
  return [h("span", { klasa: "tabela-nazwa-wiersza" }, opisMontowania(m)), sciezka || (m.rodzaj === "pamiec" ? drugaLinia("tylko w pamięci, znika razem z kontenerem", false) : null)];
}

function wierszeMontowanKontenerow(serwer, dane, nazwy, tekst) {
  return dane.filter((x) => nazwy.has(x.nazwa)).flatMap((x) => x.montowania
    .filter((m) => pasujeDoTekstu([x.nazwa, m.nazwa, m.zrodlo, m.cel].filter(Boolean).join(" "), tekst))
    .map((m, i) => ({
      klucz: x.nazwa + "|" + i,
      komorki: {
        kontener: { tresc: linkWiersza(x.nazwa, adresKontenera(serwer, x.nazwa)) },
        podlaczone: { tresc: podlaczonyZasob(serwer, m, x.nazwa) },
        miejsce: { tresc: h("span", { klasa: "mono tabela-mono tabela-druga-linia" }, m.cel) },
        zapis: m.zapis ? "odczyt i zapis" : "tylko odczyt",
      },
    })));
}

/* Woluminy i katalogi serwera podłączone do kontenerów z wybranej grupy filtra; szukany tekst dopasowuje kontener, ścieżkę i miejsce w kontenerze.
   Dane pobierane osobnym odczytem, bo stan serwera ich nie niesie. */
function blokMontowanKontenerow(ctx, nazwy, tekst) {
  const { w, wstep } = wstepZarzadzania(ctx, "kontenery-montowania", {
    bezPolaczenia: "Woluminy i katalogi kontenerów są dostępne, gdy strona ma połączenie z usługą diagnostyki.",
    ladowanie: "Pobieram woluminy i katalogi kontenerów…", ponow: () => pobierzMontowania(ctx.nazwa),
  });
  const dane = montowaniaKontenerow(ctx.nazwa);
  const wiersze = dane ? wierszeMontowanKontenerow(ctx.nazwa, dane, nazwy, tekst) : [];
  return blok({
    klucz: "kontenery-montowania", tytul: "Woluminy i katalogi kontenerów", klasaTytulu: "k-tytul-karty",
    podtytul: "Co jest podłączone do kontenerów z listy powyżej. Ścieżkę woluminu albo katalogu otworzysz w eksploratorze.",
    akcja: dane ? h("button", { type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: "kontenery|montowania|odswiez", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.odswiezMontowania, onclick: () => pobierzMontowania(ctx.nazwa) }, w.trwa ? "Pobieram…" : "Odśwież") : null,
  }, wstep, dane ? h("div", { klucz: "lista|tabela-montowania", "data-lista": "tabela-montowania" }, tabelaStopniowa({
    id: "tabela-montowania", rejestr: "kontenery", etykieta: "Woluminy i katalogi kontenerów", start: 10, krok: 20,
    kolumny: [
      { id: "kontener", naglowek: "Kontener", glowna: true, opisRef: "kolumny.kontenery.montowanieKontener" }, { id: "podlaczone", naglowek: "Podłączone", opisRef: "kolumny.kontenery.montowaniePodlaczone" },
      { id: "miejsce", naglowek: "W kontenerze", priorytet: 2, opisRef: "kolumny.kontenery.montowanieMiejsce" }, { id: "zapis", naglowek: "Zapis", priorytet: 3, opisRef: "kolumny.kontenery.montowanieZapis" },
    ],
    wiersze, pusty: nazwy.size && !tekst ? "Żaden z tych kontenerów nie ma woluminów ani podłączonych katalogów." : "Żaden wolumin ani katalog nie pasuje do filtra.",
  })) : null);
}

export function sekcjaMontowanKontenera(ctx, c) {
  const { w, wstep } = wstepZarzadzania(ctx, "kontenery-montowania", {
    bezPolaczenia: "Woluminy i katalogi kontenera są dostępne, gdy strona ma połączenie z usługą diagnostyki.",
    ladowanie: "Pobieram woluminy i katalogi kontenera…", ponow: () => pobierzMontowania(ctx.nazwa),
  });
  const dane = montowaniaKontenerow(ctx.nazwa);
  const wpis = dane ? dane.find((x) => x.nazwa === c.nazwa) : null;
  const montowania = wpis ? wpis.montowania.filter((m) => m && typeof m === "object") : [];
  let tresc = null;
  if (dane && !wpis) tresc = h("p", { klasa: "przyciszone", klucz: "kontener|montowania|brak-danych" }, "Docker nie podał jeszcze woluminów tego kontenera. Odśwież dane.");
  else if (dane && !montowania.length) tresc = h("p", { klasa: "przyciszone", klucz: "kontener|montowania|pusty" }, "Kontener nie ma woluminów ani podłączonych katalogów.");
  else if (dane) {
    tresc = h("ul", { klasa: "kontenery-montowania", klucz: "kontener|montowania|lista" }, montowania.map((m, i) => h("li", { klasa: "kontenery-montowanie", klucz: "kontener|montowanie|" + i },
      h("p", { klasa: "kontenery-montowanie-opis" }, h("strong", null, opisMontowania(m)), " w kontenerze jako ", h("span", { klasa: "mono tabela-mono" }, m.cel), " · ", m.zapis ? "odczyt i zapis" : "tylko odczyt"),
      podlaczonyZasob(ctx.nazwa, m, c.nazwa).slice(1))));
  }
  return sekcjaSzczegolow("montowania-kontenera", "Woluminy i katalogi", wstep, tresc,
    dane ? h("p", { klucz: "kontener|montowania|odswiez" }, h("button", {
      type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.odswiezMontowania, onclick: () => pobierzMontowania(ctx.nazwa),
    }, w.trwa ? "Pobieram…" : "Odśwież")) : null);
}

function dostepneDzialaniaKontenera(c) {
  if (c.stan === "dziala") return ["restartuj-kontener", "wstrzymaj-kontener", "zatrzymaj-kontener", "usun-kontener"];
  if (c.stan === "restartuje") return ["zatrzymaj-kontener", "usun-kontener"];
  if (c.stan === "wstrzymany") return ["wznow-kontener", "zatrzymaj-kontener", "usun-kontener"];
  if (c.stan === "zatrzymany") return ["uruchom-kontener", "usun-kontener"];
  return [];
}

/* ---------- Zaznaczanie hurtowe kontenerów: każde działanie z listy dla wielu kontenerów naraz ---------- */
const SKUTKI_HURTOWE_KONTENEROW = {
  "uruchom-kontener": ["Każdy kontener zostanie uruchomiony."], "zatrzymaj-kontener": ["Każdy kontener zostanie zatrzymany; jego usługi przestaną odpowiadać."],
  "restartuj-kontener": ["Każdy kontener zostanie zatrzymany i uruchomiony od nowa; przez chwilę nie odpowiada."], "wstrzymaj-kontener": ["Procesy każdego kontenera zostaną zamrożone (pauza)."],
  "wznow-kontener": ["Zamrożone kontenery wrócą do pracy."], "usun-kontener": ["Każdy kontener zostanie zatrzymany i usunięty; obraz i woluminy nazwane zostają."],
};

function zaznaczanieKontenerow(serwer) {
  return {
    nazwa: "kontenery", etykieta: (c) => c.nazwa,
    dostepny: (c) => (dostepneDzialaniaKontenera(c).length ? true : "Kontener jest w stanie, w którym strona nie oferuje działań."),
    akcje: Object.keys(DZIALANIA_KONTENEROW).map((a) => ({
      id: a, tekst: DZIALANIA_KONTENEROW[a].tekst, niszczaca: a === "usun-kontener" || a === "zatrzymaj-kontener", rownolegle: 3,
      tytul: DZIALANIA_KONTENEROW[a].tekst + " — zaznaczone kontenery", przycisk: DZIALANIA_KONTENEROW[a].tekst, pytanie: DZIALANIA_KONTENEROW[a].tekst + " na serwerze " + serwer,
      opis: OPISY.zarzadzanie.przyciski[DZIALANIA_KONTENEROW[a].opisRef] || DZIALANIA_KONTENEROW[a].tekst, ryzyko: a === "uruchom-kontener" || a === "wznow-kontener" ? "niskie" : (poz) => (poz.some((e) => e.dane.krytyczny) ? "wysokie" : "srednie"),
      coSieStanie: SKUTKI_HURTOWE_KONTENEROW[a], cofniecie: a === "usun-kontener" ? "Nie. Usunięty kontener trzeba utworzyć od nowa (np. docker compose up)." : "Tak: odwrotnym działaniem z tej samej listy.",
      dostepnaDla: (el) => (dostepneDzialaniaKontenera(el.dane).includes(a) ? true : "Nie dotyczy kontenera w stanie „" + (STANY_KONTENEROW[el.dane.stan] || [null, tekstLub(el.dane.stan, "?")])[1].toLowerCase() + "”."),
      wykonaj: (el) => wykonajNaprawe(serwer, a, { kontener: el.dane.nazwa }),
    })),
  };
}

function przyciskKontenera(c, akcja, ctx, opcje) {
  const o = opcje || {};
  const d = DZIALANIA_KONTENEROW[akcja];
  return przyciskAkcji({
    klucz: "kontenery|" + c.nazwa + "|" + akcja + (o.duzy ? "|duzy" : ""), tekst: d.tekst, maly: !o.duzy, wSiatce: !o.duzy, wariant: o.duzy ? (d.niebezpieczne ? "przycisk-niebezpieczny" : "przycisk-obrys") : null,
    zwarty: o.zwarty, ikona: o.zwarty ? d.ikona : null,
    dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: d.etykieta + c.nazwa + " na serwerze " + ctx.nazwa,
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski[d.opisRef],
    dziala: () => otworzOknoAkcji(kontekstZarzadzania(akcja, ctx.nazwa, { kontener: c.nazwa }, "Kontenery", [["Serwer", ctx.nazwa], ["Kontener", c.nazwa], ["Obraz", tekstLub(c.obraz, "—")]])),
  });
}

function przyciskiKontenera(c, ctx) {
  const akcje = dostepneDzialaniaKontenera(c);
  if (!akcje.length) return h("span", { klasa: "przyciszone", klucz: "kontenery|" + c.nazwa + "|brak", opis: "Kontener jest w stanie, w którym ta strona nie oferuje działań." }, "—");
  return h("span", { klasa: "przycisk-grupa tabela-grupa-akcji", klucz: "kontenery|" + c.nazwa + "|grupa" }, akcje.map((a) => przyciskKontenera(c, a, ctx, { zwarty: true })));
}

export function panelKontenera(c, ctx) {
  const akcje = dostepneDzialaniaKontenera(c);
  if (!akcje.length) return { blokada: "Kontener jest w nietypowym stanie, więc ta strona nie oferuje na nim działań.", zamiast: "Sprawdź jego stan w terminalu serwera." };
  const dziala = c.stan === "dziala";
  const wstrzymany = c.stan === "wstrzymany";
  const krytyczny = !!c.krytyczny;
  const dopisek = krytyczny ? " To kontener krytyczny (baza danych, poczta albo serwer HTTPS): okno potwierdzenia opisze skutek." : "";
  const zdanie = dziala ? "Możesz wstrzymać, zatrzymać albo uruchomić ponownie ten kontener, a także usunąć go (zostanie najpierw zatrzymany)."
    : (wstrzymany ? "Kontener jest wstrzymany: możesz go wznowić, zatrzymać albo usunąć." : "Możesz uruchomić ten kontener albo usunąć go na dobre.");
  const usuniecie = "Usunięcia nie da się cofnąć: kontener trzeba utworzyć od nowa z obrazu, a pliki zapisane tylko w nim przepadają.";
  return {
    zdanie: zdanie + dopisek,
    ryzyko: krytyczny && (dziala || wstrzymany || c.stan === "restartuje") ? { poziom: "wysokie", powod: "Inne usługi korzystają z tego kontenera i po jego wstrzymaniu, zatrzymaniu, restarcie albo usunięciu stracą połączenie." }
      : (dziala || wstrzymany || c.stan === "restartuje") ? { poziom: "srednie", powod: "Wstrzymanie, zatrzymanie, restart i usunięcie przerywają pracę usługi w kontenerze; inne kontenery tego samego projektu mogą od niego zależeć." }
        : { poziom: "srednie", powod: "Uruchomienie jest bezpieczne, ale usunięcie kasuje kontener razem z plikami zapisanymi tylko w nim." },
    cofniecie: dziala ? "Wstrzymanie cofa „Wznów”, zatrzymanie „Uruchom”; dane w woluminach zostają. " + usuniecie
      : (wstrzymany ? "Wznowienie wraca do pracy od miejsca wstrzymania. " + usuniecie : "Uruchomienie można cofnąć zatrzymaniem. " + usuniecie),
    przyciski: akcje.map((a) => przyciskKontenera(c, a, ctx, { duzy: true })), blokadaNapraw: ctx.blokada,
  };
}

export function dziennikKontenera(serwer, nazwa) {
  const klucz = serwer + "|kontener|" + nazwa;
  return { w: wpisZarzadzania(klucz), f: formularzZarzadzania("dziennik-kontenera|" + klucz, FORMULARZ_DZIENNIKA_KONTENERA), klucz };
}

export function pobierzDziennikKontenera(serwer, nazwa) {
  const { w, f, klucz } = dziennikKontenera(serwer, nazwa);
  if (w.trwa) return;
  const parametry = { kontener: nazwa, wiersze: Number(f.wiersze) };
  if (f.szukaj.trim()) parametry.szukaj = f.szukaj.trim();
  pobierzOdczytZarzadzania(serwer, "kontener-dziennik", parametry, klucz);
}

export function sekcjaDziennikaKontenera(ctx, c) {
  const { w, f } = dziennikKontenera(ctx.nazwa, c.nazwa);
  const wiersze = w.dane ? tablica(w.dane.wiersze) : [];
  let tresc;
  if (app.tryb !== "na-zywo") tresc = pustyKomunikat("Dziennik kontenera jest dostępny, gdy strona ma połączenie z usługą diagnostyki.", "info");
  else if (!w.dane) tresc = w.blad ? komunikat("uwaga", w.blad) : h("p", { klasa: "ladowanie", rola: "status", klucz: "kontener|dziennik|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram dziennik kontenera…");
  else if (!wiersze.length) tresc = h("p", { klasa: "przyciszone", klucz: "kontener|dziennik|pusty" }, f.szukaj.trim() ? "Żaden wiersz dziennika nie zawiera tego tekstu." : "Dziennik kontenera jest pusty.");
  else {
    tresc = h("pre", { klasa: "blok-polecenia dziennik-zadania", tabindex: "0", rola: "region", "aria-label": "Wiersze dziennika kontenera " + c.nazwa, klucz: "kontener|dziennik|wiersze" }, wiersze.map((x, i) => h("span", {
      klasa: ["dziennik-zadania-wiersz", x.strumien === "stderr" && "tekst-uwaga"], klucz: "kontener|wiersz|" + i,
    }, (godzina(x.czas, true) || "—") + (x.strumien === "stderr" ? "  [błędy] " : "  ") + tekstLub(x.tekst, ""))));
  }
  return sekcjaSzczegolow("dziennik-kontenera", "Dziennik kontenera",
    h("form", {
      klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "kontener|dziennik|formularz",
      onsubmit: (e) => { e.preventDefault(); pobierzDziennikKontenera(ctx.nazwa, c.nazwa); },
    },
    poleWyboru({ klucz: "wiersze-dziennika-kontenera", etykieta: "Liczba wierszy", wartosc: f.wiersze, opis: OPISY.zarzadzanie.pola.wierszeDziennikaKontenera, opcje: WIERSZE_DZIENNIKA_KONTENERA, zmiana: (v) => { f.wiersze = v; } }),
    poleTekstowe({ klucz: "szukaj-dziennika-kontenera", etykieta: "Szukany tekst", wartosc: f.szukaj, maks: 100, opis: OPISY.zarzadzanie.pola.szukajDziennikaKontenera, zmiana: (v) => { f.szukaj = v; } }),
    h("button", { type: "submit", klasa: "przycisk tabela-przycisk przycisk-obrys", klucz: "kontener|dziennik|pobierz", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.pobierzDziennikKontenera }, w.trwa ? "Pobieram…" : "Pobierz dziennik")),
    tresc);
}
