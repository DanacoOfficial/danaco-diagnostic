import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { KARTY_KOSZTOW, adresKontModelu, adresKosztow, adresPulpitu } from "../../wspolne/trasy.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Koszty i limity: konta modelu, zużycie sesji i agentów, limity z formularzem zbudowanym ze schematu. Strona pokazuje i alarmuje; limity egzekwuje program hooków. ---------- */
const SERWER_ZAPISU_LIMITOW = "danaco-server";
const ETYKIETY_KART = { konta: "Konta", zuzycie: "Zużycie", limity: "Limity" };
const GRUPY_ZUZYCIA = [["session", "Sesje"], ["day", "Dni"], ["agent", "Agenci w tle"], ["model", "Modele"], ["account", "Konta systemowe"], ["project", "Projekty"]];
const ZAKRESY_ZUZYCIA = [["1", "Dziś"], ["7", "7 dni"], ["30", "30 dni"]];
const ETYKIETY_POZIOMOW_LIMITU = { ok: "W normie", uwaga: "Od 80 %", krytyczne: "Limit przekroczony" };
const filtrKosztow = { grupa: "session", dni: "7" };
const stanLimitow = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0 };

function polaczonyKoszty() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function usd(wartosc) {
  return Number.isFinite(wartosc) ? "$" + liczba(wartosc, 2) : "—";
}

/* Kwota liczona stawką cennika bez potwierdzenia dostawcy (`szacunkowa` w odpowiedzi): przybliżona. */
function plakietkaStawkiSzacunkowej() {
  return plakietka("neutralna", "stawka szacunkowa", "Cennik tego modelu nie pochodzi z dokumentu dostawcy, więc kwota jest przybliżona.");
}

function dataIso(przesuniecieDni) {
  return new Date(Date.now() - przesuniecieDni * 86400000).toISOString().slice(0, 10);
}

function sciezkaZuzycia() {
  return "/api/costs/usage?group=" + encodeURIComponent(filtrKosztow.grupa) + "&from=" + dataIso(Number(filtrKosztow.dni) - 1) + "&to=" + dataIso(0);
}

export function pobierzKoszty(t) {
  if (!t || t.widok !== "koszty" || !polaczonyKoszty()) return;
  const sciezka = t.karta === "zuzycie" ? sciezkaZuzycia() : (t.karta === "limity" ? "/api/costs/limits" : "/api/costs/accounts");
  // Dane starsze niż minuta są pobierane od nowa przy wejściu na kartę (agregacja kosztów odświeża się co 5 minut).
  pobierzZasob(sciezka, Date.now() - wpisZasobu(sciezka).pobrano > 60000);
}

function odswiezDane(t) {
  if (t.karta === "konta") pobierzZasob("/api/costs/accounts", true);
  else if (t.karta === "zuzycie") pobierzZasob(sciezkaZuzycia(), true);
  else pobierzZasob("/api/costs/limits", true);
}

function zawartosc(sciezka, nazwa, budowa) {
  const wpis = wpisZasobu(sciezka);
  if (!wpis.dane) return [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(sciezka, true), "koszty|blad|" + nazwa) : ladowanie("Wczytuję dane kosztów…", "koszty|ladowanie|" + nazwa)];
  return budowa(wpis.dane);
}

