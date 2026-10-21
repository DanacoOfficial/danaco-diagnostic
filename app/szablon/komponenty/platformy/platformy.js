import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { bajty, dataGodzina, ilosc, liczba, mnoga, procent, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { adresListy, adresPlatformy, adresUslugFirmy, filtrPlatform, filtrUslug, filtrujPlatformy, filtrujUslugi, liczbyStanow, podsumowanieLiczb, RODZAJE_USLUG, serweryPlatform, SORTOWANIA, sortujPlatformy, STANY_PLATFORM, stanPlatformy } from "./platformy-model.js";
import { pobierzZasobPlatform, polaczonyPlatformy, sciezkaListyPlatform, sciezkaUslugFirmy, stanPlatform, zaplanujOdczytPlatform } from "./platformy-dane.js";
import { plakietkaCertyfikatuPlatform } from "./platformy-elementy.js";
import { widokSzczegolowPlatformy } from "./platformy-szczegoly.js";

/* ---------- Platformy (#/platformy) i Usługi firmy (#/uslugi-firmy): widoki w pakiecie na żądanie „platformy” ---------- */
Object.assign(OPISY.kolumny, {
  platformy: {
    platforma: "Platforma firmy: odnośnik otwiera jej widok ze wszystkimi składnikami.",
    stan: "Ocena z reguł: najgorszy stan składników platformy (adresy, certyfikaty, usługi, kontenery, bazy, alarmy).",
    serwery: "Serwery, na których działają składniki platformy.",
    strony: "Adresy platformy, które odpowiadają z zewnątrz, z liczby sprawdzanych (bez testowych).",
    uslugi: "Usługi systemd platformy, które działają, z liczby usług, które powinny działać.",
    kontenery: "Kontenery platformy, które działają, z liczby kontenerów, które powinny działać.",
    bazy: "Bazy danych platformy w dobrym stanie, z liczby baz.",
    certyfikat: "Najbliższe wygaśnięcie certyfikatu TLS spośród adresów platformy.",
    wersja: "Wydanie produkcji platformy według rejestru wydań projektu i czas jego zbudowania.",
    alarmy: "Trwające alarmy krytyczne i ostrzegawcze dotyczące platformy.",
  },
  uslugiFirmy: {
    usluga: "Usługa publiczna firmy z adresem, pod którym jest dostępna.",
    rodzaj: "Rodzaj usługi: MCP, API, poczta, worker, aplikacja, chmura albo narzędzie.",
    platforma: "Platforma, do której należy usługa.",
    stan: "Ocena z wyniku sprawdzania z zewnątrz, certyfikatu i usług, na których usługa działa.",
    h24: "Dostępność w ostatnich 24 godzinach (najgorsza z adresów usługi).",
    d7: "Dostępność w ostatnich 7 dniach (najgorsza z adresów usługi).",
    d30: "Dostępność w ostatnich 30 dniach (najgorsza z adresów usługi).",
    certyfikat: "Najbliższe wygaśnięcie certyfikatu TLS adresów usługi.",
    odpowiedz: "Najdłuższy czas odpowiedzi spośród adresów usługi w ostatnim sprawdzeniu.",
    sprawdza: "Serwery, które sprawdzają usługę z zewnątrz.",
  },
});

const RODZAJE_USLUG_TEKST = Object.fromEntries(RODZAJE_USLUG.map((r) => [r.id, r.etykieta]));

function tekstAlarmowPlatform(a) {
  const czesci = [];
  if (a.krytyczny) czesci.push(a.krytyczny + " " + mnoga(a.krytyczny, "krytyczny", "krytyczne", "krytycznych"));
  if (a.ostrzezenie) czesci.push(a.ostrzezenie + " " + mnoga(a.ostrzezenie, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń"));
  return czesci.length ? czesci.join(", ") : null;
}

function pasekFiltrowPlatform(o) {
  const zmien = (zmiana) => { zmienParametryAdresu(zmiana); odswiezWidok(); };
  const lista = (klucz, etykieta, opcje, wartosc, pole) => h("label", { klasa: ["platformy-pole", wartosc !== "wszystkie" && pole !== "sortuj" && "platformy-pole-aktywne"], klucz: o.klucz + "|l|" + klucz },
    h("span", { klasa: "platformy-etykieta" }, etykieta),
    h("select", { klasa: "platformy-lista", klucz: o.klucz + "|s|" + klucz, etykieta, onchange: (e) => zmien({ [pole]: e.target.value === o.domyslne[pole] ? null : e.target.value }) },
      opcje.map((op) => h("option", { value: op.wartosc, selected: op.wartosc === wartosc ? true : null, klucz: o.klucz + "|o|" + klucz + "|" + op.wartosc }, op.tekst + (Number.isFinite(op.liczba) ? " (" + op.liczba + ")" : "")))));
  const aktywne = o.aktywne;
  return h("div", { klasa: "platformy-filtry", klucz: o.klucz + "|filtry", rola: "search", etykieta: o.etykieta },
    h("div", { klasa: "pole-szukaj-opakowanie platformy-szukaj", klucz: o.klucz + "|szukaj" }, ikona("lupa"),
      h("input", { type: "search", klasa: "pole-szukaj", klucz: o.klucz + "|szukaj-pole", placeholder: o.szukaj, etykieta: o.szukaj, wartosc: o.tekst, autocomplete: "off", oninput: (e) => zmien({ q: e.target.value || null }) })),
    o.listy.map((l) => lista(l.klucz, l.etykieta, l.opcje, l.wartosc, l.pole)),
    aktywne ? h("button", { type: "button", klasa: "platformy-wyczysc", klucz: o.klucz + "|wyczysc", onclick: () => zmien(o.czysc) }, "Wyczyść") : null);
}

/* ---------- Lista platform ---------- */
function wierszPlatformy(p) {
  const stan = stanPlatformy(p.stan);
  const liczby = podsumowanieLiczb(p);
  const powod = tablica(p.powody)[0];
  return {
    klucz: p.id, klasa: p.stan === "critical" ? "tabela-blad" : (p.stan === "warning" ? "tabela-problem" : null),
    komorki: {
      platforma: { tresc: [linkWiersza(p.nazwa, adresPlatformy(p.id)), drugaLinia(p.opis)] },
      stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis), powod ? drugaLinia(powod.tekst) : null] },
      serwery: tablica(p.serwery).join(", ") || null, strony: liczby.strony, uslugi: liczby.uslugi, kontenery: liczby.kontenery,
      bazy: p.bazy.razem ? { tresc: [liczby.bazy, p.bazy.rozmiar_b !== null ? drugaLinia(bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "")) : null] } : null,
      certyfikat: p.certyfikat ? { tresc: plakietkaCertyfikatuPlatform(p.certyfikat) } : null,
      wersja: p.wersja && p.wersja.wydanie ? { tresc: [p.wersja.wydanie, p.wersja.zbudowano ? drugaLinia(dataGodzina(p.wersja.zbudowano)) : null] } : null,
      alarmy: tekstAlarmowPlatform(p.alarmy || {}),
    },
  };
}

