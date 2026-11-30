// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, ilosc, tablica, tekstLub, zKropka } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { sciezkaPoprawna } from "../../common/routes.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { kontekstZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { komunikat } from "../message/message.js";
import { przyciskAkcji } from "../button/button.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { section } from "../section/section.js";
import { resourceView } from "../resource-state/resource-state.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { celeStron } from "../pages/pages.js";
import { WITRYNY_ODCZYT_CADDY, daneWitryn, witrynyLinkiWitryny } from "./sites.js";
import { metricsFacts } from "../visits/visits-resources.js";

/* ---------- Witryny Caddy (#/serwer/<serwer>/witryny): widok obszaru w pakiecie na żądanie „platforms” ----------
   Metryki jako `fact-list`, filtry (szukanie i stan certyfikatu) w adresie, `data-table` z wierszem rozwijanym (pliki, katalog, certyfikaty każdego adresu i przejścia), poniżej
   „Ustawienia Caddy”: sprawdzenie ustawień (odczyt) i przeładowanie przez okno potwierdzenia. Odczyt witryn to zasób z odświeżaniem sprzed widoku (`common/management.js`). */
const CADDY_TARGETS = { proxy: "Przekazuje ruch do usługi", pliki: "Serwuje pliki", odpowiedz: "Odpowiada stałą treścią", przekierowanie: "Przekierowuje", inne: "Inna konfiguracja" };

const CADDY_CERTIFICATE_LEVELS = { ok: "ok", uwaga: "uwaga", krytyczne: "krytyczne", blad: "neutralna" };

const CADDY_CATEGORIES = [["wygasajace", "Wygasają wkrótce"], ["bez-odczytu", "Bez odczytu"], ["bez-certyfikatu", "Bez certyfikatu"], ["w-normie", "W normie"]];

/* Odczyt w kształcie `Resource`: stan z wpisu zarządzania (dane, błąd, trwanie); „Spróbuj ponownie” pobiera odczyt od nowa. */
function caddyResource(ctx) {
  const key = ctx.nazwa + "|witryny";
  const entry = wpisZarzadzania(key);
  let state = "loading";
  if (entry.dane) state = entry.blad ? "error" : (entry.trwa ? "refreshing" : "ready");
  else if (entry.blad) state = "error";
  return {
    state, data: entry.dane, error: entry.blad ? { message: String(entry.blad).replace(/\.+$/, ""), code: null } : null, fetchedAt: entry.pobrano || null, source: "manual",
    reload: () => pobierzOdczytZarzadzania(ctx.nazwa, "witryny", {}, key),
  };
}

function caddyMonitoring() {
  const map = new Map();
  for (const e of celeStron()) {
    const c = e.cel;
    if (c.typ !== "https" || typeof c.host !== "string") continue;
    const host = c.host.toLowerCase();
    // Ten sam host może mieć kilka celów (np. podstronę); przejście prowadzi do celu strony głównej.
    if (!map.has(host) || ((c.sciezka || "/") === "/" && (map.get(host).cel.sciezka || "/") !== "/")) map.set(host, e);
  }
  return map;
}

function caddyDaysText(c, threshold) {
  if (!Number.isFinite(c.dni)) return "brak odczytu";
  if (c.dni < 0) return "wygasł " + ilosc(-c.dni, "dzień", "dni", "dni") + " temu";
  if (c.dni === 0) return "wygasa dziś";
  return (c.dni < threshold ? "wygasa za " : "ważny jeszcze ") + ilosc(c.dni, "dzień", "dni", "dni");
}

function caddyCategory(site, threshold) {
  const certificates = tablica(site.certyfikaty);
  if (certificates.some((c) => Number.isFinite(c.dni) && c.dni < threshold)) return "wygasajace";
  if (certificates.some((c) => c.stan === "blad")) return "bez-odczytu";
  return certificates.length ? "w-normie" : "bez-certyfikatu";
}

