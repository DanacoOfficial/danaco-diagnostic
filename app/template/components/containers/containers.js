// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { godzina, ilosc, pobierz, tablica, tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { sciezkaPoprawna } from "../../common/routes.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { pustyKomunikat } from "../message/message.js";
import { przyciskAkcji } from "../button/button.js";
import { formularzZarzadzania, kontekstZarzadzania, pobierzOdczytZarzadzania, poleTekstowe, poleWyboru, wpisZarzadzania, wstepZarzadzania } from "../../common/management.js";
import { KONTEKSTY_ZARZADZANIA, ODCZYTY_OBSZAROW } from "../../common/management-registries.js";
import { sekcjaSzczegolow } from "../details/details.js";
import { entryView } from "../alerts/area-entry.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";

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

export function plakietkaZdrowia(c) {
  const mz = c.zdrowie ? ZDROWIE_KONTENEROW[c.zdrowie] : null;
  return mz ? plakietka(mz[0], mz[1], OPISY.stany.zdrowie[c.zdrowie]) : h("span", { klasa: "brak", opis: OPISY.stany.zdrowie.brak }, "Brak");
}

export function ocenaObszaruKontenery(ctx) {
  const k = ctx.st.kontenery;
  if (!k || typeof k !== "object" || k.dostepne === false) return { poziom: "neutralna", fakt: tekstLub(k && k.powod, "Brak danych o kontenerach").replace(/\.$/, "") };
  const w = kontenery(ctx.st);
  const dziala = w.filter((c) => c.stan === "dziala").length;
  const problemy = w.filter(problemKontenera).length;
  return {
    poziom: problemy ? "krytyczne" : "ok",
    fakt: w.length ? ilosc(dziala, "kontener działa", "kontenery działają", "kontenerów działa") + (problemy ? ", " + ilosc(problemy, "wymaga", "wymagają", "wymaga") + " uwagi" : "") : "Na tym serwerze nie ma kontenerów",
    znacznik: problemy ? { tekst: String(problemy), poziom: "krytyczne", etykieta: ilosc(problemy, "kontener wymaga uwagi", "kontenery wymagają uwagi", "kontenerów wymaga uwagi") } : null,
  };
}

/* Treść obszaru jest w pakiecie „obszary” (`containers-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescKontenery(ctx) { return trescObszaruZPakietu(ctx, "trescKontenerowWidok", "Kontenery", "kontenery"); }

/* ---------- Kontenery: uruchamianie, zatrzymywanie, restart i dziennik ---------- */
const WIERSZE_DZIENNIKA_KONTENERA = [["50", "50 wierszy"], ["200", "200 wierszy"], ["500", "500 wierszy"], ["1000", "1000 wierszy"]];

const FORMULARZ_DZIENNIKA_KONTENERA = { wiersze: "200", szukaj: "" };

