// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataGodzina } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { zadanieJson } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { nawiguj } from "../../common/browser-history.js";
import { routeAddress, topicLabelOfState } from "../../common/route-registry.js";
import { zParametrami, zmienParametryAdresu } from "../../common/routes.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { blok } from "../block/block.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { miernik } from "../gauge/gauge.js";
import { drugaLinia, linkWiersza, tabela } from "../table/table.js";
import { powiadom } from "../notification/notification.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { CLOUD_ACTIONS, cloudApiClient, cloudDownloadUrl } from "./cloud-api.js";
import {
  CLOUD_DNS_TTLS,
  CLOUD_DNS_TYPES,
  CLOUD_MAX_DELETE_BATCH,
  CLOUD_NO_TRASH,
  CLOUD_OVERVIEW_TABS,
  CLOUD_PROVIDERS,
  CLOUD_PROVIDER_TABS,
  cloudAlertLabel,
  cloudAlertTone,
  cloudAllAlerts,
  cloudBytes,
  cloudCertView,
  cloudCostRows,
  cloudCount,
  cloudDnsCapabilityView,
  cloudDnsErrors,
  cloudDnsFields,
  cloudDnsFormValues,
  cloudDnsHistoryRow,
  cloudDnsProxiable,
  cloudDnsProxyLabel,
  cloudDeleteLabel,
  cloudFilterRows,
  cloudFreshness,
  cloudLimitRows,
  cloudMeterLevel,
  cloudMoney,
  cloudMonthLabel,
  cloudObjectCrumbs,
  cloudObjectName,
  cloudPanelFor,
  cloudParsePanel,
  cloudPercent,
  cloudProvider,
  cloudProviderSummary,
  cloudRenewalView,
  cloudServerState,
  cloudSpeed,
  cloudStatusTone,
  cloudSuggestKey,
  cloudTab,
  cloudUploadErrors,
  cloudUsageTone,
  cloudZoneProxy,
} from "./cloud-model.js";

/* ---------- Chmura: strona „Chmura” (#/chmura) i strony dostawców (#/chmura/<dostawca>) ----------
   Pakiet na żądanie „cloud”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „cloud”.
   Odczyty idą do usługi (`/api/cloud/…`), która trzyma je w pamięci z czasem odczytu i sprawdza limit zapytań do API dostawców; klucze czyta tylko usługa.
   Zmiany w chmurze (wysłanie pliku, usunięcie obiektów) wyłącznie oknem potwierdzenia; DNS jest tylko do odczytu. */
const CLOUD_AUTO_MS = 60000;
const CLOUD_PROVIDER_IDS = CLOUD_PROVIDERS.map((p) => p.id);

function cloudResource() {
  return { env: null, error: null, loading: false, fetchedAt: 0 };
}

const cloudState = {
  ovh: cloudResource(), cloudflare: cloudResource(), huggingface: cloudResource(), magazyny: cloudResource(), limits: cloudResource(),
  zones: new Map(), objects: new Map(), pages: new Map(), selected: new Set(), uploadOpen: false,
  dns: { selected: null, form: null, history: new Map() },
  upload: { path: "", key: "", overwrite: false, attempted: false },
};


const cloudClient = cloudApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

function cloudRefresh() {
  if (app.trasa && (app.trasa.widok === "chmura" || app.trasa.widok === "chmura-dostawca")) odswiezWidok();
}

function cloudHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

/* Odczyt zasobu: raz na CLOUD_AUTO_MS (usługa i tak podaje wpis z pamięci); `force` pyta dostawcę od nowa w granicach limitu zapytań. */
async function cloudFetch(resource, call, force) {
  if (resource.loading || !serviceConnected()) return;
  if (!force && resource.fetchedAt && Date.now() - resource.fetchedAt < CLOUD_AUTO_MS) return;
  resource.loading = true;
  const result = await call(!!force);
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { env: result.data, error: null });
  else {
    resource.error = result.error;
    cloudHandleError(result.error);
  }
  cloudRefresh();
}

const CLOUD_LOADERS = {
  ovh: (force) => cloudClient.ovh(force), cloudflare: (force) => cloudClient.cloudflare(force), huggingface: (force) => cloudClient.huggingface(force),
  magazyny: (force) => cloudClient.storage(force), limits: () => cloudClient.limits(),
};

function cloudLoad(name, force) {
  cloudFetch(cloudState[name], CLOUD_LOADERS[name], force);
}

function cloudLoadAll(force) {
  for (const name of [...CLOUD_PROVIDER_IDS, "limits"]) cloudLoad(name, force);
}

function cloudWaiting(resource, label, key) {
  if (resource.env) return null;
  if (resource.error) return bladPobierania(resource.error.text, () => cloudFetch(resource, CLOUD_LOADERS[key], true), "cloud|blad|" + key);
  return ladowanie("Wczytuję " + label + "…", "cloud|ladowanie|" + key);
}

function cloudStaleNote(resource, key) {
  const env = resource.env;
  if (!env) return null;
  const text = env.nieaktualne && env.blad ? "Pokazuję ostatni odczyt (" + dataGodzina(env.odczytano) + "): " + env.blad.komunikat
    : (resource.error ? "Nie udało się odświeżyć: " + resource.error.text + " Pokazuję ostatni odczyt." : null);
  return text ? h("div", { klucz: "cloud|nieaktualne|" + key }, komunikat("uwaga", text)) : null;
}

function cloudSectionNotes(sections, prefix) {
  return sections.filter((s) => s && s.stan && s.stan !== "ok").map((s, i) => h("div", { klucz: "cloud|sekcja|" + prefix + "|" + i },
    komunikat("info", (s.stan === "brak-uprawnien" ? "Brak uprawnień klucza: " : "Błąd odczytu: ") + (s.komunikat || "dostawca nie zwrócił danych.") + (s.sciezka ? " (" + s.sciezka + ")" : ""))));
}

/* ---------- Wspólne elementy ---------- */
function cloudQuery(t) {
  return t && t.parametry && t.parametry.q ? t.parametry.q : "";
}

function cloudSearch(t, label, key) {
  return h("div", { klasa: "field-szukaj-opakowanie cloud-szukaj", klucz: "cloud|szukaj|" + key }, ikona("lupa"),
    h("input", { type: "search", klasa: "field-szukaj", placeholder: label, "aria-label": label, wartosc: cloudQuery(t), autocomplete: "off",
      oninput: (e) => { zmienParametryAdresu({ q: e.target.value || null }); odswiezWidok(); } }));
}

function cloudDate(iso) {
  return /^\d{4}-\d{2}-\d{2}$/.test(String(iso)) ? iso : (dataGodzina(iso) || "—");
}

function cloudProviderAddress(id, params) {
  return zParametrami(routeAddress("cloud-provider", { provider: id }), params);
}

function cloudMeterRow(percent, text, key, thresholds) {
  const tone = cloudUsageTone(percent, thresholds && thresholds.ostrzezenie, thresholds && thresholds.krytyczny);
  return h("div", { klasa: "cloud-zajetosc", "data-cloud": "usage", klucz: key },
    h("span", { klasa: "cloud-zajetosc-pasek" }, miernik({ wartosc: Number.isFinite(percent) ? percent : NaN, maks: 100, poziom: cloudMeterLevel(tone), progi: [thresholds ? thresholds.ostrzezenie : 85, thresholds ? thresholds.krytyczny : 90],
      etykieta: "Zajętość " + (Number.isFinite(percent) ? cloudPercent(percent) : "nieznana") })),
    h("span", { klasa: "cloud-zajetosc-wartosc" }, Number.isFinite(percent) ? cloudPercent(percent) : "—"),
    plakietka(tone, tone === "krytyczne" ? "Prawie pełny" : (tone === "uwaga" ? "Zapełnia się" : (tone === "ok" ? "W normie" : "Brak danych")), text));
}

/* Na stronie dostawcy alarm bez odnośnika do niej samej (`plain`); na przeglądzie z odnośnikiem do dostawcy. */
function cloudAlertRowPlain(alert, index) {
  return cloudAlertRow(alert, index, true);
}

function cloudAlertRow(alert, index, plain) {
  const provider = cloudProvider(alert.dostawca);
  return h("li", { klasa: "cloud-alarm cloud-alarm-" + cloudAlertTone(alert.poziom), "data-cloud-alert": alert.poziom, klucz: "cloud|alarm|" + alert.id + "|" + index },
    plakietka(cloudAlertTone(alert.poziom), cloudAlertLabel(alert.poziom), null),
    h("span", { klasa: "cloud-alarm-tekst" }, alert.tekst),
    plain === true ? null : h("a", { klasa: "arrow-link cloud-alarm-link", href: routeAddress("cloud-provider", { provider: alert.dostawca }) }, provider ? provider.label : alert.dostawca, ikona("strzalka")));
}

/* ---------- Przegląd ---------- */
function cloudTile(provider, t) {
  const resource = cloudState[provider.id];
  const summary = cloudProviderSummary(provider.id, resource);
  const address = routeAddress("cloud-provider", { provider: provider.id });
  const stateBadge = summary.state === "ladowanie" ? plakietka("neutralna", "Wczytuję", null)
    : (summary.state === "blad" ? plakietka("krytyczne", "Błąd odczytu", summary.error) : (summary.state === "nieaktualne" ? plakietka("uwaga", "Nieaktualne", "Pokazuję ostatni odczyt z pamięci.")
      : (summary.worst === "krytyczny" ? plakietka("krytyczne", "Wymaga reakcji", null) : (summary.worst === "ostrzezenie" ? plakietka("uwaga", "Wymaga uwagi", null) : plakietka("ok", "W normie", null)))));
  return h("article", { klasa: "cloud-kafel", "data-cloud-tile": provider.id, klucz: "cloud|kafel|" + provider.id, "aria-labelledby": "cloud-kafel-" + provider.id },
    h("div", { klasa: "cloud-kafel-naglowek" }, h("h2", { klasa: "cloud-kafel-tytul", "data-cloud": "tile-title", id: "cloud-kafel-" + provider.id }, provider.label), stateBadge),
    h("p", { klasa: "k-maly" }, provider.lead),
    summary.facts.length ? h("dl", { klasa: "cloud-fakty" }, summary.facts.map(([label, value]) => [h("dt", { klucz: "cloud|f|" + provider.id + "|" + label + "|t" }, label), h("dd", { klucz: "cloud|f|" + provider.id + "|" + label + "|d" }, value)])) : null,
    summary.alerts ? h("p", { klasa: "k-maly" }, "Alarmy: " + summary.alerts) : null,
    h("a", { klasa: "arrow-link", href: address, opis: "Otwiera szczegóły dostawcy: " + provider.label + "." }, "Otwórz", ikona("strzalka")));
}

