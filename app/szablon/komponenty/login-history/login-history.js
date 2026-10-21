import { app } from "../../wspolne/stale.js";
import { dataGodzina, godzina, liczba, tablica } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { LIMIT_ZARZADZANIA_MS, kontekstZarzadzania } from "../../wspolne/zarzadzanie.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { powodBlokadyNapraw, przyciskAkcji } from "../przycisk/przycisk.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { nadtytulStanu } from "../obszary/obszary-model.js";
import {
  LOGIN_HISTORY_COLUMNS,
  LOGIN_HISTORY_PERIODS,
  LOGIN_HISTORY_READ,
  LOGIN_HISTORY_RESULTS,
  LOGIN_HISTORY_SERVICES,
  loginHistoryActiveFilters,
  loginHistoryAccountHidden,
  loginHistoryAddressType,
  loginHistoryBlockable,
  loginHistoryBlockedInfo,
  loginHistoryBlockComment,
  loginHistoryBlockReason,
  loginHistoryChange,
  loginHistoryDetailRows,
  loginHistoryFilters,
  loginHistoryNewAddressNote,
  loginHistoryNotices,
  loginHistoryPageCount,
  loginHistoryPageSummary,
  loginHistoryParams,
  loginHistoryPlace,
  loginHistoryProvider,
  loginHistoryRequest,
  loginHistoryResourceKey,
  loginHistoryResultView,
  loginHistoryServiceName,
  loginHistorySort,
  loginHistorySortArrow,
  loginHistorySortLabel,
  loginHistorySourceComment,
  loginHistoryTiles,
} from "./login-history-model.js";

/* ---------- Historia logowań serwera: podsumowanie, źródła nieudanych prób, nowe adresy i lista zdarzeń ----------
   Pakiet na żądanie „login-history” (trasa `#/serwer/<serwer>/logowania`). Dane z odczytu zarządzania `logowania` (SSH, sudo, su, konsola i Diagnostic z dziennika
   systemu, także na drugim serwerze). Jedyna czynność to przygotowana blokada adresu: otwiera okno potwierdzenia modułu zapory (`zablokuj-adres-w-zaporze`),
   które pokazuje skutki, a sama blokada dzieje się dopiero po zatwierdzeniu. Nazwy najwyższego poziomu mają przedrostek „loginHistory”. */
const LOGIN_HISTORY_MAX_AGE_MS = 60000;
const LOGIN_HISTORY_DEBOUNCE_MS = 450;
const LOGIN_HISTORY_MAX_RESOURCES = 12;
const loginHistoryResources = new Map();
const loginHistoryLastData = new Map();
const loginHistoryLastFetch = new Map();
const loginHistoryRevealed = new Set();
const loginHistoryDraft = { server: null, account: null, address: null };
let loginHistoryTimer = 0;

Object.assign(OPISY.zarzadzanie.kolumny, {
  logowania: {
    czas: "Kiedy zdarzenie zapisano w dzienniku systemu (czas w strefie Europe/Warsaw).",
    usluga: "Skąd pochodzi zdarzenie: SSH, konsola, Diagnostic (strona), sudo albo su.",
    konto: "Konto, na które ktoś się logował albo próbował. Nazwę nieistniejącego konta podaje atakujący, więc nie zawsze jest prawdziwa.",
    metoda: "Jak próbowano się uwierzytelnić: klucz SSH, hasło, klucz dostępu albo kod z e-maila.",
    adres: "Adres, z którego przyszło połączenie. Adresy własne (sieć prywatna, tunel, serwery Danaco) są oznaczone.",
    wynik: "Udane albo nieudane; informacje to zdarzenia pośrednie i zmiany w profilu.",
    powod: "Dlaczego próba się nie udała albo co zdarzenie oznacza.",
    szczegoly: "Pokazuje wszystkie dane zdarzenia pod tabelą.",
    nieudane24: "Nieudane próby z tego adresu w ostatniej dobie.",
    nieudane7: "Nieudane próby z tego adresu w ostatnich 7 dniach.",
    konta: "Konta, które z tego adresu próbowano najczęściej.",
    ostatnia: "Czas ostatniej nieudanej próby z tego adresu.",
    pierwsze: "Kiedy adres pojawił się po raz pierwszy w logowaniach.",
    udane: "Udane logowania z tego adresu w oknie porównania.",
    nieudane: "Nieudane próby z tego adresu w oknie porównania.",
    uslugi: "Usługi, w których pojawił się adres.",
    akcja: "„Zablokuj adres” otwiera okno potwierdzenia zapory: zobaczysz skutki, a blokada powstanie dopiero po zatwierdzeniu.",
  },
});

function loginHistoryConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function loginHistoryOnRoute() {
  return !!app.trasa && app.trasa.widok === "logowania";
}

async function loginHistoryFetch(resource, filters) {
  resource.loading = true;
  const result = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer: resource.server, odczyt: LOGIN_HISTORY_READ, parametry: loginHistoryRequest(filters) }, LIMIT_ZARZADZANIA_MS);
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) {
    resource.data = result.dane;
    resource.error = null;
    loginHistoryLastData.set(resource.server, result.dane);
    loginHistoryLastFetch.set(resource.server, resource.fetchedAt);
  } else if (result.kod === "sesja-wygasla") {
    wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    return;
  } else {
    resource.error = result.blad || "Nie udało się pobrać historii logowań.";
  }
  if (loginHistoryOnRoute()) odswiezWidok();
}

/* Jeden odczyt na zestaw filtrów; stare dane zostają na ekranie, dopóki nie przyjdą nowe (nowy zestaw filtrów pokazuje ostatnie dane tego serwera). */
function loginHistoryResource(server, filters, force) {
  const key = loginHistoryResourceKey(server, filters);
  let resource = loginHistoryResources.get(key);
  if (!resource) {
    resource = { key, server, data: null, error: null, loading: false, fetchedAt: 0 };
    loginHistoryResources.set(key, resource);
    if (loginHistoryResources.size > LOGIN_HISTORY_MAX_RESOURCES) loginHistoryResources.delete(loginHistoryResources.keys().next().value);
  }
  if (loginHistoryConnected() && !resource.loading && (force || Date.now() - resource.fetchedAt > LOGIN_HISTORY_MAX_AGE_MS)) loginHistoryFetch(resource, filters);
  return resource;
}

function loginHistoryRefresh(server, filters) {
  loginHistoryResource(server, filters, true);
  odswiezWidok();
}

function loginHistoryShown(resource) {
  return resource.data || (resource.loading ? loginHistoryLastData.get(resource.server) || null : null);
}

/* Zmiana filtrów trafia do adresu strony po „?” (bez nowego wpisu historii) i odświeża widok. */
function loginHistoryApply(filters) {
  clearTimeout(loginHistoryTimer);
  loginHistoryDraft.account = null;
  loginHistoryDraft.address = null;
  zmienParametryAdresu(loginHistoryParams(filters));
  odswiezWidok();
}

function loginHistoryApplyLater(filters, change) {
  const server = app.trasa ? app.trasa.serwer : null;
  if (loginHistoryDraft.server !== server) Object.assign(loginHistoryDraft, { server, account: null, address: null });
  Object.assign(loginHistoryDraft, change);
  clearTimeout(loginHistoryTimer);
  loginHistoryTimer = setTimeout(() => {
    // Zmiana strony w czasie oczekiwania (inny serwer, inna trasa) porzuca niezatwierdzony wpis.
    if (!loginHistoryOnRoute() || app.trasa.serwer !== server) return;
    const current = loginHistoryFilters(app.trasa.parametry);
    loginHistoryApply(loginHistoryChange(current, {
      account: loginHistoryDraft.account === null ? current.account : loginHistoryDraft.account.trim(),
      address: loginHistoryDraft.address === null ? current.address : loginHistoryDraft.address.trim(),
    }));
  }, LOGIN_HISTORY_DEBOUNCE_MS);
}

function loginHistoryDraftValue(server, name, current) {
  return loginHistoryDraft.server === server && loginHistoryDraft[name] !== null ? loginHistoryDraft[name] : current;
}