/* ---------- Konta ---------- */
function kartaKonta(k) {
  const poziom = (u) => (u >= 0.95 ? "krytyczne" : (u >= 0.8 ? "uwaga" : "neutralne"));
  return h("article", { klasa: ["config-costs-konto", k.wolne ? null : "config-costs-konto-zajete"], klucz: "konto|" + k.id, "aria-label": "Konto modelu " + k.id },
    h("div", { klasa: "config-costs-konto-naglowek" }, h("h3", { klasa: "config-costs-konto-nazwa" }, k.id), plakietka(k.wolne ? "ok" : (k.stan === "limited" ? "krytyczne" : "uwaga"), k.wolne ? "Wolne" : (k.stan === "limited" ? "Na limicie" : k.stan), null)),
    h("div", { klasa: "config-costs-okno", klucz: "okno5|" + k.id }, h("span", null, "Okno 5 h"), miernik({ wartosc: (k.util_5h || 0) * 100, maks: 100, poziom: poziom(k.util_5h), etykieta: "Okno 5 godzin konta " + k.id, progi: [80] }), h("span", { klasa: "config-costs-liczba" }, liczba((k.util_5h || 0) * 100, 0) + " %")),
    h("div", { klasa: "config-costs-okno", klucz: "okno7|" + k.id }, h("span", null, "Tydzień"), miernik({ wartosc: (k.util_7d || 0) * 100, maks: 100, poziom: poziom(k.util_7d), etykieta: "Okno 7 dni konta " + k.id, progi: [80] }), h("span", { klasa: "config-costs-liczba" }, liczba((k.util_7d || 0) * 100, 0) + " %")),
    h("p", { klasa: "k-maly" }, "Odnowienie 5 h: ", k.reset_5h ? czasZWiekiem(k.reset_5h) : "—", " · tygodnia: ", k.reset_7d ? czasZWiekiem(k.reset_7d) : "—"),
    k.agenci_usd ? h("p", { klasa: "k-maly" }, "Agenci w tle na tym koncie: " + usd(k.agenci_usd)) : null);
}

function trescKont() {
  return zawartosc("/api/costs/accounts", "konta", (d) => {
    if (!d.dostepne) return [komunikat("info", d.powod, null)];
    return [
      ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
      d.stare ? komunikat("uwaga", "Stan kont modelu jest starszy niż pół godziny.", null) : null,
      h("div", { klasa: "config-costs-konta", klucz: "konta|karty" }, tablica(d.konta).map(kartaKonta)),
      h("p", { klasa: "k-maly", klucz: "konta|zarzadzanie" }, h("a", { href: adresKontModelu() }, "Zarządzaj kontami"), " — klucze dostępu, organizacje i reguły przełączania kont."),
      h("p", { klasa: "k-maly", klucz: "konta|stopka" }, ilosc(d.dostepne_konta, "wolne konto", "wolne konta", "wolnych kont") + " z " + tablica(d.konta).length + ". Odczyt " + (d.zaktualizowano ? czasZWiekiem(d.zaktualizowano) : "—") + " z serwera " + (d.host || "—") + "."),
    ];
  });
}

/* ---------- Zużycie ---------- */
function paskiFiltrow() {
  return h("div", { klasa: "config-costs-filtry", klucz: "zuzycie|filtry" },
    h("div", { klasa: "pole" }, h("label", { for: "config-costs-grupa" }, "Grupuj według"),
      h("select", { id: "config-costs-grupa", onchange: (e) => { filtrKosztow.grupa = e.target.value; pobierzZasob(sciezkaZuzycia(), false); odswiezWidok(); } },
        GRUPY_ZUZYCIA.map(([v, e]) => h("option", { value: v, selected: v === filtrKosztow.grupa ? true : null, klucz: "grupa|" + v }, e)))),
    h("div", { klasa: "pole" }, h("label", { for: "config-costs-zakres" }, "Zakres"),
      h("select", { id: "config-costs-zakres", onchange: (e) => { filtrKosztow.dni = e.target.value; pobierzZasob(sciezkaZuzycia(), false); odswiezWidok(); } },
        ZAKRESY_ZUZYCIA.map(([v, e]) => h("option", { value: v, selected: v === filtrKosztow.dni ? true : null, klucz: "zakres|" + v }, e)))));
}

