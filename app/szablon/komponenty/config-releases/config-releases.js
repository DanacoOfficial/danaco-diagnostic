import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { ETYKIETY_RYZYKA } from "../../wspolne/dla-obszarow.js";
import { adresPulpitu } from "../../wspolne/trasy.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";

/* ---------- Wydania ze strony: kontrola → przygotowanie → podgląd → wydanie → po wydaniu; cofnięcie jednym przyciskiem; wysłanie gałęzi main do GitHuba osobno ---------- */
/* Moduły strony są sklejane w jeden skrypt, więc nazwy najwyższego poziomu muszą być unikalne w całej stronie (stąd przyrostki „Wydan”). */
const SERWER_WYDAN = "danaco-server";
const OKRES_ODPYTYWANIA_MS = 2000;
const MAKS_BLEDOW_POLACZENIA = 150;
const OCENY_RYZYKA_WYDAN = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };
const stanWydan = { dane: null, blad: null, trwa: false, pobrano: 0, kontrola: { trwa: false, blad: null }, podglad: null, podgladBlad: null, podgladWersja: null, zrzuty: {}, zadanie: null, postep: null, bledyPolaczenia: 0, czasomierz: null };

function polaczonyWydania() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function opisBleduWydan(r) {
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return b.komunikat + (b.pomoc ? " " + b.pomoc : "");
}

async function pobierzStanWydan(wymus) {
  if (stanWydan.trwa || (!wymus && stanWydan.pobrano) || !polaczonyWydania()) return;
  stanWydan.trwa = true;
  const r = await zadanieJson(app.adres, "/api/releases/state", { limit: 30000 });
  stanWydan.trwa = false;
  stanWydan.pobrano = Date.now();
  if (r.siec && r.dane && r.dane.ok === true) {
    Object.assign(stanWydan, { dane: r.dane, blad: null });
    if (r.dane.zadanie && r.dane.zadanie.stan === "w-toku" && !stanWydan.zadanie) rozpocznijOdpytywanieWydan(r.dane.zadanie.id);
    if (r.dane.gotowa && stanWydan.podgladWersja !== r.dane.gotowa.wersja) pobierzPodgladWydania(r.dane.gotowa.wersja);
    if (!r.dane.gotowa) Object.assign(stanWydan, { podglad: null, podgladWersja: null, zrzuty: {} });
  } else {
    stanWydan.blad = opisBleduWydan(r);
  }
  odswiezWidok();
}

async function pobierzPodgladWydania(wersja) {
  stanWydan.podgladWersja = wersja;
  stanWydan.podgladBlad = null;
  const r = await zadanieJson(app.adres, "/api/releases/preview?version=" + encodeURIComponent(wersja), { limit: 30000 });
  if (stanWydan.podgladWersja !== wersja) return;
  if (r.siec && r.dane && r.dane.ok === true) stanWydan.podglad = r.dane;
  else Object.assign(stanWydan, { podglad: null, podgladBlad: opisBleduWydan(r) });
  odswiezWidok();
}

async function pobierzZrzutWydania(wersja, nazwa) {
  stanWydan.zrzuty[nazwa] = { trwa: true };
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/releases/screenshot?version=" + encodeURIComponent(wersja) + "&name=" + encodeURIComponent(nazwa), { limit: 30000 });
  stanWydan.zrzuty[nazwa] = r.siec && r.dane && r.dane.ok === true ? { adres: "data:image/png;base64," + r.dane.dane } : { blad: opisBleduWydan(r) };
  odswiezWidok();
}

async function sprawdzWydania() {
  stanWydan.kontrola = { trwa: true, blad: null };
  odswiezWidok();
  const r = await zadanieJson(app.adres, "/api/releases/check", { metoda: "POST", cialo: {}, limit: 90000 });
  stanWydan.kontrola = { trwa: false, blad: r.siec && r.dane && r.dane.ok === true ? null : opisBleduWydan(r) };
  await pobierzStanWydan(true);
}