function tabelaPlatform(platformy) {
  return tabela({
    id: "tabela-platformy", rejestr: "platformy", etykieta: "Platformy firmy",
    kolumny: [
      { id: "platforma", naglowek: "Platforma", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "serwery", naglowek: "Serwery", priorytet: 2 },
      { id: "strony", naglowek: "Adresy", liczba: true, priorytet: 2 }, { id: "uslugi", naglowek: "Usługi", liczba: true, priorytet: 2 }, { id: "kontenery", naglowek: "Kontenery", liczba: true, priorytet: 3 },
      { id: "bazy", naglowek: "Bazy", liczba: true, priorytet: 3 }, { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 }, { id: "wersja", naglowek: "Wersja", priorytet: 3 },
      { id: "alarmy", naglowek: "Alarmy", priorytet: 2 },
    ],
    wiersze: platformy.map(wierszPlatformy), pusty: "Żadna platforma nie pasuje do filtrów.",
  });
}

function blokNieprzypisanychPlatform(nieprzypisane) {
  const hosty = tablica(nieprzypisane.hosty);
  const uslugi = tablica(nieprzypisane.uslugi);
  const kontenery = tablica(nieprzypisane.kontenery);
  if (!hosty.length && !uslugi.length && !kontenery.length) return null;
  const lista = (klucz, tytul, elementy) => (elementy.length ? h("div", { klasa: "platformy-nieprzypisane-grupa", klucz: "np|" + klucz },
    h("h3", { klasa: "k-etykieta" }, tytul + " (" + elementy.length + ")"), h("ul", { klasa: "platformy-nieprzypisane-lista" }, elementy.map((x, i) => h("li", { klucz: "np|" + klucz + "|" + i }, x)))) : null);
  return blok({ klucz: "platformy-nieprzypisane", tytul: "Bez platformy", klasaTytulu: "k-tytul-karty",
    podtytul: "Składniki, których wykrycie nie przypisało do żadnej platformy. Przypisanie dopisuje się w ustawieniach (platforms.assignments w settings.json)." },
  lista("hosty", "Adresy", hosty.map((x) => x.host + " (" + tekstLub(x.serwer, "—") + ")")),
  lista("uslugi", "Usługi", uslugi.map((x) => x.jednostka + " (" + x.serwer + ")")),
  lista("kontenery", "Kontenery", kontenery.map((x) => x.nazwa + " (" + x.serwer + ")")));
}

