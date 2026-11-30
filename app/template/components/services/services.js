// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataGodzina, godzina, ilosc, liczbaLub, tablica, tekstLub, wiek } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresUslugi, zParametrami, zmienParametryAdresu } from "../../common/routes.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { przyciskAkcji } from "../button/button.js";
import { ETYKIETY_RYZYKA } from "../../common/for-areas.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { adresZadania, nazwaZadania, zadaniaZStanu } from "../tasks/tasks.js";
import { formularzZarzadzania, pobierzOdczytZarzadzania, poleWyboru, wpisZarzadzania } from "../../common/management.js";
import { POZIOMY_DZIENNIKA, pobierzDziennikSystemowy } from "../logs/logs.js";
import { sekcjaSzczegolow } from "../details/details.js";
import { entryView } from "../alerts/area-entry.js";
import { kontekstAkcjiUslugi, otworzOknoAkcji } from "../repair-window/repair-window.js";

/* ---------- Usługi ---------- */

/* ---------- Opis usług i porządek procesów: projekty, ważność, stany sesji ---------- */
const NAZWY_PROJEKTOW = {
  system: "System", infrastruktura: "Infrastruktura Danaco", "nexus-1.0": "Nexus 1.0", "nexus-2.0": "Nexus 2.0", "danaco-lex": "danaco-lex",
  "e-kancelaria": "e-kancelaria", "danaco-group": "danaco-group", poczta: "Poczta", diagnostyka: "Diagnostyka", claude: "Claude Code",
};

export const WAZNOSCI = {
  system: { tekst: "System", haslo: "System — nie ruszać", poziom: "neutralna", opis: "System — nie ruszać. Część systemu albo infrastruktury, od której zależy działanie serwera." },
  projekt: { tekst: "Projekt", haslo: "Projekt — działa dla klientów", poziom: "info", opis: "Projekt — działa dla klientów. Zatrzymanie będzie zauważalne." },
  narzedzie: { tekst: "Narzędzie", haslo: "Narzędzie — można zatrzymać", poziom: "neutralna", opis: "Narzędzie — można zatrzymać. Usługa pomocnicza albo środowisko testowe; klienci tego nie odczują." },
  pozostalosc: { tekst: "Pozostałość", haslo: "Pozostałość — można zakończyć", poziom: "uwaga", opis: "Pozostałość — można zakończyć. Procesy zostały po zakończonej sesji i nikt na nie nie czeka." },
};

export function nazwaProjektu(idProjektu) {
  return idProjektu ? (NAZWY_PROJEKTOW[idProjektu] || String(idProjektu)) : null;
}

export function plakietkaWaznosci(w) {
  const m = WAZNOSCI[w];
  return m ? plakietka(m.poziom, m.tekst, m.opis) : h("span", { klasa: "brak", opis: "Ta pozycja nie ma jeszcze oceny ważności." }, "Bez oceny");
}

export function komorkaProjektu(idProjektu) {
  const nazwa = nazwaProjektu(idProjektu);
  return nazwa ? h("span", { klasa: "badge-rola", opis: "Projekt: " + nazwa + "." }, nazwa) : h("span", { klasa: "brak" }, "—");
}

export const STANY_SESJI_CLAUDE = {
  aktywna: ["ok", "Aktywna"], bezczynna: ["neutralna", "Bezczynna"], zakonczona: ["uwaga", "Zakończona"], ssh: ["info", "Z innego serwera"],
  reczna: ["neutralna", "Uruchomiona ręcznie"], nieznana: ["neutralna", "Sesja nieznana"],
};

export function plakietkaStanuSesji(stan, bezczynnaOd) {
  const m = STANY_SESJI_CLAUDE[stan];
  if (!m) return h("span", { klasa: "brak" }, "—");
  const dodatek = stan === "bezczynna" && Number.isFinite(bezczynnaOd) ? " od " + wiek(bezczynnaOd) : "";
  return plakietka(m[0], m[1] + dodatek, OPISY.stanySesjiClaude[stan] || null);
}

export const STANY_USLUG = {
  dziala: ["ok", "Działa"], zatrzymana: ["neutralna", "Zatrzymana"], awaria: ["krytyczne", "Błąd"], uruchamia: ["info", "Uruchamia się"], zatrzymuje: ["info", "Zatrzymuje się"],
};