/* Odpytywanie postępu zadania. Instalacja uruchamia usługę diagnostyki ponownie, więc chwilowy brak odpowiedzi jest oczekiwany: zadanie działa poza usługą i stan wraca z plików. */
function rozpocznijOdpytywanieWydan(identyfikator) {
  clearTimeout(stanWydan.czasomierz);
  Object.assign(stanWydan, { zadanie: identyfikator, bledyPolaczenia: 0, postep: { id: identyfikator, stan: "w-toku", etap: "Start zadania", procent: 0, ogon: [], pamiec: {} } });
  odswiezWidok();
  stanWydan.czasomierz = setTimeout(odpytajPostepWydan, 600);
}

async function odpytajPostepWydan() {
  const identyfikator = stanWydan.zadanie;
  if (!identyfikator) return;
  const r = await zadanieJson(app.adres, "/api/releases/progress?id=" + encodeURIComponent(identyfikator), { limit: 8000 });
  if (stanWydan.zadanie !== identyfikator) return;
  if (r.siec && r.dane && r.dane.ok === true) {
    stanWydan.bledyPolaczenia = 0;
    stanWydan.postep = r.dane;
    if (r.dane.stan !== "w-toku") {
      stanWydan.zadanie = null;
      odswiezWidok();
      await pobierzStanWydan(true);
      return;
    }
  } else if (++stanWydan.bledyPolaczenia > MAKS_BLEDOW_POLACZENIA) {
    stanWydan.zadanie = null;
    stanWydan.postep = Object.assign({}, stanWydan.postep, { stan: "blad", etap: "Utracono połączenie z usługą na dłużej niż 5 minut. Sprawdź wersję na wszystkich serwerach." });
  }
  odswiezWidok();
  stanWydan.czasomierz = setTimeout(odpytajPostepWydan, OKRES_ODPYTYWANIA_MS);
}

export function pobierzWydania(t) {
  if (!t || t.widok !== "wydania" || !polaczonyWydania()) return;
  pobierzStanWydan(Date.now() - stanWydan.pobrano > 20000);
}

/* ---------- okna potwierdzenia ---------- */
function poSukcesieWydan(odp) {
  const id = odp && odp.szczegoly && odp.szczegoly.id;
  if (id) rozpocznijOdpytywanieWydan(id);
}

function kontekstAkcjiWydan(akcja, cel, opisy) {
  return Object.assign({ serwer: SERWER_WYDAN, akcja, cel, kicker: "Wydania", ostrzezenia: [], poSukcesie: poSukcesieWydan }, opisy);
}

function kontekstPrzygotowania() {
  return kontekstAkcjiWydan("release-prepare", {}, {
    tytul: "Przygotować wersję do wydania?", przycisk: "Przygotuj", tytulSukcesu: "Przygotowanie rozpoczęte", tytulBledu: "Nie rozpoczęto przygotowania",
    fakty: [["Kroki", "kontrola, testy, numer wersji, przeglądarka i staging"], ["Czas", "ok. 2 min 25 s"], ["Produkcja", "bez zmian"]],
    coSieStanie: ["Narzędzie wydań sprawdza kod z gałęzi main i zostawia wersję „gotową”. Produkcja się nie zmienia, a wydanie to osobny krok."],
    ryzyko: { poziom: "niskie", powod: "przygotowanie uruchamia tylko testy i próbną usługę (staging)." }, cofniecie: "Przygotowaną wersję można zostawić albo przygotować od nowa.",
  });
}

