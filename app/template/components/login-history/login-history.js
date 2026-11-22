// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, godzina, liczba, tablica } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, zmienParametryAdresu } from "../../common/routes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { serviceConnected } from "../../common/service-connection.js";
import { LIMIT_ZARZADZANIA_MS, kontekstZarzadzania } from "../../common/management.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { listaStopniowa } from "../stepped-list/stepped-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { entryView, safeEntryId } from "../alerts/area-entry.js";
import { bulkConfirm } from "../alerts/area-bulk.js";
import { powodBlokadyNapraw } from "../button/button.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import {
  LOGIN_HISTORY_ORDERS,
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
  loginHistoryOrder,
  loginHistoryOrderChange,
  loginHistoryPortionHasMore,
  loginHistoryPortionLoad,
  loginHistoryPortionRequest,
  loginHistoryPortionText,
  loginHistoryParams,
  loginHistoryPlace,
  loginHistoryProvider,
  loginHistoryResourceKey,
  loginHistoryResultView,
  loginHistoryServiceName,
  loginHistorySourceComment,
  loginHistoryTiles,
} from "./login-history-model.js";

/* ---------- Historia logowań serwera: podsumowanie, źródła nieudanych prób, nowe adresy i lista zdarzeń ----------
   Pakiet na żądanie „login-history” (trasa `#/serwer/<serwer>/logowania`). Dane z odczytu zarządzania `logowania` (SSH, sudo, su, konsola i Diagnostic z dziennika
   systemu, także na drugim serwerze). Tabele to `data-table` w sekcjach, szczegóły zdarzenia — `detail-panel` (`?panel=`), stany wczytywania i błędu — `Resource`.
   Filtry, kolejność i strona liczy usługa (odczyt `logowania`), więc filtry są własnym paskiem (zgłoszenie wspólnego kontraktu filtra po stronie usługi).
   Jedyna czynność to przygotowana blokada adresu: otwiera okno potwierdzenia modułu zapory (`zablokuj-adres-w-zaporze`),
   które pokazuje skutki, a sama blokada dzieje się dopiero po zatwierdzeniu; blokada kilku adresów to jedno okno `confirm`. Nazwy najwyższego poziomu mają przedrostek „loginHistory”. */
const LOGIN_HISTORY_MAX_AGE_MS = 60000;
const LOGIN_HISTORY_DEBOUNCE_MS = 450;
const LOGIN_HISTORY_MAX_RESOURCES = 12;
const LOGIN_HISTORY_VISIBLE_ROWS = 10;
const LOGIN_HISTORY_FIRST_PORTION = 100;
const loginHistoryShownRows = new Map();
const loginHistoryResources = new Map();
const loginHistoryLastData = new Map();
const loginHistoryLastFetch = new Map();
const loginHistoryRevealed = new Set();
const loginHistoryDraft = { server: null, account: null, address: null };
let loginHistoryTimer = 0;

function loginHistoryOnRoute() {
  return !!app.trasa && app.trasa.widok === "logowania";
}

async function loginHistoryFetch(resource, filters) {
  resource.loading = true;
  const result = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer: resource.server, odczyt: LOGIN_HISTORY_READ, parametry: loginHistoryPortionRequest(filters, { limit: LOGIN_HISTORY_FIRST_PORTION }) }, LIMIT_ZARZADZANIA_MS);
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
  if (serviceConnected() && !resource.loading && (force || Date.now() - resource.fetchedAt > LOGIN_HISTORY_MAX_AGE_MS)) loginHistoryFetch(resource, filters);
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
function loginHistoryBlockReasonFor(server, address, own, blocked) {
  return loginHistoryBlockReason(address, own, powodBlokadyNapraw(server), blocked);
}

function loginHistoryBlockOne(server, address, comment) {
  otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", server, { adres: address, komentarz: comment }, "Zapora", [["Serwer", server], ["Adres", address]]));
}