function cloudOverviewStats() {
  const alerts = cloudAllAlerts(cloudState);
  const critical = alerts.filter((a) => a.poziom === "krytyczny").length;
  const renewals = alerts.filter((a) => /:(wkrotce|wygasla)$/.test(a.id)).length;
  const storage = [];
  const ovh = cloudState.ovh.env && cloudState.ovh.env.dane;
  if (ovh && ovh.magazyny) for (const m of ovh.magazyny.elementy || []) if (Number.isFinite(m.uzycie_proc)) storage.push(m.uzycie_proc);
  const mounts = cloudState.magazyny.env && cloudState.magazyny.env.dane;
  if (mounts) for (const m of mounts.magazyny || []) if (Number.isFinite(m.uzycie_proc)) storage.push(m.uzycie_proc);
  const fullest = storage.length ? Math.max(...storage) : null;
  const tone = (n, bad) => (n > 0 ? bad : "ok");
  return [
    { etykieta: "Alarmy", wartosc: alerts.length, plakietka: critical ? plakietka("krytyczne", critical + " krytycznych", null) : (alerts.length ? plakietka("uwaga", "Do przejrzenia", null) : plakietka("ok", "Brak", null)),
      opis: "Alarmy ze wszystkich wczytanych dostawców: odnowienia, zajętość magazynów, stan usług. Lista jest na karcie „Alarmy”." },
    { etykieta: "Odnowienia", wartosc: renewals, plakietka: plakietka(tone(renewals, "uwaga"), renewals ? "Wygasają" : "Brak", null), opis: "Usługi i domeny OVH, które wygasły albo wygasną w ciągu 30 dni." },
    { etykieta: "Najpełniejszy magazyn", wartosc: fullest === null ? "—" : cloudPercent(fullest), slowna: true, plakietka: fullest === null ? null : plakietka(cloudUsageTone(fullest), fullest >= 90 ? "Prawie pełny" : (fullest >= 85 ? "Zapełnia się" : "W normie"), null),
      opis: "Najwyższa zajętość spośród udziałów OVH i zamontowanych magazynów sieciowych." },
  ];
}

function cloudOverviewTab(t) {
  return {
    statystyki: cloudOverviewStats(),
    tresc: [
      h("div", { klasa: "cloud-siatka", klucz: "cloud|siatka" }, CLOUD_PROVIDERS.map((p) => cloudTile(p, t))),
      blok({ klucz: "cloud-decyzja-dns", tytul: "Zmiany DNS", podtytul: "Tylko za zgodą." },
        komunikat("info", "Rekordy Cloudflare (dodanie, zmiana, usunięcie, proxy) zmienia się na stronie Cloudflare, w szczegółach strefy: okno pokazuje porównanie przed i po oraz ryzyko, a zmianę zatwierdza hasło Danaco Official. Każda zmiana trafia do historii z możliwością cofnięcia.")),
    ],
  };
}

function cloudAlertsTab(t) {
  const alerts = cloudAllAlerts(cloudState);
  const loading = CLOUD_PROVIDER_IDS.filter((id) => !cloudState[id].env && !cloudState[id].error);
  return { tresc: [blok({ klucz: "cloud-alarmy", tytul: "Alarmy chmury", podtytul: "Od najpoważniejszych. Źródło: odczyty dostawców i stan serwerów." },
    loading.length ? ladowanie("Wczytuję dane dostawców (" + loading.length + ")…", "cloud|alarmy|ladowanie") : null,
    alerts.length ? h("ul", { klasa: "cloud-lista", klucz: "cloud|alarmy|lista" }, alerts.map(cloudAlertRow)) : (loading.length ? null : pustyKomunikat("Brak alarmów chmury.", "ok")))] };
}

function cloudCostsTab() {
  const { rows, notes, totals } = cloudCostRows(cloudState);
  const sums = Object.entries(totals);
  return { tresc: [
    blok({ klucz: "cloud-koszty", tytul: "Koszty miesięczne", podtytul: "Tylko to, co podaje API dostawcy: rachunki OVH i plany Cloudflare." },
      tabela({
        id: "cloud-tabela-kosztow", rejestr: "cloudKoszty", etykieta: "Koszty chmury",
        kolumny: [{ id: "dostawca", naglowek: "Dostawca", glowna: true }, { id: "pozycja", naglowek: "Pozycja", priorytet: 2 }, { id: "okres", naglowek: "Okres" }, { id: "kwota", naglowek: "Kwota", liczba: true }],
        wiersze: rows.map((r) => ({ klucz: r.key, komorki: { dostawca: r.provider, pozycja: r.item, okres: r.period, kwota: cloudMoney(r.amount, r.currency) } })),
        pusty: "API dostawców nie podało jeszcze żadnych kosztów.",
      }),
      sums.length ? h("p", { klasa: "k-maly", klucz: "cloud|koszty|suma" }, "Suma w tabeli: " + sums.map(([currency, value]) => cloudMoney(value, currency)).join(", ") + ".") : null),
    blok({ klucz: "cloud-koszty-uwagi", tytul: "Czego API nie podaje" }, h("ul", { klasa: "cloud-lista cloud-lista-prosta" }, notes.map((n, i) => h("li", { klucz: "cloud|uwaga|" + i }, n)))),
  ] };
}

function cloudLimitsTab() {
  cloudLoad("limits", false);
  const waiting = cloudWaiting(cloudState.limits, "limity zapytań", "limits");
  if (waiting) return { tresc: [waiting] };
  const env = cloudState.limits.env;
  const rows = cloudLimitRows(env);
  return { tresc: [
    blok({ klucz: "cloud-limity", tytul: "Limity zapytań do API", podtytul: "Okno przesuwne 60 s dla każdego dostawcy. Po wyczerpaniu strona pokazuje ostatni odczyt z pamięci." },
      tabela({
        id: "cloud-tabela-limitow", rejestr: "cloudLimity", etykieta: "Limity zapytań do dostawców",
        kolumny: [{ id: "dostawca", naglowek: "Dostawca", glowna: true }, { id: "okno", naglowek: "W oknie 60 s" }, { id: "zostalo", naglowek: "Zostało", liczba: true }, { id: "razem", naglowek: "Od startu", liczba: true, priorytet: 2 },
          { id: "odrzucone", naglowek: "Odrzucone", liczba: true, priorytet: 2 }, { id: "odczyt", naglowek: "Ostatni odczyt", priorytet: 3 }],
        wiersze: rows.map((r) => ({ klucz: r.id, komorki: {
          dostawca: r.label,
          okno: { tresc: h("span", { klasa: "cloud-zajetosc", "data-cloud": "usage" }, h("span", { klasa: "cloud-zajetosc-pasek" }, miernik({ wartosc: r.used, maks: r.perMinute, poziom: cloudMeterLevel(r.tone), etykieta: "Zapytania w oknie: " + r.used + " z " + r.perMinute })),
            h("span", { klasa: "cloud-zajetosc-wartosc" }, r.used + " / " + r.perMinute)) },
          zostalo: { tresc: plakietka(r.tone, String(r.left), r.left === 0 ? "Limit wyczerpany; odblokuje się za " + r.resetIn + " s." : "Tyle zapytań zostało w bieżącym oknie.") },
          razem: cloudCount(r.total), odrzucone: cloudCount(r.denied), odczyt: r.lastRead ? dataGodzina(r.lastRead) : "—" } })),
      })),
    blok({ klucz: "cloud-pamiec", tytul: "Pamięć podręczna odczytów", podtytul: "Jak długo odczyt jest ważny, zanim strona zapyta dostawcę ponownie." },
      h("dl", { klasa: "cloud-fakty", klucz: "cloud|pamiec" },
        [["Usługi i strefy", env.pamiec.uslugi_s + " s"], ["Analityka Cloudflare", env.pamiec.analityka_s + " s"], ["Listy obiektów", env.pamiec.obiekty_s + " s"]].map(([label, value]) =>
          [h("dt", { klucz: "cloud|pm|" + label + "|t" }, label), h("dd", { klucz: "cloud|pm|" + label + "|d" }, value)]))),
  ] };
}

function cloudOverviewTabs(tab) {
  const base = routeAddress("cloud");
  return { label: "Karty strony Chmura", active: tab, items: CLOUD_OVERVIEW_TABS.map((x) => ({ id: x.id, label: x.label, address: zParametrami(base, { karta: x.id === "przeglad" ? null : x.id }) })) };
}

function cloudFreshnessFor(resources) {
  const info = cloudFreshness(resources.map((r) => r.env));
  return { at: info.at, source: "manual", connected: serviceConnected(), note: info.note };
}