function caddyRows(ctx, data) {
  const monitoring = caddyMonitoring();
  const used = new Set();
  return data.witryny.map((site) => {
    const base = (site.adresy.join("_") || "witryna").replace(/[^A-Za-z0-9_.:@+-]/g, "-").slice(0, 150);
    let id = base;
    for (let i = 2; used.has(id); i += 1) id = base + "-" + i;
    used.add(id);
    const days = tablica(site.certyfikaty).map((c) => (Number.isFinite(c.dni) ? c.dni : Infinity));
    const min = days.length ? Math.min(...days) : Infinity;
    const states = tablica(site.certyfikaty).map((c) => c.stan);
    return { id, site, address: site.adresy.join(", "), minDays: Number.isFinite(min) ? min : null, category: caddyCategory(site, data.prog), links: witrynyLinkiWitryny(site, monitoring), level: states.includes("krytyczne") ? "krytyczne" : (states.includes("uwaga") ? "uwaga" : null) };
  });
}

function caddyCertificateBadges(site, threshold) {
  const list = tablica(site.certyfikaty);
  if (!list.length) return h("span", { klasa: "platforms-sub", opis: "Ta witryna nie ma certyfikatu do sprawdzenia: działa po HTTP, ma adres IP, wildcard albo nietypowy port." }, "Bez sprawdzenia");
  return h("span", { klasa: "platforms-state" }, list.map((c) => h("span", { klasa: "platforms-state", klucz: "witryny|cert|" + c.host },
    plakietka(CADDY_CERTIFICATE_LEVELS[c.stan] || "neutralna", caddyDaysText(c, threshold), c.wazny_do ? "Ważny do " + dataGodzina(c.wazny_do) + (c.wystawca ? ", wystawca: " + c.wystawca : "") + "." : c.komunikat),
    list.length > 1 ? h("span", { klasa: "platforms-sub" }, c.host) : null)));
}

function caddyDetailItems(ctx, row, threshold) {
  const site = row.site;
  const items = [
    { id: "addresses", label: "Adresy", value: row.address, mono: true, copy: true },
    { id: "target", label: "Cel", value: (CADDY_TARGETS[site.rodzaj] || site.rodzaj) + (site.cel ? ": " + site.cel : "") },
    { id: "file", label: "Plik konfiguracji", value: sciezkaPoprawna(site.sciezka_pliku) ? elementSciezki(ctx.nazwa, site.sciezka_pliku, { rodzaj: "plik", zwarty: true, etykieta: "plik konfiguracji Caddy", klucz: "witryny" }) : site.plik },
    sciezkaPoprawna(site.katalog) ? { id: "directory", label: "Katalog plików", value: elementSciezki(ctx.nazwa, site.katalog, { zwarty: true, etykieta: "katalog plików witryny", klucz: "witryny-katalog" }) } : null,
  ];
  for (const c of tablica(site.certyfikaty)) {
    items.push({
      id: "cert-" + c.host, label: "Certyfikat " + c.host, value: caddyDaysText(c, threshold), state: { level: CADDY_CERTIFICATE_LEVELS[c.stan] || "neutralna", text: c.stan === "ok" ? "W normie" : (c.stan === "blad" ? "Bez odczytu" : (c.stan === "krytyczne" ? "Wygasł albo wygasa" : "Wygasa wkrótce")) },
      hint: c.wazny_do ? "Ważny do " + dataGodzina(c.wazny_do) + (c.wystawca ? ", wystawca: " + c.wystawca : "") : (c.komunikat || null),
    });
  }
  return items;
}

function caddyActions(row) {
  const open = row.links.find((l) => l.id === "strona");
  const rest = row.links.filter((l) => l.id !== "strona");
  return {
    main: open ? { label: "Otwórz stronę", icon: "strzalka", href: open.href, attrs: { target: "_blank", rel: "noopener noreferrer" } } : null,
    more: rest.map((l) => ({ id: l.id, label: l.label, href: l.href })),
  };
}