/* Blokada kilku adresów jednym oknem: pozycje, których nie wolno blokować (adres własny, już zablokowany, serwer zablokowany), są pominięte z powodem; ponowienie po błędzie powtarza tylko nieudane. */
function loginHistoryBlockMany(server, rows) {
  bulkConfirm({
    verb: "Zablokuj adresy", title: "Zablokować zaznaczone adresy w zaporze?", noun: "adresów", danger: true,
    items: rows.map((r) => ({
      id: r.id, label: r.dane.adres, skip: loginHistoryBlockReasonFor(server, r.dane.adres, r.dane.wlasny, r.dane.zablokowany),
      run: () => wykonajNaprawe(server, "zablokuj-adres-w-zaporze", { adres: r.dane.adres, komentarz: r.dane.komentarz }),
    })),
    effects: ["Zapora odrzuci cały ruch przychodzący z tych adresów, także do SSH i witryn."],
    risk: { level: "srednie", reason: "Blokada obejmuje cały ruch z adresu." }, reversible: { value: "yes", note: "Usuń regułę w tabeli zapory." },
    done: () => { if (loginHistoryOnRoute()) loginHistoryRefresh(server, loginHistoryFilters(app.trasa.parametry)); },
  });
}

/* ---------- Elementy wspólne ---------- */
function loginHistoryHint(text) {
  return text ? h("span", { klasa: "login-history-druga", klucz: "druga|" + text }, text) : null;
}

function loginHistoryAddressCell(row, key) {
  const type = loginHistoryAddressType(row.adres_typ);
  const place = loginHistoryPlace(row);
  const provider = loginHistoryProvider(row);
  const blocked = loginHistoryBlockedInfo(row.zablokowany);
  return h("span", { klasa: "login-history-adres", klucz: key },
    row.adres ? h("span", { klasa: "login-history-ip mono" }, row.adres) : h("span", { klasa: "brak", etykieta: "brak adresu" }, "—"),
    type ? plakietka("neutralna", type.text, type.description) : null,
    blocked ? plakietka("info", blocked.text, blocked.description) : null,
    loginHistoryHint(place), loginHistoryHint(provider));
}

function loginHistoryResultBadge(result, key) {
  const view = loginHistoryResultView(result);
  return plakietka(view.level, view.text, view.description, key);
}

function loginHistoryTime(iso) {
  return [dataGodzina(iso) || "—", h("span", { klasa: "login-history-druga mono", klucz: "godzina" }, godzina(iso, true) || "")];
}

function loginHistoryNumber(value) {
  return liczba(Number.isFinite(value) ? value : 0, 0);
}

const loginHistoryAccounts = (konta) => h("span", { klasa: "login-history-konta" }, tablica(konta).join(", "));

/* ---------- Sekcje ---------- */
function loginHistoryServicesSection(data) {
  const rows = tablica(data.podsumowanie && data.podsumowanie.uslugi).map((u) => ({ id: safeEntryId(u.usluga), u }));
  return section({ key: "lh-uslugi", title: "Według usług", collapsible: true, collapsed: true, subtitle: "Udane i nieudane zdarzenia każdego źródła. Liczniki u góry strony obejmują SSH, konsolę i Diagnostic." },
    dataTable({
      key: "lh-uslugi", label: "Zdarzenia według usług", rows, emptyText: "Brak danych o usługach.", rowLabel: (x) => x.u.nazwa,
      columns: [
        { id: "usluga", label: "Usługa", priority: 1, main: true, render: (x) => [x.u.nazwa, loginHistoryHint(x.u.grupa === "dostep" ? "dostęp do serwera" : "podniesienie uprawnień")] },
        { id: "ok24", label: "Udane · 24 h", priority: 1, numeric: true, render: (x) => loginHistoryNumber(x.u.ok_24h) },
        { id: "failed24", label: "Nieudane · 24 h", priority: 1, numeric: true, render: (x) => loginHistoryNumber(x.u.failed_24h) },
        { id: "ok7", label: "Udane · 7 dni", priority: 2, numeric: true, render: (x) => loginHistoryNumber(x.u.ok_7d) },
        { id: "failed7", label: "Nieudane · 7 dni", priority: 2, numeric: true, render: (x) => loginHistoryNumber(x.u.failed_7d) },
      ],
    }));
}