export function cloudView(t) {
  const tab = cloudTab(CLOUD_OVERVIEW_TABS, t && t.parametry ? t.parametry.karta : null);
  const label = CLOUD_OVERVIEW_TABS.find((x) => x.id === tab).label;
  const base = {
    tytul: "Chmura" + (tab === "przeglad" ? "" : " · " + label), kicker: topicLabelOfState(t), h1: "Chmura", lead: "OVH, Cloudflare, Hugging Face i magazyny sieciowe: stan, odnowienia, zajętość i koszty.",
    tabs: cloudOverviewTabs(tab), refresh: () => cloudLoadAll(true), freshness: cloudFreshnessFor(CLOUD_PROVIDER_IDS.map((id) => cloudState[id])),
    actions: { more: [{ id: "odswiez-dostawcow", label: "Odśwież u dostawców", hint: "Pyta API w granicach limitu", onclick: () => cloudLoadAll(true) }] },
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Chmura wymaga połączenia z usługą diagnostyki.")] });
  cloudLoadAll(false);
  const content = { przeglad: cloudOverviewTab, alarmy: cloudAlertsTab, koszty: cloudCostsTab, limity: cloudLimitsTab }[tab](t);
  return Object.assign(base, { statystyki: content.statystyki || null, tresc: content.tresc });
}

/* ---------- OVH ---------- */
function cloudRenewalCell(renewal, withDate) {
  const v = cloudRenewalView(renewal);
  return [plakietka(v.tone, v.text, v.detail), withDate && renewal && renewal.wygasa && renewal.ocena !== "ok" ? drugaLinia(renewal.wygasa) : null];
}

function cloudOvhServers(env, t) {
  const section = env.dane.serwery;
  const query = cloudQuery(t);
  const items = cloudFilterRows(section.elementy || [], query, (s) => [s.nazwa, s.id, s.centrum, s.ip, s.system, s.model].join(" "));
  return [
    cloudSectionNotes(Object.values(section.podsekcje || {}), "serwery"),
    blok({ klucz: "cloud-ovh-serwery", tytul: "Serwery dedykowane i VPS", podtytul: "Stan, region i data odnowienia z konta OVH.", akcja: cloudSearch(t, "Szukaj serwera", "ovh-serwery") },
      tabela({
        id: "cloud-tabela-serwerow", rejestr: "cloudSerwery", etykieta: "Serwery OVH",
        kolumny: [{ id: "nazwa", naglowek: "Serwer", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "stan", naglowek: "Stan" }, { id: "centrum", naglowek: "Region", priorytet: 2 },
          { id: "odnowienie", naglowek: "Odnowienie" }, { id: "auto", naglowek: "Automatyczne", priorytet: 3 }, { id: "szczegoly", naglowek: "Szczegóły", priorytet: 3 }],
        wiersze: items.map((s) => {
          const state = cloudServerState(s.stan);
          return { klucz: s.rodzaj + "|" + s.id, dane: s, komorki: {
            nazwa: { tresc: [h("span", { klasa: "table-nazwa-wiersza" }, s.nazwa), drugaLinia(s.id !== s.nazwa ? s.id : null, true)] },
            rodzaj: s.rodzaj === "vps" ? "VPS" : "Dedykowany", stan: plakietka(state.tone, state.text, "Stan usługi według OVH: " + s.stan + "."), centrum: s.centrum || "—",
            odnowienie: { tresc: cloudRenewalCell(s.odnowienie, true) }, auto: s.odnowienie && s.odnowienie.automatyczne ? "tak" : "nie",
            szczegoly: [s.ip, s.system, s.model].filter(Boolean).join(" · ") || "—" } };
        }),
        pusty: query ? "Żaden serwer nie pasuje do wyszukiwania." : "Konto OVH nie ma serwerów dedykowanych ani VPS (albo klucz nie ma do nich uprawnień).",
      })),
  ];
}

function cloudOvhDomains(env, t) {
  const section = env.dane.domeny;
  const query = cloudQuery(t);
  const items = cloudFilterRows(section.elementy || [], query, (d) => d.nazwa);
  return [
    cloudSectionNotes([section], "domeny"),
    blok({ klucz: "cloud-ovh-domeny", tytul: "Domeny", podtytul: "Od najbliższego wygaśnięcia.", akcja: cloudSearch(t, "Szukaj domeny", "ovh-domeny") },
      tabela({
        id: "cloud-tabela-domen", rejestr: "cloudDomeny", etykieta: "Domeny OVH",
        kolumny: [{ id: "nazwa", naglowek: "Domena", glowna: true }, { id: "wygasa", naglowek: "Wygasa" }, { id: "odnowienie", naglowek: "Odnowienie" }, { id: "auto", naglowek: "Automatyczne", priorytet: 2 }, { id: "stan", naglowek: "Stan usługi", priorytet: 3 }],
        wiersze: items.map((d) => ({ klucz: d.nazwa, dane: d, komorki: {
          nazwa: d.nazwa, wygasa: d.odnowienie.wygasa || "—", odnowienie: { tresc: cloudRenewalCell(d.odnowienie, false) }, auto: d.odnowienie.automatyczne ? "tak" : "nie", stan: d.odnowienie.stan_uslugi || "—" } })),
        pusty: query ? "Żadna domena nie pasuje do wyszukiwania." : "Konto OVH nie ma domen (albo klucz nie ma do nich uprawnień).",
      })),
  ];
}

function cloudOvhStorage(env) {
  const section = env.dane.magazyny;
  const items = section.elementy || [];
  const kinds = { nasha: "Udział NAS-HA", veeam: "Veeam Cloud Connect", obiektowy: "Magazyn obiektowy Public Cloud" };
  return [
    cloudSectionNotes(Object.values(section.podsekcje || {}), "magazyny"),
    items.length ? items.map((m) => blok({ klucz: "cloud-ovh-magazyn-" + m.id, tytul: m.nazwa || m.id, kicker: (kinds[m.rodzaj] || m.rodzaj) + (m.centrum ? " · " + m.centrum : "") },
      Number.isFinite(m.uzycie_proc) || Number.isFinite(m.rozmiar_b) ? cloudMeterRow(m.uzycie_proc, "Zajęte " + (cloudBytes(m.uzyte_b) || "—") + " z " + (cloudBytes(m.rozmiar_b) || "—") + ".", "cloud|ovh|m|" + m.id) : null,
      Number.isFinite(m.obiektow) ? h("p", { klasa: "k-maly" }, "Obiektów: " + cloudCount(m.obiektow) + (Number.isFinite(m.uzyte_b) ? ", zajęte " + cloudBytes(m.uzyte_b) : "") + ".") : null,
      (m.partycje || []).length ? tabela({
        id: "cloud-tabela-partycji-" + m.id.replace(/[^a-z0-9-]/gi, "-"), rejestr: "cloudPartycje", etykieta: "Partycje udziału " + (m.nazwa || m.id), zaznaczanie: false,
        kolumny: [{ id: "nazwa", naglowek: "Partycja", glowna: true }, { id: "protokol", naglowek: "Protokół", priorytet: 2 }, { id: "uzyte", naglowek: "Zajęte" }, { id: "migawki", naglowek: "Migawki", priorytet: 3 }, { id: "proc", naglowek: "Zajętość" }],
        wiersze: m.partycje.map((p) => ({ klucz: p.nazwa, komorki: { nazwa: [p.nazwa, drugaLinia(p.opis)], protokol: p.protokol || "—", uzyte: (cloudBytes(p.uzyte_b) || "—") + " z " + (cloudBytes(p.rozmiar_b) || "—"),
          migawki: cloudBytes(p.migawki_b) || "—", proc: plakietka(cloudUsageTone(p.uzycie_proc), cloudPercent(p.uzycie_proc) || "—", null) } })),
      }) : null))
      : pustyKomunikat("Konto OVH nie ma udziałów ani magazynów dostępnych dla tego klucza.", "info"),
  ];
}

function cloudOvhBills(env, t) {
  const section = env.dane.rachunki;
  const months = section.miesiecznie || [];
  const query = cloudQuery(t);
  const bills = cloudFilterRows(section.elementy || [], query, (b) => [b.id, b.data, b.kwota].join(" "));
  return [
    cloudSectionNotes([section], "rachunki"),
    blok({ klucz: "cloud-ovh-koszty", tytul: "Koszty miesięczne", podtytul: "Suma rachunków z VAT w danym miesiącu." },
      tabela({
        id: "cloud-tabela-miesiecy", rejestr: "cloudMiesiace", etykieta: "Koszty OVH według miesięcy", zaznaczanie: false,
        kolumny: [{ id: "miesiac", naglowek: "Miesiąc", glowna: true }, { id: "rachunki", naglowek: "Rachunki", liczba: true, priorytet: 2 }, { id: "suma", naglowek: "Suma", liczba: true }],
        wiersze: months.map((m) => ({ klucz: m.miesiac + "|" + m.waluta, komorki: { miesiac: cloudMonthLabel(m.miesiac), rachunki: String(m.rachunkow), suma: cloudMoney(m.suma, m.waluta) } })),
        pusty: "OVH nie zwróciło rachunków z ostatnich miesięcy.",
      })),
    blok({ klucz: "cloud-ovh-rachunki", tytul: "Rachunki", podtytul: "Ostatnie 190 dni.", akcja: cloudSearch(t, "Szukaj rachunku", "ovh-rachunki") },
      tabela({
        id: "cloud-tabela-rachunkow", rejestr: "cloudRachunki", etykieta: "Rachunki OVH",
        kolumny: [{ id: "numer", naglowek: "Numer", glowna: true }, { id: "data", naglowek: "Data" }, { id: "kwota", naglowek: "Kwota", liczba: true }, { id: "pdf", naglowek: "Dokument", priorytet: 2 }],
        wiersze: bills.map((b) => ({ klucz: b.id, komorki: { numer: b.id, data: b.data || "—", kwota: cloudMoney(b.kwota, b.waluta) || "—",
          pdf: b.pdf ? h("a", { klasa: "table-nazwa-wiersza", href: b.pdf, target: "_blank", rel: "noopener noreferrer", tabindex: "-1", opis: "Otwiera fakturę PDF na stronie OVH w nowej karcie." }, "PDF") : "—" } })),
        pusty: query ? "Żaden rachunek nie pasuje do wyszukiwania." : "Brak rachunków w ostatnich 190 dniach.",
      })),
  ];
}

function cloudOvhView(t, tab) {
  const waiting = cloudWaiting(cloudState.ovh, "dane OVH", "ovh");
  if (waiting) return { tresc: [waiting] };
  const env = cloudState.ovh.env;
  const account = env.dane.konto || {};
  const body = { serwery: cloudOvhServers, domeny: cloudOvhDomains, magazyny: cloudOvhStorage, rachunki: cloudOvhBills }[tab](env, t);
  const servers = (env.dane.serwery.elementy || []).length;
  const domains = (env.dane.domeny.elementy || []).length;
  return {
    statystyki: [{ etykieta: "Konto", wartosc: account.nichandle || "—", slowna: true, opis: "Identyfikator klienta OVH, na który wystawiono klucz API." }, { etykieta: "Serwery", wartosc: servers }, { etykieta: "Domeny", wartosc: domains },
      { etykieta: "Alarmy", wartosc: env.alarmy.length, plakietka: env.alarmy.length ? plakietka("uwaga", "Do przejrzenia", null) : plakietka("ok", "Brak", null) }],
    tresc: [cloudStaleNote(cloudState.ovh, "ovh"), env.alarmy.length ? h("ul", { klasa: "cloud-lista", klucz: "cloud|ovh|alarmy" }, env.alarmy.map(cloudAlertRowPlain)) : null, body],
  };
}

/* ---------- Cloudflare ---------- */
function cloudZoneResource(zone) {
  if (!cloudState.zones.has(zone.id)) cloudState.zones.set(zone.id, cloudResource());
  return cloudState.zones.get(zone.id);
}

/* ---------- Edycja DNS: każda zmiana tylko oknem potwierdzenia (porównanie przed/po, ryzyko, hasło), historia z cofnięciem ---------- */
function cloudDnsCapability() {
  const env = cloudState.cloudflare.env;
  return cloudDnsCapabilityView(env && env.dane ? env.dane.dns_edycja : null);
}

function cloudDnsButton(capability, text, label, description, onClick) {
  return h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", "aria-label": label, disabled: capability.canEdit ? null : true,
    opis: capability.canEdit ? description : capability.reason, onclick: onClick }, text);
}

function cloudDnsBanner(capability) {
  if (capability.state === "tak") return null;
  const tone = capability.state === "nie" ? "uwaga" : "info";
  const details = [capability.state === "nie" ? capability.detail : capability.help, capability.state === "nie" ? capability.help : null].filter(Boolean);
  return h("div", { klucz: "cloud|dns|baner|" + capability.state },
    komunikat(tone, capability.state === "nieznane" ? capability.text + "." : capability.reason, details.length ? h("p", { klasa: "k-maly" }, details.join(" ")) : null));
}

function cloudDnsHistoryResource(zoneId) {
  if (!cloudState.dns.history.has(zoneId)) cloudState.dns.history.set(zoneId, cloudResource());
  return cloudState.dns.history.get(zoneId);
}

function cloudDnsAfterChange(zoneId) {
  Object.assign(cloudState.dns, { selected: null, form: null });
  cloudState.zones.delete(zoneId);
  cloudDnsHistoryResource(zoneId).fetchedAt = 0;
  cloudState.cloudflare.fetchedAt = 0;
  cloudLoad("cloudflare", true);
  cloudRefresh();
}

function cloudDnsConfirm(zone, action, title, button) {
  otworzOknoAkcji(Object.assign({
    serwer: cloudServer(), kicker: "Chmura · DNS", tytul: title, przycisk: button, tytulSukcesu: "Zmiana DNS wykonana", tytulBledu: "Nie zmieniono DNS", poSukcesie: () => cloudDnsAfterChange(zone.id),
    fakty: [["Strefa", zone.nazwa]], coSieStanie: ["Usługa pokaże porównanie przed i po, sprawdzi rekord w API Cloudflare po zapisie i zapisze poprzedni stan w historii zmian DNS."], ostrzezenia: [],
    ryzyko: { poziom: "srednie", powod: "zmiana DNS działa na użytkowników domeny po wygaśnięciu pamięci resolwerów." }, cofniecie: "Tak: z historii zmian DNS (to samo okno i hasło).",
  }, action));
}