function opisListyPlatform(d, wszystkie) {
  const l = liczbyStanow(wszystkie);
  if (!wszystkie.length) return "Brak platform w danych serwerów.";
  if (l.critical) return "Nie działa: " + wszystkie.filter((p) => p.stan === "critical").map((p) => p.nazwa).join(", ") + ".";
  if (l.warning) return "Wymaga uwagi: " + wszystkie.filter((p) => p.stan === "warning").map((p) => p.nazwa).join(", ") + ".";
  if (l.unknown) return "Brakuje danych o platformach: " + wszystkie.filter((p) => p.stan === "unknown").map((p) => p.nazwa).join(", ") + ".";
  return "Wszystkie platformy firmy działają bez zastrzeżeń.";
}

export function widokPlatform(t) {
  const wpis = stanPlatform.lista;
  const naglowek = {
    tytul: "Platformy", kicker: "Witryny i ruch", h1: "Platformy", lead: "Platformy firmy jako całość: dostępność z zewnątrz, usługi, kontenery, bazy, certyfikaty, wersje i alarmy.",
    refresh: () => pobierzZasobPlatform(wpis, sciezkaListyPlatform(), true), freshness: { at: wpis.pobrano || null, source: "manual", connected: polaczonyPlatformy() },
    akcjePasma: [linkStrzalka("Usługi firmy", adresUslugFirmy()), linkStrzalka("Strony i usługi", "#/strony")],
  };
  if (!polaczonyPlatformy()) return Object.assign(naglowek, { tresc: [komunikat("info", "Platformy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  zaplanujOdczytPlatform(wpis, sciezkaListyPlatform());
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasobPlatform(wpis, sciezkaListyPlatform(), true), "platformy|blad") : ladowanie("Wczytuję platformy…", "platformy|ladowanie")] });
  const d = wpis.dane;
  const wszystkie = tablica(d.platformy);
  const serwery = serweryPlatform(wszystkie);
  const f = filtrPlatform({ stan: (t.parametry || {}).stan, serwer: (t.parametry || {}).serwer, sortuj: (t.parametry || {}).sortuj, q: (t.parametry || {}).q }, serwery);
  const liczby = liczbyStanow(wszystkie);
  const pokazane = sortujPlatformy(filtrujPlatformy(wszystkie, f), f.sortuj);
  const aktywne = f.stan !== "wszystkie" || f.serwer !== "wszystkie" || f.tekst !== "" || f.sortuj !== "stan";
  const nieosiagalne = tablica(d.serwery).filter((s) => !s.osiagalny && !s.wylaczony);
  return Object.assign(naglowek, {
    lead: opisListyPlatform(d, wszystkie),
    skrot: kartaSkrotu([["Platform", String(wszystkie.length)], ["Serwery", serwery.join(", ") || null], ["Odczyt", d.wygenerowano ? czasZWiekiem(d.wygenerowano) : null]]),
    statystyki: [
      { etykieta: "Platform", wartosc: String(liczby.wszystkie) }, { etykieta: "Nie działa", wartosc: String(liczby.critical), opis: STANY_PLATFORM.critical.opis },
      { etykieta: "Wymaga uwagi", wartosc: String(liczby.warning), opis: STANY_PLATFORM.warning.opis }, { etykieta: "Brak danych", wartosc: String(liczby.unknown), opis: STANY_PLATFORM.unknown.opis },
    ],
    tresc: [
      wpis.blad ? komunikat("uwaga", wpis.blad + " Pokazuję dane sprzed chwili.") : null,
      nieosiagalne.length ? komunikat("info", "Serwer " + nieosiagalne.map((s) => s.serwer).join(", ") + " nie odpowiada, więc dane jego platform są niepełne.") : null,
      ...tablica(d.ostrzezenia).map((o, i) => komunikat("uwaga", o)),
      pasekFiltrowPlatform({
        klucz: "platformy", etykieta: "Filtry platform", szukaj: "Szukaj platformy", tekst: f.tekst, aktywne, domyslne: { stan: "wszystkie", serwer: "wszystkie", sortuj: "stan" },
        czysc: { stan: null, serwer: null, sortuj: null, q: null },
        listy: [
          { klucz: "stan", pole: "stan", etykieta: "Stan", wartosc: f.stan, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: liczby.wszystkie }].concat(Object.entries(STANY_PLATFORM).map(([id, s]) => ({ wartosc: id, tekst: s.tekst, liczba: liczby[id] }))) },
          { klucz: "serwer", pole: "serwer", etykieta: "Serwer", wartosc: f.serwer, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie" }].concat(serwery.map((s) => ({ wartosc: s, tekst: s, liczba: wszystkie.filter((p) => tablica(p.serwery).includes(s)).length }))) },
          { klucz: "sortuj", pole: "sortuj", etykieta: "Sortuj", wartosc: f.sortuj, opcje: SORTOWANIA.map((s) => ({ wartosc: s.id, tekst: s.etykieta })) },
        ],
      }),
      h("p", { klasa: "platformy-licznik", klucz: "platformy|licznik", rola: "status" }, "Pokazano " + pokazane.length + " z " + wszystkie.length + "."),
      pokazane.length ? tabelaPlatform(pokazane) : pustyKomunikat("Żadna platforma nie pasuje do filtrów.", "info"),
      blokNieprzypisanychPlatform(d.nieprzypisane || {}),
    ],
  });
}