function loginHistorySourcesSection(server, data) {
  const used = new Set();
  const rows = tablica(data.podsumowanie && data.podsumowanie.zrodla_nieudanych).map((z) => ({
    id: safeEntryId(z.adres, used), z, dane: { adres: z.adres, wlasny: !!z.wlasny, zablokowany: z.zablokowany || null, komentarz: loginHistorySourceComment(z) },
  }));
  return section({ key: "lh-zrodla", title: "Najczęstsze źródła nieudanych prób", subtitle: "Adresy z największą liczbą nieudanych prób w ostatnich 7 dniach. Adresy własne są pominięte." },
    // Pierwsze 8 adresów (z największą liczbą prób), reszta przez wspólne „Pokaż kolejne” (strona nie przekracza 3500 px).
    listaStopniowa({ klucz: "lh-zrodla-" + server, elements: rows, start: 8, krok: 10, buduj: (widoczne) => dataTable({
      key: "lh-zrodla", label: "Źródła nieudanych prób logowania", rows: widoczne, select: true, emptyText: "Brak nieudanych prób z adresów zewnętrznych w ostatnich 7 dniach.", rowLabel: (x) => x.z.adres,
      columns: [
        { id: "adres", label: "Adres", priority: 1, main: true, render: (x) => loginHistoryAddressCell(x.z, "lh|zrodlo|" + x.z.adres) },
        { id: "nieudane24", label: "Nieudane · 24 h", priority: 1, numeric: true, render: (x) => loginHistoryNumber(x.z.nieudane_24h) },
        { id: "nieudane7", label: "Nieudane · 7 dni", priority: 1, numeric: true, render: (x) => loginHistoryNumber(x.z.nieudane_7d) },
        { id: "konta", label: "Konta", priority: 2, render: (x) => loginHistoryAccounts(x.z.konta) },
        { id: "ostatnia", label: "Ostatnia próba", priority: 3, render: (x) => loginHistoryTime(x.z.ostatnia) },
      ],
      actions: (x) => (loginHistoryBlockReasonFor(server, x.dane.adres, x.dane.wlasny, x.dane.zablokowany) ? {}
        : { main: { label: "Zablokuj adres", icon: "blokada", attrs: { "data-akcja": "lh-zablokuj", opis: OPISY.zarzadzanie.przyciski.zablokujAdres }, onclick: () => loginHistoryBlockOne(server, x.dane.adres, x.dane.komentarz) } }),
      bulk: (wybrane) => [h("button", { type: "button", klasa: "button button-maly", klucz: "lh|zablokuj-adresy", "data-akcja": "lh-zablokuj-adresy", opis: "Otwiera jedno okno zapory dla zaznaczonych adresów; adresy własne i już zablokowane są pomijane.",
        onclick: () => loginHistoryBlockMany(server, wybrane) }, "Zablokuj adresy")],
    }) }));
}