export function uslugi(st) {
  return tablica(st.uslugi).filter((u) => u && typeof u === "object" && typeof u.jednostka === "string");
}

export function problemUslugi(u) {
  return u.stan !== "dziala" || liczbaLub(u.restarty, 0) >= 3;
}

export const DZIALANIA_USLUG = {
  "uruchom-usluge": { tekst: "Uruchom", tytul: "Uruchomić usługę?", etykieta: "Uruchom usługę ", opis: (u) => "Uruchomi usługę " + u.jednostka + ". Ryzyko: niskie. Wymaga potwierdzenia." },
  "restart-uslugi": {
    tekst: "Uruchom ponownie", tytul: "Uruchomić ponownie usługę?", etykieta: "Uruchom ponownie usługę ",
    opis: (u) => "Zatrzyma usługę " + u.jednostka + " i uruchomi ją od nowa. Przez kilka sekund usługa nie odpowiada, a trwające połączenia zostaną przerwane. Po ponownym uruchomieniu usługa powinna wrócić do pracy; jeśli nie wystartuje, zobaczysz przy niej stan „Błąd”. Ryzyko: " + ETYKIETY_RYZYKA[ryzykoUslugi(u, "restart-uslugi").poziom] + ". Wymaga potwierdzenia.",
  },
  "zatrzymaj-usluge": {
    tekst: "Zatrzymaj", tytul: "Zatrzymać usługę?", etykieta: "Zatrzymaj usługę ",
    opis: (u) => "Zatrzyma usługę " + u.jednostka + ". Do czasu ręcznego uruchomienia nie będzie działać. Przed potwierdzeniem zobaczysz, co od niej zależy. Ryzyko: " + ETYKIETY_RYZYKA[ryzykoUslugi(u, "zatrzymaj-usluge").poziom] + ".",
  },
  "wlacz-usluge-przy-starcie": { tekst: "Włącz przy starcie", tytul: "Włączyć uruchamianie przy starcie serwera?", etykieta: "Włącz przy starcie usługę ", opis: (u) => "Usługa " + u.jednostka + " będzie uruchamiać się sama po każdym uruchomieniu serwera. Teraz nic nie zmienia. Ryzyko: niskie." },
  "wylacz-usluge-przy-starcie": { tekst: "Wyłącz przy starcie", tytul: "Wyłączyć uruchamianie przy starcie serwera?", etykieta: "Wyłącz przy starcie usługę ", opis: (u) => "Usługa " + u.jednostka + " nie będzie uruchamiać się po uruchomieniu serwera. Teraz nic nie zatrzymuje." },
};

// Ikony zwartych przycisków w wierszu listy (tekst zostaje dla czytnika ekranu i w dymku).
const IKONY_DZIALAN_USLUG = { "uruchom-usluge": "start", "restart-uslugi": "odswiez", "zatrzymaj-usluge": "stop", "wlacz-usluge-przy-starcie": "plus", "wylacz-usluge-przy-starcie": "zamknij" };

export const KOLEJNOSC_DZIALAN_USLUG = ["uruchom-usluge", "restart-uslugi", "zatrzymaj-usluge", "wlacz-usluge-przy-starcie", "wylacz-usluge-przy-starcie"];

export const ETYKIETY_PLIKU_USLUGI = { enabled: "tak", "enabled-runtime": "tak (do ponownego uruchomienia serwera)", disabled: "nie", static: "nie (usługa wbudowana)", masked: "nie (usługa zamaskowana)", indirect: "nie (uruchamia ją inna jednostka)", generated: "nie (usługa utworzona przez system)" };

function uslugiGlowne(st) {
  return uslugi(st).filter((u) => !u.dodatkowa);
}

export function akcjeUslugi(u) {
  return Array.isArray(u.akcje) ? u.akcje.filter((a) => DZIALANIA_USLUG[a]) : (u.restart_dozwolony ? ["restart-uslugi"] : []);
}

export function blokadyUslugi(u) {
  if (u.blokady && typeof u.blokady === "object" && !Array.isArray(u.blokady)) return u.blokady;
  return {};
}