function caddyTable(ctx, rows, threshold) {
  return dataTable({
    key: "witryny-caddy", label: "Witryny Caddy i ważność certyfikatów", rows, rowLabel: (row) => row.address, defaultSort: "certificate", emptyText: "W plikach Caddy nie ma witryn.",
    columns: [
      { id: "site", label: "Witryna", priority: 1, sortable: true, main: true, value: (row) => row.address,
        render: (row) => h("span", { klasa: "platforms-name" }, h("span", { klasa: "platforms-name-main mono" }, row.address), h("span", { klasa: "platforms-sub" }, row.site.plik)) },
      { id: "target", label: "Cel", priority: 3, sortable: true, value: (row) => CADDY_TARGETS[row.site.rodzaj] || row.site.rodzaj,
        render: (row) => h("span", { klasa: "platforms-name" }, CADDY_TARGETS[row.site.rodzaj] || row.site.rodzaj, row.site.cel ? h("span", { klasa: "platforms-sub mono" }, row.site.cel) : null) },
      { id: "certificate", label: "Certyfikat", priority: 1, sortable: true, numeric: true, value: (row) => row.minDays, render: (row) => caddyCertificateBadges(row.site, threshold) },
    ],
    actions: caddyActions,
    expand: { what: "szczegółów witryny", height: 120, load: (row) => Promise.resolve(row), render: (row) => factList({ key: "witryny-" + row.id, label: "Szczegóły: " + row.address, items: caddyDetailItems(ctx, row, threshold).filter(Boolean) }) },
  });
}

function caddyList(ctx, data) {
  const rows = caddyRows(ctx, data).sort((a, b) => (a.minDays === null) - (b.minDays === null) || (a.minDays || 0) - (b.minDays || 0) || a.address.localeCompare(b.address, "pl"));
  const present = CADDY_CATEGORIES.filter(([id]) => rows.some((row) => row.category === id));
  return filterList({
    key: "witryny-caddy", items: rows, step: 25, label: "Filtry witryn", text: (row) => row.address + " " + row.site.plik + " " + (row.site.cel || ""), emptyText: "W plikach Caddy nie ma witryn.",
    dimensions: [{ id: "certyfikat", label: "Certyfikat", value: (row) => row.category, options: present.map(([value, label]) => ({ value, label })) }],
    render: (visible) => caddyTable(ctx, visible, data.prog),
  });
}

function caddyMetrics(ctx, info) {
  const { d, witryny, certyfikaty, wygasajace, najblizsze, prog } = info;
  return metricsFacts("witryny-" + ctx.nazwa, "Witryny Caddy w skrócie", [
    { etykieta: "Witryny", wartosc: String(witryny.length) },
    { etykieta: "Certyfikaty", wartosc: String(certyfikaty.length), kontekst: "odczytane z Caddy" },
    { etykieta: "Najbliższe wygaśnięcie", wartosc: najblizsze === null ? null : (najblizsze < 0 ? "Wygasł" : String(najblizsze)), jednostka: najblizsze === null || najblizsze < 0 ? null : "dni",
      kontekst: najblizsze !== null && najblizsze < 0 ? ilosc(-najblizsze, "dzień", "dni", "dni") + " temu" : null, stan: najblizsze !== null && najblizsze < prog ? { level: najblizsze < 0 ? "krytyczne" : "uwaga", text: najblizsze < 0 ? "Wygasł" : "Wkrótce" } : null },
    { etykieta: "Wygasają w ciągu " + prog + " dni", wartosc: String(wygasajace.length), stan: wygasajace.length ? { level: "uwaga", text: "Do odnowienia" } : null },
    d.pobrano ? { etykieta: "Odczytano", wartosc: dataGodzina(d.pobrano) } : null,
  ], "platforms-metrics");
}

/* ----- Ustawienia Caddy: sprawdzenie (odczyt) i przeładowanie (okno potwierdzenia) ----- */
function caddyCheckButton(ctx) {
  const entry = wpisZarzadzania(ctx.nazwa + "|" + WITRYNY_ODCZYT_CADDY);
  const reason = app.tryb !== "na-zywo" ? "Sprawdzenie wymaga połączenia z usługą diagnostyki." : (entry.trwa ? "Sprawdzenie już trwa." : null);
  return przyciskAkcji({
    klucz: "witryny|sprawdz", tekst: entry.trwa ? "Sprawdzam…" : "Sprawdź ustawienia", maly: false, wariant: "przycisk-obrys", dostepna: !reason, powodBlokady: reason,
    etykietaDostepna: "Sprawdź ustawienia Caddy na serwerze " + ctx.nazwa, opis: OPISY.zarzadzanie.przyciski.sprawdzUstawieniaCaddy,
    dziala: () => { pobierzOdczytZarzadzania(ctx.nazwa, WITRYNY_ODCZYT_CADDY, {}, ctx.nazwa + "|" + WITRYNY_ODCZYT_CADDY); odswiezWidok(); },
  });
}