function kontekstWydania(g, p) {
  const ryzyko = p ? p.ryzyko : { poziom: "srednie", powod: "nie wczytano podglądu zmian." };
  return kontekstAkcjiWydan("release-run", { wersja: g.wersja }, {
    tytul: "Wydać wersję " + g.wersja + " na produkcję?", przycisk: "Wydaj", tytulSukcesu: "Wydanie rozpoczęte", tytulBledu: "Nie rozpoczęto wydania",
    fakty: [["Wersja", g.wersja], ["Obecna produkcja", stanWydan.dane.produkcja ? stanWydan.dane.produkcja.wersja : "—"], ["Serwery", "danaco-server i danaco-nexus"], ["Zatwierdzenia", p ? String(p.liczba_commitow) : "—"], ["Czas", "ok. 1 min"]],
    coSieStanie: ["Wersja zostanie zainstalowana na wszystkich serwerach, a usługa diagnostyki uruchomi się ponownie: strona rozłączy się na kilka sekund i połączy sama.",
      "Po instalacji program sprawdza obie usługi, odpowiedź strony i pamięć (3 pomiary co minutę). Przy błędzie albo pamięci powyżej 95 % limitu produkcja wraca sama do poprzedniej wersji."],
    ryzyko, cofniecie: "Przycisk „Cofnij” przywraca poprzednią wersję (" + (stanWydan.dane.poprzednia || "brak") + ") na wszystkich serwerach w ok. 40 s.",
  });
}

function kontekstCofnieciaWydania(wersja) {
  return kontekstAkcjiWydan("release-rollback", wersja ? { wersja } : {}, {
    tytul: wersja ? "Cofnąć do wersji " + wersja + "?" : "Cofnąć produkcję do poprzedniej wersji?", przycisk: "Cofnij", tytulSukcesu: "Cofnięcie rozpoczęte", tytulBledu: "Nie rozpoczęto cofnięcia",
    fakty: [["Do wersji", wersja || stanWydan.dane.poprzednia || "—"], ["Z wersji", stanWydan.dane.produkcja ? stanWydan.dane.produkcja.wersja : "—"], ["Serwery", "danaco-server i danaco-nexus"], ["Czas", "ok. 40 s"]],
    coSieStanie: ["Produkcja wróci do starszego kodu na wszystkich serwerach, a usługa diagnostyki uruchomi się ponownie. Cofnięcie pomija testy staging, a po nim idzie ta sama kontrola co po wydaniu."],
    ryzyko: { poziom: "srednie", powod: "produkcja wraca do starszego kodu, który nie zna najnowszych zmian." }, cofniecie: "Wersję, z której cofasz, można wydać ponownie albo przygotować od nowa.",
  });
}

function kontekstPushu() {
  return kontekstAkcjiWydan("push-main", {}, {
    tytul: "Wysłać gałąź main do GitHuba?", przycisk: "Wyślij", tytulSukcesu: "Wysyłanie rozpoczęte", tytulBledu: "Nie rozpoczęto wysyłania",
    fakty: [["Zatwierdzenia do wysłania", stanWydan.dane.przed_githubem === null ? "?" : String(stanWydan.dane.przed_githubem)], ["Gałąź", "main"], ["Poświadczenia", "konto GitHub wydań"]],
    coSieStanie: ["Zatwierdzenia gałęzi main trafią do GitHuba bez nadpisywania historii. Wysyłanie nigdy nie idzie samo."],
    ryzyko: { poziom: "niskie", powod: "wysłanie tylko dodaje zatwierdzenia do zdalnego repozytorium." }, cofniecie: "Nie ze strony: wysłane zatwierdzenia poprawia się nowym zatwierdzeniem odwracającym.",
  });
}

/* ---------- widok ---------- */
const POZIOMY_KONTROLI = { ok: "ok", uwaga: "uwaga", blad: "krytyczne", info: "info", neutralne: "neutralna" };

function krokiWydania(kroki) {
  return h("ol", { klasa: "config-releases-kroki", "aria-label": "Kroki wydania", klucz: "kroki" }, tablica(kroki).map((k) => h("li", { klasa: "config-releases-krok", "data-stan": k.stan, klucz: "krok|" + k.id, "aria-current": k.stan === "biezacy" ? "step" : null }, k.etykieta)));
}