/* ---------- Usługi firmy ---------- */
function dostepnoscUslugiFirmy(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function drobiazgiUslugiFirmy(u) {
  return h("details", { klasa: "platformy-szczegoly-uslugi", klucz: "usluga|" + u.id + "|szczegoly" },
    h("summary", null, ilosc(u.cele.length, "adres", "adresy", "adresów") + (u.uslugi.length ? ", " + ilosc(u.uslugi.length, "usługa serwera", "usługi serwera", "usług serwera") : "")),
    h("ul", { klasa: "platformy-lista-celow" }, u.cele.map((c) => h("li", { klucz: "usluga|" + u.id + "|cel|" + c.id },
      h("a", { href: "#/strony/" + encodeURIComponent(c.id) }, c.nazwa), " — ", stanSprawdzaniaUslugi(c)))),
    u.uslugi.length ? h("ul", { klasa: "platformy-lista-celow" }, u.uslugi.map((x) => h("li", { klucz: "usluga|" + u.id + "|jednostka|" + x.serwer + "|" + x.jednostka },
      x.jednostka + " (" + x.serwer + ") — " + (x.stan === "dziala" ? "działa" : tekstLub(x.stan, "brak danych"))))) : null);
}

function stanSprawdzaniaUslugi(c) {
  const poziom = c.ocena === "critical" ? "nie odpowiada" : (c.ocena === "warning" ? "wymaga uwagi" : (c.ocena === "unknown" ? "brak wyniku" : "odpowiada"));
  return poziom + (Number.isFinite(c.kod) ? ", kod " + c.kod : "") + (Number.isFinite(c.czas_ms) ? ", " + liczba(c.czas_ms, 0) + " ms" : "");
}

function wierszUslugiFirmy(u) {
  const stan = stanPlatformy(u.stan);
  const powod = tablica(u.powody)[0];
  return {
    klucz: u.id, klasa: u.stan === "critical" ? "tabela-blad" : (u.stan === "warning" ? "tabela-problem" : null),
    komorki: {
      usluga: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, u.nazwa), drugaLinia(u.adres + " · " + u.protokol, true), drobiazgiUslugiFirmy(u)] },
      rodzaj: RODZAJE_USLUG_TEKST[u.rodzaj] || u.rodzaj,
      platforma: u.platforma ? { tresc: linkWiersza(u.platforma_nazwa, adresPlatformy(u.platforma)) } : null,
      stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis), powod ? drugaLinia(powod.tekst) : null] },
      h24: dostepnoscUslugiFirmy(u.dostepnosc.h24), d7: dostepnoscUslugiFirmy(u.dostepnosc.d7), d30: dostepnoscUslugiFirmy(u.dostepnosc.d30),
      certyfikat: u.certyfikat ? { tresc: plakietkaCertyfikatuPlatform(u.certyfikat) } : null,
      odpowiedz: Number.isFinite(u.odpowiedz_ms) ? liczba(u.odpowiedz_ms, 0) + " ms" : null,
      sprawdza: tablica(u.cele).map((c) => c.sprawdzajacy).filter((x, i, a) => x && a.indexOf(x) === i).join(", ") || null,
    },
  };
}