function trescZuzycia() {
  return [paskiFiltrow(), ...zawartosc(sciezkaZuzycia(), "zuzycie", (d) => {
    if (d.brak_danych) return [komunikat("info", "Agregacja kosztów jeszcze nie zapisała wyniku. Pierwszy wynik pojawi się w ciągu kilku minut.", null)];
    const pozycje = tablica(d.pozycje);
    const maks = Math.max(0.0001, ...pozycje.map((p) => p.usd || 0));
    return [
      d.stare ? komunikat("uwaga", "Dane kosztów są starsze niż 5 minut; odświeżenie zostało zlecone.", null) : null,
      blok({ klucz: "config-costs-zuzycie", tytul: "Zużycie " + d.od + " – " + d.do, klasaTytulu: "k-tytul-karty", podtytul: "Razem " + usd(d.razem_usd) + " · cennik: " + (d.cennik ? d.cennik.zrodlo : "—") + " · liczone z zapisów zużycia, bez powtórzeń · doba UTC" },
        !pozycje.length ? h("p", { klasa: "przyciszone" }, "Brak zużycia w tym zakresie.") : h("table", { klasa: "config-costs-tabela", klucz: "zuzycie|tabela" },
          h("thead", null, h("tr", null, h("th", { scope: "col" }, "Pozycja"), h("th", { scope: "col" }, "Udział"), h("th", { scope: "col", klasa: "config-costs-liczba" }, "USD"), h("th", { scope: "col", klasa: "config-costs-liczba" }, "Tury"))),
          h("tbody", null, pozycje.map((p) => h("tr", { klucz: "zuzycie|" + p.id },
            h("th", { scope: "row" }, p.etykieta, p.stan ? h("span", { klasa: "przyciszone" }, " · " + p.stan) : null, p.projekt ? h("span", { klasa: "przyciszone" }, " · " + p.projekt) : null),
            h("td", null, miernik({ wartosc: (p.usd / maks) * 100, maks: 100, poziom: "neutralne", etykieta: "Udział w największej pozycji" })),
            h("td", { klasa: "config-costs-liczba" }, usd(p.usd), p.szacunkowa ? [" ", plakietkaStawkiSzacunkowej()] : null), h("td", { klasa: "config-costs-liczba" }, p.tury === undefined || p.tury === null ? "—" : liczba(p.tury, 0))))))),
    ];
  })];
}

/* ---------- Limity ---------- */
function kopiaLimitow(x) {
  return JSON.parse(JSON.stringify(x));
}

function przygotujLimity(konf) {
  if (stanLimitow.baza === konf.baza && stanLimitow.poczatek) return;
  const poczatek = {};
  for (const p of tablica(konf.pola)) poczatek[p.pole] = p.wartosc;
  Object.assign(stanLimitow, { baza: konf.baza, numer: stanLimitow.numer + 1, poczatek, biezace: kopiaLimitow(poczatek), podglad: null, trwa: false, blad: null });
}

function zmienioneLimity() {
  const wynik = {};
  for (const pole of Object.keys(stanLimitow.poczatek)) {
    if (JSON.stringify(stanLimitow.biezace[pole]) !== JSON.stringify(stanLimitow.poczatek[pole])) wynik[pole] = stanLimitow.biezace[pole];
  }
  return wynik;
}

async function podgladLimitow(konf) {
  Object.assign(stanLimitow, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "limits", baza: konf.baza, autor: stanLimitow.autor, ...zmienioneLimity() });
  stanLimitow.trwa = false;
  if (odp.ok) {
    stanLimitow.podglad = odp.dane;
    stanLimitow.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanLimitow.blad = odp;
  }
  odswiezWidok();
}

