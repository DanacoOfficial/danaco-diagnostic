import { dataGodzina, godzina, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { adresUslugi } from "../../wspolne/trasy.js";
import { blok } from "../blok/blok.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { jednostkaDziennikaZAdresu, uslugi, zapamietajJednostkeDziennika, zrodloWpisuDziennika } from "../uslugi/uslugi.js";
import {
  formularzZarzadzania,
  pobierzOdczytZarzadzania,
  poleTekstowe,
  poleWyboru,
  wpisZarzadzania,
  wstepZarzadzania,
} from "../../wspolne/zarzadzanie.js";
import { ODCZYTY_PIERWSZE } from "../../wspolne/rejestry-zarzadzania.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";

/* ---------- Dzienniki systemowe ---------- */
const PRZEDZIALY_DZIENNIKA = [["15m", "Ostatnie 15 minut"], ["1h", "Ostatnia godzina"], ["6h", "Ostatnie 6 godzin"], ["24h", "Ostatnia doba"], ["7d", "Ostatnie 7 dni"], ["dowolny", "Dowolny przedział"]];

export const POZIOMY_DZIENNIKA = [[7, "Wszystkie wpisy"], [6, "Informacje i ważniejsze"], [5, "Uwagi i ważniejsze"], [4, "Ostrzeżenia i ważniejsze"], [3, "Błędy i ważniejsze"], [2, "Tylko krytyczne"]];

const FORMULARZ_DZIENNIKA = { jednostka: "", przedzial: "1h", od: "", do: "", poziom: "7", szukaj: "" };

const POZIOMY_WPISU_DZIENNIKA = { blad: ["krytyczne", "Błąd"], uwaga: ["uwaga", "Ostrzeżenie"], info: ["neutralna", "Informacja"] };
// Osiem poziomów ważności dziennika systemowego (0 awaria … 7 szczegóły techniczne) nazwane dla dymka zamiast surowej liczby.
const WAZNOSC_WEDLUG_SYSTEMU = ["awaria", "alarm", "stan krytyczny", "błąd", "ostrzeżenie", "uwaga", "informacja", "szczegóły techniczne"];

function waznoscWpisu(x) {
  return "Ważność według systemu: " + (WAZNOSC_WEDLUG_SYSTEMU[x.priorytet] || "nieznana") + ".";
}

Object.assign(OPISY.zarzadzanie.kolumny, {
  dziennik: {
    czas: "Kiedy system zapisał wpis (czas polski).",
    poziom: "Ważność wpisu według dziennika systemowego: błąd, uwaga albo informacja.",
    zrodlo: "Usługa albo program, który zapisał wpis.",
    tresc: "Treść wpisu. Hasła, klucze i tokeny są zasłonięte, a jedna linia ma najwyżej 700 znaków.",
  },
});

Object.assign(OPISY.zarzadzanie.pola, {
  jednostkaDziennika: "Nazwa usługi, np. ssh.service, albo zadania zaplanowanego (nazwa .timer). Puste pole pokazuje dziennik całego systemu.",
  przedzialDziennika: "Jak daleko wstecz sięgać. „Dowolny przedział” pozwala podać początek i koniec.",
  odDziennika: "Początek przedziału (czas przeglądarki).",
  doDziennika: "Koniec przedziału (czas przeglądarki). Puste pole oznacza „teraz”.",
  poziomDziennika: "Pokazuje wpisy o wybranej ważności i wszystkie ważniejsze.",
  szukajDziennika: "Szuka tekstu w treści wpisów, bez rozróżniania wielkości liter.",
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  pokazDziennik: "Pobiera wpisy dziennika według wybranych ustawień, zaczynając od najnowszych. Niczego nie zmienia na serwerze.",
  nowszeWpisy: "Wraca do poprzedniej strony, czyli do nowszych wpisów.",
  starszeWpisy: "Pokazuje kolejną stronę, czyli starsze wpisy z tego samego przedziału.",
  odswiezDziennik: "Pobiera wpisy jeszcze raz, od najnowszych, z bieżącym czasem.",
});

function daneDziennika(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|dzienniki");
  return { w, d: w.dane, f: formularzZarzadzania("dziennik|" + ctx.nazwa, FORMULARZ_DZIENNIKA) };
}

function czasDoUslugi(wartosc) {
  const t = Date.parse(wartosc);
  return Number.isFinite(t) ? new Date(t).toISOString().replace(/\.\d+Z$/, "Z") : null;
}

function parametryDziennika(f, strona, kotwica) {
  const p = { przedzial: f.przedzial, poziom: Number(f.poziom), strona: strona || 1 };
  if (f.jednostka.trim()) p.jednostka = f.jednostka.trim();
  if (f.szukaj.trim()) p.szukaj = f.szukaj.trim();
  if (f.przedzial === "dowolny") {
    p.od = czasDoUslugi(f.od);
    if (f.do) p.do = czasDoUslugi(f.do);
  }
  if (kotwica) p.kotwica = kotwica;
  return p;
}

function powodBledowFormularzaDziennika(f) {
  if (f.przedzial === "dowolny" && !czasDoUslugi(f.od)) return "Podaj początek przedziału.";
  if (f.przedzial === "dowolny" && f.do && Date.parse(f.od) >= Date.parse(f.do)) return "Początek przedziału musi być wcześniejszy niż koniec.";
  if (f.jednostka.trim() && !/^[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]{0,119}\.(service|timer|socket|mount|path|target|slice|scope)$/.test(f.jednostka.trim())) return "Nazwa powinna kończyć się na .service albo .timer (dopuszczalne też inne zakończenia systemd, np. .socket).";
  return null;
}

export function pobierzDziennikSystemowy(serwer, strona, kotwica) {
  const f = formularzZarzadzania("dziennik|" + serwer, FORMULARZ_DZIENNIKA);
  const w = wpisZarzadzania(serwer + "|dzienniki");
  if (w.trwa) return;
  w.zapytanie = { strona: strona || 1 };
  pobierzOdczytZarzadzania(serwer, "dziennik", parametryDziennika(f, strona, kotwica), serwer + "|dzienniki");
}

ODCZYTY_PIERWSZE.dzienniki = (serwer) => pobierzDziennikSystemowy(serwer, 1, null);

function formularzDziennika(ctx, f, w) {
  const uslugiSerwera = uslugi(ctx.st).map((u) => u.jednostka).sort();
  return h("form", {
    klasa: "formularz-zarzadzania dzienniki-formularz", novalidate: true, autocomplete: "off", klucz: "dziennik|formularz",
    onsubmit: (e) => {
      e.preventDefault();
      const powod = powodBledowFormularzaDziennika(f);
      if (powod) powiadom(powod, "info"); else { zapamietajJednostkeDziennika(ctx.nazwa, f); pobierzDziennikSystemowy(ctx.nazwa, 1, null); }
    },
  },
  poleTekstowe({ klucz: "jednostka-dziennika", etykieta: "Usługa (puste: cały system)", wartosc: f.jednostka, lista: "zarz-lista-uslug", maks: 120, opis: OPISY.zarzadzanie.pola.jednostkaDziennika, zmiana: (v) => { f.jednostka = v; } }),
  h("datalist", { id: "zarz-lista-uslug", klucz: "dziennik|lista-uslug" }, uslugiSerwera.map((u) => h("option", { value: u, klucz: "dziennik|usluga|" + u }))),
  poleWyboru({ klucz: "przedzial-dziennika", etykieta: "Przedział czasu", wartosc: f.przedzial, opis: OPISY.zarzadzanie.pola.przedzialDziennika, opcje: PRZEDZIALY_DZIENNIKA, zmiana: (v) => { f.przedzial = v; odswiezWidok(); } }),
  f.przedzial === "dowolny" ? poleTekstowe({ klucz: "od-dziennika", etykieta: "Od", typ: "datetime-local", wartosc: f.od, opis: OPISY.zarzadzanie.pola.odDziennika, zmiana: (v) => { f.od = v; } }) : null,
  f.przedzial === "dowolny" ? poleTekstowe({ klucz: "do-dziennika", etykieta: "Do (puste: teraz)", typ: "datetime-local", wartosc: f.do, opis: OPISY.zarzadzanie.pola.doDziennika, zmiana: (v) => { f.do = v; } }) : null,
  poleWyboru({ klucz: "poziom-dziennika", etykieta: "Poziom", wartosc: f.poziom, opis: OPISY.zarzadzanie.pola.poziomDziennika, opcje: POZIOMY_DZIENNIKA.map(([v, t]) => [String(v), t]), zmiana: (v) => { f.poziom = v; } }),
  poleTekstowe({ klucz: "szukaj-dziennika", etykieta: "Szukany tekst", wartosc: f.szukaj, maks: 100, opis: OPISY.zarzadzanie.pola.szukajDziennika, zmiana: (v) => { f.szukaj = v; } }),
  h("button", { type: "submit", klasa: "przycisk przycisk-obrys", klucz: "dziennik|pokaz", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.pokazDziennik }, w.trwa ? "Pobieram…" : "Pokaż dziennik"));
}

function wierszeDziennika(wpisy, ctx) {
  return wpisy.map((x, i) => {
    const m = POZIOMY_WPISU_DZIENNIKA[x.poziom] || POZIOMY_WPISU_DZIENNIKA.info;
    return {
      klucz: String(x.czas) + "|" + i, klasa: x.poziom === "blad" ? "tabela-blad" : (x.poziom === "uwaga" ? "tabela-problem" : null),
      komorki: {
        czas: { tresc: dataGodzina(x.czas) || "—", opis: x.czas ? "Czas wpisu: " + dataGodzina(x.czas) + " (z sekundami: " + godzina(x.czas, true) + ")." : null },
        poziom: { tresc: plakietka(m[0], m[1], waznoscWpisu(x)), opis: waznoscWpisu(x) },
        zrodlo: { tresc: zrodloWpisuDziennika(ctx.nazwa, ctx.st, x), opis: x.pid ? "Numer procesu: " + x.pid + "." : null },
        tresc: { tresc: h("span", { klasa: "dzienniki-tresc" }, tekstLub(x.tekst, "—")) },
      },
    };
  });
}

function stronicowanieDziennika(ctx, d, w) {
  const strona = d.strona || 1;
  const przejdz = (nowa) => { if (!w.trwa) pobierzDziennikSystemowy(ctx.nazwa, nowa, d.kotwica); };
  return h("div", { klasa: "dzienniki-stronicowanie", klucz: "dziennik|strony" },
    h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "dziennik|nowsze", "aria-disabled": strona <= 1 || w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.nowszeWpisy, onclick: () => { if (strona > 1) przejdz(strona - 1); } }, "Nowsze"),
    h("span", { klasa: "lista-stopniowa-stan", klucz: "dziennik|numer", "aria-live": "polite" }, "Strona " + strona),
    h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "dziennik|starsze", "aria-disabled": !d.jest_wiecej || w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.starszeWpisy, onclick: () => { if (d.jest_wiecej) przejdz(strona + 1); } }, "Starsze"),
    h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "dziennik|odswiez", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.odswiezDziennik, onclick: () => { if (!w.trwa) pobierzDziennikSystemowy(ctx.nazwa, 1, null); } }, "Odśwież"));
}