export function ryzykoUslugi(u, akcja) {
  if (akcja === "uruchom-usluge" || akcja === "wlacz-usluge-przy-starcie") return { poziom: "niskie", powod: "Zmiana nie przerywa niczego, co teraz działa." };
  if (u.krytyczna === true && u.skutki_krytyczne && akcja !== "uruchom-usluge" && akcja !== "wlacz-usluge-przy-starcie" && (akcja !== "restart-uslugi" || u.stan === "dziala")) {
    const skutek = akcja === "zatrzymaj-usluge" ? u.skutki_krytyczne.zatrzymanie : (akcja === "wylacz-usluge-przy-starcie" ? u.skutki_krytyczne.wylaczenie : u.skutki_krytyczne.restart);
    if (skutek && !(akcja === "restart-uslugi" && u.jednostka === "danaco-diagnostic.service")) return { poziom: "wysokie", powod: "To usługa krytyczna dla serwera: " + skutek };
  }
  if (akcja === "wylacz-usluge-przy-starcie") return u.stan === "dziala" ? { poziom: "srednie", powod: "Po ponownym uruchomieniu serwera usługa nie wstanie, a łatwo to przeoczyć." } : { poziom: "niskie", powod: "Usługa już teraz nie działa, a zmiana dotyczy tylko następnego uruchomienia serwera." };
  if (akcja === "zatrzymaj-usluge") return { poziom: "srednie", powod: "Usługa przestanie odpowiadać, a jej użytkownicy zobaczą przerwę w działaniu." };
  if (u.stan !== "dziala") return { poziom: "niskie", powod: "Usługa i tak nie działa poprawnie, więc ponowne uruchomienie niczego nie zepsuje." };
  if (u.jednostka === "danaco-diagnostic.service") return { poziom: "niskie", powod: "To usługa tej strony. Strona straci połączenie na kilka sekund i połączy się sama." };
  if (u.krytyczna === true) return { poziom: "wysokie", powod: "Od tej usługi zależy działanie stron albo całego serwera, a błąd przy starcie byłby od razu widoczny." };
  return { poziom: "srednie", powod: "Usługa działa i może być w użyciu: na kilka sekund przestanie odpowiadać, a trwające połączenia zostaną przerwane." };
}

export function przyciskDzialaniaUslugi(u, akcja, ctx, opcje) {
  const o = opcje || {};
  const d = DZIALANIA_USLUG[akcja];
  return przyciskAkcji({
    klucz: "uslugi|" + u.jednostka + "|" + akcja + (o.duzy ? "|duzy" : ""), tekst: d.tekst, maly: !o.duzy, wSiatce: !o.duzy && !o.dodatkowy, wariant: o.duzy && !o.glowny ? "button-obrys" : null,
    zwarty: o.zwarty, ikona: o.zwarty ? IKONY_DZIALAN_USLUG[akcja] : null,
    dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: d.etykieta + u.jednostka, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : d.opis(u),
    dziala: () => otworzOknoAkcji(kontekstAkcjiUslugi(akcja, u, ctx.nazwa)),
  });
}

