import { dataGodzina, ilosc, liczbaLub, tablica, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { drugaLinia } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { blok } from "../blok/blok.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { kontekstAkcjiSerwera } from "../maszyny/maszyny.js";
import { odczytyNaZadanieDostepne, pobierzStroneOdczytu, stronaOdczytu } from "../kopie/kopie.js";
import { formularzZarzadzania, poleTekstowe } from "../../wspolne/zarzadzanie.js";
import { faktySzczegolow } from "../szczegoly/szczegoly.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";

/* ---------- Aktualizacje systemu ---------- */
const ETYKIETY_ZADANIA_AKTUALIZACJI = { sprawdz: "Sprawdzanie aktualizacji", bezpieczenstwa: "Instalacja poprawek bezpieczeństwa", wszystkie: "Instalacja wszystkich aktualizacji" };

const STANY_ZADANIA_AKTUALIZACJI = { trwa: ["info", "Trwa"], gotowe: ["ok", "Gotowe"], blad: ["krytyczne", "Błąd"] };

const WYNIKI_AUTOMATYCZNYCH_AKTUALIZACJI = { zainstalowano: "Zainstalowano poprawki", "nic-do-zrobienia": "Nic do zainstalowania", blad: "Zakończył się błędem" };

export const AKCJE_AKTUALIZACJI = ["sprawdz-aktualizacje", "aktualizuj-bezpieczenstwa", "aktualizuj-wszystkie"];

const KOMUNIKAT_ZAJETEGO_APT = "Trwa inna instalacja, spróbuj za kilka minut.";

export function aktualizacjeSerwera(st) {
  const a = st && st.aktualizacje;
  return a && typeof a === "object" ? a : null;
}

export function liczbyAktualizacji(a) {
  const l = a && a.liczby && typeof a.liczby === "object" ? a.liczby : {};
  return {
    wszystkie: liczbaLub(l.wszystkie, 0), bezpieczenstwa: liczbaLub(l.bezpieczenstwa, 0), wstrzymane: liczbaLub(l.wstrzymane, 0),
    znane: typeof l.wszystkie === "number" && typeof l.bezpieczenstwa === "number",
  };
}

function zadanieAktualizacji(a) {
  const z = a && a.zadanie && typeof a.zadanie === "object" ? a.zadanie : {};
  return {
    stan: STANY_ZADANIA_AKTUALIZACJI[z.stan] ? z.stan : "brak", rodzaj: z.rodzaj, start: z.start, koniec: z.koniec, przyczyna: tekstLub(z.przyczyna, null),
    wiersze: tablica(z.wiersze).filter((w) => typeof w === "string"),
  };
}

function restartAktualizacji(a) {
  const r = a && a.restart && typeof a.restart === "object" ? a.restart : {};
  return { potrzebny: r.potrzebny === true, od: r.od, pakiety: tablica(r.pakiety).filter((x) => typeof x === "string") };
}

export function ocenaObszaruAktualizacje(ctx) {
  const a = aktualizacjeSerwera(ctx.st);
  if (!a) return { poziom: "neutralna", fakt: "Brak danych o aktualizacjach" };
  if (a.dostepne === false) return { poziom: "neutralna", fakt: "Nie udało się odczytać" };
  if (!a.zmierzono) return { poziom: "neutralna", fakt: "Sprawdzam aktualizacje" };
  const l = liczbyAktualizacji(a);
  const r = restartAktualizacji(a);
  const ostrzezenia = alarmyPosortowane(ctx.st).filter((x) => x.obszar === "aktualizacje");
  const poziom = ostrzezenia.length ? "uwaga" : (l.bezpieczenstwa || r.potrzebny ? "info" : "ok");
  const fakt = [l.bezpieczenstwa ? ilosc(l.bezpieczenstwa, "poprawka bezpieczeństwa", "poprawki bezpieczeństwa", "poprawek bezpieczeństwa") : "Brak poprawek bezpieczeństwa", r.potrzebny ? "czeka restart" : null].filter(Boolean).join(", ");
  let znacznik = null;
  if (l.bezpieczenstwa) znacznik = { tekst: String(l.bezpieczenstwa), poziom: "uwaga", etykieta: ilosc(l.bezpieczenstwa, "poprawka bezpieczeństwa czeka", "poprawki bezpieczeństwa czekają", "poprawek bezpieczeństwa czeka") };
  else if (r.potrzebny) znacznik = { tekst: "!", poziom: "uwaga", etykieta: "Serwer czeka na ponowne uruchomienie" };
  return { poziom, fakt, znacznik };
}

function plakietkaPakietu(p) {
  if (p.reczne) return plakietka("uwaga", "Wstrzymana ręcznie", "Aktualizacje tego pakietu zostały wstrzymane. Zdejmij wstrzymanie, żeby znów go aktualizować.");
  if (p.wstrzymany) return plakietka("neutralna", "Wstrzymana", p.powod_wstrzymania === "zaleznosci" ? "Apt wstrzymał tę aktualizację z powodu zależności między pakietami." : "Ubuntu wydaje tę aktualizację stopniowo. Ten serwer dostanie ją później.");
  if (p.bezpieczenstwa) return plakietka("uwaga", "Bezpieczeństwo", "Poprawka bezpieczeństwa z archiwum " + tekstLub(p.archiwum, "security") + ".");
  if (p.nowy) return plakietka("info", "Nowy pakiet", "Pakiet potrzebny do aktualizacji, który nie jest jeszcze zainstalowany.");
  return plakietka("neutralna", "Zwykła", "Zwykła aktualizacja bez znaczenia dla bezpieczeństwa.");
}

function wersjaPakietu(p) {
  if (!p.nowa) return null;
  return h("span", { klasa: "mono tabela-mono" }, p.nowy || !p.obecna ? p.nowa : p.obecna + " → " + p.nowa);
}

function przyciskiAktualizacji(ctx, a) {
  const l = liczbyAktualizacji(a);
  const z = zadanieAktualizacji(a);
  const zajety = !!(a.apt && a.apt.zajety === true);
  const blokadaInstalacji = ctx.blokada || (z.stan === "trwa" ? "Trwa instalacja aktualizacji. Poczekaj, aż się skończy." : null) || (zajety ? KOMUNIKAT_ZAJETEGO_APT : null);
  const listaNieznana = l.znane ? null : "Nie udało się odczytać listy aktualizacji. Użyj „Sprawdź teraz”.";
  const przycisk = (akcja, tekst, opis, blokada, wariant) => przyciskAkcji({
    klucz: "aktualizacje|" + akcja, tekst, maly: false, wariant, dostepna: !blokada, powodBlokady: blokada, opis: blokada ? "Niedostępne: " + blokada : opis,
    etykietaDostepna: tekst + " na serwerze " + ctx.nazwa, dziala: () => otworzOknoAkcji(kontekstAkcjiSerwera(akcja, ctx.nazwa)),
  });
  return h("div", { klasa: "przycisk-rzad", klucz: "przyciski-aktualizacji" },
    przycisk("aktualizuj-bezpieczenstwa", "Zainstaluj poprawki bezpieczeństwa", "Instaluje w tle tylko poprawki bezpieczeństwa, tak jak robi to co noc system.",
      blokadaInstalacji || listaNieznana || (l.bezpieczenstwa === 0 ? "Nie ma poprawek bezpieczeństwa do zainstalowania." : null), null),
    przycisk("aktualizuj-wszystkie", "Zainstaluj wszystkie", "Instaluje w tle wszystkie czekające aktualizacje. Nic nie jest usuwane.",
      blokadaInstalacji || listaNieznana || (l.wszystkie === 0 ? "Nie ma aktualizacji do zainstalowania." : null), "przycisk-obrys"),
    przycisk("sprawdz-aktualizacje", "Sprawdź teraz", "Pobiera aktualną listę pakietów i odświeża tę stronę. Niczego nie instaluje.", blokadaInstalacji, "przycisk-obrys"),
    przycisk("restart-serwera", "Uruchom ponownie serwer", OPISY.naprawyRodzaje["restart-serwera"],
      ctx.blokada || (z.stan === "trwa" ? "Trwa instalacja aktualizacji. Poczekaj, aż się skończy." : null) || (zajety ? KOMUNIKAT_ZAJETEGO_APT : null), "przycisk-niebezpieczny"));
}

function blokZadaniaAktualizacji(z) {
  if (z.stan === "brak") return null;
  const [poziom, tekst] = STANY_ZADANIA_AKTUALIZACJI[z.stan];
  const kiedy = z.stan === "trwa" ? "od " + (wiekOd(z.start) || "chwili") : (dataGodzina(z.koniec) || null);
  return blok({ klucz: "zadanie-aktualizacji", tytul: ETYKIETY_ZADANIA_AKTUALIZACJI[z.rodzaj] || "Ostatnie zadanie", klasaTytulu: "k-tytul-karty" },
    h("p", { klasa: "aktualizacje-stan-zadania", klucz: "stan-zadania" }, plakietka(poziom, tekst), kiedy ? h("span", { klasa: "przyciszone" }, kiedy) : null),
    z.stan === "blad" && z.przyczyna ? komunikat("krytyczne", z.przyczyna) : null,
    z.wiersze.length ? h("pre", { klasa: "dziennik-zadania mono tabela-mono", klucz: "dziennik-zadania", rola: "log", etykieta: "Ostatnie wiersze dziennika instalacji" }, z.wiersze.join("\n")) : h("p", { klasa: "przyciszone", klucz: "dziennik-zadania-pusty" }, "Dziennik instalacji jest jeszcze pusty."));
}

/* ---------- Aktualizacje: wstrzymanie pakietów i historia instalacji, przedrostki klas „wstrzymane-pakiety-” i „historia-apt-” ----------
   Wstrzymanie to apt-mark hold (akcje wstrzymaj-pakiet i zdejmij-wstrzymanie-pakietu, każda z oknem potwierdzenia); historia pochodzi z dzienników
   apt (odczyt aktualizacje-historia) i jest pobierana po kliknięciu.
   Etap 16 (komponenty): blok przechodzi do modułu „aktualizacje-wstrzymanie”. Wywołuje go trescAktualizacje (tabela pakietów, blokWstrzymanychPakietow,
   blokHistoriiApt); korzysta z przyciskAkcji, otworzOknoAkcji, poleTekstowe, formularzZarzadzania, stronaOdczytu i pobierzStroneOdczytu. */
const WZOR_NAZWY_PAKIETU = /^[a-z0-9][a-z0-9+.-]{1,100}$/;

const LICZBA_WPISOW_HISTORII_APT = 25;

const PAKIETOW_W_WIERSZU_HISTORII = 6;

const DZIALANIA_HISTORII_APT = {
  instalacja: "Zainstalowano", aktualizacja: "Zaktualizowano", "ponowna-instalacja": "Zainstalowano ponownie", "obnizenie-wersji": "Obniżono wersję",
  usuniecie: "Usunięto", "usuniecie-z-ustawieniami": "Usunięto razem z ustawieniami",
};

const KONTEKSTY_WSTRZYMANIA = {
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

Object.assign(OPISY.kolumny.aktualizacje, {
  wstrzymanie: "Wstrzymany pakiet zostaje w obecnej wersji, także podczas automatycznych aktualizacji. Wymaga potwierdzenia.",
});

const OPIS_POLA_PAKIETU = "Dokładna nazwa zainstalowanego pakietu, np. nginx. Małe litery, cyfry oraz znaki + . -.";

function kontekstWstrzymania(akcja, serwer, pakiet) {
  return Object.assign({ serwer, akcja, cel: { pakiet }, kicker: "Aktualizacje", tytulSukcesu: "Gotowe", tytulBledu: "Nie wykonano", fakty: [["Serwer", serwer], ["Pakiet", pakiet]], ostrzezenia: [] }, KONTEKSTY_WSTRZYMANIA[akcja]);
}

function blokadaZmianyPakietow(ctx, a) {
  const z = zadanieAktualizacji(a);
  if (ctx.blokada) return ctx.blokada;
  if (z.stan === "trwa") return "Trwa instalacja aktualizacji. Poczekaj, aż się skończy.";
  return a.apt && a.apt.zajety === true ? KOMUNIKAT_ZAJETEGO_APT : null;
}

function przyciskWstrzymaniaPakietu(ctx, a, nazwa, wstrzymany, wSiatce) {
  const blokada = blokadaZmianyPakietow(ctx, a);
  const tekst = wstrzymany ? "Zdejmij wstrzymanie" : "Wstrzymaj";
  return przyciskAkcji({
    klucz: "aktualizacje|wstrzymanie|" + nazwa, tekst, maly: true, wSiatce, dostepna: !blokada, powodBlokady: blokada,
    etykietaDostepna: tekst + " pakietu " + nazwa + " na serwerze " + ctx.nazwa,
    opis: blokada ? "Niedostępne: " + blokada : (wstrzymany ? "Pakiet znów będzie aktualizowany. Wymaga potwierdzenia." : "Pakiet zostanie w obecnej wersji, także podczas automatycznych aktualizacji. Wymaga potwierdzenia."),
    dziala: () => otworzOknoAkcji(kontekstWstrzymania(wstrzymany ? "zdejmij-wstrzymanie-pakietu" : "wstrzymaj-pakiet", ctx.nazwa, nazwa)),
  });
}

function komorkaWstrzymaniaPakietu(ctx, a, p) {
  return p.nowy ? "—" : przyciskWstrzymaniaPakietu(ctx, a, p.nazwa, p.reczne === true, true);
}

function powodBlokadyWstrzymania(ctx, a, nazwa, wstrzymane) {
  const blokada = blokadaZmianyPakietow(ctx, a);
  if (blokada) return blokada;
  if (!nazwa) return "Wpisz nazwę pakietu.";
  if (!WZOR_NAZWY_PAKIETU.test(nazwa)) return "Nazwa pakietu jest niepoprawna: małe litery, cyfry oraz znaki + . -.";
  return wstrzymane.includes(nazwa) ? "Ten pakiet jest już wstrzymany." : null;
}

function blokWstrzymanychPakietow(ctx, a) {
  const wstrzymane = tablica(a.wstrzymane_recznie).filter((x) => typeof x === "string");
  const f = formularzZarzadzania("wstrzymanie-pakietu|" + ctx.nazwa, { nazwa: "" });
  const nazwa = f.nazwa.trim();
  const powod = powodBlokadyWstrzymania(ctx, a, nazwa, wstrzymane);
  return blok({ klucz: "wstrzymane-pakiety", tytul: "Pakiety wstrzymane ręcznie", klasaTytulu: "k-tytul-karty", podtytul: "Wstrzymany pakiet zostaje w obecnej wersji: nie aktualizuje go ani ta strona, ani automatyczne aktualizacje." },
    a.wstrzymane_odczytane === false ? komunikat("uwaga", "Nie udało się odczytać listy pakietów wstrzymanych ręcznie. Spróbuj „Sprawdź teraz”.") : null,
    wstrzymane.length
      ? h("ul", { klasa: "aktualizacje-wstrzymane-pakiety-lista", klucz: "wstrzymane-pakiety-lista" }, wstrzymane.map((n) => h("li", { klasa: "aktualizacje-wstrzymane-pakiety-element", klucz: "wstrzymane|" + n },
        h("span", { klasa: "mono tabela-mono" }, n), przyciskWstrzymaniaPakietu(ctx, a, n, true, false))))
      : (a.wstrzymane_odczytane === false ? null : pustyKomunikat("Żaden pakiet nie jest wstrzymany ręcznie.", "info")),
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "wstrzymanie-pakietu|formularz", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "pakiet-do-wstrzymania", etykieta: "Wstrzymaj kolejny pakiet", wartosc: f.nazwa, maks: 101, opis: OPIS_POLA_PAKIETU, zmiana: (v) => { f.nazwa = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "aktualizacje|wstrzymanie|nowe", tekst: "Wstrzymaj pakiet", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Wstrzymaj pakiet " + nazwa + " na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : "Pakiet zostanie w obecnej wersji. Wymaga potwierdzenia.",
        dziala: () => otworzOknoAkcji(kontekstWstrzymania("wstrzymaj-pakiet", ctx.nazwa, nazwa)),
      })));
}