export const DZIALANIA_KONTENEROW = {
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
  usunKontener: "Usuwa kontener z Dockera razem z plikami zapisanymi wewnątrz niego. Działający kontener jest najpierw zatrzymywany (prośba o zakończenie, po 10 sekundach wymuszenie). Wolumeny i podłączone katalogi zostają na dysku. Wymaga potwierdzenia, a okno potwierdzenia opisuje skutki.",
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
    cofniecie: "Przycisk „Uruchom” startuje kontener ponownie; dane w wolumenach zostają.", coSieStanie: ["Program w kontenerze dostanie prośbę o zakończenie, a po 10 sekundach zostanie zakończony siłą."],
  },
  "restartuj-kontener": {
    tytul: "Uruchomić kontener ponownie?", przycisk: "Uruchom ponownie", ryzyko: { poziom: "srednie", powod: "Restart na chwilę przerywa pracę usługi w kontenerze." },
    cofniecie: "Kontener wraca do pracy sam po restarcie; przepada tylko to, co trzymał w pamięci.", coSieStanie: ["Kontener zostanie zatrzymany i uruchomiony od nowa."],
  },
  "usun-kontener": {
    tytul: "Usunąć kontener?", przycisk: "Usuń kontener", ryzyko: { poziom: "srednie", powod: "Usuniętego kontenera nie ma jak uruchomić, a pliki zapisane tylko w nim przepadają." },
    cofniecie: "Kontener można utworzyć od nowa z jego obrazu, ale pliki zapisane wewnątrz niego przepadają. Wolumeny zostają.", coSieStanie: ["Działający kontener zostanie najpierw zatrzymany.", "Kontener zniknie z Dockera razem z plikami zapisanymi wewnątrz niego.", "Wolumeny i podłączone katalogi zostają na dysku."],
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

export function montowaniaKontenerow(serwer) {
  const d = wpisZarzadzania(serwer + "|kontenery-montowania").dane;
  return d && Array.isArray(d.kontenery) ? d.kontenery.filter((x) => x && typeof x.nazwa === "string" && Array.isArray(x.montowania)) : null;
}

export function pobierzMontowania(serwer) {
  return pobierzOdczytZarzadzania(serwer, "kontenery-montowania", {}, serwer + "|kontenery-montowania");
}

export function opisMontowania(m) {
  if (m.rodzaj === "wolumin") return m.nazwa && !WZORZEC_NAZWY_ANONIMOWEGO_WOLUMINU.test(m.nazwa) ? "Wolumin „" + m.nazwa + "”" : "Wolumin anonimowy";
  if (m.rodzaj === "katalog" && m.plik === true) return "Plik serwera";
  return RODZAJE_MONTOWAN_KONTENEROW[m.rodzaj] || RODZAJE_MONTOWAN_KONTENEROW.inne;
}

export function podlaczonyZasob(serwer, m, kluczKontenera) {
  const sciezka = sciezkaPoprawna(m.zrodlo)
    ? elementSciezki(serwer, m.zrodlo, { zwarty: true, rodzaj: m.plik === true ? "plik" : "katalog", etykieta: (m.rodzaj === "wolumin" ? "wolumin " : (m.plik === true ? "plik " : "katalog ")) + kluczKontenera, klucz: "montowanie|" + kluczKontenera + "|" + m.cel })
    : null;
  return [h("span", { klasa: "table-nazwa-wiersza" }, opisMontowania(m)), sciezka || (m.rodzaj === "pamiec" ? h("span", { klasa: "table-druga-linia", klucz: "tylko-w-pamieci" }, "tylko w pamięci, znika razem z kontenerem") : null)];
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
    tresc = h("ul", { klasa: "containers-montowania", klucz: "kontener|montowania|lista" }, montowania.map((m, i) => h("li", { klasa: "containers-montowanie", klucz: "kontener|montowanie|" + i },
      h("p", { klasa: "containers-montowanie-opis" }, h("strong", null, opisMontowania(m)), " w kontenerze jako ", h("span", { klasa: "mono table-mono" }, m.cel), " · ", m.zapis ? "odczyt i zapis" : "tylko odczyt"),
      podlaczonyZasob(ctx.nazwa, m, c.nazwa).slice(1))));
  }
  return sekcjaSzczegolow("montowania-kontenera", "Woluminy i katalogi", wstep, tresc,
    dane ? h("p", { klucz: "kontener|montowania|odswiez" }, h("button", {
      type: "button", klasa: "button table-przycisk button-obrys button-maly", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.odswiezMontowania, onclick: () => pobierzMontowania(ctx.nazwa),
    }, w.trwa ? "Pobieram…" : "Odśwież")) : null);
}

export function dostepneDzialaniaKontenera(c) {
  if (c.stan === "dziala") return ["restartuj-kontener", "wstrzymaj-kontener", "zatrzymaj-kontener", "usun-kontener"];
  if (c.stan === "restartuje") return ["zatrzymaj-kontener", "usun-kontener"];
  if (c.stan === "wstrzymany") return ["wznow-kontener", "zatrzymaj-kontener", "usun-kontener"];
  if (c.stan === "zatrzymany") return ["uruchom-kontener", "usun-kontener"];
  return [];
}

