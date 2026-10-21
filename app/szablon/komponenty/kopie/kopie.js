import { app } from "../../wspolne/stale.js";
import { dataGodzina, liczbaLub, tablica, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { LIMIT_ZARZADZANIA_MS, formularzZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { bladKopii, zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { blokPunktowKopii } from "../przywracanie-kopii/przywracanie-kopii.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { pakietNaZadanieGotowy, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";

/* ---------- Kopie zapasowe (Veeam) ---------- */
const STANY_SESJI_KOPII = { success: ["ok", "Udana"], warning: ["uwaga", "Udana z ostrzeżeniem"], failed: ["krytyczne", "Nieudana"], running: ["info", "Trwa"] };

export function ocenaObszaruKopie(ctx) {
  const k = ctx.st.kopie;
  if (!k || typeof k !== "object") return { poziom: "neutralna", fakt: "Brak danych o kopiach" };
  if (k.brak_agenta) return { poziom: "neutralna", fakt: "Brak agenta kopii" };
  const alarmy = alarmyPosortowane(ctx.st).filter((a) => a.obszar === "kopie");
  const poziom = alarmy.some((a) => a.poziom === "krytyczny") ? "krytyczne" : alarmy.length ? "uwaga" : "ok";
  return { poziom, fakt: k.ostatnia_udana ? "Ostatnia udana: " + dataGodzina(k.ostatnia_udana) : "Brak udanej kopii" };
}

/* ---------- Kopie: starsze sesje i dziennik sesji (tylko odczyt), przedrostek klas „kopie-sesje-” ----------
   Kolejne strony sesji (odczyt kopie-sesje) i dziennik wybranej sesji (kopie-sesja-dziennik). Program niczego nie uruchamia w agencie Veeam.
   Pomocniki odczytów stronicowanych (stronaOdczytu, pobierzStroneOdczytu) służą też historii instalacji. */
const SESJI_KOPII_W_STANIE = 10;

const LICZBA_STARSZYCH_SESJI = 25;

const POZIOMY_DZIENNIKA_KOPII = { error: "błąd", warning: "ostrzeżenie", info: "informacja" };

/* Strony wyników pobieranych na żądanie (starsze kopie, historia instalacji): kolejne strony dopisują się do listy bez powtórzeń. */
export function odczytyNaZadanieDostepne() {
  return !!(app.sesja && app.tryb === "na-zywo" && app.adres);
}

export function stronaOdczytu(klucz) {
  const w = wpisZarzadzania(klucz);
  if (!w.strona) w.strona = { wpisy: [], razem: null, trwa: false, blad: null };
  return w.strona;
}

export async function pobierzStroneOdczytu(serwer, odczyt, strona, parametry, opcje) {
  if (strona.trwa) return;
  strona.trwa = true;
  strona.blad = null;
  odswiezWidok();
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt, parametry }, LIMIT_ZARZADZANIA_MS);
  strona.trwa = false;
  if (r.ok) {
    const nowe = tablica(r.dane[opcje.pole]).filter((x) => x && typeof x === "object");
    const znane = new Set(strona.wpisy.map(opcje.klucz));
    strona.wpisy = strona.wpisy.concat(nowe.filter((x) => !znane.has(opcje.klucz(x))));
    strona.razem = liczbaLub(r.dane.razem, strona.wpisy.length);
  } else {
    strona.blad = r.blad || "Nie udało się pobrać danych z serwera.";
  }
  odswiezWidok();
}

function sesjeKopiiZeStarszymi(serwer, sesjeStanu) {
  const starsze = stronaOdczytu(serwer + "|kopie-sesje");
  const znane = new Set(sesjeStanu.map((s) => s.id));
  return { starsze, sesje: sesjeStanu.concat(starsze.wpisy.filter((s) => !znane.has(s.id))) };
}

function pokazStarszeKopie(serwer, starsze, pokazane) {
  pobierzStroneOdczytu(serwer, "kopie-sesje", starsze, { przesuniecie: pokazane, ilosc: LICZBA_STARSZYCH_SESJI }, { pole: "sesje", klucz: (x) => x.id });
}

function przyciskStarszychKopii(serwer, sesjeStanu, sesje, starsze) {
  if (!odczytyNaZadanieDostepne()) return null;
  const wszystkie = starsze.razem !== null && sesje.length >= starsze.razem;
  const mozeBycWiecej = starsze.razem === null ? sesjeStanu.length >= SESJI_KOPII_W_STANIE : !wszystkie;
  return h("div", { klasa: "kopie-sesje-wiecej", klucz: "kopie-sesje-wiecej" },
    starsze.razem !== null ? h("p", { klasa: "przyciszone" }, "Pokazano " + sesje.length + " z " + starsze.razem + " kopii.") : null,
    starsze.blad ? komunikat("uwaga", starsze.blad) : null,
    starsze.trwa ? h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję starsze kopie…") : null,
    mozeBycWiecej && !starsze.trwa
      ? h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "kopie-sesje-pokaz-starsze", onclick: () => pokazStarszeKopie(serwer, starsze, sesje.length) },
        starsze.blad ? "Spróbuj ponownie" : "Pokaż starsze kopie")
      : null);
}

