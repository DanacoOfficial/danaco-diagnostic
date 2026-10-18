import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, procent, tablica, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresKontModelu, adresObszaru } from "../../wspolne/trasy.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { pobierzZasob, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { ladowanie } from "../../wspolne/elementy-config.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { blok } from "../blok/blok.js";
import { tabela } from "../tabela/tabela.js";
import { plakietka } from "../plakietka/plakietka.js";
import { komunikat } from "../komunikat/komunikat.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { adresTerminala } from "../terminal/terminal.js";
import { kluczTokenowGithub } from "./uwierzytelnienia-ladowanie.js";

/* ---------- Uwierzytelnienia (pakiet na żądanie „obszary”): klucze dostępu (tokeny) i klucze SSH GitHuba serwera ze sprawdzeniem ważności (odczyt
   „tokeny-github”, bez wartości) i konta modelu (GET /api/model-accounts: stan, zużycie, pomiar akcją model-account-check; odnowienie klucza dostępu
   i przypięcie konta w widoku Konta modelu, przez istniejące okno z hasłem). Klasy z przedrostkiem „uwierzytelnienia-”. ---------- */
const STANY_TOKENOW = { wazny: ["ok", "Ważny"], niewazny: ["krytyczne", "Nieważny"], blad: ["uwaga", "Błąd sprawdzenia"], nieznany: ["neutralna", "Nie sprawdzono"] };
// Rodzaj z zaplecza (pole `rodzaj` odczytu) → nazwa dla właściciela bez słowa „token” (decyzja D-35); nieznany rodzaj pokazuje się bez zmian.
const ETYKIETY_RODZAJU = {
  "token klasyczny": "klucz dostępu (klasyczny)", "token drobnoziarnisty": "klucz dostępu (drobnoziarnisty)", "token OAuth": "klucz dostępu z logowania OAuth",
  "token aplikacji (instalacja)": "klucz dostępu aplikacji (instalacja)", "token użytkownika aplikacji": "klucz dostępu użytkownika aplikacji",
  "token OAuth gh": "logowanie gh (narzędzie GitHub)", token: "klucz dostępu (rodzaj nierozpoznany)",
};
const STANY_KONT_MODELU = { ok: ["ok", "Dostępne"], limited: ["uwaga", "Limit"], invalid: ["krytyczne", "Błąd klucza dostępu"], disabled: ["neutralna", "Wyłączone"], error: ["uwaga", "Błąd"] };
const KONTA_MODELU = "/api/model-accounts";

OPISY.kolumny.tokenyGithub = {
  wpis: "Plik z kluczem dostępu albo kluczem SSH (katalog sekretów serwera albo logowanie gh konta danaco-official). Wartość nigdy nie trafia na stronę.",
  rodzaj: "Rodzaj klucza rozpoznany z budowy pliku (bez pokazywania wartości).",
  stan: "Wynik ostatniego sprawdzenia: GitHub przyjął albo odrzucił klucz. „Nie sprawdzono” — wpis nie wygląda na klucz GitHuba, więc nie został wysłany.",
  konto: "Login konta albo repozytorium, do którego należy klucz (z odpowiedzi GitHuba).",
  wygasa: "Data wygaśnięcia klucza dostępu z nagłówka GitHuba (klucze bez daty nie wygasają same).",
  rada: "Co zrobić, gdy sprawdzenie się nie udało.",
};
OPISY.kolumny.kontaModeluUwierzytelnienia = {
  konto: "Konto modelu Danaco Official (kolejność wyboru z ustawień kont).",
  stan: "Stan z ostatniego pomiaru: dostępne, limit, błąd klucza dostępu, wyłączone.",
  zuzycie: "Zużycie okna 5 godzin i tygodnia z ostatniego pomiaru.",
  sprawdzono: "Kiedy konto zmierzono ostatni raz.",
};

function testujTokeny(serwer) {
  pobierzOdczytZarzadzania(serwer, "tokeny-github", { test: true }, kluczTokenowGithub(serwer, true));
}

function radaTokenu(serwer, t) {
  if (!t.test || t.test.stan === "wazny" || t.test.stan === "nieznany") return null;
  if (t.rodzaj === "token OAuth gh") {
    return h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: adresTerminala(serwer, { wstaw: "gh auth refresh -h github.com" }), klucz: "uwierzytelnienia|gh|" + t.sciezka,
      opis: "Otwiera terminal serwera " + serwer + " z poleceniem odnowienia logowania gh (bez wykonania; uruchamiasz je klawiszem Enter)." }, ikona("terminal"), "Odnów w terminalu");
  }
  if (t.rodzaj === "klucz SSH") return h("span", { klasa: "uwierzytelnienia-rada" }, "Dodaj klucz publiczny ponownie w repozytorium (Deploy keys) albo w koncie GitHub.");
  return h("span", { klasa: "uwierzytelnienia-rada" }, "Utwórz nowy klucz dostępu w GitHubie i zapisz go w tym samym pliku (tylko konto danaco-official może go czytać).");
}

