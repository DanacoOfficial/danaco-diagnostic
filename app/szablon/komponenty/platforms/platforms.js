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
import { listAddress, platformAddress, companyServicesAddress, platformFilter, serviceFilter, filterPlatforms, filterServices, stateCounts, countsSummary, SERVICE_KINDS, platformServers, SORT_OPTIONS, sortPlatforms, PLATFORM_STATES, platformState } from "./platforms-model.js";
import { fetchPlatformResource, platformsConnected, platformsListPath, companyServicesPath, platformStore, schedulePlatformRead } from "./platforms-data.js";
import { certificateBadge } from "./platforms-elements.js";
import { platformDetailsView } from "./platforms-details.js";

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
  companyServices: {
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

const SERVICE_KIND_LABELS = Object.fromEntries(SERVICE_KINDS.map((r) => [r.id, r.etykieta]));

function alarmCountsText(a) {
  const czesci = [];
  if (a.krytyczny) czesci.push(a.krytyczny + " " + mnoga(a.krytyczny, "krytyczny", "krytyczne", "krytycznych"));
  if (a.ostrzezenie) czesci.push(a.ostrzezenie + " " + mnoga(a.ostrzezenie, "ostrzeżenie", "ostrzeżenia", "ostrzeżeń"));
  return czesci.length ? czesci.join(", ") : null;
}

function filterBar(o) {
  const zmien = (zmiana) => { zmienParametryAdresu(zmiana); odswiezWidok(); };
  const lista = (klucz, etykieta, opcje, wartosc, pole) => h("label", { klasa: ["platforms-field", wartosc !== "wszystkie" && pole !== "sortuj" && "platforms-field-active"], klucz: o.klucz + "|l|" + klucz },
    h("span", { klasa: "platforms-label" }, etykieta),
    h("select", { klasa: "platforms-select", klucz: o.klucz + "|s|" + klucz, etykieta, onchange: (e) => zmien({ [pole]: e.target.value === o.domyslne[pole] ? null : e.target.value }) },
      opcje.map((op) => h("option", { value: op.wartosc, selected: op.wartosc === wartosc ? true : null, klucz: o.klucz + "|o|" + klucz + "|" + op.wartosc }, op.tekst + (Number.isFinite(op.liczba) ? " (" + op.liczba + ")" : "")))));
  const aktywne = o.aktywne;
  return h("div", { klasa: "platforms-filters", klucz: o.klucz + "|filtry", rola: "search", etykieta: o.etykieta },
    h("div", { klasa: "pole-szukaj-opakowanie platforms-search", klucz: o.klucz + "|szukaj" }, ikona("lupa"),
      h("input", { type: "search", klasa: "pole-szukaj", klucz: o.klucz + "|szukaj-pole", placeholder: o.szukaj, etykieta: o.szukaj, wartosc: o.tekst, autocomplete: "off", oninput: (e) => zmien({ q: e.target.value || null }) })),
    o.listy.map((l) => lista(l.klucz, l.etykieta, l.opcje, l.wartosc, l.pole)),
    aktywne ? h("button", { type: "button", klasa: "platforms-clear", klucz: o.klucz + "|wyczysc", onclick: () => zmien(o.czysc) }, "Wyczyść") : null);
}

/* ---------- Lista platform ---------- */
function platformRow(p) {
  const stan = platformState(p.stan);
  const liczby = countsSummary(p);
  const powod = tablica(p.powody)[0];
  return {
    klucz: p.id, klasa: p.stan === "critical" ? "tabela-blad" : (p.stan === "warning" ? "tabela-problem" : null),
    komorki: {
      platforma: { tresc: [linkWiersza(p.nazwa, platformAddress(p.id)), drugaLinia(p.opis)] },
      stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis), powod ? drugaLinia(powod.tekst) : null] },
      serwery: tablica(p.serwery).join(", ") || null, strony: liczby.strony, uslugi: liczby.uslugi, kontenery: liczby.kontenery,
      bazy: p.bazy.razem ? { tresc: [liczby.bazy, p.bazy.rozmiar_b !== null ? drugaLinia(bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "")) : null] } : null,
      certyfikat: p.certyfikat ? { tresc: certificateBadge(p.certyfikat) } : null,
      wersja: p.wersja && p.wersja.wydanie ? { tresc: [p.wersja.wydanie, p.wersja.zbudowano ? drugaLinia(dataGodzina(p.wersja.zbudowano)) : null] } : null,
      alarmy: alarmCountsText(p.alarmy || {}),
    },
  };
}