/* ---------- Blokada adresu: tylko przygotowanie czynności w oknie potwierdzenia modułu zapory ---------- */
function loginHistoryBlockButton(server, address, own, blocked, comment, key, small) {
  const reason = loginHistoryBlockReason(address, own, powodBlokadyNapraw(server), blocked);
  return przyciskAkcji({
    klucz: key, tekst: "Zablokuj adres", maly: small !== false, wSiatce: small !== false, wariant: "przycisk-obrys", dostepna: !reason, powodBlokady: reason,
    etykietaDostepna: "Zablokuj adres " + (address || "") + " w zaporze serwera " + server, opis: reason ? "Niedostępne: " + reason : OPISY.zarzadzanie.przyciski.zablokujAdres,
    dziala: () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", server, { adres: address, komentarz: comment }, "Zapora", [["Serwer", server], ["Adres", address]])),
  });
}

function loginHistoryBulkBlock(server) {
  return {
    nazwa: "adresy", etykieta: (d) => d.adres,
    dostepny: (d) => loginHistoryBlockReason(d.adres, d.wlasny, powodBlokadyNapraw(server), d.zablokowany) || true,
    akcje: [{
      id: "zablokuj", tekst: "Zablokuj adresy", niszczaca: true, rownolegle: 1, tytul: "Zablokować zaznaczone adresy w zaporze?", przycisk: "Zablokuj adresy", ryzyko: "srednie",
      opis: "Dodaje stałe blokady zaznaczonych adresów w zaporze UFW. Każda blokada jest sprawdzana pod kątem skutków.",
      coSieStanie: ["Zapora odrzuci cały ruch przychodzący z tych adresów, także do SSH i witryn."], cofniecie: "Tak: usuń regułę w tabeli zapory.",
      wykonaj: (el) => wykonajNaprawe(server, "zablokuj-adres-w-zaporze", { adres: el.dane.adres, komentarz: el.dane.komentarz }),
    }],
  };
}

/* ---------- Elementy wspólne ---------- */
function loginHistoryAddressCell(row, key) {
  const type = loginHistoryAddressType(row.adres_typ);
  const place = loginHistoryPlace(row);
  const provider = loginHistoryProvider(row);
  const blocked = loginHistoryBlockedInfo(row.zablokowany);
  return {
    tresc: h("span", { klasa: "login-history-adres", klucz: key },
      row.adres ? h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono login-history-ip" }, row.adres) : h("span", { klasa: "brak", etykieta: "brak adresu" }, "—"),
      type ? plakietka("neutralna", type.text, type.description) : null,
      blocked ? plakietka("info", blocked.text, blocked.description) : null,
      drugaLinia(place), drugaLinia(provider)),
  };
}

function loginHistoryResultBadge(result, key) {
  const view = loginHistoryResultView(result);
  return plakietka(view.level, view.text, view.description, key);
}

function loginHistoryTime(iso) {
  return [dataGodzina(iso) || "—", h("span", { klasa: "tabela-druga-linia mono tabela-mono" }, godzina(iso, true) || "")];
}

function loginHistoryNumber(value) {
  return liczba(Number.isFinite(value) ? value : 0, 0);
}

function loginHistoryColumn(id, title, extra) {
  return Object.assign({ id, naglowek: title, opisRef: "zarzadzanie.kolumny.logowania." + id }, extra);
}