function loginHistoryNewAddressesSection(server, data) {
  const summary = data.podsumowanie || {};
  const list = tablica(summary.nowe_adresy);
  const used = new Set();
  const rows = list.map((n) => ({ id: safeEntryId(n.adres, used), n, bezUdanych: n.failed > 0 && n.ok === 0 }));
  const more = Number.isFinite(summary.nowe_adresy_razem) && summary.nowe_adresy_razem > list.length ? " Pokazano " + list.length + " z " + summary.nowe_adresy_razem + "." : "";
  return section({ key: "lh-nowe", title: "Nowe adresy", collapsible: true, collapsed: true, subtitle: loginHistoryNewAddressNote(summary.porownanie_adresow) + " Z udanym logowaniem najpierw." + more },
    dataTable({
      key: "lh-nowe", label: "Nowe adresy w logowaniach", rows, emptyText: "W ostatniej dobie nie pojawił się żaden nowy adres.", rowLabel: (x) => x.n.adres,
      columns: [
        { id: "adres", label: "Adres", priority: 1, main: true, render: (x) => loginHistoryAddressCell(x.n, "lh|nowy|" + x.n.adres) },
        { id: "pierwsze", label: "Pierwszy raz", priority: 2, render: (x) => loginHistoryTime(x.n.pierwsze) },
        { id: "udane", label: "Udane", priority: 1, numeric: true, render: (x) => loginHistoryNumber(x.n.ok) },
        { id: "nieudane", label: "Nieudane", priority: 1, numeric: true, render: (x) => loginHistoryNumber(x.n.failed) },
        { id: "uslugi", label: "Usługi", priority: 3, render: (x) => tablica(x.n.uslugi).map(loginHistoryServiceName).join(", ") },
        { id: "konta", label: "Konta", priority: 3, render: (x) => loginHistoryAccounts(x.n.konta) },
        { id: "uwaga", label: "Uwaga", priority: 2, render: (x) => (x.bezUdanych ? "—" : plakietka(x.n.ok > 0 ? "uwaga" : "neutralna", x.n.ok > 0 ? "Udane logowanie" : "Bez prób", x.n.ok > 0 ? "Z tego adresu ktoś zalogował się po raz pierwszy: sprawdź, czy to Ty." : "Adres nie próbował logowania.")) },
      ],
      actions: (x) => (x.bezUdanych && !loginHistoryBlockReasonFor(server, x.n.adres, false, x.n.zablokowany)
        ? { main: { label: "Zablokuj adres", icon: "blokada", attrs: { "data-akcja": "lh-zablokuj", opis: OPISY.zarzadzanie.przyciski.zablokujAdres },
          onclick: () => loginHistoryBlockOne(server, x.n.adres, loginHistoryBlockComment("nowy adres, " + x.n.failed + " nieudanych prób")) } } : {}),
    }));
}

/* ---------- Filtry i lista ---------- */
function loginHistorySelect(key, label, options, value, onChange, description) {
  return h("label", { klasa: ["filters-pole", value !== options[0].id && "filters-pole-aktywne"], klucz: "lh|filtr|" + key },
    h("span", { klasa: "filters-etykieta" }, label),
    h("select", { klasa: "filters-lista", klucz: "lh|wybor|" + key, "aria-label": label, opis: description, onchange: (e) => onChange(e.target.value) },
      options.map((o) => h("option", { value: o.id, selected: o.id === value ? true : null, klucz: "lh|opcja|" + key + "|" + o.id }, o.label))));
}

function loginHistoryTextField(key, label, value, placeholder, onInput, description) {
  return h("label", { klasa: ["filters-pole", value && "filters-pole-aktywne"], klucz: "lh|filtr|" + key },
    h("span", { klasa: "filters-etykieta" }, label),
    h("input", {
      type: "text", klasa: "filters-lista", klucz: "lh|wejscie|" + key, "aria-label": label, placeholder, opis: description, wartosc: value, autocomplete: "off", autocapitalize: "off", spellcheck: "false", maxlength: "64",
      oninput: (e) => onInput(e.target.value),
    }));
}

