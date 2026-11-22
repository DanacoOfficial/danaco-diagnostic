// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { wynikPolecenia } from "../../common/configuration-model.js";
import { zmienKonfiguracje } from "../../common/configuration-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { app } from "../../common/stale.js";
import { zmienParametryAdresu } from "../../common/routes.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { confirmAction } from "../confirm/confirm.js";
import { factList } from "../fact-list/fact-list.js";
import { CONFIG_REPO_LABELS } from "../configuration-repository/config-repo-resource.js";
import { deployCatalogs, deployPlanKey, outputExcerpt, planBadge, planSentence } from "./config-deploy-model.js";

/* ---------- Wdrożenie i testy katalogów repozytorium konfiguracji ----------
   Katalogi w `data-table` (zaznaczanie, wiersz expandable `?row=` z wynikiem narzędzia, kolumna „Działania”). „Sprawdź plan” porównuje zatwierdzone pliki z wdrożonymi i niczego nie zmienia;
   „Wdróż…” sprawdza plan od nowa i pokazuje go w oknie potwierdzenia przed wdrożeniem; testy też idą przez okno. Stan i wyniki pamięta moduł, więc odświeżenie rendering ich nie gubi. */
const deployStates = new Map();

function deployState(server, name) {
  const key = server + "|" + name;
  if (!deployStates.has(key)) deployStates.set(key, { busy: null, plan: null, result: null, error: null, picked: new Set(), pickerOpen: false });
  return deployStates.get(key);
}

export function wynikWdrozenia(w, klucz) {
  const o = wynikPolecenia(w);
  return h("div", { klasa: "configuration-deployment-wynik", "data-config-deploy": "result", klucz },
    h("div", { klasa: "configuration-deployment-wiersz" }, plakietka(o.poziom, o.tekst, null),
      h("span", { klasa: "k-maly" }, (w.tryb === "wdroz" ? "Wdrożenie" : "Plan wdrożenia") + (Number.isFinite(w.czas_s) ? " · " + liczba(w.czas_s, 1) + " s" : ""))),
    tablica(w.niezatwierdzone).length ? komunikat("uwaga", "Wdrożenie obejmuje niezatwierdzone zmiany plików: " + w.niezatwierdzone.join(", ") + ".", null) : null,
    w.wyjscie ? h("pre", { klasa: "configuration-deployment-wyjscie", "data-config-deploy": "output", tabindex: "0", "aria-label": "Wyjście narzędzia wdrożenia" }, w.wyjscie) : null,
    w.obcieto ? h("p", { klasa: "k-maly" }, "Wyjście obcięto do ostatnich 16 KiB.") : null);
}

/* Wynik testów w dwóch kształtach usługi: pojedynczy katalog (`uruchomienia`) albo kilka katalogów (`katalogi`). */
export function wynikTestow(t, klucz) {
  if (!t) return null;
  const katalogi = Array.isArray(t.katalogi) ? t.katalogi : [t];
  const uruchomienia = katalogi.flatMap((k) => tablica(k.uruchomienia));
  return h("div", { klasa: "configuration-deployment-wynik", "data-config-deploy": "result", klucz },
    h("div", { klasa: "configuration-deployment-wiersz" }, plakietka(t.ok ? "ok" : "krytyczne", t.ok ? "Testy zaliczone" : "Testy nie przeszły", null),
      h("span", { klasa: "k-maly" }, ilosc(uruchomienia.length, "test", "testy", "testów"))),
    uruchomienia.map((u, i) => rozwijanyBlok(klucz + "|u|" + i, [h("span", { klasa: "mono" }, u.polecenie || "test " + (i + 1)), plakietka(u.kod === 0 ? "ok" : "krytyczne", u.kod === 0 ? "OK" : "Kod " + u.kod, null)],
      h("pre", { klasa: "configuration-deployment-wyjscie", "data-config-deploy": "output", tabindex: "0", "aria-label": "Wyjście testu" }, u.wyjscie || "(bez wyjścia)"), !t.ok && u.kod !== 0)));
}