function blokKontroli(dane) {
  const k = dane.kontrola;
  const pozycje = k ? tablica(k.pozycje) : [];
  return blok({ klucz: "config-releases-kontrola", tytul: "Kontrola", klasaTytulu: "k-tytul-karty", podtytul: k ? "Sprawdzono " + czasZWiekiem(k.zmierzono) : "Kontrola jeszcze nie była uruchamiana." },
    stanWydan.kontrola.blad ? komunikat("krytyczne", stanWydan.kontrola.blad, null) : null,
    pozycje.length ? h("ul", { klasa: "config-releases-lista", klucz: "kontrola|lista" }, pozycje.map((p) => h("li", { klucz: "kontrola|" + p.klucz }, h("span", null, p.nazwa), plakietka(POZIOMY_KONTROLI[p.stan] || "neutralna", p.tekst, null)))) : null,
    h("div", { klasa: "config-releases-rzad", klucz: "kontrola|przyciski" },
      przyciskAkcji({ klucz: "config-releases|sprawdz", tekst: stanWydan.kontrola.trwa ? "Sprawdzam…" : "Sprawdź teraz", dostepna: !stanWydan.kontrola.trwa, maly: true, opis: "Sprawdza drzewo robocze, gałąź, miejsce, blokadę, nexus, rozmiar strony i pamięć obu usług. Niczego nie zmienia.", dziala: sprawdzWydania })));
}

function zrzutyTestu(p) {
  const zrzuty = tablica(p.staging.zrzuty);
  if (!zrzuty.length) return null;
  return h("div", { klasa: "config-releases-zrzuty", klucz: "podglad|zrzuty", "aria-label": "Zrzuty ekranu z testu staging" }, zrzuty.map((z) => {
    const w = stanWydan.zrzuty[z.nazwa];
    return h("figure", { klasa: "config-releases-zrzut", klucz: "zrzut|" + z.nazwa },
      w && w.adres ? h("img", { klasa: "config-releases-miniatura", src: w.adres, alt: "Zrzut ekranu: " + z.podpis }) : h("button", {
        type: "button", klasa: "config-releases-miniatura config-releases-miniatura-pusta", disabled: w && w.trwa ? true : null, opis: w && w.blad ? w.blad : "Wczytuje zrzut ekranu z testu staging.",
        onclick: () => pobierzZrzutWydania(p.wersja, z.nazwa),
      }, w && w.trwa ? "Wczytuję…" : (w && w.blad ? "Nie wczytano" : "Pokaż")),
      h("figcaption", null, z.podpis));
  }));
}