/* ---------- Bloki ---------- */
function loginHistoryServicesBlock(data) {
  const rows = tablica(data.podsumowanie && data.podsumowanie.uslugi).map((u) => ({
    klucz: u.usluga,
    komorki: {
      usluga: { tresc: [u.nazwa, drugaLinia(u.grupa === "dostep" ? "dostęp do serwera" : "podniesienie uprawnień")] },
      ok24: loginHistoryNumber(u.ok_24h), failed24: loginHistoryNumber(u.failed_24h), ok7: loginHistoryNumber(u.ok_7d), failed7: loginHistoryNumber(u.failed_7d),
    },
  }));
  return blok({ klucz: "lh-uslugi", tytul: "Według usług", podtytul: "Udane i nieudane zdarzenia każdego źródła. Liczniki u góry strony obejmują SSH, konsolę i Diagnostic." },
    tabela({
      id: "tabela-logowania-uslugi", rejestr: "zarzadzanie", etykieta: "Zdarzenia według usług", zaznaczanie: false,
      kolumny: [
        loginHistoryColumn("usluga", "Usługa", { glowna: true }), loginHistoryColumn("ok24", "Udane · 24 h", { liczba: true, opisRef: "zarzadzanie.kolumny.logowania.udane" }),
        loginHistoryColumn("failed24", "Nieudane · 24 h", { liczba: true, opisRef: "zarzadzanie.kolumny.logowania.nieudane" }),
        loginHistoryColumn("ok7", "Udane · 7 dni", { liczba: true, priorytet: 2, opisRef: "zarzadzanie.kolumny.logowania.udane" }),
        loginHistoryColumn("failed7", "Nieudane · 7 dni", { liczba: true, priorytet: 2, opisRef: "zarzadzanie.kolumny.logowania.nieudane" }),
      ],
      wiersze: rows, pusty: "Brak danych o usługach.",
    }));
}

function loginHistorySourcesBlock(server, data) {
  const sources = tablica(data.podsumowanie && data.podsumowanie.zrodla_nieudanych);
  const rows = sources.map((z) => ({
    klucz: z.adres,
    dane: { adres: z.adres, wlasny: !!z.wlasny, zablokowany: z.zablokowany || null, komentarz: loginHistorySourceComment(z) },
    komorki: {
      adres: loginHistoryAddressCell(z, "lh|zrodlo|" + z.adres),
      nieudane24: loginHistoryNumber(z.nieudane_24h), nieudane7: loginHistoryNumber(z.nieudane_7d),
      konta: { tresc: h("span", { klasa: "login-history-konta" }, tablica(z.konta).join(", ")) },
      ostatnia: { tresc: loginHistoryTime(z.ostatnia) },
      akcja: { tresc: h("span", { klasa: "formularz-zarzadzania-przyciski", klucz: "lh|zrodlo|akcja|" + z.adres },
        loginHistoryBlockButton(server, z.adres, !!z.wlasny, z.zablokowany, loginHistorySourceComment(z), "lh|zrodlo|zablokuj|" + z.adres)) },
    },
  }));
  return blok({ klucz: "lh-zrodla", tytul: "Najczęstsze źródła nieudanych prób", podtytul: "Adresy z największą liczbą nieudanych prób w ostatnich 7 dniach. Adresy własne są pominięte." },
    tabela({
      id: "tabela-logowania-zrodla", rejestr: "zarzadzanie", etykieta: "Źródła nieudanych prób logowania", zaznaczanie: loginHistoryBulkBlock(server),
      kolumny: [
        loginHistoryColumn("adres", "Adres", { glowna: true }), loginHistoryColumn("nieudane24", "Nieudane · 24 h", { liczba: true }), loginHistoryColumn("nieudane7", "Nieudane · 7 dni", { liczba: true }),
        loginHistoryColumn("konta", "Konta", { priorytet: 2 }), loginHistoryColumn("ostatnia", "Ostatnia próba", { priorytet: 3 }), loginHistoryColumn("akcja", "Działanie", { akcja: true }),
      ],
      wiersze: rows, pusty: "Brak nieudanych prób z adresów zewnętrznych w ostatnich 7 dniach.",
    }));
}