function opisDzialaniaHistoriiApt(d) {
  const nazwy = tablica(d.pakiety).map((p) => p && p.nazwa).filter((n) => typeof n === "string");
  const liczba = liczbaLub(d.liczba, nazwy.length);
  const reszta = liczba - Math.min(nazwy.length, PAKIETOW_W_WIERSZU_HISTORII);
  return (DZIALANIA_HISTORII_APT[d.rodzaj] || "Zmieniono") + " " + ilosc(liczba, "pakiet", "pakiety", "pakietów") + ": " + nazwy.slice(0, PAKIETOW_W_WIERSZU_HISTORII).join(", ") + (reszta > 0 ? " i " + reszta + " innych" : "");
}

function wierszHistoriiApt(w, i) {
  const kto = w.automatyczne ? "Automatyczna aktualizacja" : (typeof w.konto === "string" && w.konto ? w.konto.replace(/\s*\(\d+\)$/, "") : "System");
  const dzialania = tablica(w.dzialania).filter((d) => d && typeof d === "object");
  return h("tr", { klucz: "historia-apt|" + i + "|" + w.start },
    h("td", null, dataGodzina(w.start) || "—"),
    h("td", null, kto, w.polecenie ? h("span", { klasa: "tabela-druga-linia mono tabela-mono aktualizacje-historia-apt-polecenie" }, w.polecenie) : null),
    h("td", null, dzialania.length ? dzialania.map((d, j) => h("span", { klasa: "aktualizacje-historia-apt-zmiana", klucz: "historia-apt|" + i + "|d|" + j }, opisDzialaniaHistoriiApt(d))) : "Bez zmian w pakietach"),
    h("td", null, w.blad ? plakietka("krytyczne", "Błąd", w.blad) : plakietka("ok", "Wykonano")));
}