function loginHistoryFilterBar(server, filters) {
  const active = loginHistoryActiveFilters(filters);
  const apply = (change) => loginHistoryApply(loginHistoryChange(filters, change));
  return h("div", { klasa: "filters login-history-filtry", klucz: "lh|filtry", rola: "search", "aria-label": "Filtry historii logowań" },
    h("div", { klasa: "filters-pasek", klucz: "lh|pasek" },
      loginHistorySelect("usluga", "Usługa", LOGIN_HISTORY_SERVICES, filters.service, (v) => apply({ service: v }), "Wybiera źródło zdarzeń. „Logowania” to SSH, konsola i Diagnostic."),
      loginHistorySelect("wynik", "Wynik", LOGIN_HISTORY_RESULTS, filters.result, (v) => apply({ result: v }), "Pokazuje tylko udane, tylko nieudane albo tylko informacyjne zdarzenia."),
      loginHistorySelect("okres", "Okres", LOGIN_HISTORY_PERIODS, filters.period, (v) => apply({ period: v }), "Jak daleko wstecz sięga lista. Liczniki u góry strony mają własne okna."),
      loginHistoryTextField("konto", "Konto", loginHistoryDraftValue(server, "account", filters.account), "np. admin", (v) => loginHistoryApplyLater(filters, { account: v }),
        "Pokazuje zdarzenia kont, których nazwa zawiera wpisany tekst (wielkość liter nie ma znaczenia)."),
      loginHistoryTextField("adres", "Adres", loginHistoryDraftValue(server, "address", filters.address), "np. 203.0.113.", (v) => loginHistoryApplyLater(filters, { address: v }),
        "Adres IP, jego początek albo sieć w zapisie 203.0.113.0/24."),
      loginHistorySelect("kolejnosc", "Kolejność", LOGIN_HISTORY_ORDERS, loginHistoryOrder(filters), (v) => loginHistoryApply(loginHistoryOrderChange(filters, v)),
        "Kolejność zdarzeń na całej liście; porządkuje ją usługa, a nie tylko pokazaną stronę."),
      active.length ? h("button", {
        type: "button", klasa: "filters-wyczysc", klucz: "lh|wyczysc", opis: "Przywraca domyślne filtry listy.",
        onclick: () => loginHistoryApply(loginHistoryChange(filters, { service: "dostep", result: "", period: "7d", account: "", address: "" })),
      }, "Wyczyść filtry") : null),
    active.length ? h("div", { klasa: "filters-aktywne", klucz: "lh|aktywne", "aria-label": "Aktywne filtry" }, active.map((a) => h("span", { klasa: "filters-znacznik", klucz: "lh|znacznik|" + a.id },
      h("span", null, a.text),
      h("button", { type: "button", klasa: "filters-znacznik-usun", "aria-label": "Usuń filtr: " + a.text, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => apply(a.reset) }, "×")))) : null);
}

/* Starsze zdarzenia doczytuje usługa porcjami (`loginHistoryPortionLoad`): te same filtry, `before` z pierwszej porcji; porcja dokłada się do danych zasobu. */
const loginHistoryMore = { busy: false };

async function loginHistoryLoadOlder(server, filters) {
  const resource = loginHistoryResource(server, filters, false);
  if (loginHistoryMore.busy || resource.loading || !resource.data) return;
  loginHistoryMore.busy = true;
  odswiezWidok();
  const result = await loginHistoryPortionLoad(zapytaniePlikow, server, filters, resource.data, {});
  loginHistoryMore.busy = false;
  if (result.ok) {
    const shownKey = server + "|" + JSON.stringify(filters);
    loginHistoryShownRows.set(shownKey, (loginHistoryShownRows.get(shownKey) || LOGIN_HISTORY_VISIBLE_ROWS) + LOGIN_HISTORY_VISIBLE_ROWS);
    resource.data = result.data;
  } else powiadom(result.error, "blad");
  odswiezWidok();
}

function loginHistoryPager(server, filters, data) {
  return h("div", { klasa: "login-history-strony", klucz: "lh|porcje" },
    h("p", { klasa: "login-history-numer", klucz: "numer", rola: "status", "aria-live": "polite" }, loginHistoryPortionText(data)),
    loginHistoryPortionHasMore(data) ? h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: "lh|starsze", "data-akcja": "lh-starsze", "aria-disabled": loginHistoryMore.busy ? "true" : null,
      opis: "Dokłada z serwera kolejną porcję starszych zdarzeń z tego samego przedziału. Niczego nie zmienia na serwerze.", onclick: () => loginHistoryLoadOlder(server, filters),
    }, loginHistoryMore.busy ? "Pobieram…" : "Pokaż starsze z serwera") : null);
}