function loginHistoryNewAddressesBlock(server, data) {
  const summary = data.podsumowanie || {};
  const list = tablica(summary.nowe_adresy);
  const rows = list.map((n) => {
    const onlyFailed = n.failed > 0 && n.ok === 0;
    return {
      klucz: n.adres,
      komorki: {
        adres: loginHistoryAddressCell(n, "lh|nowy|" + n.adres), pierwsze: { tresc: loginHistoryTime(n.pierwsze) },
        udane: loginHistoryNumber(n.ok), nieudane: loginHistoryNumber(n.failed),
        uslugi: tablica(n.uslugi).map(loginHistoryServiceName).join(", "), konta: { tresc: h("span", { klasa: "login-history-konta" }, tablica(n.konta).join(", ")) },
        akcja: { tresc: onlyFailed
          ? h("span", { klasa: "formularz-zarzadzania-przyciski", klucz: "lh|nowy|akcja|" + n.adres },
            loginHistoryBlockButton(server, n.adres, false, n.zablokowany, loginHistoryBlockComment("nowy adres, " + n.failed + " nieudanych prób"), "lh|nowy|zablokuj|" + n.adres))
          : plakietka(n.ok > 0 ? "uwaga" : "neutralna", n.ok > 0 ? "Udane logowanie" : "Bez prób", n.ok > 0 ? "Z tego adresu ktoś zalogował się po raz pierwszy: sprawdź, czy to Ty." : "Adres nie próbował logowania.") },
      },
    };
  });
  const more = Number.isFinite(summary.nowe_adresy_razem) && summary.nowe_adresy_razem > list.length ? " Pokazano " + list.length + " z " + summary.nowe_adresy_razem + "." : "";
  return blok({ klucz: "lh-nowe", tytul: "Nowe adresy", podtytul: loginHistoryNewAddressNote(summary.porownanie_adresow) + " Z udanym logowaniem najpierw." + more },
    tabela({
      id: "tabela-logowania-nowe", rejestr: "zarzadzanie", etykieta: "Nowe adresy w logowaniach", zaznaczanie: false,
      kolumny: [
        loginHistoryColumn("adres", "Adres", { glowna: true }), loginHistoryColumn("pierwsze", "Pierwszy raz", { priorytet: 2 }), loginHistoryColumn("udane", "Udane", { liczba: true }),
        loginHistoryColumn("nieudane", "Nieudane", { liczba: true }), loginHistoryColumn("uslugi", "Usługi", { priorytet: 3 }), loginHistoryColumn("konta", "Konta", { priorytet: 3 }),
        loginHistoryColumn("akcja", "Działanie", { akcja: true }),
      ],
      wiersze: rows, pusty: "W ostatniej dobie nie pojawił się żaden nowy adres.",
    }));
}

/* ---------- Filtry i lista ---------- */
function loginHistorySelect(key, label, options, value, onChange, description) {
  return h("label", { klasa: ["filtry-pole", value !== options[0].id && "filtry-pole-aktywne"], klucz: "lh|filtr|" + key },
    h("span", { klasa: "filtry-etykieta" }, label),
    h("select", { klasa: "filtry-lista", klucz: "lh|wybor|" + key, "aria-label": label, opis: description, onchange: (e) => onChange(e.target.value) },
      options.map((o) => h("option", { value: o.id, selected: o.id === value ? true : null, klucz: "lh|opcja|" + key + "|" + o.id }, o.label))));
}

function loginHistoryTextField(key, label, value, placeholder, onInput, description) {
  return h("label", { klasa: ["filtry-pole", value && "filtry-pole-aktywne"], klucz: "lh|filtr|" + key },
    h("span", { klasa: "filtry-etykieta" }, label),
    h("input", {
      type: "text", klasa: "filtry-lista", klucz: "lh|wejscie|" + key, "aria-label": label, placeholder, opis: description, wartosc: value, autocomplete: "off", autocapitalize: "off", spellcheck: "false", maxlength: "64",
      oninput: (e) => onInput(e.target.value),
    }));
}