function cloudDnsOpenForm(zone, record) {
  cloudState.dns.form = { zoneId: zone.id, mode: record ? "edit" : "create", record, values: cloudDnsFormValues(record), attempted: false };
  odswiezWidok();
}

function cloudDnsSubmit(zone, form) {
  form.attempted = true;
  const errors = cloudDnsErrors(form.values);
  if (Object.keys(errors).length) {
    odswiezWidok();
    const first = Object.keys(errors)[0];
    const element = document.getElementById("cloud-dns-" + first);
    if (element) element.focus();
    return;
  }
  const fields = cloudDnsFields(form.values);
  if (form.mode === "edit") cloudDnsConfirm(zone, CLOUD_ACTIONS.dnsUpdate(zone.id, form.record.id, fields, form.values.sprawdz), "Zmienić rekord DNS?", "Zapisz zmianę");
  else cloudDnsConfirm(zone, CLOUD_ACTIONS.dnsCreate(zone.id, form.values.typ, fields, form.values.sprawdz), "Dodać rekord DNS?", "Dodaj rekord");
}

function cloudDnsForm(zone, form) {
  const v = form.values;
  const errors = form.attempted ? cloudDnsErrors(v) : {};
  const edit = form.mode === "edit";
  const message = (name) => (errors[name] ? h("span", { klasa: "field-blad cloud-pole-blad", id: "cloud-dns-" + name + "-blad", klucz: "cloud|dns|blad|" + name, rola: "alert" }, ikona("krytyczne"), errors[name]) : null);
  const describedBy = (name, extra) => [extra, errors[name] ? "cloud-dns-" + name + "-blad" : null].filter(Boolean).join(" ") || null;
  const text = (name, label, hint, options) => h("div", { klasa: "field", klucz: "cloud|dns|pole|" + name },
    h("label", { for: "cloud-dns-" + name }, label),
    h("input", Object.assign({ type: "text", id: "cloud-dns-" + name, wartosc: v[name], autocomplete: "off", spellcheck: "false", "aria-invalid": errors[name] ? "true" : null, "aria-describedby": describedBy(name, hint ? "cloud-dns-" + name + "-podpowiedz" : null),
      oninput: (e) => { v[name] = e.target.value; } }, options || {})),
    hint ? h("span", { klasa: "field-podpowiedz", id: "cloud-dns-" + name + "-podpowiedz" }, hint) : null, message(name));
  return h("form", { klasa: "cloud-formularz cloud-formularz-dns", "data-cloud": "dns-form", klucz: "cloud|dns|formularz", novalidate: true, "aria-label": edit ? "Zmiana rekordu DNS" : "Nowy rekord DNS",
    onsubmit: (e) => { e.preventDefault(); cloudDnsSubmit(zone, form); } },
  h("h3", { klasa: "cloud-podtytul cloud-formularz-tytul", "data-cloud": "dns-form-title" }, edit ? "Zmiana rekordu " + form.record.typ + " " + form.record.nazwa : "Nowy rekord DNS"),
  h("div", { klasa: "field", klucz: "cloud|dns|pole|typ" }, h("label", { for: "cloud-dns-typ" }, "Typ"),
    h("select", { id: "cloud-dns-typ", disabled: edit ? true : null, onchange: (e) => { v.typ = e.target.value; if (!cloudDnsProxiable(v.typ)) v.proxy = false; odswiezWidok(); } },
      CLOUD_DNS_TYPES.map((x) => h("option", { value: x, selected: x === v.typ ? true : null, klucz: "cloud|dns|typ|" + x }, x)))),
  text("nazwa", "Nazwa", "„@” oznacza wierzchołek strefy " + zone.nazwa + "; nazwa względna dostaje jej przyrostek."),
  text("wartosc", v.typ === "A" ? "Adres IPv4" : (v.typ === "AAAA" ? "Adres IPv6" : (["CNAME", "MX", "NS"].includes(v.typ) ? "Nazwa hosta" : "Wartość")), null),
  v.typ === "MX" ? text("priorytet", "Priorytet", "Mniejsza liczba oznacza wyższy priorytet.", { inputmode: "numeric" }) : null,
  h("div", { klasa: "field", klucz: "cloud|dns|pole|ttl" }, h("label", { for: "cloud-dns-ttl" }, "TTL"),
    h("select", { id: "cloud-dns-ttl", disabled: cloudDnsProxiable(v.typ) && v.proxy ? true : null, onchange: (e) => { v.ttl = Number(e.target.value); } },
      CLOUD_DNS_TTLS.concat(CLOUD_DNS_TTLS.some(([n]) => n === v.ttl) ? [] : [[v.ttl, v.ttl + " s"]]).map(([n, label]) => h("option", { value: String(n), selected: n === v.ttl ? true : null, klucz: "cloud|dns|ttl|" + n }, label)))),
  cloudDnsProxiable(v.typ) ? h("label", { klasa: "cloud-zaznacz", klucz: "cloud|dns|pole|proxy" }, h("input", { type: "checkbox", id: "cloud-dns-proxy", checked: v.proxy ? true : null,
    onchange: (e) => { v.proxy = e.target.checked; odswiezWidok(); } }), " Proxy Cloudflare (ruch HTTP i HTTPS przechodzi przez Cloudflare; TTL jest wtedy automatyczny)") : null,
  text("komentarz", "Komentarz", null),
  h("label", { klasa: "cloud-zaznacz", klucz: "cloud|dns|pole|sprawdz" }, h("input", { type: "checkbox", id: "cloud-dns-sprawdz", checked: v.sprawdz ? true : null, onchange: (e) => { v.sprawdz = e.target.checked; } }),
    " Sprawdź rekord w publicznym DNS (1.1.1.1) po zmianie — dotyczy typów A, AAAA i MX bez proxy"),
  h("div", { klasa: "cloud-rzad", klucz: "cloud|dns|formularz|przyciski" },
    h("button", { type: "submit", klasa: "button window-przycisk", opis: "Pokazuje okno z porównaniem przed i po; zmianę zatwierdza dopiero hasło." }, "Dalej…"),
    h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: () => { cloudState.dns.form = null; odswiezWidok(); } }, "Anuluj")));
}

function cloudDnsHistoryBlock(zone, capability) {
  const resource = cloudDnsHistoryResource(zone.id);
  cloudFetch(resource, () => cloudClient.dnsHistory(zone.id), false);
  const waiting = cloudWaiting(resource, "historię zmian DNS", "dns-historia|" + zone.id);
  const rows = resource.env ? resource.env.wpisy.map(cloudDnsHistoryRow) : [];
  return [h("h3", { klasa: "cloud-podtytul" }, "Historia zmian DNS"),
    waiting || tabela({
      id: "cloud-tabela-historii-dns", rejestr: "cloudDnsHistoria", etykieta: "Historia zmian DNS strefy " + zone.nazwa, zaznaczanie: false,
      kolumny: [{ id: "czas", naglowek: "Czas" }, { id: "czynnosc", naglowek: "Czynność" }, { id: "rekord", naglowek: "Rekord", glowna: true }, { id: "zmiana", naglowek: "Zmiana", szeroka: true }, { id: "sprawdzenie", naglowek: "Sprawdzenie", priorytet: 2 },
        { id: "akcja", naglowek: "Działanie", akcja: true }],
      wiersze: rows.map((r) => ({ klucz: r.id, komorki: {
        czas: dataGodzina(r.when) || r.when, czynnosc: r.action + (r.isUndo ? " (cofnięcie)" : ""), rekord: r.record, zmiana: { tresc: h("span", { klasa: "cloud-wartosc" }, r.change) },
        sprawdzenie: plakietka(r.checkTone, r.check, "Wynik sprawdzenia po zmianie: odczyt rekordu z API Cloudflare i (opcjonalnie) zapytanie do publicznego DNS."),
        akcja: r.reverted ? plakietka("neutralna", "Cofnięto", "Ta zmiana została już cofnięta późniejszym wpisem.")
          : (r.undo ? cloudDnsButton(capability, "Cofnij", "Cofnij zmianę " + r.action + " " + r.record, "Otwiera to samo okno z akcją odwrotną; zmianę zatwierdza hasło.",
            () => cloudDnsConfirm(zone, CLOUD_ACTIONS.dnsUndo(r.undo), "Cofnąć zmianę DNS?", "Cofnij zmianę")) : "—") } })),
      pusty: "Nie było jeszcze zmian DNS z tej strony.",
    })];
}