/* Rozwija wiersz katalogu w adresie (`?row=`), żeby wynik czynności było widać od razu. */
function openDeployRow(name) {
  if (app.trasa && app.trasa.parametry && app.trasa.parametry.row === name) return;
  zmienParametryAdresu({ row: name });
}

async function runPlan(server, catalog, stan) {
  const s = deployState(server, catalog.nazwa);
  if (s.busy) return null;
  Object.assign(s, { busy: "sprawdz", error: null });
  openDeployRow(catalog.nazwa);
  odswiezWidok();
  const r = await zmienKonfiguracje(server, "wdroz", { katalog: catalog.nazwa, tryb: "sprawdz" }, true);
  s.busy = null;
  if (r.ok) {
    s.plan = { key: deployPlanKey(stan), at: Date.now(), dane: r.dane };
    s.result = { kind: "sprawdz", dane: r.dane };
  } else {
    s.error = r.blad;
  }
  odswiezWidok();
  return r.ok ? s.plan : null;
}

async function deployCatalog(server, catalog, stan) {
  const s = deployState(server, catalog.nazwa);
  const plan = await runPlan(server, catalog, stan);
  if (!plan) return false;
  const dane = plan.dane;
  const facts = [["Serwer", server], ["Katalog", catalog.nazwa, "mono"], ["Plan", planSentence(plan)]];
  if (tablica(dane.niezatwierdzone).length) facts.push(["Niezatwierdzone pliki", dane.niezatwierdzone.join(", "), "mono"]);
  facts.push(["Wyjście planu", outputExcerpt(dane.wyjscie), "mono"]);
  const confirmed = await confirmAction({
    verb: CONFIG_REPO_LABELS.deploy, title: "Wdrożyć katalog " + catalog.nazwa + "?", target: catalog.nazwa, danger: true, facts,
    risk: { level: "wysokie", reason: "Wdrożenie zmienia działający system na serwerze " + server + "." },
    reversible: { value: "partly", note: "Wdrożenie odwrócisz tylko przez cofnięcie zmiany w historii i ponowne wdrożenie." },
    onConfirm: async () => {
      Object.assign(s, { busy: "wdroz", error: null });
      odswiezWidok();
      const r = await zmienKonfiguracje(server, "wdroz", { katalog: catalog.nazwa, tryb: "wdroz" }, true);
      s.busy = null;
      if (!r.ok) { s.error = r.blad; odswiezWidok(); throw new Error(r.blad); }
      s.result = { kind: "wdroz", dane: r.dane };
      s.plan = null;
      odswiezWidok();
    },
  });
  if (!confirmed) return false;
  const ok = !!s.result && s.result.dane.ok !== false;
  powiadom(ok ? "Wdrożono katalog " + catalog.nazwa + "." : "Wdrożenie katalogu " + catalog.nazwa + " zakończyło się błędem.", ok ? "ok" : "blad");
  return true;
}

async function testCatalogs(server, catalogs, picked) {
  const names = catalogs.map((c) => c.nazwa);
  const several = catalogs.length > 1;
  const facts = [["Serwer", server]];
  if (!several && picked && picked.size) facts.push(["Wybrane testy", [...picked].join(", "), "mono"]);
  const confirmed = await confirmAction({
    verb: CONFIG_REPO_LABELS.runTests, title: several ? "Uruchomić testy (" + catalogs.length + " katalogi)?" : "Uruchomić testy katalogu " + names[0] + "?", target: names.join(", "), facts,
    risk: { level: "niskie", reason: "Testy działają na serwerze " + server + " i mogą potrwać kilka minut." },
    reversible: { value: "yes", note: "Testy niczego nie zmieniają w repozytorium ani w systemie." },
    onConfirm: async () => {
      for (const catalog of catalogs) {
        const s = deployState(server, catalog.nazwa);
        Object.assign(s, { busy: "testy", error: null });
        openDeployRow(catalog.nazwa);
        odswiezWidok();
        const wanted = !several && picked && picked.size ? [...picked] : null;
        const r = await zmienKonfiguracje(server, "testy", Object.assign({ katalog: catalog.nazwa }, wanted ? { nazwy: wanted } : {}), true);
        s.busy = null;
        if (r.ok) s.result = { kind: "testy", dane: r.dane }; else s.error = r.blad;
        odswiezWidok();
        if (!r.ok) throw new Error(r.blad);
      }
    },
  });
  if (!confirmed) return false;
  const failed = catalogs.filter((c) => { const s = deployState(server, c.nazwa); return s.result && s.result.kind === "testy" && s.result.dane.ok === false; });
  powiadom(failed.length ? "Testy nie przeszły: " + failed.map((c) => c.nazwa).join(", ") + "." : "Testy zaliczone.", failed.length ? "blad" : "ok");
  return true;
}