function blokGithub(ctx) {
  const lista = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, false));
  const test = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, true));
  if (!lista.pobrano && !lista.trwa && app.sesja && app.tryb === "na-zywo") pobierzOdczytZarzadzania(ctx.nazwa, "tokeny-github", {}, kluczTokenowGithub(ctx.nazwa, false));
  const dane = test.dane || lista.dane;
  const tokeny = tablica(dane && dane.tokeny);
  const przycisk = przyciskAkcji({
    klucz: "uwierzytelnienia|testuj", tekst: test.trwa ? "Testuję…" : "Testuj ważność", ikona: "odswiez", maly: false, wariant: "przycisk-obrys", dostepna: !test.trwa,
    powodBlokady: "Sprawdzenie właśnie trwa.", opis: "Sprawdza każdy klucz dostępu i klucz SSH w GitHubie (jedno krótkie zapytanie do GitHuba albo próba logowania SSH). Wartości nie opuszczają serwera i nie trafiają do dziennika; wpis, który nie wygląda na klucz GitHuba, jest pomijany.",
    dziala: () => testujTokeny(ctx.nazwa),
  });
  const wiersze = tokeny.map((t) => {
    const [poziom, tekst] = t.test ? (STANY_TOKENOW[t.test.stan] || STANY_TOKENOW.blad) : ["neutralna", "Nie testowano"];
    return { klucz: t.sciezka, komorki: {
      wpis: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, t.nazwa), h("code", { klasa: "uwierzytelnienia-sciezka" }, t.sciezka)] },
      rodzaj: { tresc: tekstLub(ETYKIETY_RODZAJU[t.rodzaj], t.rodzaj), opis: t.zmieniono ? "Plik zmieniony: " + dataGodzina(t.zmieniono) + "." : null },
      stan: { tresc: plakietka(poziom, tekst, t.test ? t.test.opis : "Kliknij „Testuj ważność”.") },
      konto: t.test && t.test.login ? t.test.login : null,
      wygasa: t.test && t.test.wygasa ? t.test.wygasa : (t.test && t.test.stan === "wazny" ? "bez daty" : null),
      rada: radaTokenu(ctx.nazwa, t),
    } };
  });
  return blok({ klucz: "uwierzytelnienia-github", tytul: "GitHub", klasaTytulu: "k-tytul-karty", akcja: przycisk,
    podtytul: "Klucze dostępu i klucze wdrożeniowe SSH z katalogu sekretów serwera oraz logowanie gh konta danaco-official. Strona pokazuje tylko rodzaj i wynik sprawdzenia, nigdy wartość." +
      (test.dane && test.dane.sprawdzono ? " Sprawdzono: " + dataGodzina(test.dane.sprawdzono) + "." : "") },
  test.blad || lista.blad ? komunikat("uwaga", "Nie udało się odczytać kluczy dostępu: " + (test.blad || lista.blad)) : null,
  !dane && (lista.trwa || test.trwa) ? ladowanie("Odczytuję klucze dostępu GitHub…", "uwierzytelnienia|ladowanie") : null,
  dane ? tabela({
    id: "tabela-tokenow-github", rejestr: "tokenyGithub", etykieta: "Klucze dostępu i klucze SSH GitHuba serwera " + ctx.nazwa,
    kolumny: [{ id: "wpis", naglowek: "Wpis", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 3 }, { id: "stan", naglowek: "Stan" },
      { id: "konto", naglowek: "Konto", priorytet: 2 }, { id: "wygasa", naglowek: "Wygasa", priorytet: 3 }, { id: "rada", naglowek: "Co zrobić", priorytet: 2 }],
    wiersze, pusty: "Na tym serwerze nie ma kluczy dostępu ani kluczy SSH GitHuba w znanych miejscach.",
  }) : null);
}