function poleLimitu(p) {
  const id = "config-costs-" + p.pole.replace(".", "-");
  const ma = (v) => v !== null && v !== undefined;
  const dolna = ma(p.min) ? (p.minWylacznie ? "więcej niż " : "od ") + p.min : "";
  const gorna = ma(p.max) ? (p.maxWylacznie ? "mniej niż " : "do ") + p.max : "";
  const zakres = [dolna, gorna].filter(Boolean).join(" ") || "bez granic";
  const bezLimitu = p.dopuszczaNull ? " Puste pole = bez limitu." : "";
  const aktualna = stanLimitow.biezace[p.pole];
  return h("div", { klasa: "pole", klucz: "limit|pole|" + p.pole },
    h("label", { for: id }, p.tytul),
    h("input", {
      type: "number", id, min: ma(p.min) && !p.minWylacznie ? String(p.min) : null, max: ma(p.max) && !p.maxWylacznie ? String(p.max) : null, step: p.typ === "integer" ? "1" : "any", klucz: "limit|wartosc|" + p.pole + "|" + stanLimitow.numer,
      wartosc: ma(aktualna) ? String(aktualna) : "", placeholder: p.dopuszczaNull ? "bez limitu" : null,
      oninput: (e) => {
        const tekst = e.target.value.trim(); const n = Number(tekst);
        stanLimitow.biezace[p.pole] = tekst === "" ? (p.dopuszczaNull ? null : "") : (Number.isFinite(n) ? n : tekst);
        Object.assign(stanLimitow, { podglad: null, blad: null });
        odswiezWidok();
      },
    }),
    h("span", { klasa: "przyciszone k-maly" }, p.opis + " Zakres: " + zakres + "." + bezLimitu + (ma(p.domyslna) ? " Domyślnie " + p.domyslna + "." : "") + (p.jawna ? "" : " Wartość domyślna ze schematu.")));
}

function formularzLimitow(konf) {
  if (konf.blad) return komunikat("uwaga", "Limitów nie da się edytować: " + konf.blad, null);
  przygotujLimity(konf);
  const grupy = new Map();
  for (const p of tablica(konf.pola)) grupy.set(p.grupa, [...(grupy.get(p.grupa) || []), p]);
  const liczbaZmian = Object.keys(zmienioneLimity()).length;
  return blok({ klucz: "config-costs-formularz", tytul: "Limity pracy", klasaTytulu: "k-tytul-karty", podtytul: "Schemat pól i granice pochodzą z " + (konf.schemat === "danaco-config" ? "repozytorium konfiguracji (danaco-config)" : "kopii w programie, do czasu wdrożenia schematu w danaco-config") + "." },
    komunikat("info", "Strona nie egzekwuje limitów. Po przekroczeniu praca agentów zostaje zatrzymana, powstaje raport limitu i sprawa do rozstrzygnięcia; odczyt dalej jest dozwolony. Nowe wartości dostanie następna sesja.", null),
    [...grupy.entries()].map(([grupa, pola]) => h("fieldset", { klasa: "config-costs-grupa", klucz: "limit|grupa|" + grupa }, h("legend", null, grupa), h("div", { klasa: "config-costs-pola" }, pola.map(poleLimitu)))),
    h("div", { klasa: "config-costs-przyciski", klucz: "limit|przyciski|" + stanLimitow.numer },
      h("p", { klasa: "config-costs-zmiany", "aria-live": "polite" }, liczbaZmian ? "Zmienione limity: " + liczbaZmian + "." : "Nic nie zmieniono."),
      h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: liczbaZmian && !stanLimitow.trwa ? null : true, opis: "Sprawdza wartości względem schematu i pokazuje różnice „było → będzie”; niczego nie zapisuje.", onclick: () => podgladLimitow(konf) },
        stanLimitow.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczbaZmian ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { stanLimitow.poczatek = null; Object.assign(stanLimitow, { podglad: null, blad: null }); odswiezWidok(); } }, "Odrzuć zmiany")),
    blokPodgladuZasobu(stanLimitow, { serwerZapisu: SERWER_ZAPISU_LIMITOW, klucz: "limity", tytul: "Podgląd zmiany limitów", poSukcesie: () => { stanLimitow.poczatek = null; } }));
}

function blokZuzyciaWobecLimitow(d) {
  const pozycje = tablica(d.pozycje);
  return blok({ klucz: "config-costs-wobec-limitow", tytul: "Zużycie wobec limitów", klasaTytulu: "k-tytul-karty", podtytul: "Sesje z ostatniej doby, zespoły ról i agenci w tle. Alarm od 80 %, krytyczny od 100 %." },
    !pozycje.length ? h("p", { klasa: "przyciszone" }, "Brak pozycji do pokazania (nic nie zbliża się do limitu albo agregacja jeszcze nie zapisała wyniku).")
      : h("ul", { klasa: "config-costs-limity", klucz: "limity|lista" }, pozycje.map((p) => h("li", { klucz: "limit|" + p.id },
        h("span", null, p.etykieta), miernik({ wartosc: Math.min(p.udzial, 1) * 100, maks: 100, poziom: p.poziom === "ok" ? "neutralne" : p.poziom, etykieta: p.etykieta, progi: [80] }),
        h("span", { klasa: "config-costs-liczba" }, usd(p.zuzycie_usd) + " / " + usd(p.limit_usd), p.szacunkowa ? [" ", plakietkaStawkiSzacunkowej()] : null), plakietka(p.poziom === "ok" ? "ok" : p.poziom, ETYKIETY_POZIOMOW_LIMITU[p.poziom] + " · " + liczba(p.udzial * 100, 0) + " %", null)))));
}