function loginHistoryFilterBar(server, filters) {
  const active = loginHistoryActiveFilters(filters);
  const apply = (change) => loginHistoryApply(loginHistoryChange(filters, change));
  return h("div", { klasa: "filtry login-history-filtry", klucz: "lh|filtry", rola: "search", "aria-label": "Filtry historii logowań" },
    h("div", { klasa: "filtry-pasek", klucz: "lh|pasek" },
      loginHistorySelect("usluga", "Usługa", LOGIN_HISTORY_SERVICES, filters.service, (v) => apply({ service: v }), "Wybiera źródło zdarzeń. „Logowania” to SSH, konsola i Diagnostic."),
      loginHistorySelect("wynik", "Wynik", LOGIN_HISTORY_RESULTS, filters.result, (v) => apply({ result: v }), "Pokazuje tylko udane, tylko nieudane albo tylko informacyjne zdarzenia."),
      loginHistorySelect("okres", "Okres", LOGIN_HISTORY_PERIODS, filters.period, (v) => apply({ period: v }), "Jak daleko wstecz sięga lista. Liczniki u góry strony mają własne okna."),
      loginHistoryTextField("konto", "Konto", loginHistoryDraftValue(server, "account", filters.account), "np. admin", (v) => loginHistoryApplyLater(filters, { account: v }),
        "Pokazuje zdarzenia kont, których nazwa zawiera wpisany tekst (wielkość liter nie ma znaczenia)."),
      loginHistoryTextField("adres", "Adres", loginHistoryDraftValue(server, "address", filters.address), "np. 203.0.113.", (v) => loginHistoryApplyLater(filters, { address: v }),
        "Adres IP, jego początek albo sieć w zapisie 203.0.113.0/24."),
      active.length ? h("button", {
        type: "button", klasa: "filtry-wyczysc", klucz: "lh|wyczysc", opis: "Przywraca domyślne filtry listy.",
        onclick: () => loginHistoryApply(loginHistoryChange(filters, { service: "dostep", result: "", period: "7d", account: "", address: "" })),
      }, "Wyczyść filtry") : null),
    active.length ? h("div", { klasa: "filtry-aktywne", klucz: "lh|aktywne", "aria-label": "Aktywne filtry" }, active.map((a) => h("span", { klasa: "filtry-znacznik", klucz: "lh|znacznik|" + a.id },
      h("span", null, a.text),
      h("button", { type: "button", klasa: "filtry-znacznik-usun", "aria-label": "Usuń filtr: " + a.text, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => apply(a.reset) }, "×")))) : null);
}

function loginHistorySortHeader(filters, column) {
  return h("button", {
    type: "button", klasa: "login-history-sortuj", klucz: "lh|sort|" + column.id, "aria-label": loginHistorySortLabel(filters, column.id), opis: loginHistorySortLabel(filters, column.id),
    onclick: () => loginHistoryApply(loginHistorySort(filters, column.id)),
  }, column.label + loginHistorySortArrow(filters, column.id));
}

function loginHistoryRows(server, filters, rows) {
  return rows.map((w) => {
    const open = filters.panel === w.id;
    return {
      klucz: w.id,
      komorki: {
        czas: { tresc: loginHistoryTime(w.czas) },
        usluga: loginHistoryServiceName(w.usluga),
        konto: { tresc: h("span", { klasa: "login-history-konto" }, w.konto) },
        metoda: w.metoda && w.metoda !== "—" ? w.metoda : null,
        adres: loginHistoryAddressCell(w, "lh|adres|" + w.id),
        wynik: { tresc: loginHistoryResultBadge(w.wynik, "lh|wynik|" + w.id) },
        powod: w.powod || null,
        szczegoly: { tresc: h("button", {
          type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: "lh|szczegoly|" + w.id, tabindex: "-1", "aria-expanded": open ? "true" : "false",
          "aria-label": (open ? "Ukryj szczegóły" : "Pokaż szczegóły") + " zdarzenia: " + w.konto + ", " + (w.adres || loginHistoryServiceName(w.usluga)), opis: OPISY.zarzadzanie.kolumny.logowania.szczegoly,
          onclick: () => loginHistoryApply(loginHistoryChange(filters, { panel: open ? null : w.id })),
        }, open ? "Ukryj" : "Szczegóły") },
      },
    };
  });
}

function loginHistoryPager(filters, list) {
  const pages = loginHistoryPageCount(list);
  const go = (page) => { loginHistoryApply(loginHistoryChange(filters, { page })); window.scrollTo(0, 0); };
  const button = (text, target, key) => h("button", {
    type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: key, disabled: target < 1 || target > pages ? true : null, opis: "Przechodzi do innej strony listy zdarzeń.", onclick: () => go(target),
  }, text);
  return h("div", { klasa: "lista-stopniowa-wiecej", klucz: "lh|strony" },
    h("p", { klasa: "lista-stopniowa-stan", "aria-live": "polite" }, loginHistoryPageSummary(list) + (pages > 1 ? " · strona " + list.strona + " z " + pages : "")),
    button("Poprzednia", filters.page - 1, "lh|poprzednia"), button("Następna", filters.page + 1, "lh|nastepna"));
}