function cloudZoneDetail(zone, t) {
  const resource = cloudZoneResource(zone);
  cloudFetch(resource, (force) => cloudClient.cloudflareZone(zone.id, force), false);
  const waiting = cloudWaiting(resource, "rekordy i certyfikaty strefy " + zone.nazwa, "strefa");
  const close = h("a", { klasa: "arrow-link", href: cloudProviderAddress("cloudflare", { karta: null }), klucz: "cloud|strefa|zamknij" }, "Zamknij szczegóły strefy");
  if (waiting) return blok({ klucz: "cloud-strefa", tytul: zone.nazwa, kicker: "Szczegóły strefy", akcja: close }, waiting);
  const detail = resource.env.dane;
  const parts = [detail.dns, detail.certyfikaty, detail.ustawienia, detail.trasy];
  const records = detail.dns.dane && detail.dns.dane.rekordy ? detail.dns.dane.rekordy : [];
  const query = cloudQuery(t);
  const filtered = cloudFilterRows(records, query, (r) => [r.typ, r.nazwa, r.wartosc].join(" "));
  const certs = detail.certyfikaty.dane || [];
  const settings = detail.ustawienia.dane || {};
  const routes = detail.trasy.dane || [];
  const dns = detail.dns.dane || {};
  const capability = cloudDnsCapability();
  const form = cloudState.dns.form && cloudState.dns.form.zoneId === zone.id ? cloudState.dns.form : null;
  const selected = cloudState.dns.selected;
  const tableRows = filtered.map((r) => ({ klucz: r.id || (r.typ + "|" + r.nazwa + "|" + r.wartosc.slice(0, 40)), komorki: {
    wybor: r.id ? h("input", { type: "checkbox", klasa: "cloud-pole-wyboru", "data-cloud": "select", "aria-label": "Zaznacz rekord " + r.typ + " " + r.nazwa, checked: selected === r.id ? true : null,
      onchange: (e) => { cloudState.dns.selected = e.target.checked ? r.id : null; odswiezWidok(); } }) : "",
    typ: r.typ, nazwa: { tresc: r.nazwa }, wartosc: { tresc: h("span", { klasa: "mono cloud-wartosc" }, r.wartosc + (r.priorytet !== null && r.priorytet !== undefined ? " (priorytet " + r.priorytet + ")" : "")) },
    proxy: r.proxy === null ? "—" : plakietka(r.proxy ? "ok" : "info", r.proxy ? "Włączone" : "Wyłączone", r.proxy ? "Ruch przechodzi przez Cloudflare." : "Ruch idzie bezpośrednio do serwera."), ttl: String(r.ttl),
    akcja: r.id ? h("span", { klasa: "cloud-rzad cloud-rzad-wiersza" },
      cloudDnsButton(capability, "Edytuj", "Edytuj rekord " + r.typ + " " + r.nazwa, "Otwiera formularz zmiany rekordu; zmianę trzeba potwierdzić w oknie z hasłem.", () => cloudDnsOpenForm(zone, r)),
      cloudDnsProxiable(r.typ) ? cloudDnsButton(capability, cloudDnsProxyLabel(r), cloudDnsProxyLabel(r) + " dla " + r.nazwa, "Przełącza proxy Cloudflare dla rekordu; zmianę trzeba potwierdzić w oknie z hasłem.",
        () => cloudDnsConfirm(zone, CLOUD_ACTIONS.dnsProxy(zone.id, r.id, !r.proxy, true), "Przełączyć proxy?", "Przełącz proxy")) : null) : "" } }));
  return blok({ klucz: "cloud-strefa", tytul: zone.nazwa, kicker: "Szczegóły strefy", akcja: close },
    cloudSectionNotes(parts, "strefa"),
    cloudDnsBanner(capability),
    form ? cloudDnsForm(zone, form) : null,
    h("h3", { klasa: "cloud-podtytul" }, "Rekordy DNS" + (Number.isFinite(dns.liczba) ? " (" + dns.liczba + ")" : "")),
    h("div", { klasa: "cloud-pasek", klucz: "cloud|dns|pasek" }, cloudSearch(t, "Szukaj rekordu", "dns"), dns.obciete ? h("span", { klasa: "k-maly" }, "Pokazuję pierwsze " + dns.wczytano + " z " + dns.liczba + " rekordów.") : null),
    tabela({
      id: "cloud-tabela-dns", rejestr: "cloudDns", etykieta: "Rekordy DNS strefy " + zone.nazwa, zaznaczanie: false,
      kolumny: [{ id: "wybor", naglowek: "Wybór", akcja: true }, { id: "typ", naglowek: "Typ" }, { id: "nazwa", naglowek: "Nazwa", glowna: true }, { id: "wartosc", naglowek: "Wartość", szeroka: true }, { id: "proxy", naglowek: "Proxy" },
        { id: "ttl", naglowek: "TTL", priorytet: 3 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
      wiersze: tableRows,
      pusty: query ? "Żaden rekord nie pasuje do wyszukiwania." : "Strefa nie ma rekordów DNS.",
    }),
    cloudDnsHistoryBlock(zone, capability),
    h("h3", { klasa: "cloud-podtytul" }, "Certyfikaty"),
    tabela({
      id: "cloud-tabela-certyfikatow", rejestr: "cloudCertyfikaty", etykieta: "Certyfikaty strefy " + zone.nazwa, zaznaczanie: false,
      kolumny: [{ id: "hosty", naglowek: "Nazwy", glowna: true }, { id: "typ", naglowek: "Typ", priorytet: 2 }, { id: "stan", naglowek: "Stan", priorytet: 2 }, { id: "wygasa", naglowek: "Ważny do" }],
      wiersze: certs.map((c, i) => { const v = cloudCertView(c); return { klucz: String(c.id || i), komorki: { hosty: c.hosty.join(", "), typ: [c.typ, c.ca].filter(Boolean).join(" · ") || "—", stan: c.stan || "—", wygasa: plakietka(v.tone, v.text, c.wygasa ? "Wygasa " + c.wygasa + "." : null) } }; }),
      pusty: "Strefa nie ma certyfikatów albo token nie ma do nich uprawnień.",
    }),
    h("h3", { klasa: "cloud-podtytul" }, "Ustawienia szyfrowania"),
    h("dl", { klasa: "cloud-fakty", klucz: "cloud|ustawienia" }, [["Tryb SSL/TLS", settings.ssl], ["Zawsze HTTPS", settings.always_use_https], ["Minimalna wersja TLS", settings.min_tls_version]].map(([label, value]) =>
      [h("dt", { klucz: "cloud|us|" + label + "|t" }, label), h("dd", { klucz: "cloud|us|" + label + "|d" }, value || "—")])),
    h("h3", { klasa: "cloud-podtytul" }, "Trasy workerów"),
    routes.length ? h("ul", { klasa: "cloud-lista cloud-lista-prosta" }, routes.map((r, i) => h("li", { klucz: "cloud|trasa|" + i }, h("span", { klasa: "mono" }, r.wzorzec), " → ", r.worker || "bez workera")))
      : pustyKomunikat("Brak tras workerów w tej strefie.", "info"));
}

function cloudCloudflareZones(env, t) {
  const zones = env.dane.strefy || [];
  const query = cloudQuery(t);
  const items = cloudFilterRows(zones, query, (z) => [z.nazwa, z.plan, z.stan].join(" "));
  const traffic = env.dane.analityka && env.dane.analityka.ruch ? Object.fromEntries(env.dane.analityka.ruch.wg_stref.map((z) => [z.strefa, z])) : {};
  const panel = t.parametry && t.parametry.panel;
  const open = panel ? zones.find((z) => z.nazwa === panel) : null;
  const base = cloudProviderAddress("cloudflare", {});
  return [
    open ? null : cloudDnsBanner(cloudDnsCapability()),
    blok({ klucz: "cloud-cf-strefy", tytul: "Strefy DNS", podtytul: "Wybierz strefę, żeby zobaczyć rekordy, certyfikaty i trasy workerów. Rekordy zmienia się tylko z potwierdzeniem i hasłem; każda zmiana trafia do historii z cofnięciem.", akcja: cloudSearch(t, "Szukaj strefy", "cf-strefy") },
      tabela({
        id: "cloud-tabela-stref", rejestr: "cloudStrefy", etykieta: "Strefy Cloudflare",
        kolumny: [{ id: "nazwa", naglowek: "Strefa", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "plan", naglowek: "Plan", priorytet: 2 }, { id: "rekordy", naglowek: "Rekordy", liczba: true, priorytet: 2 },
          { id: "proxy", naglowek: "Proxy" }, { id: "ruch", naglowek: "Żądania (7 dni)", liczba: true, priorytet: 3 }],
        wiersze: items.map((z) => {
          const proxy = cloudZoneProxy(z);
          return { klucz: z.id, dane: z, komorki: {
            nazwa: { tresc: [linkWiersza(z.nazwa, zParametrami(base, { panel: z.nazwa }), "Pokazuje rekordy, certyfikaty i trasy workerów strefy " + z.nazwa + "."), drugaLinia((z.ns || []).slice(0, 1).join(", ") || null, true)] },
            stan: plakietka(cloudStatusTone(z.stan), z.stan === "active" ? "Aktywna" : (z.stan || "nieznany") + (z.wstrzymana ? " · wstrzymana" : ""), null),
            plan: z.plan || "—", rekordy: z.dns && Number.isFinite(z.dns.liczba) ? String(z.dns.liczba) : "—", proxy: plakietka(proxy.tone, proxy.text, proxy.detail),
            ruch: traffic[z.nazwa] ? cloudCount(traffic[z.nazwa].zapytania) : "—" } };
        }),
        pusty: query ? "Żadna strefa nie pasuje do wyszukiwania." : "Konto Cloudflare nie ma stref dostępnych dla tokenu.",
      })),
    open ? cloudZoneDetail(open, t) : null,
  ];
}

function cloudCloudflareWorkers(env) {
  const workers = env.dane.workery;
  return [
    cloudSectionNotes([workers], "workery"),
    blok({ klucz: "cloud-cf-workery", tytul: "Workery", podtytul: "Skrypty Cloudflare Workers na kontach z tokenu; worker e-kancelarii jest oznaczony." },
      tabela({
        id: "cloud-tabela-workerow", rejestr: "cloudWorkery", etykieta: "Workery Cloudflare",
        kolumny: [{ id: "nazwa", naglowek: "Worker", glowna: true }, { id: "zmieniono", naglowek: "Zmieniono" }, { id: "utworzono", naglowek: "Utworzono", priorytet: 2 }, { id: "model", naglowek: "Model", priorytet: 3 }],
        wiersze: (workers.elementy || []).map((w) => ({ klucz: w.konto_id + "|" + w.nazwa, komorki: {
          nazwa: [w.nazwa, w.e_kancelaria ? plakietka("info", "e-kancelaria", "Worker obsługujący api.e-kancelaria.app.") : null], zmieniono: cloudDate(w.zmieniono), utworzono: w.utworzono || "—", model: w.model || "—" } })),
        pusty: workers.stan === "ok" ? "Konta Cloudflare nie mają workerów." : "Workerów nie odczytano.",
      })),
  ];
}

function cloudCloudflareTraffic(env) {
  const analytics = env.dane.analityka;
  if (!analytics || analytics.stan !== "ok") return [cloudSectionNotes([analytics], "ruch"), pustyKomunikat("Analityka Cloudflare nie jest dostępna dla tego tokenu.", "info")];
  const traffic = analytics.ruch;
  const blocked = analytics.zablokowane || {};
  if (!traffic) return [pustyKomunikat("Brak stref, więc brak ruchu do pokazania.", "info")];
  const week = traffic.siedem_dni;
  const total = Object.values(week.kody).reduce((a, b) => a + b, 0);
  const cached = week.zapytania ? Math.round((week.z_pamieci * 1000) / week.zapytania) / 10 : null;
  return [
    h("div", { klucz: "cloud|ruch|stat", klasa: "cloud-statystyki", "data-cloud": "traffic-stats" }, [["Żądania dziś (UTC)", cloudCount(traffic.dzisiaj.zapytania)], ["Żądania 7 dni", cloudCount(week.zapytania)], ["Z pamięci podręcznej", cached === null ? "—" : cloudPercent(cached)],
      ["Wysłane dane 7 dni", cloudBytes(week.bajty)], ["Zagrożenia 7 dni", cloudCount(week.zagrozenia)]].map(([label, value]) => h("div", { klasa: "cloud-stat", klucz: "cloud|ruch|" + label }, h("span", { klasa: "cloud-stat-wartosc" }, value || "—"), h("span", { klasa: "k-etykieta" }, label)))),
    blok({ klucz: "cloud-cf-kody", tytul: "Kody odpowiedzi", podtytul: "Ostatnie 7 dni, wszystkie strefy." },
      h("ul", { klasa: "cloud-lista cloud-lista-prosta" }, Object.entries(week.kody).map(([group, count]) => h("li", { klasa: "cloud-kod", klucz: "cloud|kod|" + group },
        h("span", { klasa: "cloud-kod-nazwa" }, group), h("span", { klasa: "cloud-zajetosc-pasek" }, miernik({ wartosc: count, maks: total || 1, poziom: group === "5xx" ? "krytyczne" : (group === "4xx" ? "uwaga" : "neutralne"), etykieta: group + ": " + cloudCount(count) })),
        h("span", { klasa: "cloud-zajetosc-wartosc" }, cloudCount(count)))))),
    blok({ klucz: "cloud-cf-zablokowane", tytul: "Zablokowane żądania", podtytul: "Ostatnie 24 godziny: blokady i wyzwania zapory." },
      blocked.stan === "ok" ? [h("p", { klasa: "cloud-duza-liczba", klucz: "cloud|zabl|liczba" }, cloudCount(blocked.liczba) + " żądań"),
        tabela({
          id: "cloud-tabela-zablokowanych", rejestr: "cloudZablokowane", etykieta: "Zablokowane żądania według działania", zaznaczanie: false,
          kolumny: [{ id: "dzialanie", naglowek: "Działanie", glowna: true }, { id: "liczba", naglowek: "Żądania", liczba: true }],
          wiersze: (blocked.wg_akcji || []).map((a) => ({ klucz: a.dzialanie, komorki: { dzialanie: a.dzialanie, liczba: cloudCount(a.liczba) } })), pusty: "W ostatniej dobie nic nie zablokowano.",
        }),
        tabela({
          id: "cloud-tabela-zrodel", rejestr: "cloudZrodla", etykieta: "Zablokowane żądania według źródła reguły", zaznaczanie: false,
          kolumny: [{ id: "zrodlo", naglowek: "Źródło reguły", glowna: true }, { id: "liczba", naglowek: "Żądania", liczba: true }],
          wiersze: (blocked.wg_zrodla || []).map((a) => ({ klucz: a.zrodlo, komorki: { zrodlo: a.zrodlo, liczba: cloudCount(a.liczba) } })), pusty: "Brak danych o źródłach reguł.",
        })]
        : [komunikat("info", (blocked.komunikat || "Dane o zablokowanych żądaniach nie są dostępne.") + " Token musi mieć uprawnienie do analityki zapory.")]),
    blok({ klucz: "cloud-cf-ruch-stref", tytul: "Ruch według stref", podtytul: "Ostatnie 7 dni." },
      tabela({
        id: "cloud-tabela-ruchu", rejestr: "cloudRuch", etykieta: "Ruch według stref",
        kolumny: [{ id: "strefa", naglowek: "Strefa", glowna: true }, { id: "zapytania", naglowek: "Żądania", liczba: true }, { id: "pamiec", naglowek: "Z pamięci", liczba: true, priorytet: 2 }, { id: "bajty", naglowek: "Dane", liczba: true, priorytet: 2 }, { id: "zagrozenia", naglowek: "Zagrożenia", liczba: true, priorytet: 3 }],
        wiersze: traffic.wg_stref.map((z) => ({ klucz: z.strefa, komorki: { strefa: z.strefa, zapytania: cloudCount(z.zapytania), pamiec: cloudCount(z.z_pamieci), bajty: cloudBytes(z.bajty), zagrozenia: cloudCount(z.zagrozenia) } })),
        pusty: "Brak ruchu w ostatnich 7 dniach.",
      })),
  ];
}

function cloudCloudflareView(t, tab) {
  const waiting = cloudWaiting(cloudState.cloudflare, "dane Cloudflare", "cloudflare");
  if (waiting) return { tresc: [waiting] };
  const env = cloudState.cloudflare.env;
  const zones = env.dane.strefy || [];
  const blocked = env.dane.analityka && env.dane.analityka.zablokowane && env.dane.analityka.zablokowane.stan === "ok" ? env.dane.analityka.zablokowane.liczba : null;
  const body = { strefy: cloudCloudflareZones, workery: cloudCloudflareWorkers, ruch: cloudCloudflareTraffic }[tab](env, t);
  return {
    statystyki: [{ etykieta: "Strefy", wartosc: zones.length }, { etykieta: "Workery", wartosc: ((env.dane.workery && env.dane.workery.elementy) || []).length },
      { etykieta: "Zablokowane (24 h)", wartosc: blocked === null ? "—" : cloudCount(blocked), opis: "Żądania zablokowane albo zakwestionowane przez zaporę Cloudflare w ostatniej dobie." },
      { etykieta: "Edycja DNS", wartosc: cloudDnsCapability().text, slowna: true, opis: "Czy token z pliku kluczy ma prawo zmieniać rekordy DNS. Zmiany zawsze przechodzą przez okno potwierdzenia z hasłem.",
        plakietka: plakietka(cloudDnsCapability().tone, cloudDnsCapability().canEdit ? "Z potwierdzeniem" : "Wyłączona", cloudDnsCapability().reason) },
      { etykieta: "Alarmy", wartosc: env.alarmy.length, plakietka: env.alarmy.length ? plakietka("uwaga", "Do przejrzenia", null) : plakietka("ok", "Brak", null) }],
    tresc: [cloudStaleNote(cloudState.cloudflare, "cloudflare"), env.alarmy.length ? h("ul", { klasa: "cloud-lista", klucz: "cloud|cf|alarmy" }, env.alarmy.map(cloudAlertRowPlain)) : null, body],
  };
}

/* ---------- Hugging Face (S3) ---------- */
function cloudHuggingBuckets(env, t) {
  const buckets = env.dane.zasobniki || [];
  const query = cloudQuery(t);
  const items = cloudFilterRows(buckets, query, (b) => b.nazwa);
  return [blok({ klucz: "cloud-hf-zasobniki", tytul: "Zasobniki", podtytul: "Punkt końcowy " + env.dane.punkt_koncowy + ". Liczby obejmują obiekty z listy zasobnika.", akcja: cloudSearch(t, "Szukaj zasobnika", "hf-zasobniki") },
    tabela({
      id: "cloud-tabela-zasobnikow", rejestr: "cloudZasobniki", etykieta: "Zasobniki S3",
      kolumny: [{ id: "nazwa", naglowek: "Zasobnik", glowna: true }, { id: "obiekty", naglowek: "Obiekty", liczba: true }, { id: "rozmiar", naglowek: "Rozmiar", liczba: true }, { id: "zmiana", naglowek: "Ostatnia zmiana", priorytet: 2 }, { id: "utworzono", naglowek: "Utworzono", priorytet: 3 }],
      wiersze: items.map((b) => ({ klucz: b.nazwa, komorki: {
        nazwa: { tresc: [linkWiersza(b.nazwa, cloudProviderAddress("huggingface", { karta: "obiekty", panel: b.nazwa + "/" }), "Przegląda obiekty zasobnika " + b.nazwa + "."), b.stan !== "ok" ? drugaLinia(b.komunikat) : null] },
        obiekty: b.stan === "ok" ? (b.co_najmniej ? "co najmniej " : "") + cloudCount(b.liczba) : "—", rozmiar: b.stan === "ok" ? (b.co_najmniej ? "co najmniej " : "") + cloudBytes(b.rozmiar_b) : "—",
        zmiana: b.ostatnia_zmiana ? dataGodzina(b.ostatnia_zmiana) : "—", utworzono: b.utworzono ? b.utworzono.slice(0, 10) : "—" } })),
      pusty: query ? "Żaden zasobnik nie pasuje do wyszukiwania." : "Magazyn S3 nie zwrócił zasobników.",
    }))];
}

function cloudObjectsResource(key) {
  if (!cloudState.objects.has(key)) cloudState.objects.set(key, cloudResource());
  return cloudState.objects.get(key);
}

function cloudPageToken(bucket, prefix) {
  const stack = cloudState.pages.get(bucket + "|" + prefix);
  return stack && stack.length ? stack[stack.length - 1] : null;
}

function cloudMovePage(bucket, prefix, token) {
  const id = bucket + "|" + prefix;
  const stack = cloudState.pages.get(id) || [];
  if (token) stack.push(token); else stack.pop();
  cloudState.pages.set(id, stack);
  cloudState.selected.clear();
  odswiezWidok();
}

async function cloudDownload(bucket, key) {
  const result = await cloudClient.downloadToken(bucket, key);
  if (!result.ok) {
    cloudHandleError(result.error);
    powiadom(result.error.text, "blad");
    return;
  }
  const link = document.createElement("a");
  link.href = cloudDownloadUrl(app.adres, result.data.token);
  link.rel = "noopener";
  link.setAttribute("download", result.data.nazwa);
  document.body.appendChild(link);
  link.click();
  link.remove();
  powiadom("Pobieranie obiektu rozpoczęte: " + result.data.nazwa + ".", "ok");
}

function cloudAfterChange() {
  cloudState.selected.clear();
  cloudState.objects.clear();
  cloudState.pages.clear();
  cloudState.huggingface.fetchedAt = 0;
  cloudLoad("huggingface", true);
}

function cloudServer() {
  return app.stan && app.stan.zrodlo ? app.stan.zrodlo : "danaco-server";
}

function cloudDeleteContext(bucket, keys) {
  const many = keys.length > 1;
  return Object.assign({
    serwer: cloudServer(), kicker: "Chmura", tytul: many ? "Usunąć " + keys.length + " obiektów z chmury?" : "Usunąć obiekt z chmury?", przycisk: many ? "Usuń " + keys.length + " obiektów" : "Usuń obiekt",
    tytulSukcesu: "Obiekty usunięte", tytulBledu: "Nie usunięto obiektów", poSukcesie: cloudAfterChange,
    fakty: [["Zasobnik", bucket], [many ? "Liczba obiektów" : "Klucz", many ? String(keys.length) : keys[0], many ? null : "mono"]],
    coSieStanie: ["Obiekty zostaną skasowane w magazynie Hugging Face i sprawdzimy, że ich tam nie ma.", CLOUD_NO_TRASH], ostrzezenia: [],
    ryzyko: { poziom: "wysokie", powod: "usunięcie z chmury jest nieodwracalne i omija każdy kosz." }, cofniecie: "Nie. W chmurze nie ma kosza ani wersji; obiekt można tylko wysłać od nowa.",
  }, CLOUD_ACTIONS.remove(bucket, keys));
}

function cloudDeleteSelected(bucket) {
  const keys = Array.from(cloudState.selected).slice(0, CLOUD_MAX_DELETE_BATCH);
  if (!keys.length) return;
  otworzOknoAkcji(cloudDeleteContext(bucket, keys));
}

function cloudUploadContext(bucket, form) {
  return Object.assign({
    serwer: cloudServer(), kicker: "Chmura", tytul: "Wysłać plik do chmury?", przycisk: "Wyślij plik", tytulSukcesu: "Plik wysłany", tytulBledu: "Nie wysłano pliku", poSukcesie: cloudAfterChange,
    fakty: [["Zasobnik", bucket], ["Klucz obiektu", form.key, "mono"], ["Plik na serwerze " + cloudServer(), form.path.trim(), "mono"], ["Nadpisanie", form.overwrite ? "tak" : "nie"]],
    coSieStanie: ["Plik zostanie skopiowany z serwera do zewnętrznego magazynu Hugging Face; po wysłaniu sprawdzimy jego rozmiar w chmurze."], ostrzezenia: [],
    ryzyko: { poziom: "srednie", powod: "plik opuszcza serwer i trafia do usługi zewnętrznej." }, cofniecie: "Wysłany obiekt można usunąć z chmury (czynność z hasłem). Nadpisanego obiektu nie da się odzyskać.",
  }, CLOUD_ACTIONS.upload(form.path.trim(), bucket, form.key, form.overwrite));
}

function cloudUploadForm(bucket, prefix) {
  const form = cloudState.upload;
  const errors = form.attempted ? cloudUploadErrors({ path: form.path, key: form.key, bucket }) : {};
  const message = (id, text) => (text ? h("span", { klasa: "field-blad cloud-pole-blad", id, klucz: id, rola: "alert" }, ikona("krytyczne"), text) : null);
  return blok({ klucz: "cloud-wysylanie", tytul: "Wyślij plik do zasobnika", podtytul: "Plik z serwera " + cloudServer() + " trafia do zasobnika " + bucket + ". Wymaga potwierdzenia w oknie." },
    h("form", { klasa: "cloud-formularz", klucz: "cloud|formularz", novalidate: true, "aria-label": "Wysyłanie pliku do chmury",
      onsubmit: (e) => {
        e.preventDefault();
        form.attempted = true;
        const found = cloudUploadErrors({ path: form.path, key: form.key, bucket });
        if (Object.keys(found).length) { odswiezWidok(); return; }
        otworzOknoAkcji(cloudUploadContext(bucket, form));
      } },
    h("div", { klasa: "field", klucz: "cloud|pole|sciezka" }, h("label", { for: "cloud-sciezka" }, "Plik na serwerze"),
      h("input", { type: "text", id: "cloud-sciezka", wartosc: form.path, autocomplete: "off", spellcheck: "false", "aria-invalid": errors.path ? "true" : null, "aria-describedby": "cloud-sciezka-podpowiedz" + (errors.path ? " cloud-sciezka-blad" : ""),
        oninput: (e) => { form.path = e.target.value; if (!form.keyTouched) { form.key = cloudSuggestKey(prefix, e.target.value); const k = document.getElementById("cloud-klucz"); if (k) k.value = form.key; } } }),
      h("span", { klasa: "field-podpowiedz", id: "cloud-sciezka-podpowiedz" }, "Ścieżka bezwzględna; wolno wysyłać tylko pliki z katalogów dozwolonych w ustawieniach usługi."), message("cloud-sciezka-blad", errors.path)),
    h("div", { klasa: "field", klucz: "cloud|pole|klucz" }, h("label", { for: "cloud-klucz" }, "Klucz obiektu w zasobniku"),
      h("input", { type: "text", id: "cloud-klucz", wartosc: form.key, autocomplete: "off", spellcheck: "false", "aria-invalid": errors.key ? "true" : null, "aria-describedby": errors.key ? "cloud-klucz-blad" : null,
        oninput: (e) => { form.key = e.target.value; form.keyTouched = true; } }), message("cloud-klucz-blad", errors.key)),
    h("label", { klasa: "cloud-zaznacz", klucz: "cloud|pole|nadpisz" }, h("input", { type: "checkbox", checked: form.overwrite ? true : null, onchange: (e) => { form.overwrite = e.target.checked; } }),
      " Nadpisz, jeśli obiekt już istnieje (bez możliwości odzyskania)"),
    h("div", { klasa: "cloud-rzad", klucz: "cloud|formularz|przyciski" }, h("button", { type: "submit", klasa: "button window-przycisk", opis: "Otwiera okno potwierdzenia wysłania." }, "Wyślij…"),
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: () => { cloudState.uploadOpen = false; odswiezWidok(); } }, "Anuluj"))));
}