function stanDziennikaKopii(serwer) {
  return formularzZarzadzania("dziennik-kopii|" + serwer, { id: null, tylkoProblemy: true });
}

function kluczDziennikaKopii(serwer, f) {
  return serwer + "|kopie-dziennik|" + f.id + "|" + (f.tylkoProblemy ? "problemy" : "wszystko");
}

function pobierzDziennikKopii(serwer, wymus) {
  const f = stanDziennikaKopii(serwer);
  const klucz = kluczDziennikaKopii(serwer, f);
  const w = wpisZarzadzania(klucz);
  if (w.trwa || (w.dane && !wymus)) return;
  pobierzOdczytZarzadzania(serwer, "kopie-sesja-dziennik", { id: f.id, tylko_problemy: f.tylkoProblemy }, klucz);
}

function przelaczDziennikKopii(serwer, sesja) {
  const f = stanDziennikaKopii(serwer);
  if (f.id === sesja.id) { f.id = null; odswiezWidok(); return; }
  f.id = sesja.id;
  f.tylkoProblemy = sesja.stan === "failed" || sesja.stan === "warning";
  pobierzDziennikKopii(serwer, false);
  odswiezWidok();
}

function wierszDziennikaKopii(w, i) {
  const poziom = w.poziom ? (POZIOMY_DZIENNIKA_KOPII[w.poziom] || w.poziom) : null;
  return [w.czas, poziom ? "[" + poziom + "]" : null, w.tekst].filter(Boolean).join(" ");
}

function blokDziennikaSesjiKopii(serwer, sesje) {
  const f = stanDziennikaKopii(serwer);
  if (!f.id || !odczytyNaZadanieDostepne()) return null;
  const sesja = sesje.find((s) => s.id === f.id) || {};
  const w = wpisZarzadzania(kluczDziennikaKopii(serwer, f));
  const wiersze = w.dane ? tablica(w.dane.wiersze).filter((x) => x && typeof x === "object") : [];
  let tresc;
  if (!w.dane) {
    tresc = w.blad
      ? komunikat("uwaga", w.blad, h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", onclick: () => pobierzDziennikKopii(serwer, true) }, "Spróbuj ponownie"))
      : h("p", { klasa: "ladowanie", rola: "status", klucz: "kopie-dziennik-ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję dziennik kopii…");
  } else if (!wiersze.length) {
    tresc = pustyKomunikat(f.tylkoProblemy ? "W tej kopii nie ma błędów ani ostrzeżeń." : "Dziennik tej kopii jest pusty.", "info");
  } else {
    tresc = [
      w.dane.razem > wiersze.length ? h("p", { klasa: "przyciszone", klucz: "kopie-dziennik-skrot" }, "Pokazano ostatnie " + wiersze.length + " z " + w.dane.razem + " wierszy.") : null,
      h("pre", { klasa: "dziennik-zadania mono", klucz: "kopie-dziennik-tresc", tabindex: "0", rola: "log", "aria-label": "Dziennik kopii" }, wiersze.map(wierszDziennikaKopii).join("\n")),
    ];
  }
  return blok({ klucz: "dziennik-sesji-kopii", tytul: "Dziennik kopii z " + (dataGodzina(sesja.rozpoczeto) || "wybranej sesji"), klasaTytulu: "k-tytul-karty" },
    h("div", { klasa: "przycisk-rzad", klucz: "kopie-dziennik-narzedzia" },
      h("label", { klasa: "kosz-etykieta-daty" }, h("input", { type: "checkbox", klucz: "kopie-dziennik-tylko-problemy", checked: f.tylkoProblemy ? true : null,
        onchange: (e) => { f.tylkoProblemy = e.target.checked; pobierzDziennikKopii(serwer, false); odswiezWidok(); } }), "Tylko błędy i ostrzeżenia"),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", disabled: w.trwa ? true : null, onclick: () => pobierzDziennikKopii(serwer, true) }, "Odśwież"),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", onclick: () => { f.id = null; odswiezWidok(); } }, "Zamknij")),
    tresc);
}

function komorkaDziennikaKopii(serwer, s) {
  const f = stanDziennikaKopii(serwer);
  const otwarty = f.id === s.id;
  return s.id ? h("button", { type: "button", klasa: "link-akcji", klucz: "kopie-dziennik|" + s.id, "aria-pressed": otwarty ? "true" : "false",
    "aria-label": (otwarty ? "Ukryj dziennik kopii z " : "Pokaż dziennik kopii z ") + (dataGodzina(s.rozpoczeto) || "nieznanej daty"), onclick: () => przelaczDziennikKopii(serwer, s) }, otwarty ? "Ukryj dziennik" : "Dziennik") : "—";
}