/* Dziennik tylko pokazuje wpisy; zarządza się ich źródłem. Wybrana jednostka prowadzi do strony usługi (uruchomienie, zatrzymanie, restart z oknem ze skutkami),
   a w tabeli każda nazwa usługi w kolumnie „Źródło” jest takim samym odnośnikiem. */
function zarzadzanieZrodlem(ctx, f) {
  const jednostka = f.jednostka.trim();
  const znana = jednostka && uslugi(ctx.st).some((u) => u.jednostka === jednostka);
  return h("p", { klasa: "k-maly", klucz: "dziennik|zarzadzanie" },
    "Wpisów nie zmieniasz z tej strony, ale ich źródłem tak: ",
    znana ? linkStrzalka("zarządzaj usługą " + jednostka, adresUslugi(ctx.nazwa, jednostka), "dziennik|link-usluga") : "kliknij nazwę usługi w kolumnie „Źródło” albo wpisz jej nazwę w filtrze.");
}

export function ocenaObszaruDzienniki() {
  return { poziom: "neutralna", fakt: "Dziennik systemowy: wpisy, filtry, szukanie" };
}

export function trescDzienniki(ctx) {
  const { w, d, f } = daneDziennika(ctx);
  jednostkaDziennikaZAdresu(ctx, f);
  const { wstep } = wstepZarzadzania(ctx, "dzienniki", { bezPolaczenia: "Dzienniki są dostępne, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram wpisy dziennika…", ponow: () => pobierzDziennikSystemowy(ctx.nazwa, 1, null) });
  const wpisy = d ? tablica(d.wpisy) : [];
  const bledy = wpisy.filter((x) => x.poziom === "blad").length;
  return {
    statystyki: d ? [
      { etykieta: "Wpisy na stronie", wartosc: String(wpisy.length) },
      { etykieta: "Błędy na stronie", wartosc: String(bledy), plakietka: bledy ? plakietka("krytyczne", "Błędy") : null },
      { etykieta: "Przedział", wartosc: dataGodzina(d.zakres && d.zakres.od) || "—", slowna: true, kontekst: "do " + (dataGodzina(d.zakres && d.zakres.do) || "—") },
    ] : [],
    tresc: [
      blok({ klucz: "dzienniki-filtry", kicker: "Filtry", tytul: "Dziennik systemowy" }, formularzDziennika(ctx, f, w), zarzadzanieZrodlem(ctx, f)),
      blok({ klucz: "dzienniki-wpisy" },
        wstep,
        d ? [
          tabela({
            id: "tabela-dziennik", rejestr: "zarzadzanie", etykieta: "Wpisy dziennika systemowego serwera " + ctx.nazwa,
            kolumny: [
              { id: "czas", naglowek: "Czas", opisRef: "zarzadzanie.kolumny.dziennik.czas" }, { id: "poziom", naglowek: "Poziom", opisRef: "zarzadzanie.kolumny.dziennik.poziom" },
              { id: "zrodlo", naglowek: "Źródło", priorytet: 3, opisRef: "zarzadzanie.kolumny.dziennik.zrodlo" }, { id: "tresc", naglowek: "Treść", glowna: true, opisRef: "zarzadzanie.kolumny.dziennik.tresc" },
            ],
            wiersze: wierszeDziennika(wpisy, ctx), pusty: "Brak wpisów w tym przedziale dla wybranych filtrów.",
          }),
          d.przeszukano_do_limitu ? h("p", { klasa: "przyciszone", klucz: "dziennik|limit-szukania" }, "Przeszukano 5000 najnowszych wpisów z tego przedziału. Starsze wpisy mogą też pasować, więc zawęź przedział czasu.") : null,
          stronicowanieDziennika(ctx, d, w),
        ] : null),
    ],
  };
}