function platformsTable(platformy) {
  return tabela({
    id: "platforms-table", rejestr: "platformy", etykieta: "Platformy firmy",
    kolumny: [
      { id: "platforma", naglowek: "Platforma", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "serwery", naglowek: "Serwery", priorytet: 2 },
      { id: "strony", naglowek: "Adresy", liczba: true, priorytet: 2 }, { id: "uslugi", naglowek: "Usługi", liczba: true, priorytet: 2 }, { id: "kontenery", naglowek: "Kontenery", liczba: true, priorytet: 3 },
      { id: "bazy", naglowek: "Bazy", liczba: true, priorytet: 3 }, { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 }, { id: "wersja", naglowek: "Wersja", priorytet: 3 },
      { id: "alarmy", naglowek: "Alarmy", priorytet: 2 },
    ],
    wiersze: platformy.map(platformRow), pusty: "Żadna platforma nie pasuje do filtrów.",
  });
}

function unassignedBlock(nieprzypisane) {
  const hosty = tablica(nieprzypisane.hosty);
  const uslugi = tablica(nieprzypisane.uslugi);
  const kontenery = tablica(nieprzypisane.kontenery);
  if (!hosty.length && !uslugi.length && !kontenery.length) return null;
  const lista = (klucz, tytul, elementy) => (elementy.length ? h("div", { klasa: "platforms-unassigned-group", klucz: "np|" + klucz },
    h("h3", { klasa: "k-etykieta" }, tytul + " (" + elementy.length + ")"), h("ul", { klasa: "platforms-unassigned-list" }, elementy.map((x, i) => h("li", { klucz: "np|" + klucz + "|" + i }, x)))) : null);
  return blok({ klucz: "platforms-unassigned", tytul: "Bez platformy", klasaTytulu: "k-tytul-karty",
    podtytul: "Składniki, których wykrycie nie przypisało do żadnej platformy. Przypisanie dopisuje się w ustawieniach (platforms.assignments w settings.json)." },
  lista("hosty", "Adresy", hosty.map((x) => x.host + " (" + tekstLub(x.serwer, "—") + ")")),
  lista("uslugi", "Usługi", uslugi.map((x) => x.jednostka + " (" + x.serwer + ")")),
  lista("kontenery", "Kontenery", kontenery.map((x) => x.nazwa + " (" + x.serwer + ")")));
}

function platformsLead(d, wszystkie) {
  const l = stateCounts(wszystkie);
  if (!wszystkie.length) return "Brak platform w danych serwerów.";
  if (l.critical) return "Nie działa: " + wszystkie.filter((p) => p.stan === "critical").map((p) => p.nazwa).join(", ") + ".";
  if (l.warning) return "Wymaga uwagi: " + wszystkie.filter((p) => p.stan === "warning").map((p) => p.nazwa).join(", ") + ".";
  if (l.unknown) return "Brakuje danych o platformach: " + wszystkie.filter((p) => p.stan === "unknown").map((p) => p.nazwa).join(", ") + ".";
  return "Wszystkie platformy firmy działają bez zastrzeżeń.";
}