export function widokUslugFirmy(t) {
  const wpis = stanPlatform.uslugi;
  const naglowek = {
    tytul: "Usługi firmy", kicker: "Witryny i ruch", h1: "Usługi firmy", lead: "Usługi publiczne firmy (MCP, API, poczta, worker Cloudflare) z dostępnością i certyfikatem.",
    refresh: () => pobierzZasobPlatform(wpis, sciezkaUslugFirmy(), true), freshness: { at: wpis.pobrano || null, source: "manual", connected: polaczonyPlatformy() },
    akcjePasma: [linkStrzalka("Platformy", adresListy()), linkStrzalka("Strony i usługi", "#/strony")],
  };
  if (!polaczonyPlatformy()) return Object.assign(naglowek, { tresc: [komunikat("info", "Usługi firmy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  zaplanujOdczytPlatform(wpis, sciezkaUslugFirmy());
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasobPlatform(wpis, sciezkaUslugFirmy(), true), "uslugi-firmy|blad") : ladowanie("Wczytuję usługi firmy…", "uslugi-firmy|ladowanie")] });
  const wszystkie = tablica(wpis.dane.uslugi);
  const parametry = t.parametry || {};
  const f = filtrUslug({ rodzaj: parametry.rodzaj, stan: parametry.stan, q: parametry.q });
  const pokazane = filtrujUslugi(wszystkie, f);
  const liczby = liczbyStanow(wszystkie);
  const rodzaje = RODZAJE_USLUG.filter((r) => wszystkie.some((u) => u.rodzaj === r.id));
  const aktywne = f.rodzaj !== "wszystkie" || f.stan !== "wszystkie" || f.tekst !== "";
  return Object.assign(naglowek, {
    lead: !wszystkie.length ? "Brak usług publicznych w katalogu." : (liczby.critical ? "Nie działa: " + wszystkie.filter((u) => u.stan === "critical").map((u) => u.nazwa).join(", ") + "."
      : (liczby.warning ? "Wymaga uwagi: " + wszystkie.filter((u) => u.stan === "warning").map((u) => u.nazwa).join(", ") + "." : "Wszystkie usługi firmy działają bez zastrzeżeń.")),
    skrot: kartaSkrotu([["Usług", String(wszystkie.length)], ["Odczyt", wpis.dane.wygenerowano ? czasZWiekiem(wpis.dane.wygenerowano) : null]]),
    statystyki: [
      { etykieta: "Usług", wartosc: String(liczby.wszystkie) }, { etykieta: "Nie działa", wartosc: String(liczby.critical) }, { etykieta: "Wymaga uwagi", wartosc: String(liczby.warning) },
      { etykieta: "Brak danych", wartosc: String(liczby.unknown) },
    ],
    tresc: [
      wpis.blad ? komunikat("uwaga", wpis.blad + " Pokazuję dane sprzed chwili.") : null,
      pasekFiltrowPlatform({
        klucz: "uslugi-firmy", etykieta: "Filtry usług firmy", szukaj: "Szukaj usługi", tekst: f.tekst, aktywne, domyslne: { stan: "wszystkie", rodzaj: "wszystkie" }, czysc: { stan: null, rodzaj: null, q: null },
        listy: [
          { klucz: "rodzaj", pole: "rodzaj", etykieta: "Rodzaj", wartosc: f.rodzaj, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: wszystkie.length }].concat(rodzaje.map((r) => ({ wartosc: r.id, tekst: r.etykieta, liczba: wszystkie.filter((u) => u.rodzaj === r.id).length }))) },
          { klucz: "stan", pole: "stan", etykieta: "Stan", wartosc: f.stan, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: liczby.wszystkie }].concat(Object.entries(STANY_PLATFORM).map(([id, s]) => ({ wartosc: id, tekst: s.tekst, liczba: liczby[id] }))) },
        ],
      }),
      h("p", { klasa: "platformy-licznik", klucz: "uslugi-firmy|licznik", rola: "status" }, "Pokazano " + pokazane.length + " z " + wszystkie.length + "."),
      pokazane.length ? tabela({
        id: "tabela-uslugi-firmy", rejestr: "uslugiFirmy", etykieta: "Usługi firmy",
        kolumny: [
          { id: "usluga", naglowek: "Usługa", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "platforma", naglowek: "Platforma", priorytet: 2 }, { id: "stan", naglowek: "Stan" },
          { id: "h24", naglowek: "24 godz.", liczba: true, priorytet: 3 }, { id: "d7", naglowek: "7 dni", liczba: true, priorytet: 3 }, { id: "d30", naglowek: "30 dni", liczba: true, priorytet: 4 },
          { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 }, { id: "odpowiedz", naglowek: "Odpowiedź", liczba: true, priorytet: 3 }, { id: "sprawdza", naglowek: "Sprawdza", priorytet: 4 },
        ],
        wiersze: pokazane.map(wierszUslugiFirmy), pusty: "Żadna usługa nie pasuje do filtrów.",
      }) : pustyKomunikat("Żadna usługa nie pasuje do filtrów.", "info"),
    ],
  });
}

/* Szczegóły jednej platformy (#/platformy/:id) są w osobnym pliku; ta funkcja jest wejściem dla rejestru tras. */
export function widokPlatformy(t) {
  return widokSzczegolowPlatformy(t);
}