function loginHistoryDetailBlock(server, filters, rows) {
  if (!filters.panel) return null;
  const row = rows.find((w) => w.id === filters.panel);
  const close = h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "lh|zamknij", opis: "Zamyka panel szczegółów.", onclick: () => loginHistoryApply(loginHistoryChange(filters, { panel: null })) }, "Zamknij");
  if (!row) {
    return blok({ klucz: "lh-szczegoly", tytul: "Szczegóły zdarzenia", akcja: close }, pustyKomunikat("Wybranego zdarzenia nie ma na tej stronie listy: zmieniły się filtry albo zdarzenie jest już poza oknem.", "info"));
  }
  const hidden = loginHistoryAccountHidden(row);
  const revealed = hidden && loginHistoryRevealed.has(row.id);
  const facts = loginHistoryDetailRows(row, revealed);
  const comment = loginHistoryBlockComment((hidden ? "nazwa nieprawidłowa" : row.konto) + " z " + row.adres + (row.powod ? ", " + row.powod : ""));
  return blok({ klucz: "lh-szczegoly", tytul: "Szczegóły zdarzenia", podtytul: loginHistoryServiceName(row.usluga) + " · " + (dataGodzina(row.czas) || "") + " " + (godzina(row.czas, true) || ""), akcja: close },
    h("dl", { klasa: "fakty-wiersze", klucz: "lh|fakty" }, facts.map(([name, value]) => h("div", { klucz: "lh|fakt|" + name }, h("dt", null, name), h("dd", { klasa: name === "Adres" || name === "Klucz" ? "mono" : null }, value)))),
    h("div", { klasa: "formularz-zarzadzania-przyciski login-history-szczegoly-akcje", klucz: "lh|szczegoly|akcje" },
      loginHistoryBlockable(row) ? loginHistoryBlockButton(server, row.adres, false, null, comment, "lh|szczegoly|zablokuj|" + row.id, false) : null,
      hidden ? h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "lh|nazwa-konta", "aria-pressed": revealed ? "true" : "false",
        opis: "Nazwę konta podał łączący się z zewnątrz, więc strona pokazuje ją dopiero na żądanie (po zamaskowaniu sekretów).",
        onclick: () => { if (revealed) loginHistoryRevealed.delete(row.id); else loginHistoryRevealed.add(row.id); odswiezWidok(); } }, revealed ? "Ukryj nazwę" : "Pokaż nazwę") : null,
      row.adres ? h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "lh|ten-adres", opis: "Zostawia na liście tylko zdarzenia z tego adresu.",
        onclick: () => loginHistoryApply(loginHistoryChange(filters, { address: row.adres })) }, "Zdarzenia z tego adresu") : null,
      row.konto && row.konto !== "—" && !hidden ? h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "lh|to-konto", opis: "Zostawia na liście tylko zdarzenia tego konta.",
        onclick: () => loginHistoryApply(loginHistoryChange(filters, { account: row.konto })) }, "Zdarzenia tego konta") : null,
      linkStrzalka("Zapora serwera " + server, adresObszaru(server, "zapora"), "lh|zapora")));
}