export function platformsView(t) {
  const wpis = platformStore.lista;
  const naglowek = {
    tytul: "Platformy", kicker: "Witryny i ruch", h1: "Platformy", lead: "Platformy firmy jako całość: dostępność z zewnątrz, usługi, kontenery, bazy, certyfikaty, wersje i alarmy.",
    refresh: () => fetchPlatformResource(wpis, platformsListPath(), true), freshness: { at: wpis.pobrano || null, source: "manual", connected: platformsConnected() },
    akcjePasma: [linkStrzalka("Usługi firmy", companyServicesAddress()), linkStrzalka("Strony i usługi", "#/strony")],
  };
  if (!platformsConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Platformy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  schedulePlatformRead(wpis, platformsListPath());
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, () => fetchPlatformResource(wpis, platformsListPath(), true), "platforms|blad") : ladowanie("Wczytuję platformy…", "platforms|ladowanie")] });
  const d = wpis.dane;
  const wszystkie = tablica(d.platformy);
  const serwery = platformServers(wszystkie);
  const f = platformFilter({ stan: (t.parametry || {}).stan, serwer: (t.parametry || {}).serwer, sortuj: (t.parametry || {}).sortuj, q: (t.parametry || {}).q }, serwery);
  const liczby = stateCounts(wszystkie);
  const pokazane = sortPlatforms(filterPlatforms(wszystkie, f), f.sortuj);
  const aktywne = f.stan !== "wszystkie" || f.serwer !== "wszystkie" || f.tekst !== "" || f.sortuj !== "stan";
  const nieosiagalne = tablica(d.serwery).filter((s) => !s.osiagalny && !s.wylaczony);
  return Object.assign(naglowek, {
    lead: platformsLead(d, wszystkie),
    skrot: kartaSkrotu([["Platform", String(wszystkie.length)], ["Serwery", serwery.join(", ") || null], ["Odczyt", d.wygenerowano ? czasZWiekiem(d.wygenerowano) : null]]),
    statystyki: [
      { etykieta: "Platform", wartosc: String(liczby.wszystkie) }, { etykieta: "Nie działa", wartosc: String(liczby.critical), opis: PLATFORM_STATES.critical.opis },
      { etykieta: "Wymaga uwagi", wartosc: String(liczby.warning), opis: PLATFORM_STATES.warning.opis }, { etykieta: "Brak danych", wartosc: String(liczby.unknown), opis: PLATFORM_STATES.unknown.opis },
    ],
    tresc: [
      wpis.blad ? komunikat("uwaga", wpis.blad + " Pokazuję dane sprzed chwili.") : null,
      nieosiagalne.length ? komunikat("info", "Serwer " + nieosiagalne.map((s) => s.serwer).join(", ") + " nie odpowiada, więc dane jego platform są niepełne.") : null,
      ...tablica(d.ostrzezenia).map((o, i) => komunikat("uwaga", o)),
      filterBar({
        klucz: "platformy", etykieta: "Filtry platform", szukaj: "Szukaj platformy", tekst: f.tekst, aktywne, domyslne: { stan: "wszystkie", serwer: "wszystkie", sortuj: "stan" },
        czysc: { stan: null, serwer: null, sortuj: null, q: null },
        listy: [
          { klucz: "stan", pole: "stan", etykieta: "Stan", wartosc: f.stan, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: liczby.wszystkie }].concat(Object.entries(PLATFORM_STATES).map(([id, s]) => ({ wartosc: id, tekst: s.tekst, liczba: liczby[id] }))) },
          { klucz: "serwer", pole: "serwer", etykieta: "Serwer", wartosc: f.serwer, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie" }].concat(serwery.map((s) => ({ wartosc: s, tekst: s, liczba: wszystkie.filter((p) => tablica(p.serwery).includes(s)).length }))) },
          { klucz: "sortuj", pole: "sortuj", etykieta: "Sortuj", wartosc: f.sortuj, opcje: SORT_OPTIONS.map((s) => ({ wartosc: s.id, tekst: s.etykieta })) },
        ],
      }),
      h("p", { klasa: "platforms-counter", klucz: "platforms|licznik", rola: "status" }, "Pokazano " + pokazane.length + " z " + wszystkie.length + "."),
      pokazane.length ? platformsTable(pokazane) : pustyKomunikat("Żadna platforma nie pasuje do filtrów.", "info"),
      unassignedBlock(d.nieprzypisane || {}),
    ],
  });
}

/* ---------- Usługi firmy ---------- */
function serviceAvailabilityText(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function serviceDetails(u) {
  return h("details", { klasa: "platforms-service-details", klucz: "usluga|" + u.id + "|szczegoly" },
    h("summary", null, ilosc(u.cele.length, "adres", "adresy", "adresów") + (u.uslugi.length ? ", " + ilosc(u.uslugi.length, "usługa serwera", "usługi serwera", "usług serwera") : "")),
    h("ul", { klasa: "platforms-target-list" }, u.cele.map((c) => h("li", { klucz: "usluga|" + u.id + "|cel|" + c.id },
      h("a", { href: "#/strony/" + encodeURIComponent(c.id) }, c.nazwa), " — ", targetStateText(c)))),
    u.uslugi.length ? h("ul", { klasa: "platforms-target-list" }, u.uslugi.map((x) => h("li", { klucz: "usluga|" + u.id + "|jednostka|" + x.serwer + "|" + x.jednostka },
      x.jednostka + " (" + x.serwer + ") — " + (x.stan === "dziala" ? "działa" : tekstLub(x.stan, "brak danych"))))) : null);
}

function targetStateText(c) {
  const poziom = c.ocena === "critical" ? "nie odpowiada" : (c.ocena === "warning" ? "wymaga uwagi" : (c.ocena === "unknown" ? "brak wyniku" : "odpowiada"));
  return poziom + (Number.isFinite(c.kod) ? ", kod " + c.kod : "") + (Number.isFinite(c.czas_ms) ? ", " + liczba(c.czas_ms, 0) + " ms" : "");
}

function serviceRow(u) {
  const stan = platformState(u.stan);
  const powod = tablica(u.powody)[0];
  return {
    klucz: u.id, klasa: u.stan === "critical" ? "tabela-blad" : (u.stan === "warning" ? "tabela-problem" : null),
    komorki: {
      usluga: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, u.nazwa), drugaLinia(u.adres + " · " + u.protokol, true), serviceDetails(u)] },
      rodzaj: SERVICE_KIND_LABELS[u.rodzaj] || u.rodzaj,
      platforma: u.platforma ? { tresc: linkWiersza(u.platforma_nazwa, platformAddress(u.platforma)) } : null,
      stan: { tresc: [plakietka(stan.poziom, stan.tekst, stan.opis), powod ? drugaLinia(powod.tekst) : null] },
      h24: serviceAvailabilityText(u.dostepnosc.h24), d7: serviceAvailabilityText(u.dostepnosc.d7), d30: serviceAvailabilityText(u.dostepnosc.d30),
      certyfikat: u.certyfikat ? { tresc: certificateBadge(u.certyfikat) } : null,
      odpowiedz: Number.isFinite(u.odpowiedz_ms) ? liczba(u.odpowiedz_ms, 0) + " ms" : null,
      sprawdza: tablica(u.cele).map((c) => c.sprawdzajacy).filter((x, i, a) => x && a.indexOf(x) === i).join(", ") || null,
    },
  };
}