function blokPodgladuWydania(dane) {
  const g = dane.gotowa;
  const p = stanWydan.podglad;
  const zajete = dane.blokada_zajeta || !!stanWydan.zadanie;
  const przyciski = h("div", { klasa: "config-releases-rzad", klucz: "podglad|przyciski" },
    przyciskAkcji({ klucz: "config-releases|przygotuj", tekst: "Przygotuj", dostepna: !zajete, maly: false, wariant: "przycisk-obrys", powodBlokady: "Inne wydanie albo przygotowanie właśnie trwa.", opis: "Kontrola, testy i staging dla kodu z gałęzi main; produkcja się nie zmienia.", dziala: () => otworzOknoAkcji(kontekstPrzygotowania()) }),
    przyciskAkcji({ klucz: "config-releases|wydaj", tekst: "Wydaj", dostepna: !!g && !zajete, maly: false, wariant: "przycisk", powodBlokady: g ? "Inne wydanie albo przygotowanie właśnie trwa." : "Najpierw przygotuj wersję.", opis: "Instaluje przygotowaną wersję na wszystkich serwerach z kontrolą pamięci i powrotem przy błędzie.", dziala: () => otworzOknoAkcji(kontekstWydania(g, p)) }),
    przyciskAkcji({ klucz: "config-releases|wyslij", tekst: "Wyślij main", dostepna: !zajete && (dane.przed_githubem || 0) > 0, maly: false, wariant: "przycisk-obrys", powodBlokady: "Nie ma zatwierdzeń do wysłania do GitHuba.", opis: "Wysyła zatwierdzenia gałęzi main do GitHuba po potwierdzeniu; nigdy automatycznie.", dziala: () => otworzOknoAkcji(kontekstPushu()) }),
    przyciskAkcji({ klucz: "config-releases|cofnij", tekst: "Cofnij", dostepna: !zajete && !!dane.poprzednia, maly: false, wariant: "przycisk-niebezpieczny config-releases-do-prawej", powodBlokady: zajete ? "Inne wydanie albo przygotowanie właśnie trwa." : "Nie ma poprzedniej wersji produkcji.", opis: "Przywraca poprzednią wersję produkcji na wszystkich serwerach jednym przyciskiem.", dziala: () => otworzOknoAkcji(kontekstCofnieciaWydania(null)) }));
  if (!g) {
    return blok({ klucz: "config-releases-podglad", tytul: "Podgląd", klasaTytulu: "k-tytul-karty", podtytul: "Brak przygotowanej wersji." },
      komunikat("info", "Przygotuj wersję: kontrola, testy i staging dla kodu z gałęzi main. Podgląd, zrzuty i ryzyko pojawią się tutaj.", null), przyciski);
  }
  return blok({ klucz: "config-releases-podglad", tytul: "Podgląd · wersja " + g.wersja, klasaTytulu: "k-tytul-karty", podtytul: "Przygotowano " + czasZWiekiem(g.czas) + (g.test === "bez-testow" ? " bez testów" : "") },
    stanWydan.podgladBlad ? komunikat("krytyczne", stanWydan.podgladBlad, null) : null,
    !p && !stanWydan.podgladBlad ? ladowanie("Wczytuję podgląd zmian…", "podglad|ladowanie") : null,
    p ? [
      h("div", { klasa: "config-releases-rzad", klucz: "podglad|podsumowanie" },
        plakietka("info", ilosc(p.liczba_commitow, "zatwierdzenie", "zatwierdzenia", "zatwierdzeń"), null), plakietka("neutralna", ilosc(p.pliki, "plik", "pliki", "plików"), null),
        h("span", { klasa: "config-releases-dodane" }, "+" + liczba(p.dodane, 0)), h("span", { klasa: "config-releases-usuniete" }, "−" + liczba(p.usuniete, 0)),
        plakietka(OCENY_RYZYKA_WYDAN[p.ryzyko.poziom] || "uwaga", "Ryzyko: " + (ETYKIETY_RYZYKA[p.ryzyko.poziom] || "nieznane"), p.ryzyko.powod),
        p.staging.zgodny ? plakietka(p.staging.nieudane ? "krytyczne" : "ok", "Staging " + p.staging.udane + (p.staging.nieudane ? " · błędy " + p.staging.nieudane : " OK"), null)
          : plakietka("uwaga", "Brak wyniku staging dla tej wersji", "Ostatni test staging dotyczył innej wersji.")),
      p.staging.zgodny ? zrzutyTestu(p) : null,
      h("h3", { klasa: "k-etykieta" }, "Zatwierdzenia od produkcji"),
      h("ul", { klasa: "config-releases-zatwierdzenia", klucz: "podglad|zatwierdzenia" }, tablica(p.commity).map((c) => h("li", { klucz: "zatwierdzenie|" + c.sha }, h("b", null, c.sha), c.temat))),
    ] : null,
    przyciski);
}