function przyciskKontenera(c, akcja, ctx, opcje) {
  const o = opcje || {};
  const d = DZIALANIA_KONTENEROW[akcja];
  return przyciskAkcji({
    klucz: "kontenery|" + c.nazwa + "|" + akcja + (o.duzy ? "|duzy" : ""), tekst: d.tekst, maly: !o.duzy, wSiatce: !o.duzy, wariant: o.duzy ? (d.niebezpieczne ? "button-niebezpieczny" : "button-obrys") : null,
    zwarty: o.zwarty, ikona: o.zwarty ? d.ikona : null,
    dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: d.etykieta + c.nazwa + " na serwerze " + ctx.nazwa,
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski[d.opisRef],
    dziala: () => otworzOknoAkcji(kontekstZarzadzania(akcja, ctx.nazwa, { kontener: c.nazwa }, "Kontenery", [["Serwer", ctx.nazwa], ["Kontener", c.nazwa], ["Obraz", tekstLub(c.obraz, "—")]])),
  });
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
    cofniecie: dziala ? "Wstrzymanie cofa „Wznów”, zatrzymanie „Uruchom”; dane w wolumenach zostają. " + usuniecie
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
  else if (!w.dane) tresc = entryView("dziennik-kontenera", { dane: null, blad: w.blad, trwa: !w.blad, pobrano: 0 }, { what: "dziennik kontenera", height: 120, reload: () => pobierzDziennikKontenera(ctx.nazwa, c.nazwa) });
  else if (!wiersze.length) tresc = h("p", { klasa: "przyciszone", klucz: "kontener|dziennik|pusty" }, f.szukaj.trim() ? "Żaden wiersz dziennika nie zawiera tego tekstu." : "Dziennik kontenera jest pusty.");
  else {
    tresc = h("pre", { klasa: "block-polecenia task-log", tabindex: "0", rola: "region", "aria-label": "Wiersze dziennika kontenera " + c.nazwa, klucz: "kontener|dziennik|wiersze" }, wiersze.map((x, i) => h("span", {
      klasa: ["task-log-wiersz", x.strumien === "stderr" && "tekst-uwaga"], klucz: "kontener|wiersz|" + i,
    }, (godzina(x.czas, true) || "—") + (x.strumien === "stderr" ? "  [błędy] " : "  ") + tekstLub(x.tekst, ""))));
  }
  return sekcjaSzczegolow("dziennik-kontenera", "Dziennik kontenera",
    h("form", {
      klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "kontener|dziennik|formularz",
      onsubmit: (e) => { e.preventDefault(); pobierzDziennikKontenera(ctx.nazwa, c.nazwa); },
    },
    poleWyboru({ klucz: "wiersze-dziennika-kontenera", etykieta: "Liczba wierszy", wartosc: f.wiersze, opis: OPISY.zarzadzanie.pola.wierszeDziennikaKontenera, opcje: WIERSZE_DZIENNIKA_KONTENERA, zmiana: (v) => { f.wiersze = v; } }),
    poleTekstowe({ klucz: "szukaj-dziennika-kontenera", etykieta: "Szukany tekst", wartosc: f.szukaj, maks: 100, opis: OPISY.zarzadzanie.pola.szukajDziennikaKontenera, zmiana: (v) => { f.szukaj = v; } }),
    h("button", { type: "submit", klasa: "button table-przycisk button-obrys", klucz: "kontener|dziennik|pobierz", "aria-disabled": w.trwa ? "true" : null, opis: OPISY.zarzadzanie.przyciski.pobierzDziennikKontenera }, w.trwa ? "Pobieram…" : "Pobierz dziennik")),
    tresc);
}