function cloudObjectsTable(t, bucket, prefix, data) {
  const query = cloudQuery(t);
  const folders = cloudFilterRows(data.katalogi || [], query, (f) => f.nazwa);
  const files = cloudFilterRows(data.pliki || [], query, (f) => f.klucz);
  const selectable = files.map((f) => f.klucz);
  const rows = folders.map((f) => ({ klucz: "d|" + f.nazwa, komorki: {
    wybor: "", nazwa: { tresc: [ikona("katalog"), " ", linkWiersza(cloudObjectName(f.nazwa) + "/", cloudProviderAddress("huggingface", { karta: "obiekty", panel: cloudPanelFor(bucket, f.nazwa) }), "Otwiera katalog " + f.nazwa + ".")] },
    rozmiar: "—", zmiana: "—", akcja: "" } })).concat(files.map((f) => ({ klucz: "f|" + f.klucz, komorki: {
    wybor: h("input", { type: "checkbox", klasa: "cloud-pole-wyboru", "data-cloud": "select", "aria-label": "Zaznacz obiekt " + f.klucz, checked: cloudState.selected.has(f.klucz) ? true : null, disabled: !cloudState.selected.has(f.klucz) && cloudState.selected.size >= CLOUD_MAX_DELETE_BATCH ? true : null,
      onchange: (e) => { if (e.target.checked) cloudState.selected.add(f.klucz); else cloudState.selected.delete(f.klucz); odswiezWidok(); } }),
    nazwa: { tresc: [cloudObjectName(f.klucz), drugaLinia(f.klucz, true)] }, rozmiar: cloudBytes(f.rozmiar_b), zmiana: f.zmieniono ? dataGodzina(f.zmieniono) : "—",
    akcja: h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", opis: "Pobiera obiekt do tego komputera (link jednorazowy).", "aria-label": "Pobierz obiekt " + f.klucz, onclick: () => cloudDownload(bucket, f.klucz) }, "Pobierz") } })));
  return { selectable, table: tabela({
    id: "cloud-tabela-obiektow", rejestr: "cloudObiekty", etykieta: "Obiekty zasobnika " + bucket, zaznaczanie: false,
    kolumny: [{ id: "wybor", naglowek: "Wybór", akcja: true }, { id: "nazwa", naglowek: "Nazwa", glowna: true }, { id: "rozmiar", naglowek: "Rozmiar", liczba: true }, { id: "zmiana", naglowek: "Zmieniono", priorytet: 2 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze: rows, pusty: query ? "Żaden obiekt na tej stronie nie pasuje do wyszukiwania." : "Ten katalog jest pusty.",
  }) };
}

function cloudHuggingObjects(env, t) {
  const buckets = (env.dane.zasobniki || []).map((b) => b.nazwa);
  if (!buckets.length) return [pustyKomunikat("Magazyn S3 nie zwrócił zasobników, więc nie ma czego przeglądać.", "info")];
  const panel = cloudParsePanel(t.parametry && t.parametry.panel) || { bucket: buckets[0], prefix: "" };
  const { bucket, prefix } = buckets.includes(panel.bucket) ? panel : { bucket: buckets[0], prefix: "" };
  const token = cloudPageToken(bucket, prefix);
  const resource = cloudObjectsResource(bucket + "|" + prefix + "|" + (token || ""));
  cloudFetch(resource, (force) => cloudClient.objects(bucket, prefix, token, force), false);
  const crumbs = cloudObjectCrumbs(bucket, prefix);
  const select = h("div", { klasa: "field cloud-wybor-zasobnika", klucz: "cloud|wybor-zasobnika" }, h("label", { for: "cloud-zasobnik" }, "Zasobnik"),
    h("select", { id: "cloud-zasobnik", onchange: (e) => { cloudState.selected.clear(); nawiguj(cloudProviderAddress("huggingface", { karta: "obiekty", panel: e.target.value + "/" })); } },
      buckets.map((b) => h("option", { value: b, selected: b === bucket ? true : null, klucz: "cloud|zasobnik|" + b }, b))));
  const header = h("nav", { klasa: "cloud-okruszki", "data-cloud": "crumbs", "aria-label": "Ścieżka w zasobniku", klucz: "cloud|okruszki" }, h("ol", null, crumbs.map((c, i) => h("li", { klucz: "cloud|okruszek|" + i },
    i === crumbs.length - 1 ? h("span", { "aria-current": "page" }, c.label) : h("a", { href: cloudProviderAddress("huggingface", { karta: "obiekty", panel: cloudPanelFor(bucket, c.prefix) }) }, c.label)))));
  const waiting = cloudWaiting(resource, "obiekty zasobnika " + bucket, "obiekty");
  let list;
  if (waiting) list = waiting;
  else {
    const data = resource.env.dane;
    const built = cloudObjectsTable(t, bucket, prefix, data);
    const stack = cloudState.pages.get(bucket + "|" + prefix) || [];
    list = [cloudStaleNote(resource, "obiekty"), h("div", { klasa: "cloud-pasek", klucz: "cloud|obiekty|pasek" }, cloudSearch(t, "Szukaj na tej stronie", "obiekty"),
      cloudState.selected.size ? h("span", { klasa: "k-maly", klucz: "cloud|zaznaczone" }, "Zaznaczono: " + cloudState.selected.size + " z " + CLOUD_MAX_DELETE_BATCH + " możliwych naraz.") : null), built.table,
    stack.length || data.dalej ? h("div", { klasa: "cloud-rzad", klucz: "cloud|strony" },
      stack.length ? h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", onclick: () => cloudMovePage(bucket, prefix, null) }, "Poprzednia strona") : null,
      data.dalej ? h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", onclick: () => cloudMovePage(bucket, prefix, data.dalej) }, "Następna strona") : null,
      h("span", { klasa: "k-maly" }, "Strona " + (stack.length + 1))) : null];
  }
  return [
    komunikat("uwaga", CLOUD_NO_TRASH),
    cloudState.uploadOpen ? cloudUploadForm(bucket, prefix) : null,
    blok({ klucz: "cloud-hf-obiekty", tytul: "Obiekty", podtytul: "Lista zasobnika wraz z pobieraniem. Usuwanie i wysyłanie tylko z potwierdzeniem.", akcja: select }, header, list),
  ];
}

function cloudHuggingView(t, tab) {
  const waiting = cloudWaiting(cloudState.huggingface, "dane Hugging Face", "huggingface");
  if (waiting) return { tresc: [waiting] };
  const env = cloudState.huggingface.env;
  const body = { zasobniki: cloudHuggingBuckets, obiekty: cloudHuggingObjects }[tab](env, t);
  return {
    statystyki: [{ etykieta: "Zasobniki", wartosc: (env.dane.zasobniki || []).length }, { etykieta: "Obiekty", wartosc: cloudCount(env.dane.obiektow) || "—" }, { etykieta: "Rozmiar", wartosc: cloudBytes(env.dane.suma_b) || "—", slowna: true }],
    tresc: [cloudStaleNote(cloudState.huggingface, "huggingface"), env.alarmy.length ? h("ul", { klasa: "cloud-lista", klucz: "cloud|hf|alarmy" }, env.alarmy.map(cloudAlertRowPlain)) : null, body],
  };
}

/* ---------- Magazyny sieciowe i rclone ---------- */
function cloudMountsTab(env, t) {
  const data = env.dane;
  const query = cloudQuery(t);
  const items = cloudFilterRows(data.magazyny || [], query, (m) => [m.punkt, m.serwer, m.typ, m.zrodlo].join(" "));
  return [blok({ klucz: "cloud-udzialy", tytul: "Zamontowane udziały", podtytul: "Udziały sieciowe (NFS, CIFS, rclone) i katalogi pod /mnt na obu serwerach. Progi: " + data.progi.ostrzezenie + " % i " + data.progi.krytyczny + " %.",
    akcja: cloudSearch(t, "Szukaj udziału", "udzialy") },
  (data.magazyny || []).length ? tabela({
    id: "cloud-tabela-udzialow", rejestr: "cloudUdzialy", etykieta: "Zamontowane udziały",
    kolumny: [{ id: "punkt", naglowek: "Udział", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "zajetosc", naglowek: "Zajętość" }, { id: "wolne", naglowek: "Wolne", liczba: true, priorytet: 2 }, { id: "typ", naglowek: "Typ", priorytet: 3 }, { id: "zrodlo", naglowek: "Źródło danych", priorytet: 3 }],
    wiersze: items.map((m) => ({ klucz: m.serwer + "|" + m.punkt, komorki: {
      punkt: { tresc: [h("span", { klasa: "mono cloud-wartosc" }, m.punkt), m.alarm ? drugaLinia(m.alarm.tekst, false, m.alarm.tekst) : null, m.blad ? drugaLinia(m.blad) : null] }, serwer: m.serwer,
      zajetosc: { tresc: cloudMeterRow(m.uzycie_proc, m.alarm ? m.alarm.tekst : "Zajęte " + (cloudBytes(m.uzyte_b) || "—") + " z " + (cloudBytes(m.razem_b) || "—") + ".", "cloud|u|" + m.serwer + "|" + m.punkt, data.progi) },
      wolne: cloudBytes(m.wolne_b) || "—", typ: m.typ || "—", zrodlo: { montowanie: "tablica montowań", stan: "stan serwera", alarm: "alarm serwera" }[m.zrodlo_danych] || m.zrodlo_danych } })),
    pusty: "Żaden udział nie pasuje do wyszukiwania.",
  }) : [pustyKomunikat("Na serwerach " + (data.serwery || []).join(", ") + " nie znaleziono zamontowanych magazynów sieciowych.", "info"),
    h("p", { klasa: "k-maly" }, "Szukam systemów plików NFS, CIFS, 9p i rclone oraz punktów montowania pod /mnt (ustawienie cloud.mount_roots). Udział pojawi się tu po zamontowaniu.")])];
}

function cloudRcloneTab(env) {
  const rclone = env.dane.rclone;
  const transfers = rclone.transfery;
  return [
    blok({ klucz: "cloud-rclone-zdalne", tytul: "Zdalne rclone", podtytul: "Z pliku konfiguracji rclone: tylko nazwy, typy i adresy; klucze i tokeny zostają w pliku." },
      rclone.bledy.length ? komunikat("uwaga", rclone.bledy.join(" ")) : null,
      tabela({
        id: "cloud-tabela-rclone", rejestr: "cloudRclone", etykieta: "Zdalne rclone", zaznaczanie: false,
        kolumny: [{ id: "nazwa", naglowek: "Zdalny", glowna: true }, { id: "typ", naglowek: "Typ" }, { id: "adres", naglowek: "Adres", priorytet: 2 }, { id: "region", naglowek: "Region", priorytet: 3 }],
        wiersze: rclone.zdalne.map((r) => ({ klucz: r.plik + "|" + r.nazwa, komorki: { nazwa: r.nazwa, typ: [r.type, r.provider].filter(Boolean).join(" · ") || "—", adres: r.endpoint || r.host || r.url || "—", region: r.region || "—" } })),
        pusty: rclone.znaleziono_plik ? "Plik konfiguracji rclone nie ma zdalnych." : "Nie znaleziono pliku konfiguracji rclone (ustawienie cloud.rclone_config_files).",
      })),
    blok({ klucz: "cloud-rclone-transfery", tytul: "Szybkość ostatnich transferów", podtytul: transfers.zrodlo === "dziennik" ? "Z dziennika rclone." : (transfers.zrodlo === "rc" ? "Ze zdalnego sterowania rclone (core/stats)." : "Brak źródła danych o transferach.") },
      transfers.komunikat ? komunikat("info", transfers.komunikat) : null,
      transfers.ostatnie.length ? [h("p", { klasa: "k-maly", klucz: "cloud|transfery|podsumowanie" }, "Średnio " + cloudSpeed(transfers.srednia_bps) + ", najwyżej " + cloudSpeed(transfers.maks_bps) + "."),
        tabela({
          id: "cloud-tabela-transferow", rejestr: "cloudTransfery", etykieta: "Ostatnie transfery rclone", zaznaczanie: false,
          kolumny: [{ id: "czas", naglowek: "Czas", glowna: true }, { id: "szybkosc", naglowek: "Szybkość", liczba: true }, { id: "bajty", naglowek: "Przesłano", liczba: true }, { id: "bledy", naglowek: "Błędy", liczba: true, priorytet: 2 }],
          wiersze: transfers.ostatnie.slice().reverse().map((r, i) => ({ klucz: i + "|" + r.czas, komorki: { czas: r.czas ? dataGodzina(r.czas) : "—", szybkosc: cloudSpeed(r.szybkosc_bps), bajty: cloudBytes(r.bajty), bledy: String(r.bledy) } })),
        })] : null),
  ];
}

function cloudBackupsTab(env) {
  const backups = env.dane.kopie || [];
  return [blok({ klucz: "cloud-kopie", tytul: "Kopie zapasowe w OVH", podtytul: "Przebiegi Veeam Cloud Connect według stanu serwerów." },
    tabela({
      id: "cloud-tabela-kopii", rejestr: "cloudKopie", etykieta: "Kopie zapasowe", zaznaczanie: false,
      kolumny: [{ id: "serwer", naglowek: "Serwer", glowna: true }, { id: "udana", naglowek: "Ostatnia udana" }, { id: "stan", naglowek: "Ostatni przebieg" }, { id: "czas", naglowek: "Czas trwania", priorytet: 2 }, { id: "przebiegi", naglowek: "Przebiegi 7 dni", liczba: true, priorytet: 2 }, { id: "nieudane", naglowek: "Nieudane", liczba: true, priorytet: 2 }],
      wiersze: backups.map((b) => ({ klucz: b.serwer, komorki: { serwer: [b.serwer, drugaLinia((b.zadania || []).join(", "), true)], udana: b.ostatnia_udana ? dataGodzina(b.ostatnia_udana) : "—",
        stan: plakietka(b.ostatni_stan === "failed" ? "krytyczne" : (b.ostatni_stan === "success" ? "ok" : "neutralna"), b.ostatni_stan === "failed" ? "Błąd" : (b.ostatni_stan === "success" ? "Udany" : (b.ostatni_stan || "brak")), null),
        czas: Number.isFinite(b.ostatni_czas_s) ? Math.round(b.ostatni_czas_s / 60) + " min" : "—", przebiegi: String(b.przebiegi_7d), nieudane: plakietka(b.nieudane_7d ? "uwaga" : "ok", String(b.nieudane_7d), null) } })),
      pusty: "Żaden serwer nie zgłasza kopii zapasowych.",
    }))];
}

function cloudStorageView(t, tab) {
  const waiting = cloudWaiting(cloudState.magazyny, "magazyny sieciowe", "magazyny");
  if (waiting) return { tresc: [waiting] };
  const env = cloudState.magazyny.env;
  const body = { udzialy: cloudMountsTab, rclone: cloudRcloneTab, kopie: cloudBackupsTab }[tab](env, t);
  const mounts = env.dane.magazyny || [];
  const used = mounts.map((m) => m.uzycie_proc).filter(Number.isFinite);
  return {
    statystyki: [{ etykieta: "Udziały", wartosc: mounts.length }, { etykieta: "Najpełniejszy", wartosc: used.length ? cloudPercent(Math.max(...used)) : "—", slowna: true,
      plakietka: used.length ? plakietka(cloudUsageTone(Math.max(...used), env.dane.progi.ostrzezenie, env.dane.progi.krytyczny), "Zajętość", null) : null }, { etykieta: "Zdalne rclone", wartosc: env.dane.rclone.zdalne.length },
    { etykieta: "Alarmy", wartosc: env.alarmy.length, plakietka: env.alarmy.length ? plakietka("uwaga", "Do przejrzenia", null) : plakietka("ok", "Brak", null) }],
    tresc: [cloudStaleNote(cloudState.magazyny, "magazyny"), env.alarmy.length ? h("ul", { klasa: "cloud-lista", klucz: "cloud|mag|alarmy" }, env.alarmy.map(cloudAlertRowPlain)) : null, body],
  };
}

/* ---------- Strona dostawcy ---------- */
function cloudProviderTabs(provider, tab) {
  const base = routeAddress("cloud-provider", { provider });
  const tabs = CLOUD_PROVIDER_TABS[provider];
  return { label: "Karty strony " + cloudProvider(provider).label, active: tab, items: tabs.map((x) => ({ id: x.id, label: x.label, address: zParametrami(base, { karta: x.id === tabs[0].id ? null : x.id }) })) };
}

export function cloudProviderView(t) {
  const provider = cloudProvider(t && t.dostawca) || CLOUD_PROVIDERS[0];
  const tabs = CLOUD_PROVIDER_TABS[provider.id];
  const tab = cloudTab(tabs, t && t.parametry ? t.parametry.karta : null);
  const resource = cloudState[provider.id];
  const reload = () => cloudLoad(provider.id, true);
  const more = [{ id: "odswiez-dostawce", label: "Odśwież u dostawcy", hint: "Pyta API w granicach limitu", onclick: reload }];
  const actions = { more };
  if (provider.id === "huggingface" && tab === "obiekty") {
    actions.main = { id: "wyslij-plik", label: "Wyślij plik…", opis: "Pokazuje formularz wysyłania pliku z serwera do zasobnika.", onclick: () => { cloudState.uploadOpen = true; odswiezWidok(); } };
    const bucket = (cloudParsePanel(t.parametry && t.parametry.panel) || {}).bucket || (resource.env && resource.env.dane.zasobniki[0] && resource.env.dane.zasobniki[0].nazwa);
    const count = cloudState.selected.size;
    more.push({ id: "usun-obiekty", label: cloudDeleteLabel(count || 0), danger: true, disabled: !count, reason: "Najpierw zaznacz obiekty na liście (najwyżej " + CLOUD_MAX_DELETE_BATCH + " naraz).", hint: "Bez kosza, z hasłem",
      onclick: () => cloudDeleteSelected(bucket) });
  }
  if (provider.id === "cloudflare" && tab === "strefy") {
    const panel = t.parametry && t.parametry.panel;
    const zone = panel && resource.env ? (resource.env.dane.strefy || []).find((z) => z.nazwa === panel) : null;
    if (zone) {
      const capability = cloudDnsCapability();
      actions.main = { id: "dodaj-rekord", label: "Dodaj rekord…", opis: capability.canEdit ? "Otwiera formularz nowego rekordu DNS; zmianę zatwierdza dopiero hasło w oknie." : capability.reason, disabled: !capability.canEdit, reason: capability.reason, onclick: () => cloudDnsOpenForm(zone, null) };
      const detail = cloudState.zones.get(zone.id);
      const records = detail && detail.env && detail.env.dane.dns.dane ? detail.env.dane.dns.dane.rekordy || [] : [];
      const picked = records.find((r) => r.id === cloudState.dns.selected) || null;
      more.push({ id: "usun-rekord", label: "Usuń rekord…", danger: true, disabled: !capability.canEdit || !picked, reason: !capability.canEdit ? capability.reason : "Najpierw zaznacz rekord na liście.",
        hint: "Z hasłem; można cofnąć z historii", onclick: () => cloudDnsConfirm(zone, CLOUD_ACTIONS.dnsDelete(zone.id, picked.id, true), "Usunąć rekord DNS?", "Usuń rekord") });
    }
  }
  const base = {
    tytul: provider.label + (tab === tabs[0].id ? "" : " · " + tabs.find((x) => x.id === tab).label), kicker: topicLabelOfState(t), h1: provider.label, lead: provider.lead,
    tabs: cloudProviderTabs(provider.id, tab), refresh: reload, freshness: cloudFreshnessFor([resource]), actions,
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Chmura wymaga połączenia z usługą diagnostyki.")] });
  cloudLoad(provider.id, false);
  const content = { ovh: cloudOvhView, cloudflare: cloudCloudflareView, huggingface: cloudHuggingView, magazyny: cloudStorageView }[provider.id](t, tab);
  return Object.assign(base, { statystyki: content.statystyki || null, tresc: [h("div", { klasa: "cloud-tresc", klucz: "cloud|tresc|" + provider.id + "|" + tab }, content.tresc)] });
}