function blokPostepuWydan() {
  const p = stanWydan.postep;
  if (!p) return null;
  const poziom = p.stan === "ok" ? "ok" : (p.stan === "w-toku" ? "info" : "krytyczne");
  const komunikatKonca = { ok: "Zadanie zakończone.", blad: "Zadanie zakończyło się błędem.", odrzucone: "Zadanie odrzucone: blokada wydań jest zajęta.", nieznane: "Brak zapisu tego zadania." }[p.stan];
  return blok({ klucz: "config-releases-postep", tytul: "Postęp zadania", klasaTytulu: "k-tytul-karty", podtytul: p.id },
    h("div", { klasa: "config-releases-postep", klucz: "postep|pasek", "aria-live": "polite" },
      miernik({ wartosc: p.procent || 0, maks: 100, poziom: poziom === "krytyczne" ? "krytyczne" : "neutralne", etykieta: "Postęp zadania", gruby: true }),
      h("p", { klasa: "config-releases-mono", klucz: "postep|etap" }, (p.procent || 0) + " % · " + (p.etap || "…"))),
    stanWydan.bledyPolaczenia > 0 && p.stan === "w-toku" ? komunikat("info", "Usługa diagnostyki uruchamia się ponownie albo nie odpowiada. Zadanie działa poza nią; stan wróci za chwilę.", null) : null,
    komunikatKonca ? komunikat(poziom, komunikatKonca + (p.blad ? " " + p.blad : ""), null) : null,
    tablica(p.ogon).length ? h("pre", { klasa: "config-releases-kod", tabindex: "0", "aria-label": "Ostatnie wiersze dziennika zadania", klucz: "postep|ogon" }, p.ogon.join("\n")) : null);
}

function wierszPamieciWydan(serwer, udzial) {
  return h("div", { klasa: "config-releases-pamiec", klucz: "pamiec|" + serwer },
    h("span", null, "Pamięć " + serwer.replace("danaco-", "")),
    miernik({ wartosc: (udzial || 0) * 100, maks: 100, poziom: udzial > 0.95 ? "krytyczne" : (udzial > 0.85 ? "uwaga" : "neutralne"), etykieta: "Pamięć usługi " + serwer, progi: [95] }),
    h("span", { klasa: "config-releases-mono" }, udzial === null || udzial === undefined ? "bez limitu" : liczba(udzial * 100, 1) + " %"));
}

function blokPoWydaniu(dane) {
  const p = stanWydan.postep;
  const dotyczy = p && (p.akcja === "release-run" || p.akcja === "release-rollback");
  const w = dotyczy ? p.rejestr : null;
  const pamiec = dotyczy ? p.pamiec || {} : {};
  const pozycje = [
    ["Kontrola produkcji", w ? w.kontrola_produkcji === "ok" : null], ["Kontrola pamięci", w ? w.kontrola_pamieci === "ok" : null],
  ];
  return blok({ klucz: "config-releases-po-wydaniu", tytul: "Po wydaniu", klasaTytulu: "k-tytul-karty", podtytul: dotyczy ? "Zadanie " + p.id : "Pojawi się po wydaniu albo cofnięciu." },
    Object.keys(pamiec).length ? Object.entries(pamiec).map(([serwer, udzial]) => wierszPamieciWydan(serwer, udzial)) : h("p", { klasa: "przyciszone", klucz: "po|brak-pamieci" }, "Pomiary pamięci (3 co minutę) pokażą się w trakcie wydania."),
    h("ul", { klasa: "config-releases-lista", klucz: "po|lista" }, pozycje.map(([nazwa, ok]) => h("li", { klucz: "po|" + nazwa }, h("span", null, nazwa), plakietka(ok === null ? "neutralna" : (ok ? "ok" : "krytyczne"), ok === null ? "—" : (ok ? "OK" : "Błąd"), null)))),
    dane.produkcja ? h("p", { klasa: "k-maly", klucz: "po|wersja" }, "Na produkcji: " + dane.produkcja.wersja + (dane.produkcja.od ? " od " + czasZWiekiem(dane.produkcja.od) : "") + ".") : null);
}