function loginHistoryListBlock(server, filters, data) {
  const list = data.lista || {};
  const rows = tablica(list.wiersze);
  const table = tabela({
    id: "tabela-logowania-lista", rejestr: "zarzadzanie", etykieta: "Zdarzenia logowania", przesuniecie: (list.strona - 1) * list.na_stronie || 0,
    zaznaczanie: { nazwa: "zdarzenia" },
    kolumny: [
      loginHistoryColumn("czas", loginHistorySortHeader(filters, LOGIN_HISTORY_COLUMNS[0]), { glowna: true, etykieta: "Czas" }),
      loginHistoryColumn("usluga", loginHistorySortHeader(filters, LOGIN_HISTORY_COLUMNS[1]), { etykieta: "Usługa" }),
      loginHistoryColumn("konto", loginHistorySortHeader(filters, LOGIN_HISTORY_COLUMNS[2]), { etykieta: "Konto" }),
      loginHistoryColumn("metoda", loginHistorySortHeader(filters, LOGIN_HISTORY_COLUMNS[3]), { priorytet: 3, etykieta: "Metoda" }),
      loginHistoryColumn("adres", loginHistorySortHeader(filters, LOGIN_HISTORY_COLUMNS[4]), { etykieta: "Adres" }),
      loginHistoryColumn("wynik", loginHistorySortHeader(filters, LOGIN_HISTORY_COLUMNS[5]), { etykieta: "Wynik" }),
      loginHistoryColumn("powod", "Powód", { priorytet: 2 }), loginHistoryColumn("szczegoly", "Szczegóły", { akcja: true, priorytet: 1 }),
    ],
    wiersze: loginHistoryRows(server, filters, rows), wszystkich: list.razem,
    pusty: loginHistoryActiveFilters(filters).length ? "Żadne zdarzenie nie pasuje do filtrów." : "W tym okresie nie ma zdarzeń tego rodzaju.",
  });
  return blok({ klucz: "lh-lista", tytul: "Zdarzenia", podtytul: "Najnowsze na górze. Kliknij nagłówek kolumny, żeby posortować, albo „Szczegóły”, żeby zobaczyć wszystkie dane zdarzenia." },
    loginHistoryFilterBar(server, filters), table, rows.length || list.razem ? loginHistoryPager(filters, list) : null, loginHistoryDetailBlock(server, filters, rows));
}

function loginHistoryLicense(data) {
  if (!data.lokalizacja || !data.lokalizacja.dostepna) return null;
  return h("p", { klasa: "k-maly formularz-zarzadzania-k-maly login-history-licencja", klucz: "lh|licencja" },
    h("a", { href: data.lokalizacja.adres || "https://db-ip.com", target: "_blank", rel: "noopener noreferrer", opis: "Lokalizacja adresów pochodzi z baz DB-IP Lite (licencja CC BY 4.0)." }, data.lokalizacja.podpis || "IP geolocation by DB-IP"));
}

/* ---------- Widok ---------- */
function loginHistoryContent(server, filters, resource) {
  const data = loginHistoryShown(resource);
  if (!data) {
    if (!loginHistoryConnected()) return [komunikat("info", "Historia logowań jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")];
    if (resource.error) return [bladPobierania(resource.error, () => loginHistoryRefresh(server, filters), "lh|blad")];
    return [ladowanie("Wczytuję historię logowań…", "lh|ladowanie")];
  }
  const notices = loginHistoryNotices(data).map((n, i) => h("div", { klucz: "lh|uwaga|" + i }, komunikat(n.level, n.text)));
  if (resource.error) notices.push(h("div", { klucz: "lh|uwaga|odswiezanie" }, komunikat("uwaga", resource.error + " Pokazuję dane sprzed chwili.")));
  return [
    ...notices,
    h("div", { klasa: "login-history-tresc", klucz: "lh|tresc" }, loginHistoryServicesBlock(data), loginHistorySourcesBlock(server, data), loginHistoryNewAddressesBlock(server, data),
      loginHistoryListBlock(server, filters, data), loginHistoryLicense(data)),
  ];
}

export function loginHistoryView(t) {
  const server = t.serwer;
  const filters = loginHistoryFilters(t.parametry || {});
  const resource = loginHistoryResource(server, filters, false);
  const data = loginHistoryShown(resource);
  const view = {
    kicker: nadtytulStanu(t), h1: "Historia logowań",
    lead: "Kto i skąd łączył się z serwerem: SSH, konsola i Diagnostic, a także użycie sudo i su. Dane pochodzą z dziennika systemu; strona niczego nie zmienia.",
    freshness: { at: resource.fetchedAt || loginHistoryLastFetch.get(server) || null, source: resource.fetchedAt || loginHistoryLastFetch.has(server) ? "auto" : "manual", connected: app.tryb === "na-zywo" },
    refresh: () => loginHistoryRefresh(server, filters),
    tresc: loginHistoryContent(server, filters, resource),
  };
  if (data) view.statystyki = loginHistoryTiles(data.podsumowanie).map((x) => ({ etykieta: x.label, wartosc: x.value === null ? null : liczba(x.value, 0), opis: x.hint }));
  return view;
}