function blokSpraw(d) {
  const sprawy = tablica(d.sprawy);
  return blok({ klucz: "config-costs-sprawy", tytul: "Sprawy o przekroczonym limicie", klasaTytulu: "k-tytul-karty", podtytul: "Sprawy z polecenia /nadzor-decyzje: strona je pokazuje, a rozstrzygnięcie jest w oknie sesji." },
    !sprawy.length ? h("p", { klasa: "przyciszone" }, "Brak otwartych spraw o przekroczeniu limitu.") : h("ul", { klasa: "config-costs-limity", klucz: "sprawy|lista" },
      sprawy.map((s, i) => h("li", { klucz: "sprawa|" + i }, h("span", null, s.tytul), plakietka("uwaga", s.stan, null), h("span", { klasa: "przyciszone k-maly" }, s.plik)))));
}

function trescLimitow() {
  return zawartosc("/api/costs/limits", "limity", (d) => [
    ...tablica(d.alarmy).map((a) => komunikat(a.poziom === "krytyczne" ? "krytyczne" : "uwaga", a.tekst, null)),
    blokZuzyciaWobecLimitow(d), blokSpraw(d), formularzLimitow(d.konfiguracja || { blad: "Brak odczytu limitów.", pola: [] }),
  ]);
}

/* ---------- widok ---------- */
function nawigacjaKart(biezaca) {
  return h("nav", { klasa: "config-costs-karty", "aria-label": "Karty kosztów", klucz: "karty" }, h("ul", null, KARTY_KOSZTOW.map((k) => h("li", { klucz: "karta|" + k },
    h("a", { klasa: "config-costs-karta", href: adresKosztow(k), "aria-current": k === biezaca ? "page" : null }, ETYKIETY_KART[k])))));
}

export function widokKoszty(t) {
  const karta = KARTY_KOSZTOW.includes(t.karta) ? t.karta : "konta";
  const naglowek = {
    tytul: "Koszty i limity", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Koszty" }], kicker: "Narzędzia · Program", h1: "Koszty i limity",
    lead: "Zużycie kont modelu i sesji, limity pracy agentów i alarmy 80 % / 100 %.",
    akcjePasma: [h("button", { type: "button", klasa: "przycisk-ikona naglowek-przycisk-ikona", klucz: "koszty|odswiez", etykieta: "Odśwież koszty", opis: "Pobiera dane kosztów od nowa. Niczego nie zmienia.", onclick: () => odswiezDane({ karta }) }, ikona("odswiez"))],
  };
  if (!polaczonyKoszty()) return Object.assign(naglowek, { tresc: [komunikat("info", "Koszty są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const konta = wpisZasobu("/api/costs/accounts").dane;
  const wolne = konta && konta.dostepne ? konta.dostepne_konta : null;
  return Object.assign(naglowek, {
    skrot: kartaSkrotu([["Wolne konta modelu", wolne === null ? null : wolne + " z " + tablica(konta.konta).length], ["Odczyt kont", konta && konta.zaktualizowano ? czasZWiekiem(konta.zaktualizowano) : null]], "Konta"),
    tresc: [nawigacjaKart(karta), h("div", { klasa: "config-costs-tresc", klucz: "tresc|" + karta }, karta === "konta" ? trescKont() : (karta === "zuzycie" ? trescZuzycia() : trescLimitow()))],
  });
}