function blokHistoriiWydan(dane) {
  const wpisy = tablica(dane.historia);
  return blok({ klucz: "config-releases-historia", tytul: "Historia", klasaTytulu: "k-tytul-karty", podtytul: ilosc(wpisy.length, "wpis", "wpisy", "wpisów") },
    !wpisy.length ? h("p", { klasa: "przyciszone" }, "Rejestr wydań jest pusty.") : h("table", { klasa: "config-releases-tabela", klucz: "historia|tabela" },
      h("thead", null, h("tr", null, ["Wersja", "Od", "Do", "Test", "Czas", ""].map((n, i) => h("th", { scope: "col", klucz: "hist|th|" + i, klasa: i === 4 ? "config-releases-liczba" : null }, n)))),
      h("tbody", null, wpisy.map((w) => h("tr", { klucz: "hist|" + w.wersja + "|" + w.od },
        h("td", { klasa: "config-releases-mono" }, h("b", null, w.wersja), w.cofniecie_z ? " (cofnięcie z " + w.cofniecie_z + ")" : ""),
        h("td", null, w.od ? czasZWiekiem(w.od) : "—"), h("td", null, w.na_produkcji ? "teraz" : (w.do ? czasZWiekiem(w.do) : "—")),
        h("td", null, plakietka(w.test === "ok" ? "ok" : (w.test === "bez-testow" ? "uwaga" : "krytyczne"), w.test === "ok" ? "OK" : (w.test === "bez-testow" ? "Bez testów" : String(w.test || "—")), null)),
        h("td", { klasa: "config-releases-liczba" }, w.czas_s ? Math.floor(w.czas_s / 60) + " min " + String(Math.round(w.czas_s % 60)).padStart(2, "0") + " s" : "—"),
        h("td", null, w.byla_na_produkcji && !w.na_produkcji && !stanWydan.zadanie && !dane.blokada_zajeta
          ? przyciskAkcji({ klucz: "config-releases|cofnij-tu|" + w.wersja, tekst: "Cofnij tu", dostepna: true, maly: true, opis: "Cofa produkcję do tej wersji na wszystkich serwerach.", dziala: () => otworzOknoAkcji(kontekstCofnieciaWydania(w.wersja)) }) : null))))));
}

export function widokWydania() {
  const naglowek = {
    tytul: "Wydania", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Wydania" }], kicker: "Narzędzia · Program", h1: "Wydania",
    lead: "Staging i produkcja: kontrola, podgląd, wydanie z kontrolą pamięci i cofnięcie jednym przyciskiem.",
    akcjePasma: [h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "wydania|odswiez", etykieta: "Odśwież wydania", opis: "Pobiera stan wydań od nowa. Niczego nie zmienia.", onclick: () => pobierzStanWydan(true) }, ikona("odswiez"))],
  };
  if (!polaczonyWydania()) return Object.assign(naglowek, { tresc: [komunikat("info", "Wydania są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!stanWydan.dane) return Object.assign(naglowek, { tresc: [stanWydan.blad ? bladPobierania(stanWydan.blad, () => pobierzStanWydan(true), "wydania|blad") : ladowanie("Wczytuję stan wydań…", "wydania|ladowanie")] });
  const d = stanWydan.dane;
  if (!d.dostepne) return Object.assign(naglowek, { tresc: [komunikat("info", d.powod || "Wydania działają tylko na serwerze, na którym leży projekt.", null)] });
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wersja", d.produkcja ? d.produkcja.wersja : null], ["Od", d.produkcja && d.produkcja.od ? czasZWiekiem(d.produkcja.od) : null],
      ["Przed GitHubem", d.przed_githubem === null ? null : ilosc(d.przed_githubem, "zatwierdzenie", "zatwierdzenia", "zatwierdzeń")], ["Serwery", "danaco-server, danaco-nexus"]], "Produkcja"),
    tresc: [
      stanWydan.blad ? komunikat("uwaga", stanWydan.blad + " Pokazuję dane sprzed chwili.", null) : null,
      krokiWydania(d.kroki),
      h("div", { klasa: "config-releases-uklad", klucz: "uklad|1" }, blokKontroli(d), blokPodgladuWydania(d)),
      stanWydan.postep ? blokPostepuWydan() : null,
      h("div", { klasa: "config-releases-uklad", klucz: "uklad|2" }, blokPoWydaniu(d), blokHistoriiWydan(d)),
    ],
  });
}