export function ocenaObszaruUslugi(ctx) {
  const st = ctx.st;
  if (st.uslugi && !Array.isArray(st.uslugi) && st.uslugi.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o usługach" };
  const w = uslugiGlowne(st);
  const bledy = w.filter((u) => u.stan === "awaria").length;
  const dziala = w.filter((u) => u.stan === "dziala").length;
  const inne = w.length - bledy - dziala;
  return {
    poziom: bledy ? "krytyczne" : (inne ? "uwaga" : "ok"),
    fakt: ilosc(dziala, "usługa działa", "usługi działają", "usług działa") + (bledy ? ", " + bledy + " z błędem" : "") + (inne ? ", " + inne + " w innym stanie" : ""),
    znacznik: bledy ? { tekst: String(bledy), poziom: "krytyczne", etykieta: ilosc(bledy, "usługa z błędem", "usługi z błędem", "usług z błędem") } : (inne ? { tekst: String(inne), poziom: "uwaga", etykieta: ilosc(inne, "usługa w innym stanie", "usługi w innym stanie", "usług w innym stanie") } : null),
  };
}

/* Treść obszaru jest w pakiecie „obszary” (`services-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescUslugi(ctx) { return trescObszaruZPakietu(ctx, "trescUslugiWidok", "Usługi", "uslugi"); }

/* ---------- Usługi niewczytane, dziennik usługi w karcie, przejścia usługa ↔ zadanie, filtr Dzienników z adresu ---------- */
const DZIENNIK_USLUGI = { karta: null, zAdresu: new Map() };

const PRZEDZIALY_DZIENNIKA_USLUGI = [["1h", "Ostatnia godzina"], ["24h", "Ostatnia doba"], ["7d", "Ostatnie 7 dni"]];

const FORMULARZ_DZIENNIKA_USLUGI = { przedzial: "7d", poziom: "7" };

const WZOR_JEDNOSTKI_DZIENNIKA = /^[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]{0,119}\.(service|timer|socket|mount|path|target|slice|scope)$/;

const OPISY_DZIENNIKA_USLUGI = {
  odswiez: "Pobiera najnowsze wpisy dziennika tej usługi jeszcze raz. Niczego nie zmienia na serwerze.",
  przedzial: "Jak daleko wstecz szukać wpisów tej usługi. Pokazywanych jest najwyżej 100 najnowszych.",
};

function adresDziennikow(n, jednostka) {
  return zParametrami(adresObszaru(n, "dzienniki"), { jednostka });
}

/* Karta usługi: wyjaśnienie dla niewczytanej, wyzwalacze z przejściem do zadania, dziennik z odczytu „dziennik” z filtrem jednostki. */
export function sekcjaNiewczytanejUslugi(u) {
  if (!u.niewczytana) return null;
  return sekcjaSzczegolow("niewczytana", "Usługa poza pamięcią systemu",
    h("p", null, "System nie trzyma tej usługi w pamięci, bo od uruchomienia serwera nic jej nie uruchomiło. Nie ma więc stanu ani procesów. " +
      "Możesz ją uruchomić albo ustawić jej uruchamianie przy starcie serwera; po uruchomieniu trafi na główną listę usług."));
}

export function zadanieTimera(st, timer) {
  return zadaniaZStanu(st).find((z) => z.zadanie === timer) || null;
}

export function wyzwalaczeUslugi(serwer, st, u) {
  const lista = tablica(u.wyzwalacze).filter((x) => typeof x === "string");
  if (!lista.length) return "brak — działa stale albo uruchamia się przy starcie";
  return h("span", { klasa: "mono" }, lista.map((x, i) => [i ? ", " : null, zadanieTimera(st, x)
    ? h("a", { href: adresZadania(serwer, x), klucz: "wyzwalacz|" + x, opis: "Otwiera zadanie zaplanowane " + x.replace(/\.timer$/, "") + ": harmonogram, przebiegi i dziennik." }, x)
    : h("span", { klucz: "wyzwalacz|" + x }, x)]));
}

export function powiazaniaUslugi(serwer, st, u) {
  const zadania = tablica(u.wyzwalacze).map((x) => zadanieTimera(st, x)).filter(Boolean)
    .concat(zadaniaZStanu(st).filter((z) => z.usluga === u.jednostka && !tablica(u.wyzwalacze).includes(z.zadanie)));
  return zadania.map((z) => ({ tekst: "Zadanie " + nazwaZadania(z), adres: adresZadania(serwer, z.zadanie) }))
    .concat([{ tekst: "Dziennik usługi w zakładce Dzienniki", adres: adresDziennikow(serwer, u.jednostka) }]);
}

function dziennikUslugi(serwer, jednostka) {
  const klucz = serwer + "|usluga-dziennik|" + jednostka;
  return { w: wpisZarzadzania(klucz), f: formularzZarzadzania("dziennik-uslugi|" + klucz, FORMULARZ_DZIENNIKA_USLUGI), klucz };
}

function pobierzDziennikUslugi(serwer, jednostka) {
  const { w, f, klucz } = dziennikUslugi(serwer, jednostka);
  if (w.trwa) return;
  pobierzOdczytZarzadzania(serwer, "dziennik", { jednostka, przedzial: f.przedzial, poziom: Number(f.poziom), strona: 1 }, klucz);
}

function wierszDziennikaUslugi(x, i) {
  const znacznik = x.poziom === "blad" ? "[błąd] " : (x.poziom === "uwaga" ? "[uwaga] " : "");
  return h("span", {
    klasa: ["task-log-wiersz", x.poziom === "blad" && "tekst-krytyczne", x.poziom === "uwaga" && "tekst-uwaga"], klucz: "usluga|wiersz|" + i,
  }, (dataGodzina(x.czas) || "—") + "  " + znacznik + tekstLub(x.tekst, ""));
}

export function sekcjaDziennikaUslugi(ctx, u) {
  const { w, f } = dziennikUslugi(ctx.nazwa, u.jednostka);
  const wpisy = w.dane ? tablica(w.dane.wpisy) : [];
  const nazwaPrzedzialu = (PRZEDZIALY_DZIENNIKA_USLUGI.find((p) => p[0] === f.przedzial) || PRZEDZIALY_DZIENNIKA_USLUGI[2])[1].toLowerCase();
  let tresc;
  if (app.tryb !== "na-zywo") {
    tresc = [pustyKomunikat("Dziennik usługi jest dostępny, gdy strona ma połączenie z usługą diagnostyki. W terminalu serwera pokaże go polecenie:", "info"),
      h("pre", { klasa: "block-polecenia", klucz: "usluga|dziennik|polecenie" }, "journalctl -u " + u.jednostka + " -n 100")];
  } else if (!w.dane) {
    tresc = entryView("dziennik-uslugi", { dane: null, blad: w.blad, trwa: !w.blad, pobrano: 0 }, { what: "dziennik usługi", height: 120, reload: () => pobierzDziennikUslugi(ctx.nazwa, u.jednostka) });
  } else if (!wpisy.length) {
    tresc = [w.blad ? komunikat("uwaga", w.blad + " Pokazuję dane sprzed chwili.") : null,
      pustyKomunikat("Usługa nie zapisała żadnego wpisu w dzienniku (" + nazwaPrzedzialu + ").", "info")];
  } else {
    tresc = [
      w.blad ? komunikat("uwaga", w.blad + " Pokazuję dane sprzed chwili.") : null,
      h("p", { klasa: "k-maly management-form-k-maly", klucz: "usluga|dziennik|opis", rola: "status" }, (w.dane.jest_wiecej ? "Najnowsze " + wpisy.length + " wpisów" : ilosc(wpisy.length, "wpis", "wpisy", "wpisów")) +
        " (" + nazwaPrzedzialu + "), od najnowszego. Pobrano " + (godzina(w.dane.pobrano, true) || "przed chwilą") + "."),
      h("pre", { klasa: "block-polecenia task-log", tabindex: "0", rola: "region", "aria-label": "Wpisy dziennika usługi " + u.jednostka, klucz: "usluga|dziennik|wiersze" }, wpisy.map(wierszDziennikaUslugi)),
      h("p", { klasa: "k-maly management-form-k-maly", klucz: "usluga|dziennik|maskowanie" }, "Hasła i klucze w wierszach dziennika są zasłonięte znakami •••."),
    ];
  }
  return sekcjaSzczegolow("dziennik-uslugi", "Dziennik usługi",
    app.tryb === "na-zywo" ? h("form", {
      klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "usluga|dziennik|formularz",
      onsubmit: (e) => { e.preventDefault(); pobierzDziennikUslugi(ctx.nazwa, u.jednostka); },
    },
    poleWyboru({ klucz: "przedzial-dziennika-uslugi", etykieta: "Przedział czasu", wartosc: f.przedzial, opis: OPISY_DZIENNIKA_USLUGI.przedzial, opcje: PRZEDZIALY_DZIENNIKA_USLUGI, zmiana: (v) => { f.przedzial = v; } }),
    poleWyboru({ klucz: "poziom-dziennika-uslugi", etykieta: "Poziom", wartosc: f.poziom, opis: OPISY.zarzadzanie.pola.poziomDziennika, opcje: POZIOMY_DZIENNIKA.map(([v, t]) => [String(v), t]), zmiana: (v) => { f.poziom = v; } }),
    h("button", { type: "submit", klasa: "button button-obrys", klucz: "usluga|dziennik|odswiez", "aria-disabled": w.trwa ? "true" : null, opis: OPISY_DZIENNIKA_USLUGI.odswiez }, w.trwa ? "Pobieram…" : "Odśwież dziennik")) : null,
    tresc,
    h("p", { klucz: "usluga|dziennik|pelny" }, linkStrzalka("Pełny dziennik z filtrami i starszymi wpisami w zakładce Dzienniki", adresDziennikow(ctx.nazwa, u.jednostka))));
}

/* Wywoływane po każdym narysowaniu widoku: dziennik pobierany przy wejściu na kartę usługi (i przy powrocie do niej), nie przy odświeżaniu stanu. */
export function pobierzDziennikiUslugGdyPotrzebne(t) {
  pobierzDziennikUslugiGdyPotrzebny(t);
  pobierzDziennikZAdresuGdyPotrzebny(t);
}

function pobierzDziennikUslugiGdyPotrzebny(t) {
  if (!t || t.widok !== "usluga") {
    DZIENNIK_USLUGI.karta = null;
    return;
  }
  if (!serviceConnected()) return;
  const karta = t.serwer + "|" + t.id;
  if (DZIENNIK_USLUGI.karta === karta || dziennikUslugi(t.serwer, t.id).w.trwa) return;
  DZIENNIK_USLUGI.karta = karta;
  pobierzDziennikUslugi(t.serwer, t.id);
}

/* Karta zadania: usługa uruchamiana przez timer jako przejście do jej strony (gdy jest na liście usług) i do jej dziennika. */
export function uslugaZadania(serwer, st, z) {
  if (typeof z.usluga !== "string" || !z.usluga) return null;
  return uslugi(st).some((u) => u.jednostka === z.usluga)
    ? h("a", { href: adresUslugi(serwer, z.usluga), klasa: "mono", opis: "Otwiera stronę usługi " + z.usluga + "." }, z.usluga)
    : h("span", { klasa: "mono" }, z.usluga);
}

export function powiazaniaZadania(serwer, st, z) {
  if (typeof z.usluga !== "string" || !z.usluga) return [];
  return [
    uslugi(st).some((u) => u.jednostka === z.usluga) ? { tekst: "Usługa " + z.usluga, adres: adresUslugi(serwer, z.usluga) } : null,
    WZOR_JEDNOSTKI_DZIENNIKA.test(z.usluga) ? { tekst: "Dziennik zadania w zakładce Dzienniki", adres: adresDziennikow(serwer, z.usluga) } : null,
  ];
}

/* Dzienniki: `?jednostka=` ustawia pole jednostki i pobiera wpisy; wysłany formularz zapisuje jednostkę w adresie, więc link prowadzi do tego samego widoku. */
export function jednostkaDziennikaZAdresu(ctx, f) {
  const t = app.trasa;
  const j = t && t.widok === "obszar" && t.obszar === "dzienniki" && t.parametry ? t.parametry.jednostka || "" : "";
  if (!j || !WZOR_JEDNOSTKI_DZIENNIKA.test(j) || DZIENNIK_USLUGI.zAdresu.get(ctx.nazwa) === j) return;
  DZIENNIK_USLUGI.zAdresu.set(ctx.nazwa, j);
  f.jednostka = j;
  const w = wpisZarzadzania(ctx.nazwa + "|dzienniki");
  if (w.pobrano || w.trwa) w.doPobrania = true;
}

export function zapamietajJednostkeDziennika(serwer, f) {
  const j = f.jednostka.trim();
  DZIENNIK_USLUGI.zAdresu.set(serwer, j);
  zmienParametryAdresu({ jednostka: j || null });
}

function pobierzDziennikZAdresuGdyPotrzebny(t) {
  if (!t || t.widok !== "obszar" || t.obszar !== "dzienniki" || !serviceConnected()) return;
  const w = wpisZarzadzania(t.serwer + "|dzienniki");
  if (!w.doPobrania || w.trwa) return;
  w.doPobrania = false;
  pobierzDziennikSystemowy(t.serwer, 1, null);
}

export function zrodloWpisuDziennika(serwer, st, x) {
  const zrodlo = tekstLub(x.zrodlo, "system");
  return uslugi(st).some((u) => u.jednostka === zrodlo)
    ? h("a", { href: adresUslugi(serwer, zrodlo), klasa: "mono", opis: "Otwiera stronę usługi " + zrodlo + "." }, zrodlo)
    : h("span", { klasa: "mono" }, zrodlo);
}