export function companyServicesView(t) {
  const wpis = platformStore.uslugi;
  const naglowek = {
    tytul: "Usługi firmy", kicker: "Witryny i ruch", h1: "Usługi firmy", lead: "Usługi publiczne firmy (MCP, API, poczta, worker Cloudflare) z dostępnością i certyfikatem.",
    refresh: () => fetchPlatformResource(wpis, companyServicesPath(), true), freshness: { at: wpis.pobrano || null, source: "manual", connected: platformsConnected() },
    akcjePasma: [linkStrzalka("Platformy", listAddress()), linkStrzalka("Strony i usługi", "#/strony")],
  };
  if (!platformsConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Usługi firmy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  schedulePlatformRead(wpis, companyServicesPath());
  if (!wpis.dane) return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, () => fetchPlatformResource(wpis, companyServicesPath(), true), "company-services|blad") : ladowanie("Wczytuję usługi firmy…", "company-services|ladowanie")] });
  const wszystkie = tablica(wpis.dane.uslugi);
  const parametry = t.parametry || {};
  const f = serviceFilter({ rodzaj: parametry.rodzaj, stan: parametry.stan, q: parametry.q });
  const pokazane = filterServices(wszystkie, f);
  const liczby = stateCounts(wszystkie);
  const rodzaje = SERVICE_KINDS.filter((r) => wszystkie.some((u) => u.rodzaj === r.id));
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
      filterBar({
        klucz: "uslugi-firmy", etykieta: "Filtry usług firmy", szukaj: "Szukaj usługi", tekst: f.tekst, aktywne, domyslne: { stan: "wszystkie", rodzaj: "wszystkie" }, czysc: { stan: null, rodzaj: null, q: null },
        listy: [
          { klucz: "rodzaj", pole: "rodzaj", etykieta: "Rodzaj", wartosc: f.rodzaj, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: wszystkie.length }].concat(rodzaje.map((r) => ({ wartosc: r.id, tekst: r.etykieta, liczba: wszystkie.filter((u) => u.rodzaj === r.id).length }))) },
          { klucz: "stan", pole: "stan", etykieta: "Stan", wartosc: f.stan, opcje: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: liczby.wszystkie }].concat(Object.entries(PLATFORM_STATES).map(([id, s]) => ({ wartosc: id, tekst: s.tekst, liczba: liczby[id] }))) },
        ],
      }),
      h("p", { klasa: "platforms-counter", klucz: "company-services|licznik", rola: "status" }, "Pokazano " + pokazane.length + " z " + wszystkie.length + "."),
      pokazane.length ? tabela({
        id: "company-services-table", rejestr: "companyServices", etykieta: "Usługi firmy",
        kolumny: [
          { id: "usluga", naglowek: "Usługa", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "platforma", naglowek: "Platforma", priorytet: 2 }, { id: "stan", naglowek: "Stan" },
          { id: "h24", naglowek: "24 godz.", liczba: true, priorytet: 3 }, { id: "d7", naglowek: "7 dni", liczba: true, priorytet: 3 }, { id: "d30", naglowek: "30 dni", liczba: true, priorytet: 4 },
          { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 }, { id: "odpowiedz", naglowek: "Odpowiedź", liczba: true, priorytet: 3 }, { id: "sprawdza", naglowek: "Sprawdza", priorytet: 4 },
        ],
        wiersze: pokazane.map(serviceRow), pusty: "Żadna usługa nie pasuje do filtrów.",
      }) : pustyKomunikat("Żadna usługa nie pasuje do filtrów.", "info"),
    ],
  });
}

/* Szczegóły jednej platformy (#/platformy/:id) są w osobnym pliku; ta funkcja jest wejściem dla rejestru tras. */
export function platformView(t) {
  return platformDetailsView(t);
}