function blokKontModelu(ctx) {
  const w = wpisZasobu(KONTA_MODELU);
  if (!w.pobrano && !w.trwa) pobierzZasob(KONTA_MODELU);
  const d = w.dane;
  if (!d) return blok({ klucz: "uwierzytelnienia-model", tytul: "Konta modelu", klasaTytulu: "k-tytul-karty" }, w.blad ? komunikat("uwaga", "Nie udało się odczytać kont modelu: " + w.blad) : ladowanie("Odczytuję konta modelu…", "uwierzytelnienia|model-ladowanie"));
  if (d.serwer !== ctx.nazwa) {
    return blok({ klucz: "uwierzytelnienia-model", tytul: "Konta modelu", klasaTytulu: "k-tytul-karty" },
      h("p", { klasa: "przyciszone" }, "Konta modelu tego panelu są na serwerze " + d.serwer + ". "), linkStrzalka("Uwierzytelnienia serwera " + d.serwer, adresObszaru(d.serwer, "uwierzytelnienia")));
  }
  const konta = tablica(d.konta);
  const pomiar = przyciskAkcji({
    klucz: "uwierzytelnienia|pomiar", tekst: "Zmierz konta", maly: false, wariant: "przycisk-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    opis: "Sprawdzenie ważności kluczy dostępu kont modelu: jedno minimalne zapytanie na konto, nowy stan zużycia i odnowień. Najpierw okno skutków.",
    dziala: () => otworzOknoAkcji({
      serwer: d.serwer, akcja: "model-account-check", cel: {}, kicker: "Uwierzytelnienia", tytul: "Zmierzyć konta modelu?", przycisk: "Zmierz",
      fakty: [["Serwer", d.serwer], ["Konta", String(konta.length)]], coSieStanie: ["Po jednym minimalnym zapytaniu na konto; wynik zastępuje stan zużycia."],
      ryzyko: { poziom: "niskie", powod: "Pomiar zużywa ułamek limitu kont." }, cofniecie: "Nie dotyczy: pomiar niczego nie zmienia w ustawieniach.", ostrzezenia: [],
      poSukcesie: () => pobierzZasob(KONTA_MODELU, true),
    }),
  });
  return blok({ klucz: "uwierzytelnienia-model", tytul: "Konta modelu", klasaTytulu: "k-tytul-karty", akcja: pomiar,
    podtytul: "Stan kluczy dostępu kont modelu bez wartości. Odnowienie klucza dostępu (logowanie z hasłem Danaco Official) i przełączenie konta (przypięcie, wyłączenie, rezerwa) są w widoku Konta modelu." +
      (d.zaktualizowano ? " Ostatni pomiar: " + dataGodzina(d.zaktualizowano) + "." : "") },
  d.stare ? komunikat("uwaga", "Stan kont jest nieaktualny — zmierz konta, żeby sprawdzić ważność kluczy dostępu.") : null,
  tabela({
    id: "tabela-kont-modelu-uwierzytelnienia", rejestr: "kontaModeluUwierzytelnienia", etykieta: "Konta modelu",
    kolumny: [{ id: "konto", naglowek: "Konto", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "zuzycie", naglowek: "5 h / tydzień", priorytet: 2 }, { id: "sprawdzono", naglowek: "Sprawdzono", priorytet: 3 }],
    wiersze: konta.map((k) => {
      const [poziom, tekst] = k.wylaczone ? STANY_KONT_MODELU.disabled : (STANY_KONT_MODELU[k.stan] || ["neutralna", "Brak pomiaru"]);
      return { klucz: k.id, komorki: {
        konto: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, k.id), k.etykieta ? h("span", { klasa: "uwierzytelnienia-sciezka" }, k.etykieta) : null] },
        stan: { tresc: plakietka(poziom, tekst) },
        zuzycie: [Number.isFinite(k.util_5h) ? procent(k.util_5h) : "—", " / ", Number.isFinite(k.util_7d) ? procent(k.util_7d) : "—"].join(""),
        sprawdzono: k.sprawdzono ? (wiekOd(k.sprawdzono) || "chwilę") + " temu" : null,
      } };
    }), pusty: "Brak kont modelu.",
  }),
  h("p", { klasa: "uwierzytelnienia-dalej", klucz: "uwierzytelnienia|konta-modelu" }, linkStrzalka("Odnów klucz dostępu albo przełącz konto (Konta modelu)", adresKontModelu())));
}

export function trescUwierzytelnienia(ctx) {
  const test = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, true)).dane;
  const tokeny = tablica(test && test.tokeny);
  return {
    statystyki: [
      { etykieta: "Klucze GitHub", wartosc: test ? String(tokeny.length) : "—", opis: "Klucze dostępu (tokeny) i klucze SSH GitHuba w znanych miejscach serwera." },
      { etykieta: "Ważne", wartosc: test ? String(tokeny.filter((t) => t.test && t.test.stan === "wazny").length) : "—" },
      { etykieta: "Nieważne", wartosc: test ? String(tokeny.filter((t) => t.test && t.test.stan === "niewazny").length) : "—", opis: "Klucze odrzucone przez GitHub przy ostatnim sprawdzeniu." },
    ],
    tresc: [notatkaNapraw(ctx), blokGithub(ctx), blokKontModelu(ctx)],
  };
}