function loginHistoryPanel(server, filters, row) {
  const hidden = loginHistoryAccountHidden(row);
  const revealed = hidden && loginHistoryRevealed.has(row.id);
  const comment = loginHistoryBlockComment((hidden ? "nazwa nieprawidłowa" : row.konto) + " z " + row.adres + (row.powod ? ", " + row.powod : ""));
  const actions = [];
  if (loginHistoryBlockable(row) && !loginHistoryBlockReasonFor(server, row.adres, false, null)) actions.push({ id: "lh-zablokuj", label: "Zablokuj adres", onclick: () => loginHistoryBlockOne(server, row.adres, comment) });
  if (hidden) actions.push({ id: "lh-nazwa-konta", label: revealed ? "Ukryj nazwę" : "Pokaż nazwę", onclick: () => { if (revealed) loginHistoryRevealed.delete(row.id); else loginHistoryRevealed.add(row.id); odswiezWidok(); } });
  if (row.adres) actions.push({ id: "lh-ten-adres", label: "Zdarzenia z tego adresu", onclick: () => loginHistoryApply(loginHistoryChange(filters, { address: row.adres })) });
  if (row.konto && row.konto !== "—" && !hidden) actions.push({ id: "lh-to-konto", label: "Zdarzenia tego konta", onclick: () => loginHistoryApply(loginHistoryChange(filters, { account: row.konto })) });
  return {
    title: loginHistoryServiceName(row.usluga) + " · " + (dataGodzina(row.czas) || "") + " " + (godzina(row.czas, true) || ""), kicker: "Zdarzenie logowania", actions,
    facts: loginHistoryDetailRows(row, revealed).map(([name, value]) => ({ id: name, label: name, value, mono: name === "Adres" || name === "Klucz" })),
    related: [{ label: "Zapora serwera " + server, href: adresObszaru(server, "zapora") }],
  };
}

function loginHistoryListSection(server, filters, data) {
  const list = data.lista || {};
  const used = new Set();
  const rows = tablica(list.wiersze).map((w) => Object.assign({ id: safeEntryId(w.id, used) }, { w }));
  /* Pierwsza porcja z usługi to 100 zdarzeń; strona pokazuje pierwsze 20, „Pokaż kolejne” odsłania resztę porcji, a „Pokaż starsze z serwera” pobiera następną. */
  const shownKey = server + "|" + JSON.stringify(filters);
  const shown = Math.min(rows.length, loginHistoryShownRows.get(shownKey) || LOGIN_HISTORY_VISIBLE_ROWS);
  const more = shown < rows.length
    ? h("div", { klasa: "filter-list-more", klucz: "lh|wiecej" },
      h("p", { klasa: "filter-list-shown", rola: "status" }, "Widoczne " + shown + " z " + rows.length),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "list-more", onclick: () => { loginHistoryShownRows.set(shownKey, shown + LOGIN_HISTORY_VISIBLE_ROWS); odswiezWidok(); } },
        "Pokaż kolejne " + Math.min(LOGIN_HISTORY_VISIBLE_ROWS, rows.length - shown)))
    : null;
  const table = dataTable({
    key: "lh-lista", label: "Zdarzenia logowania", rows: rows.slice(0, shown), rowLabel: (x) => x.w.konto + ", " + (x.w.adres || loginHistoryServiceName(x.w.usluga)),
    emptyText: loginHistoryActiveFilters(filters).length ? "Żadne zdarzenie nie pasuje do filtrów." : "W tym okresie nie ma zdarzeń tego rodzaju.",
    columns: [
      { id: "time", label: "Czas", priority: 1, main: true, render: (x) => loginHistoryTime(x.w.czas) },
      { id: "service", label: "Usługa", priority: 1, render: (x) => loginHistoryServiceName(x.w.usluga) },
      { id: "account", label: "Konto", priority: 1, render: (x) => h("span", { klasa: "login-history-konto", klucz: "konto" }, x.w.konto) },
      { id: "method", label: "Metoda", priority: 3, render: (x) => (x.w.metoda && x.w.metoda !== "—" ? x.w.metoda : "—") },
      { id: "address", label: "Adres", priority: 1, render: (x) => loginHistoryAddressCell(x.w, "lh|adres|" + x.w.id) },
      { id: "result", label: "Wynik", priority: 1, render: (x) => loginHistoryResultBadge(x.w.wynik, "lh|wynik|" + x.w.id) },
      { id: "reason", label: "Powód", priority: 2, render: (x) => x.w.powod || "—" },
    ],
    actions: (x) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": x.id, opis: "Pokazuje wszystkie dane zdarzenia obok listy." }, onclick: () => openDetailPanel(x.id) } }),
  });
  const panel = detailPanel({ key: "lh-lista", items: rows, getId: (x) => x.id, render: (x) => loginHistoryPanel(server, filters, x.w) });
  return section({ key: "lh-lista", title: "Zdarzenia", subtitle: "Najnowsze na górze. „Szczegóły” pokazują wszystkie dane zdarzenia; kolejność i filtry ustawia pasek nad listą." },
    loginHistoryFilterBar(server, filters), detailLayout([table, more, rows.length || list.razem ? loginHistoryPager(server, filters, data) : null], panel));
}