function testPicker(catalog, s) {
  const names = tablica(catalog.testy);
  if (names.length < 2) return null;
  return h("details", { klasa: "configuration-deployment-zestaw", "data-config-deploy": "set", klucz: "wdrozenie|testy|" + catalog.nazwa, open: s.pickerOpen ? "" : null, ontoggle: (e) => { s.pickerOpen = e.target.open; } },
    h("summary", null, "Wybór testów (" + (s.picked.size ? "wybrane " + s.picked.size : "wszystkie " + names.length) + ")"),
    h("p", { klasa: "k-maly" }, s.picked.size ? "Wybrane: " + [...s.picked].join(", ") + "." : "Bez zaznaczenia uruchomię wszystkie testy katalogu."),
    h("div", { klasa: "configuration-deployment-opcje" }, names.map((n) => h("label", { klasa: "configuration-deployment-opcja", "data-config-deploy": "option", klucz: "wdrozenie|test|" + catalog.nazwa + "|" + n },
      h("input", { type: "checkbox", checked: s.picked.has(n) ? true : null, onchange: (e) => { if (e.target.checked) s.picked.add(n); else s.picked.delete(n); odswiezWidok(); } }), h("span", null, n)))));
}

function deployDetail(server, catalog, stan) {
  const s = deployState(server, catalog.nazwa);
  const key = deployPlanKey(stan);
  const stale = s.plan && s.plan.key !== key;
  const outcome = s.result ? (s.result.kind === "testy" ? wynikTestow(s.result.dane, "wdrozenie|wynik-testow|" + catalog.nazwa) : wynikWdrozenia(Object.assign({}, s.result.dane, { tryb: s.result.dane.tryb || s.result.kind }), "wdrozenie|wynik|" + catalog.nazwa)) : null;
  return h("div", { klasa: "configuration-deployment-szczegoly", klucz: "wdrozenie|szczegoly|" + catalog.nazwa },
    stale ? komunikat("uwaga", "Repozytorium zmieniło się po sprawdzeniu planu. Sprawdź plan jeszcze raz przed wdrożeniem.", null) : null,
    testPicker(catalog, s),
    s.busy ? h("p", { klasa: "loading", rola: "status", klucz: "wdrozenie|trwa|" + catalog.nazwa }, h("span", { klasa: "loading-kolko" }), "Narzędzie pracuje na serwerze. To może potrwać kilka minut.") : null,
    s.error ? h("p", { klasa: "field-blad", rola: "alert", klucz: "wdrozenie|blad|" + catalog.nazwa }, s.error) : null,
    outcome || (s.busy || s.error ? null : h("p", { klasa: "k-maly", klucz: "wdrozenie|brak-wyniku|" + catalog.nazwa }, "Nic jeszcze nie uruchomiono dla tego katalogu.")));
}

function deployRows(stan, only) {
  return deployCatalogs(stan, only).map((catalog) => ({ id: catalog.nazwa, catalog }));
}