function wczytajHistorieApt(serwer, dolacz) {
  const f = formularzZarzadzania("historia-apt|" + serwer, { szukaj: "", zastosowany: null });
  const strona = stronaOdczytu(serwer + "|historia-apt");
  if (strona.trwa) return;
  if (!dolacz) { strona.wpisy = []; strona.razem = null; }
  pobierzStroneOdczytu(serwer, "aktualizacje-historia", strona, { pakiet: f.zastosowany || "", ilosc: LICZBA_WPISOW_HISTORII_APT, przesuniecie: dolacz ? strona.wpisy.length : 0 },
    { pole: "wpisy", klucz: (x) => JSON.stringify(x) });
}

function blokHistoriiApt(ctx) {
  const f = formularzZarzadzania("historia-apt|" + ctx.nazwa, { szukaj: "", zastosowany: null });
  const strona = stronaOdczytu(ctx.nazwa + "|historia-apt");
  const opis = "Co i kiedy zainstalowano, zaktualizowano albo usunięto na tym serwerze, według dzienników apt.";
  if (!odczytyNaZadanieDostepne()) return blok({ klucz: "historia-apt", tytul: "Historia instalacji", klasaTytulu: "k-tytul-karty", podtytul: opis }, pustyKomunikat("Historia instalacji jest dostępna po połączeniu z usługą diagnostyki.", "info"));
  if (f.zastosowany === null) {
    return blok({ klucz: "historia-apt", tytul: "Historia instalacji", klasaTytulu: "k-tytul-karty", podtytul: opis },
      h("button", { type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", klucz: "historia-apt-pokaz", onclick: () => { f.zastosowany = ""; wczytajHistorieApt(ctx.nazwa, false); } }, "Pokaż historię instalacji"));
  }
  const filtr = h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "historia-apt|filtr", "aria-label": "Szukanie w historii instalacji",
    onsubmit: (e) => { e.preventDefault(); if (strona.trwa) return; f.zastosowany = f.szukaj.trim(); wczytajHistorieApt(ctx.nazwa, false); } },
  poleTekstowe({ klucz: "historia-apt-szukaj", etykieta: "Szukaj pakietu", wartosc: f.szukaj, maks: 100, podpowiedz: "Część nazwy pakietu. Puste pole pokazuje całą historię.", zmiana: (v) => { f.szukaj = v; } }),
  h("div", { klasa: "przycisk-rzad", klucz: "historia-apt|filtr-przyciski" },
    h("button", { type: "submit", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", "aria-disabled": strona.trwa ? "true" : null }, "Szukaj"),
    f.zastosowany ? h("button", { type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", onclick: () => { f.szukaj = ""; f.zastosowany = ""; wczytajHistorieApt(ctx.nazwa, false); } }, "Wyczyść szukanie") : null));
  let tresc;
  if (strona.blad && !strona.wpisy.length) {
    tresc = komunikat("uwaga", strona.blad, h("button", { type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", onclick: () => wczytajHistorieApt(ctx.nazwa, false) }, "Spróbuj ponownie"));
  } else if (strona.razem === null) {
    tresc = h("p", { klasa: "ladowanie", rola: "status", klucz: "historia-apt-ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję historię instalacji…");
  } else if (!strona.wpisy.length) {
    tresc = pustyKomunikat(f.zastosowany ? "Żaden wpis historii nie dotyczy pakietu o tej nazwie." : "Dziennik apt nie ma jeszcze żadnych wpisów.", "info");
  } else {
    const wiecej = strona.wpisy.length < strona.razem;
    tresc = [
      h("div", { klasa: "tabela-plikow-ramka", klucz: "historia-apt|ramka", tabindex: "0", rola: "group", "aria-label": "Historia instalacji" }, h("table", { klasa: "tabela-plikow" },
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Kiedy"), h("th", { scope: "col" }, "Kto"), h("th", { scope: "col" }, "Co się zmieniło"), h("th", { scope: "col" }, "Wynik"))),
        h("tbody", null, strona.wpisy.map(wierszHistoriiApt)))),
      h("p", { klasa: "przyciszone", klucz: "historia-apt|licznik" }, "Pokazano " + strona.wpisy.length + " z " + strona.razem + (f.zastosowany ? " wpisów z tym pakietem." : " wpisów.")),
      strona.blad ? komunikat("uwaga", strona.blad) : null,
      wiecej ? h("button", { type: "button", klasa: "przycisk tabela-przycisk formularz-zarzadzania-przycisk przycisk-obrys przycisk-maly", klucz: "historia-apt-starsze", disabled: strona.trwa ? true : null, onclick: () => wczytajHistorieApt(ctx.nazwa, true) }, strona.trwa ? "Wczytuję…" : "Pokaż starsze wpisy") : null,
    ];
  }
  return blok({ klucz: "historia-apt", tytul: "Historia instalacji", klasaTytulu: "k-tytul-karty", podtytul: opis }, filtr, tresc);
}

export function trescAktualizacje(ctx) {
  const a = aktualizacjeSerwera(ctx.st);
  if (!a) return { statystyki: [], tresc: [pustyKomunikat("Brak danych o aktualizacjach.", "info")] };
  const brak = niedostepna(a);
  if (!brak && !a.zmierzono) return { statystyki: [], tresc: [h("p", { klasa: "ladowanie", rola: "status", klucz: "ladowanie-aktualizacji" }, h("span", { klasa: "ladowanie-kolko" }), "Sprawdzam, czy są aktualizacje…")] };
  const l = liczbyAktualizacji(a);
  const r = restartAktualizacji(a);
  const z = zadanieAktualizacji(a);
  const alarmy = alarmyPosortowane(ctx.st).filter((x) => x.obszar === "aktualizacje");
  const pakiety = tablica(a.pakiety).filter((p) => p && typeof p === "object" && typeof p.nazwa === "string");
  const auto = a.automatyczne && typeof a.automatyczne === "object" ? a.automatyczne : {};
  const fakty = faktySzczegolow([
    ["Ostatni przebieg", auto.ostatni_przebieg ? dataGodzina(auto.ostatni_przebieg) : "Brak wpisów"],
    ["Wynik", WYNIKI_AUTOMATYCZNYCH_AKTUALIZACJI[auto.wynik] || null],
    ["Ostatnia instalacja", auto.ostatnia_instalacja ? dataGodzina(auto.ostatnia_instalacja) + ", " + ilosc(liczbaLub(auto.ostatnia_instalacja_pakietow, 0), "pakiet", "pakiety", "pakietów") : null],
    ["Lista pakietów sprawdzona", a.listy_sprawdzono ? dataGodzina(a.listy_sprawdzono) : null],
  ]);
  return {
    statystyki: brak ? [] : [
      { etykieta: "Bezpieczeństwa", wartosc: String(l.bezpieczenstwa), opis: "Poprawki bezpieczeństwa czekające na instalację." },
      { etykieta: "Wszystkie", wartosc: String(l.wszystkie), kontekst: l.wstrzymane ? "i " + ilosc(l.wstrzymane, "wstrzymana", "wstrzymane", "wstrzymanych") : null, opis: "Wszystkie aktualizacje gotowe do instalacji. Wstrzymane przez Ubuntu nie są liczone." },
      { etykieta: "Restart", wartosc: r.potrzebny ? "Potrzebny" : "Nie", slowna: true, kontekst: r.potrzebny && r.od ? "od " + dataGodzina(r.od) : null, opis: "Po aktualizacji jądra i niektórych bibliotek serwer musi zostać uruchomiony ponownie, żeby zacząć używać nowych wersji." },
    ],
    tresc: [
      notatkaNapraw(ctx),
      alarmy.length ? h("ul", { klasa: "alarmy", klucz: "alarmy-aktualizacji" }, alarmy.map((x, i) => kartaAlarmu(x, ctx.nazwa, ctx.st, { pozycja: i }))) : null,
      brak,
      r.potrzebny ? komunikat("uwaga", "Serwer czeka na ponowne uruchomienie" + (r.od ? " od " + dataGodzina(r.od) : "") + ".", r.pakiety.length ? h("p", { klasa: "k-maly formularz-zarzadzania-k-maly" }, "Powód: " + r.pakiety.join(", ") + ".") : null) : null,
      blok({ klucz: "dzialania-aktualizacji", tytul: "Działania", klasaTytulu: "k-tytul-karty" }, przyciskiAktualizacji(ctx, a)),
      blokZadaniaAktualizacji(z),
      brak ? null : blok({ klucz: "pakiety-aktualizacji", tytul: "Pakiety do aktualizacji", klasaTytulu: "k-tytul-karty" },
        h("div", { klucz: "lista|tabela-aktualizacje", "data-lista": "tabela-aktualizacje" }, tabelaStopniowa({
          id: "tabela-aktualizacje", rejestr: "aktualizacje", etykieta: "Pakiety do aktualizacji", start: 15, krok: 25,
          kolumny: [{ id: "nazwa", naglowek: "Pakiet", glowna: true }, { id: "wersja", naglowek: "Wersja", priorytet: 2 }, { id: "rodzaj", naglowek: "Rodzaj" }, { id: "wstrzymanie", naglowek: "Wstrzymanie", akcja: true }],
          wiersze: pakiety.map((p) => ({
            klucz: p.nazwa,
            komorki: { nazwa: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, p.nazwa), drugaLinia(tekstLub(p.archiwum, null), true)] }, wersja: wersjaPakietu(p), rodzaj: { tresc: plakietkaPakietu(p) }, wstrzymanie: { tresc: komorkaWstrzymaniaPakietu(ctx, a, p) } },
          })),
          pusty: "Wszystko jest zaktualizowane.",
        })),
        a.obcieto ? h("p", { klasa: "przyciszone", klucz: "obcieto-aktualizacji" }, "Lista jest skrócona do " + pakiety.length + " pakietów.") : null),
      Array.isArray(a.wstrzymane_recznie) ? blokWstrzymanychPakietow(ctx, a) : null,
      blokHistoriiApt(ctx),
      blok({ klucz: "automatyczne-aktualizacje", tytul: "Automatyczne aktualizacje", klasaTytulu: "k-tytul-karty" }, fakty || pustyKomunikat("Brak danych o automatycznych aktualizacjach.", "info")),
    ],
  };
}