function loginHistoryLicense(data) {
  if (!data.lokalizacja || !data.lokalizacja.dostepna) return null;
  return h("p", { klasa: "k-maly login-history-licencja", klucz: "lh|licencja" },
    h("a", { href: data.lokalizacja.adres || "https://db-ip.com", target: "_blank", rel: "noopener noreferrer", opis: "Lokalizacja adresów pochodzi z baz DB-IP Lite (licencja CC BY 4.0)." }, data.lokalizacja.podpis || "IP geolocation by DB-IP"));
}

/* ---------- Widok ---------- */
function loginHistoryContent(server, filters, resource) {
  if (!serviceConnected()) return [komunikat("info", "Historia logowań jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")];
  return [entryView("login-history", { dane: loginHistoryShown(resource), blad: resource.error, trwa: resource.loading, pobrano: resource.fetchedAt }, {
    what: "historię logowań", height: 480, reload: () => loginHistoryRefresh(server, filters),
    render: (data) => [
      ...loginHistoryNotices(data).map((n, i) => h("div", { klucz: "lh|uwaga|" + i }, komunikat(n.level, n.text))),
      h("div", { klasa: "login-history-tresc", klucz: "lh|tresc" }, loginHistoryServicesSection(data), loginHistorySourcesSection(server, data), loginHistoryNewAddressesSection(server, data),
        loginHistoryListSection(server, filters, data), loginHistoryLicense(data)),
    ],
  })];
}

export function loginHistoryView(t) {
  const server = t.serwer;
  const filters = loginHistoryFilters(t.parametry || {});
  const resource = loginHistoryResource(server, filters, false);
  const data = loginHistoryShown(resource);
  const view = {
    kicker: topicLabelOfState(t), h1: "Historia logowań",
    lead: "Kto i skąd łączył się z serwerem: SSH, konsola i Diagnostic, a także użycie sudo i su. Dane pochodzą z dziennika systemu; strona niczego nie zmienia.",
    freshness: { at: resource.fetchedAt || loginHistoryLastFetch.get(server) || null, source: resource.fetchedAt || loginHistoryLastFetch.has(server) ? "auto" : "manual", connected: app.tryb === "na-zywo" },
    refresh: () => loginHistoryRefresh(server, filters),
    tresc: loginHistoryContent(server, filters, resource),
  };
  if (data) view.statystyki = loginHistoryTiles(data.podsumowanie).map((x) => ({ etykieta: x.label, wartosc: x.value === null ? null : liczba(x.value, 0), opis: x.hint }));
  return view;
}