/* options: { catalog (nazwa: zawęża do jednego katalogu, karta pliku), file ({ sciezka, miejsca }: fakty o pliku nad tabelą) }. */
export function widokWdrozen(serwer, stan, options) {
  const opts = options || {};
  const rows = deployRows(stan, opts.catalog || null);
  const key = deployPlanKey(stan);
  const single = !!opts.catalog;
  const table = dataTable({
    key: single ? "config-repo-deploy-file" : "config-repo-deploy", label: "Katalogi wdrożenia", rows, select: !single && rows.length > 1, rowLabel: (row) => row.id, emptyText: "Repozytorium nie ma katalogów z narzędziami wdrożenia i testów.",
    rowState: (row) => (deployState(serwer, row.id).busy ? "busy" : null),
    columns: [
      { id: "name", label: "Katalog", priority: 1, sortable: true, main: true, value: (row) => row.id, render: (row) => h("span", { klasa: "mono" }, row.id) },
      { id: "plan", label: "Plan", priority: 1, value: (row) => planBadge(deployState(serwer, row.id).plan, key, deployState(serwer, row.id).busy).text,
        render: (row) => { const b = planBadge(deployState(serwer, row.id).plan, key, deployState(serwer, row.id).busy); return plakietka(b.level, b.text, null); } },
      { id: "tool", label: "Narzędzie", priority: 2, value: (row) => (row.catalog.wdrozenie ? "Jest" : "Brak") },
      { id: "tests", label: "Testy", priority: 2, sortable: true, numeric: true, value: (row) => tablica(row.catalog.testy).length },
    ],
    actions: (row) => {
      const catalog = row.catalog;
      const busy = deployState(serwer, row.id).busy !== null;
      const hasTests = tablica(catalog.testy).length > 0;
      const more = [];
      if (hasTests && catalog.wdrozenie) more.push({ id: "deploy-tests", label: CONFIG_REPO_LABELS.runTests + "…", disabled: busy, reason: "Narzędzie już pracuje.", onclick: () => testCatalogs(serwer, [catalog], deployState(serwer, row.id).picked) });
      if (catalog.wdrozenie) more.push({ id: "deploy-run", label: CONFIG_REPO_LABELS.deploy + "…", danger: true, disabled: busy, reason: "Narzędzie już pracuje.", onclick: () => deployCatalog(serwer, catalog, stan) });
      if (catalog.wdrozenie) return { main: { label: CONFIG_REPO_LABELS.checkPlan, icon: "odswiez", attrs: { "data-akcja": "deploy-plan", "data-katalog": row.id, "aria-disabled": busy ? "true" : null }, onclick: () => { if (!busy) runPlan(serwer, catalog, stan); } }, more };
      if (hasTests) return { main: { label: CONFIG_REPO_LABELS.runTests + "…", icon: "strzalka", attrs: { "data-akcja": "deploy-tests", "data-katalog": row.id, "aria-disabled": busy ? "true" : null }, onclick: () => { if (!busy) testCatalogs(serwer, [catalog], deployState(serwer, row.id).picked); } } };
      return {};
    },
    bulk: (chosen) => [
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "deploy-plan-selected", onclick: async () => { for (const row of chosen) if (row.catalog.wdrozenie) await runPlan(serwer, row.catalog, stan); } }, CONFIG_REPO_LABELS.checkPlan),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "deploy-tests-selected",
        onclick: () => { const withTests = chosen.filter((row) => tablica(row.catalog.testy).length).map((row) => row.catalog); if (withTests.length) testCatalogs(serwer, withTests, null); } }, CONFIG_REPO_LABELS.runTests + "…"),
    ],
    expand: { what: "wynik narzędzia", height: 80, load: () => Promise.resolve(true), render: (row) => deployDetail(serwer, row.catalog, stan) },
  });
  const about = opts.file ? factList({ key: "plik-wdrozenie", label: "Wdrożenie pliku", items: [
    { id: "catalog", label: "Katalog", value: opts.catalog || null, mono: true },
    { id: "places", label: "Na serwerze", value: tablica(opts.file.miejsca).length ? opts.file.miejsca.map((m) => m.plik_na_serwerze + " (" + (m.tryb === "dowiazanie" ? "dowiązanie: zmiana działa od razu" : "kopia przy wdrożeniu") + ")").join("; ") : null, mono: true },
    { id: "pending", label: "Niezatwierdzone", value: opts.file.niezatwierdzony ? "Plik ma niezatwierdzone zmiany: wdrożenie je uwzględni." : "Brak" },
  ] }) : null;
  return section({ key: single ? "config-repo-deploy-file" : "config-repo-deploy", title: "Wdrożenie i testy", subtitle: "Plan porównuje zatwierdzone pliki z wdrożonymi i niczego nie zmienia. Wdrożenie i testy pytają o potwierdzenie." }, about, table);
}