/* Zadania kopii z uruchomieniem, źródła, oś czasu i wejście na stronę Przywracanie: bloki z pakietu na żądanie „backup-restore” (po połączeniu z usługą). */
function blokiPrzywracania(ctx) {
  if (!odczytyNaZadanieDostepne()) return [];
  const pakiet = pakietNaZadanieGotowy("backup-restore");
  if (!pakiet) zaladujPakietNaZadanie("backup-restore");
  return pakiet ? pakiet.blokiKopii(ctx) : [];
}

export function trescKopie(ctx) {
  const k = ctx.st.kopie;
  if (!k || typeof k !== "object") return { statystyki: [], tresc: [pustyKomunikat("Brak danych o kopiach zapasowych.", "info")] };
  if (k.brak_agenta) return { statystyki: [], tresc: [komunikat("info", "Na tym serwerze nie ma agenta kopii Veeam."), ...blokiPrzywracania(ctx)] };
  const brak = niedostepna(k);
  if (brak) return { statystyki: [], tresc: [brak] };
  const sesjeStanu = tablica(k.sesje);
  const { starsze, sesje } = sesjeKopiiZeStarszymi(ctx.nazwa, sesjeStanu);
  const dziennikDostepny = odczytyNaZadanieDostepne();
  const ostatnia = sesje[0] || null;
  const zadania = tablica(k.zadania);
  const alarmy = alarmyPosortowane(ctx.st).filter((a) => a.obszar === "kopie");
  return {
    statystyki: [
      { etykieta: "Ostatnia udana kopia", wartosc: k.ostatnia_udana ? wiekOd(k.ostatnia_udana) + " temu" : "Brak", slowna: true, kontekst: k.ostatnia_udana ? dataGodzina(k.ostatnia_udana) : null },
      { etykieta: "Ostatnia próba", wartosc: ostatnia ? (STANY_SESJI_KOPII[ostatnia.stan] || [null, ostatnia.stan])[1] : "Brak", slowna: true, kontekst: ostatnia ? dataGodzina(ostatnia.rozpoczeto) : null },
      { etykieta: "Harmonogram", wartosc: zadania.length ? (zadania[0].harmonogram || "—") : "Brak zadania", slowna: true, kontekst: zadania.length && zadania[0].automatycznie === false ? "wyłączony" : null },
    ],
    tresc: [
      alarmy.length ? h("ul", { klasa: "alarmy", klucz: "alarmy-kopii" }, alarmy.map((a, i) => kartaAlarmu(a, ctx.nazwa, ctx.st, { pozycja: i }))) : null,
      ...blokiPrzywracania(ctx),
      blok({ klucz: "sesje-kopii", tytul: "Ostatnie kopie", klasaTytulu: "k-tytul-karty" },
        sesje.length
          ? h("div", { klasa: "tabela-plikow-ramka", klucz: "sesje-kopii-tabela", tabindex: "0", rola: "group", "aria-label": "Ostatnie kopie" }, h("table", { klasa: "tabela-plikow" },
            h("thead", null, h("tr", null, h("th", { scope: "col" }, "Rozpoczęta"), h("th", { scope: "col" }, "Zakończona"), h("th", { scope: "col" }, "Wynik"), h("th", { scope: "col" }, "Błąd"), dziennikDostepny ? h("th", { scope: "col" }, "Dziennik") : null)),
            h("tbody", null, sesje.map((s) => {
              const [poziom, tekst] = STANY_SESJI_KOPII[s.stan] || ["neutralna", s.stan || "—"];
              return h("tr", { klucz: "sesja-kopii|" + (s.id || s.rozpoczeto) },
                h("td", null, dataGodzina(s.rozpoczeto) || "—"), h("td", null, dataGodzina(s.zakonczono) || "—"),
                h("td", null, plakietka(poziom, tekst)), h("td", null, bladKopii(s.blad)), dziennikDostepny ? h("td", null, komorkaDziennikaKopii(ctx.nazwa, s)) : null);
            }))))
          : pustyKomunikat("Nie było jeszcze żadnej kopii.", "info"),
        przyciskStarszychKopii(ctx.nazwa, sesjeStanu, sesje, starsze),
        h("p", { klasa: "przyciszone", klucz: "kopie-tylko-odczyt" }, "Obraz maszyny uruchamia harmonogram agenta Veeam (zarządza nim portal kopii), więc ta lista tylko pokazuje jego stan i dzienniki. Kopie plikowe zadań systemu uruchomisz w bloku „Zadania kopii”."),
        k.zmierzono ? h("p", { klasa: "przyciszone", klucz: "zadanie-kopii" }, "Sprawdzono " + dataGodzina(k.zmierzono)) : null),
      blokDziennikaSesjiKopii(ctx.nazwa, sesje),
      blokPunktowKopii(ctx),
    ],
  };
}