function caddyReloadButton(ctx) {
  return przyciskAkcji({
    klucz: "witryny|przeladuj", tekst: "Przeładuj Caddy", maly: false, wariant: "przycisk-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Przeładuj Caddy na serwerze " + ctx.nazwa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.przeladujCaddy,
    dziala: () => otworzOknoAkcji(kontekstZarzadzania("przeladuj-caddy", ctx.nazwa, {}, "Witryny", [["Serwer", ctx.nazwa]])),
  });
}

function caddyCheckResult(ctx) {
  const entry = wpisZarzadzania(ctx.nazwa + "|" + WITRYNY_ODCZYT_CADDY);
  const d = entry.dane;
  let content = null;
  if (entry.blad) content = komunikat("uwaga", "Nie udało się sprawdzić ustawień Caddy: " + zKropka(entry.blad));
  else if (entry.trwa && !d) content = h("p", { klasa: "loading", klucz: "witryny|sprawdzenie|trwa" }, h("span", { klasa: "loading-kolko" }), "Sprawdzam pliki ustawień Caddy…");
  else if (d && d.poprawne) {
    content = h("p", { klasa: "platforms-check-ok", "data-sprawdzenie": "ok", klucz: "witryny|sprawdzenie|ok" }, plakietka("ok", "Poprawne"),
      h("span", null, "Ustawienia Caddy przeszły sprawdzenie" + (d.plik_ustawien ? " (" + d.plik_ustawien + ")" : "") + ". Sprawdzono " + tekstLub(dataGodzina(d.sprawdzono), "przed chwilą") + "."));
  } else if (d) {
    const b = d.blad && typeof d.blad === "object" ? d.blad : {};
    const place = sciezkaPoprawna(b.plik) ? elementSciezki(ctx.nazwa, b.plik, { rodzaj: "plik", etykieta: "plik z błędem w ustawieniach Caddy", klucz: "witryny-blad-caddy" }) : null;
    content = komunikat("krytyczne", "Ustawienia Caddy zawierają błąd, więc przeładowanie zostanie wstrzymane, a Caddy działa dalej na poprzednich ustawieniach.", [
      h("p", { klucz: "opis" }, b.wiersz ? h("strong", null, "Wiersz " + b.wiersz + (b.opis ? ": " : ".")) : null, b.opis ? zKropka(b.opis) : (b.wiersz ? null : "Przyczynę podaje komunikat Caddy poniżej.")),
      place,
      b.tekst_caddy ? h("pre", { klasa: "block-polecenia", klucz: "tekst", tabindex: "0", rola: "region", "aria-label": "Komunikat Caddy" }, b.tekst_caddy) : null,
      h("p", { klasa: "przyciszone", klucz: "kiedy" }, "Sprawdzono " + tekstLub(dataGodzina(d.sprawdzono), "przed chwilą") + "."),
    ]);
  }
  return h("div", { klasa: "platforms-check-result", "data-sprawdzenie-caddy": "", rola: "status", "aria-live": "polite", klucz: "witryny|sprawdzenie" }, content);
}

export function witrynyObszarView(ctx) {
  const resource = caddyResource(ctx);
  return {
    statystyki: [],
    tresc: [
      notatkaNapraw(ctx),
      resourceView(resource, {
        key: "witryny-" + ctx.nazwa, what: "witryn i certyfikatów", emptyWhat: "witryn", height: 240,
        render: () => {
          const info = daneWitryn(ctx);
          if (!info) return komunikat("info", "Odczyt Caddy nie zawiera listy witryn.");
          return [caddyMetrics(ctx, info), section({ key: "witryny-lista", title: "Witryny Caddy", subtitle: "Najbliższe wygaśnięcie certyfikatu na początku; wiersz rozwija pliki i certyfikaty każdego adresu." }, caddyList(ctx, info))];
        },
      }),
      section({ key: "witryny-ustawienia", title: "Ustawienia Caddy", subtitle: "Sprawdzenie niczego nie zmienia; przeładowanie wymaga potwierdzenia.", actions: h("div", { klasa: "platforms-buttons", "data-przyciski-caddy": "", klucz: "witryny|przyciski" }, caddyCheckButton(ctx), caddyReloadButton(ctx)) },
      caddyCheckResult(ctx)),
    ],
  };
}
