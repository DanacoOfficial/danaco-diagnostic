// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { bajty, dataGodzina, tablica, wiek, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { routeAddress } from "../../common/route-registry.js";
import { adresObszaru, adresUslugi, zParametrami } from "../../common/routes.js";
import { nawiguj } from "../../common/browser-history.js";
import { zadanieJson } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { serviceConnected } from "../../common/service-connection.js";
import { kolejnoscSerwerow, kontekstSerwera, wylaczony } from "../../common/servers.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { factList } from "../fact-list/fact-list.js";
import { entryView, safeEntryId } from "../alerts/area-entry.js";
import { bulkConfirm } from "../alerts/area-bulk.js";
import { KOMUNIKATY_BLEDOW, kontekstAkcjiUslugi, otworzOknoAkcji } from "../repair-window/repair-window.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { wylogujLokalnie } from "../login/login.js";
import { testujPolaczenia, wynikTestuPolaczen } from "../connections/connections-loading.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { CONNECTIVITY_ACTIONS, connectivityApiClient } from "./connectivity-api.js";
import {
  CONNECTIVITY_TERMINAL_TABS,
  CONNECTIVITY_TUNNEL_TABS,
  connectivityForwardText,
  connectivityKeyTone,
  connectivityLatency,
  connectivityMultiplexerRows,
  connectivityPeerState,
  connectivityRepairEntries,
  connectivityRepairVerdict,
  connectivityRestartAllowed,
  connectivityTerminalCloseable,
  connectivityTerminalCounts,
  connectivityTerminalRows,
  connectivityTerminalState,
  connectivityTerminalText,
  connectivityTunnelSummary,
  connectivityUnitState,
} from "./connectivity-model.js";

/* ---------- Łączność: strony „Tunel SSH” (`#/serwer/<serwer>/tunel`) i „Terminale” (`#/terminale`) ----------
   Pakiet na żądanie „connectivity”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „connectivity”, „tunnel” albo „terminals”.
   Oba widoki tylko czytają (`POST /api/connectivity/…`); zmiany — restart jednostki tunelu i tunelu WireGuard oraz zamknięcie terminala — idą wyłącznie przez okno
   potwierdzenia i akcje usługi (`restart-uslugi`, `uruchom-ponownie-tunel`, `close-terminal`), z weryfikacją po wykonaniu; zamknięcie kilku terminali to jedno okno `confirm`.
   Tabele to `data-table` w `section`, lista terminali ma `filter-list` i panel szczegółów (`detail-panel`, `?panel=`), stany wczytywania i błędu to `Resource`. */
const CONNECTIVITY_MAX_AGE_MS = 20000;
const TUNNEL_TAB_LABELS = { wireguard: "Tunel WireGuard", ssh: "Tunele SSH", klucze: "Klucze SSH", komputer: "Komputer", test: "Test połączeń" };
const TERMINAL_TAB_LABELS = { terminale: "Terminale", multipleksery: "tmux i screen" };

/* ---------- Dane: odczyty z usługi (po jednym zasobie na serwer) ---------- */
const connectivityClient = connectivityApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs })
    .then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

const connectivityStore = { tunnel: new Map(), terminals: new Map(), history: new Map() };
/* Restart tunelu wykonany z tej strony: serwer → { at, message }; werdykt po restarcie liczy się dopiero z odczytu zrobionego po nim. */
const tunnelRepairs = new Map();

function connectivityResource(kind, server) {
  const map = connectivityStore[kind];
  if (!map.has(server)) map.set(server, { data: null, error: null, loading: false, fetchedAt: 0 });
  return map.get(server);
}

function connectivityRefreshView() {
  const widok = app.trasa && app.trasa.widok;
  if (widok === "ssh-tunnel" || widok === "terminals") odswiezWidok();
}

async function connectivityLoad(kind, server, force) {
  const resource = connectivityResource(kind, server);
  if (resource.loading || !serviceConnected()) return;
  if (!force && resource.fetchedAt && Date.now() - resource.fetchedAt < CONNECTIVITY_MAX_AGE_MS) return;
  resource.loading = true;
  const result = await (kind === "tunnel" ? connectivityClient.tunnel(server) : connectivityClient.terminals(server));
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else {
    resource.error = result.error;
    if (result.error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  }
  connectivityRefreshView();
}

async function connectivityLoadHistory(server, force) {
  const resource = connectivityResource("history", server);
  if (resource.loading || !serviceConnected()) return;
  if (!force && resource.fetchedAt && Date.now() - resource.fetchedAt < CONNECTIVITY_MAX_AGE_MS) return;
  resource.loading = true;
  const result = await connectivityClient.history(server);
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else resource.error = result.error;
  connectivityRefreshView();
}

function connectivityReloadAll(kind, servers) {
  for (const server of servers) connectivityLoad(kind, server, true);
}

/* Zasób odczytu jako `Resource`: wczytywanie, błąd z „Spróbuj ponownie” (stare dane zostają pod komunikatem), odświeżanie. */
function connectivityView(key, resource, retry, options) {
  return entryView(key, { dane: resource.data, blad: resource.error ? resource.error.text : null, trwa: resource.loading, pobrano: resource.fetchedAt }, Object.assign({ reload: retry }, options));
}

function connectivityFacts(rows, key) {
  const items = rows.filter((r) => r[1] !== null && r[1] !== undefined && r[1] !== "").map((r) => ({ id: r[0], label: r[0], value: r[1], mono: r[2] === "mono" }));
  return factList({ key, label: key, items });
}

function connectivityTone(text, tone, hint, key) {
  return plakietka(tone, text, hint || null, key);
}

/* Czas z wiekiem: „21 paź, 12:00 (5 min temu)”. */
function connectivityAge(iso) {
  const kiedy = dataGodzina(iso);
  if (!kiedy) return null;
  const age = wiekOd(iso);
  return age ? kiedy + " (" + age + " temu)" : kiedy;
}

function connectivityHint(text, mono) {
  return text ? h("span", { klasa: ["connectivity-druga-linia", mono && "mono"], klucz: "druga|" + text }, text) : null;
}

function connectivityMono(text) {
  return h("span", { klasa: "mono connectivity-adres", klucz: "mono|" + text }, text);
}

function connectivityTransfer(peer) {
  return h("span", { klasa: "connectivity-transfer" }, "↓ " + (bajty(peer.odebrano_b) || "0 B"), " · ↑ " + (bajty(peer.wyslano_b) || "0 B"));
}

function connectivityList(items, key) {
  if (!items.length) return null;
  return h("ul", { klasa: "connectivity-lista", klucz: key }, items.map((x, i) => h("li", { klucz: key + "|" + i }, x)));
}

/* Karta strony jest w adresie po „?” (`?karta=`); szkielet nie zna jej z ścieżki, więc widok podaje karty sam. Nieznana karta daje pierwszą. */
function connectivityTab(t, ids) {
  const requested = t && t.parametry ? t.parametry.karta : null;
  return ids.includes(requested) ? requested : ids[0];
}

function connectivityTabs(label, address, labels, active) {
  const ids = Object.keys(labels);
  return { label: "Karty strony " + label, active, items: ids.map((id) => ({ id, label: labels[id], address: id === ids[0] ? address : address + "?karta=" + id })) };
}

/* ================================ Tunel SSH ================================ */
function tunnelRestartContext(server, wg) {
  const peers = tablica(wg && wg.peery);
  return {
    serwer: server, akcja: CONNECTIVITY_ACTIONS.restartTunnel, cel: {}, kicker: "Tunel SSH", tytul: "Uruchomić ponownie tunel WireGuard?", przycisk: "Uruchom ponownie",
    fakty: [["Serwer", server], ["Interfejs", wg && wg.interfejs, "mono"], ["Peery", peers.map((p) => (p.nazwa || p.adres || "?") + " (" + connectivityPeerState(p).text.toLowerCase() + ")").join(", ")], ["MTU", wg && wg.mtu ? String(wg.mtu) : null]],
    coSieStanie: [
      "Usługa przeładuje ustawienia sieci tego serwera. Gdy tunel nie wróci, usunie interfejs i utworzy go od nowa z tych samych ustawień — adresy, klucze i peery nie są zmieniane.",
      "Potem sprawdzi łączność z drugim serwerem: ping przez tunel i świeże uzgodnienie WireGuard. Wynik zobaczysz w oknie po wykonaniu.",
    ],
    ostrzezenia: ["Na kilka sekund przerwie ruch w tunelu, także odczyt stanu drugiego serwera w tej stronie."],
    ryzyko: { poziom: "srednie", powod: "ruch w tunelu na chwilę ustaje, a z nim połączenia między serwerami." },
    cofniecie: "Restartu nie trzeba cofać. Ustawienia tunelu (adresy, klucze, peery) nie są zmieniane.", tytulSukcesu: "Tunel uruchomiony ponownie",
    poSukcesie: (dane) => {
      tunnelRepairs.set(server, { at: Date.now(), message: dane && typeof dane.komunikat === "string" ? dane.komunikat : null });
      connectivityLoad("tunnel", server, true);
      connectivityLoadHistory(server, true);
    },
  };
}

/* Skutek ostatniego restartu z tej strony: powodzenie akcji nie wystarcza, liczy się odczyt tunelu zrobiony po restarcie. */
function tunnelRepairBanner(server, resource, wg) {
  const verdict = connectivityRepairVerdict(tunnelRepairs.get(server), wg, resource.loading ? 0 : resource.fetchedAt);
  if (!verdict) return null;
  return h("div", { klucz: "connectivity|werdykt" }, verdict.tone === "ok" ? pustyKomunikat(verdict.text, "ok") : komunikat("uwaga", verdict.text));
}

function tunnelHistorySection(server) {
  const resource = connectivityResource("history", server);
  return section({ key: "tunel-restarty", title: "Historia restartów tunelu",
    subtitle: "Wpisy dziennika akcji usługi (akcja „Uruchom ponownie tunel”), także z napraw połączeń i drugiego serwera. Wynik zapisuje usługa; po restarcie z tej strony strona sprawdza tunel osobnym odczytem." },
  connectivityView("connectivity|historia", resource, () => connectivityLoadHistory(server, true), {
    what: "historii restartów", emptyWhat: "restartów", height: 120,
    render: (data) => dataTable({
      key: "connectivity-restarty", label: "Historia restartów tunelu serwera " + server, rows: connectivityRepairEntries(data).map((e, i) => ({ id: "r" + i, e })), rowLabel: (x) => "restart z " + (x.e.at || "nieznanego czasu"),
      emptyText: "Na serwerze " + server + " nie zapisano jeszcze restartu tunelu.",
      columns: [
        { id: "kiedy", label: "Kiedy", priority: 1, main: true, render: (x) => (x.e.at ? connectivityAge(x.e.at) : "—") },
        { id: "wynik", label: "Wynik", priority: 1, render: (x) => connectivityTone(x.e.text, x.e.tone, x.e.raw === "ok" ? null : x.e.raw) },
        { id: "szczegoly", label: "Komunikat usługi", priority: 2, render: (x) => x.e.detail || "—" },
      ],
    }),
  }));
}

function tunnelUnitRestart(server, unit) {
  otworzOknoAkcji(Object.assign(kontekstAkcjiUslugi(CONNECTIVITY_ACTIONS.restartService, unit, server), {
    kicker: "Tunel SSH", poSukcesie: () => connectivityLoad("tunnel", server, true),
  }));
}

function tunnelPeersSection(wg, server) {
  const rows = tablica(wg.peery).map((p, i) => ({ id: safeEntryId(p.nazwa || p.adres || "peer" + i), p }));
  return section({ key: "tunel-peery", title: "Peery", subtitle: "Drugi serwer i komputer właściciela w tunelu 10.77.0.0/24. Opóźnienie to trzy pakiety ICMP." },
    dataTable({
      key: "connectivity-peery", label: "Peery tunelu na serwerze " + server, rows, rowLabel: (x) => x.p.nazwa || "nieznany peer", emptyText: "Interfejs nie ma żadnych peerów.",
      columns: [
        { id: "peer", label: "Peer", priority: 1, main: true, render: (x) => [h("strong", { klucz: "nazwa" }, x.p.nazwa || "nieznany peer"), connectivityHint(x.p.adres || "—", true)] },
        { id: "stan", label: "Stan", priority: 1, render: (x) => { const s = connectivityPeerState(x.p); return connectivityTone(s.text, s.tone, s.hint); } },
        { id: "uzgodnienie", label: "Ostatnie uzgodnienie", priority: 2, render: (x) => (x.p.uzgodnienie ? connectivityAge(x.p.uzgodnienie) : "nie było") },
        { id: "transfer", label: "Transfer", priority: 3, render: (x) => connectivityTransfer(x.p) },
        { id: "opoznienie", label: "Opóźnienie", priority: 2, render: (x) => { const l = connectivityLatency(x.p); return connectivityTone(l.text, l.tone); } },
        { id: "punkt", label: "Punkt końcowy", priority: 4, render: (x) => (x.p.punkt_koncowy ? connectivityMono(x.p.punkt_koncowy + (x.p.keepalive_s ? " · keepalive " + x.p.keepalive_s + " s" : "")) : "—") },
      ],
    }));
}

function tunnelWireguardTab(data, server, resource) {
  const wg = data.wireguard || {};
  if (wg.dostepne === false) return [komunikat("uwaga", "Nie udało się odczytać tunelu: " + String(wg.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")];
  if (wg.skonfigurowany === false) return [pustyKomunikat("Tunel WireGuard nie jest używany na serwerze " + server + ".", "info")];
  if (wg.dostepny === false) return [komunikat("uwaga", String(wg.powod || "Nie udało się odczytać stanu tunelu.")), tunnelHistorySection(server)];
  const problems = tablica(wg.problemy);
  return [
    tunnelRepairBanner(server, resource, wg),
    wg.jest === false ? komunikat("krytyczne", problems[0] || ("Interfejsu " + wg.interfejs + " nie ma w systemie.")) : null,
    wg.jest !== false && wg.poziom && wg.poziom !== "ok" ? komunikat(wg.poziom === "krytyczne" ? "krytyczne" : "uwaga", problems.join(" ") || String(wg.tekst || "Tunel wymaga uwagi.")) : null,
    wg.jest === false ? null : section({ key: "tunel-interfejs", title: "Interfejs" }, connectivityFacts([
      ["Nazwa", wg.interfejs, "mono"], ["Stan łącza", wg.stan_lacza === "UNKNOWN" ? "bez stanu nośnika (normalne dla WireGuard)" : wg.stan_lacza], ["Port nasłuchu", wg.port ? String(wg.port) : null],
      ["Podsieć", wg.podsiec, "mono"], ["Adres serwera", tablica(wg.adresy).join(", "), "mono"], ["MTU", wg.mtu ? wg.mtu + " B" : null],
      ["Progi uzgodnienia", wg.progi_uzgodnienia_s ? "ostrzeżenie po " + wiek(wg.progi_uzgodnienia_s.ostrzezenie) + ", błąd po " + wiek(wg.progi_uzgodnienia_s.blad) : null],
    ], "connectivity-interfejs")),
    wg.jest === false ? null : tunnelPeersSection(wg, server),
    tunnelHistorySection(server),
  ];
}

function tunnelForwards(list, key) {
  return connectivityList(tablica(list).map((f) => connectivityForwardText(f)), key);
}

function tunnelUnitsSection(data, server, ctx) {
  const rows = tablica(data.jednostki).map((u) => ({ id: safeEntryId(u.jednostka), u }));
  const error = data.jednostki_blad ? komunikat("uwaga", "Nie udało się odczytać jednostek: " + String(data.jednostki_blad).replace(/\.$/, "") + ".") : null;
  return section({ key: "tunel-jednostki", title: "Jednostki tunelu SSH", subtitle: "Usługi systemd o nazwie pasującej do *tunnel* albo *autossh*. Restart idzie istniejącą akcją usług: okno potwierdzenia, a po wykonaniu sprawdzenie stanu." },
    error, dataTable({
      key: "connectivity-jednostki", label: "Jednostki tunelu SSH na serwerze " + server, rows, rowLabel: (x) => x.u.jednostka,
      emptyText: "Na serwerze " + server + " nie ma jednostek tunelu SSH (nazwa z „tunnel” albo „autossh”). Tunel między serwerami to WireGuard — jest na karcie „Tunel WireGuard”.",
      columns: [
        { id: "jednostka", label: "Jednostka", priority: 1, main: true, render: (x) => [h("a", { href: adresUslugi(server, x.u.jednostka), klasa: "connectivity-link", klucz: "link" }, x.u.jednostka), connectivityHint(x.u.opis),
          connectivityRestartAllowed(x.u) && ctx.blokada ? connectivityHint("Restart niedostępny: " + ctx.blokada) : null] },
        { id: "stan", label: "Stan", priority: 1, render: (x) => { const [tone, text] = connectivityUnitState(x.u); return connectivityTone(text, tone, x.u.uwaga || null); } },
        { id: "od", label: "Od", priority: 3, render: (x) => (x.u.od ? connectivityAge(x.u.od) : "—") },
        { id: "przekierowania", label: "Przekierowania", priority: 2, render: (x) => tunnelForwards(x.u.przekierowania, "connectivity|przek|" + x.u.jednostka) || "brak" },
        { id: "cel", label: "Cel i klucz", priority: 2, render: (x) => [x.u.ssh && x.u.ssh.cel ? connectivityMono((x.u.ssh.uzytkownik ? x.u.ssh.uzytkownik + "@" : "") + x.u.ssh.cel + (x.u.ssh.port ? ":" + x.u.ssh.port : "")) : "—",
          tablica(x.u.klucze).map((k) => connectivityHint(k, true))] },
        { id: "restarty", label: "Restarty", priority: 4, numeric: true, render: (x) => (x.u.restarty === null || x.u.restarty === undefined ? "—" : String(x.u.restarty)) },
      ],
      actions: (x) => (connectivityRestartAllowed(x.u) && !ctx.blokada
        ? { main: { label: "Uruchom ponownie", icon: "odswiez", attrs: { "data-akcja": "connectivity-restart", "data-jednostka": x.u.jednostka, opis: "Zatrzymuje jednostkę i uruchamia ją od nowa po potwierdzeniu; potem sprawdza, że działa." }, onclick: () => tunnelUnitRestart(server, x.u) } } : {}),
    }));
}

function tunnelProcessesSection(data, server) {
  const rows = tablica(data.procesy).map((p) => ({ id: "p" + p.pid, p }));
  const error = data.procesy_blad ? komunikat("uwaga", "Nie udało się odczytać procesów: " + String(data.procesy_blad).replace(/\.$/, "") + ".") : null;
  return section({ key: "tunel-procesy", title: "Przekierowania i połączenia ssh", subtitle: "Działające procesy ssh i autossh z przekierowaniem portów (-L, -R, -D) albo bez polecenia (-N). Zwykłe sesje i terminale są pominięte." },
    error, dataTable({
      key: "connectivity-procesy", label: "Procesy ssh z przekierowaniami na serwerze " + server, rows, rowLabel: (x) => "PID " + x.p.pid,
      emptyText: "Na serwerze " + server + " nie działa żaden proces ssh z przekierowaniem portów ani połączenie trwałe (-N).",
      columns: [
        { id: "pid", label: "Proces", priority: 1, main: true, render: (x) => [h("strong", { klucz: "pid" }, "PID " + x.p.pid), connectivityHint(x.p.program)] },
        { id: "rodzaj", label: "Rodzaj", priority: 2, render: (x) => (x.p.rodzaj === "przekierowanie" ? "przekierowanie portów" : "połączenie trwałe") },
        { id: "konto", label: "Konto", priority: 3, render: (x) => x.p.konto || "—" },
        { id: "cel", label: "Cel i przekierowania", priority: 1, render: (x) => [x.p.cel ? connectivityMono((x.p.uzytkownik ? x.p.uzytkownik + "@" : "") + x.p.cel + (x.p.port ? ":" + x.p.port : "")) : "—", tunnelForwards(x.p.przekierowania, "connectivity|pp|" + x.p.pid)] },
        { id: "od", label: "Od", priority: 3, render: (x) => [x.p.start ? connectivityAge(x.p.start) : "—", x.p.jednostka ? h("a", { href: adresUslugi(server, x.p.jednostka), klasa: "connectivity-link connectivity-druga-linia", klucz: "pj|" + x.p.pid }, x.p.jednostka) : null] },
      ],
    }));
}

function tunnelKeysTab(data) {
  const keys = data.klucze && data.klucze.dostepne === false ? null : tablica(data.klucze && data.klucze.klucze);
  if (keys === null) return [komunikat("uwaga", "Nie udało się odczytać kluczy: " + String(data.klucze.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")];
  const problems = tablica(data.klucze && data.klucze.problemy);
  const used = new Set();
  const rows = keys.map((k) => ({ id: safeEntryId(k.sciezka, used), k }));
  return [
    ...problems.map((p, i) => h("div", { klucz: "connectivity|klucze|problem|" + i }, komunikat("uwaga", p))),
    section({ key: "tunel-klucze", title: "Klucze SSH połączeń", subtitle: "Ścieżki i odciski kluczy używanych przez połączenia tego serwera. Treść kluczy prywatnych nie jest odczytywana ani pokazywana." },
      dataTable({
        key: "connectivity-klucze", label: "Klucze SSH połączeń", rows, rowLabel: (x) => x.k.sciezka, emptyText: "Ustawienia połączeń tego serwera nie wskazują żadnych plików kluczy.",
        columns: [
          { id: "sciezka", label: "Klucz", priority: 1, main: true, render: (x) => [connectivityMono(x.k.sciezka), x.k.typ ? connectivityHint(x.k.typ + (x.k.komentarz ? " · " + x.k.komentarz : "")) : null] },
          { id: "odcisk", label: "Odcisk", priority: 2, render: (x) => (x.k.odcisk ? connectivityMono(x.k.odcisk) : "—") },
          { id: "prawa", label: "Prawa", priority: 3, render: (x) => (x.k.prawa ? x.k.prawa + (x.k.wlasciciel ? " · " + x.k.wlasciciel : "") : "—") },
          { id: "uzycie", label: "Używany przez", priority: 1, render: (x) => connectivityList(tablica(x.k.uzycia), "connectivity|uzycie|" + x.k.sciezka) || "—" },
          { id: "stan", label: "Stan", priority: 1, render: (x) => { const ocena = connectivityKeyTone(x.k); return [connectivityTone(ocena.text, ocena.tone), connectivityList(tablica(x.k.uwagi), "connectivity|uwagi|" + x.k.sciezka)]; } },
        ],
      })),
  ];
}

function tunnelComputerTab(data) {
  const c = data.komputer;
  if (c && c.dostepne === false) return [komunikat("uwaga", "Nie udało się sprawdzić komputera: " + String(c.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")];
  if (!c || c.skonfigurowany === false) return [pustyKomunikat("Komputer właściciela nie jest w ustawieniach tunelu tego serwera.", "info")];
  const state = connectivityPeerState({ stan: c.stan_tunelu });
  return [
    section({ key: "tunel-komputer", title: "Komputer Danaco Official w tunelu", subtitle: c.uwaga },
      connectivityFacts([["Adres w tunelu", c.adres, "mono"], ["Uzgodnienie WireGuard", c.uzgodnienie ? connectivityAge(c.uzgodnienie) : "nie było"], ["Stan", state.text],
        ["Opóźnienie", connectivityLatency({ adres: c.adres, opoznienie_ms: c.opoznienie_ms }).text]], "connectivity-komputer")),
    section({ key: "tunel-porty", title: "Porty i przekierowania komputera",
      subtitle: "Połączenie TCP z tego serwera przez tunel. Przekierowania portów (netsh portproxy) są na komputerze — ta strona ich tylko sprawdza." },
    dataTable({
      key: "connectivity-porty", label: "Porty komputera w tunelu", rows: tablica(c.porty).map((p) => ({ id: "port" + p.port, p })), rowLabel: (x) => "port " + x.p.port, emptyText: "Brak portów do sprawdzenia.",
      columns: [
        { id: "port", label: "Port", priority: 1, main: true, numeric: true, render: (x) => String(x.p.port) },
        { id: "opis", label: "Do czego", priority: 1, render: (x) => x.p.opis },
        { id: "przekierowanie", label: "Przekierowanie na", priority: 3, render: (x) => (x.p.przekierowanie_na ? connectivityMono(x.p.przekierowanie_na) : "—") },
        { id: "stan", label: "Stan", priority: 1, render: (x) => (x.p.otwarty ? connectivityTone("Odpowiada", "ok", x.p.czas_ms ? x.p.czas_ms + " ms" : null) : connectivityTone("Nie odpowiada", "uwaga", x.p.powod || null)) },
      ],
    })),
  ];
}

function tunnelTestTab(server) {
  const w = wynikTestuPolaczen(server);
  if (!w.pobrano && !w.trwa) testujPolaczenia(server, false);
  const wanted = tablica(w.dane && w.dane.polaczenia).filter((p) => p.id === "tunel" || p.id === "komputer" || String(p.id).startsWith("ssh:") || String(p.id).startsWith("siec:"));
  const used = new Set();
  return [
    section({ key: "tunel-test", title: "Test połączeń tunelu",
      subtitle: "Wyniki testu z modułu Połączenia (SSH, sieć prywatna, tunel i komputer). Ten sam test, bez kopii: naprawa i pozostałe połączenia są w obszarze Połączenia." + (w.dane && w.dane.sprawdzono ? " Sprawdzono: " + dataGodzina(w.dane.sprawdzono) + "." : ""),
      actions: h("button", { type: "button", klasa: "button button-obrys", klucz: "connectivity|testuj", "data-akcja": "connectivity-testuj", disabled: w.trwa ? true : null,
        opis: "Sprawdza połączenia tego serwera od nowa. Niczego nie zmienia i nie trafia do dziennika napraw.", onclick: () => testujPolaczenia(server, true) }, w.trwa ? "Testuję…" : "Testuj ponownie") },
    w.blad ? komunikat("krytyczne", "Test się nie udał: " + w.blad) : null,
    w.trwa && !wanted.length ? h("div", { klucz: "connectivity|test|ladowanie", rola: "status", "aria-busy": "true" }, komunikat("info", "Testuję połączenia serwera " + server + "…")) : dataTable({
      key: "connectivity-test", label: "Test połączeń tunelu serwera " + server, rows: wanted.map((p) => ({ id: safeEntryId(p.id, used), p })), rowLabel: (x) => x.p.nazwa, emptyText: "Test nie zwrócił połączeń tunelu dla tego serwera.",
      columns: [
        { id: "polaczenie", label: "Połączenie", priority: 1, main: true, render: (x) => [h("strong", { klucz: "nazwa" }, x.p.nazwa), connectivityHint(x.p.cel, true)] },
        { id: "stan", label: "Stan", priority: 1, render: (x) => (x.p.stan === "ok" ? connectivityTone("Działa", "ok") : connectivityTone(x.p.stan === "uwaga" ? "Nie odpowiada" : "Nie działa", x.p.stan === "uwaga" ? "uwaga" : "krytyczne", x.p.rada || null)) },
        { id: "wynik", label: "Wynik", priority: 2, render: (x) => x.p.wynik || "—" },
        { id: "czas", label: "Czas", priority: 4, numeric: true, render: (x) => (Number.isFinite(x.p.czas_ms) ? Math.round(x.p.czas_ms) + " ms" : "—") },
      ],
    })),
    h("p", { klasa: "connectivity-dalej", klucz: "connectivity|test|dalej" }, h("a", { klasa: "arrow-link", href: adresObszaru(server, "polaczenia") }, "Wszystkie połączenia i naprawa")),
  ];
}

export function tunnelView(t) {
  const server = t.serwer;
  const tab = connectivityTab(t, CONNECTIVITY_TUNNEL_TABS);
  const connected = serviceConnected();
  const resource = connectivityResource("tunnel", server);
  if (connected) { connectivityLoad("tunnel", server, false); connectivityLoadHistory(server, false); }
  const ctx = kontekstSerwera(server);
  const data = resource.data;
  const wg = data && data.wireguard && typeof data.wireguard === "object" ? data.wireguard : null;
  const summary = connectivityTunnelSummary(wg);
  const base = {
    kicker: topicLabelOfState(t), h1: "Tunel SSH", lead: "Tunel WireGuard między serwerami, tunele i przekierowania SSH, klucze połączeń i komputer właściciela. Zmiany tylko przez okno potwierdzenia.",
    refresh: () => { connectivityLoad("tunnel", server, true); if (tab === "test") testujPolaczenia(server, true); },
    freshness: { at: resource.fetchedAt || null, source: "manual", connected },
    tabs: connectivityTabs("Tunel SSH", routeAddress("ssh-tunnel", { server }), TUNNEL_TAB_LABELS, tab),
    actions: {
      main: { id: "test", label: "Testuj połączenia", ikona: "odswiez", opis: "Uruchamia test połączeń tego serwera (moduł Połączenia) i pokazuje wynik na karcie „Test połączeń”.",
        onclick: () => { testujPolaczenia(server, true); nawiguj(zParametrami(routeAddress("ssh-tunnel", { server }), { karta: "test" })); } },
      more: [
        { id: "restart-wireguard", label: "Uruchom ponownie tunel WireGuard", danger: true, disabled: !!ctx.blokada || !wg || wg.skonfigurowany === false, reason: ctx.blokada || "Tunel WireGuard nie jest dostępny na tym serwerze.",
          hint: "po potwierdzeniu", opis: "Przeładowuje sieć i sprawdza łączność z drugim serwerem. Najpierw okno potwierdzenia.", onclick: () => otworzOknoAkcji(tunnelRestartContext(server, wg)) },
        { id: "polaczenia", label: "Połączenia i naprawa", href: adresObszaru(server, "polaczenia") },
        { id: "dostep", label: "Dostęp i klucze serwera", href: adresObszaru(server, "dostep") },
        { id: "terminal", label: "Terminal na tym serwerze", href: routeAddress("terminal", { server }) },
      ],
    },
  };
  if (!connected) return Object.assign(base, { tresc: [komunikat("info", "Tunel SSH jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  base.statystyki = [
    { etykieta: "Tunel", wartosc: wg && wg.interfejs ? wg.interfejs : "—", opis: "Interfejs WireGuard tego serwera." },
    { etykieta: "Peery w normie", wartosc: wg && wg.jest ? summary.ok + " z " + summary.total : "—", opis: "Peery ze świeżym uzgodnieniem." },
    { etykieta: "MTU", wartosc: wg && wg.mtu ? String(wg.mtu) : "—", opis: "Największy pakiet bez fragmentacji na interfejsie tunelu." },
    { etykieta: "Jednostki SSH", wartosc: data ? String(tablica(data.jednostki).length) : "—", opis: "Jednostki systemd *tunnel* i *autossh*." },
  ];
  const content = tab === "test" ? tunnelTestTab(server) : [connectivityView("connectivity|tunel", resource, () => connectivityLoad("tunnel", server, true), {
    what: "danych tunelu", height: 240,
    render: (d) => {
      if (tab === "wireguard") return tunnelWireguardTab(d, server, resource);
      if (tab === "ssh") return [tunnelUnitsSection(d, server, ctx), tunnelProcessesSection(d, server)];
      return tab === "klucze" ? tunnelKeysTab(d) : tunnelComputerTab(d);
    },
  })];
  return Object.assign(base, { tresc: [h("div", { klasa: "connectivity-tresc", klucz: "connectivity|tunel|" + tab }, content)] });
}

/* ================================ Terminale ================================ */
function terminalsServers() {
  return kolejnoscSerwerow().filter((n) => {
    const wpis = app.stan && app.stan.serwery ? app.stan.serwery[n] : null;
    return !wylaczony(wpis);
  });
}

function terminalsReachable(server) {
  const wpis = app.stan && app.stan.serwery ? app.stan.serwery[server] : null;
  return !(wpis && wpis.osiagalny === false);
}

function terminalsCloseContext(t) {
  const state = connectivityTerminalState(t);
  return {
    serwer: t.serwer, akcja: CONNECTIVITY_ACTIONS.closeTerminal, cel: { id: t.id }, kicker: "Terminale", tytul: "Zamknąć terminal?", przycisk: "Zamknij terminal",
    fakty: [["Serwer", t.serwer], ["Terminal", t.id_krotki, "mono"], ["Serwer docelowy", t.cel], ["Konto", t.konto], ["Stan", state.text], ["Otwarty od", Number.isFinite(t.czas_s) ? wiek(t.czas_s) : null],
      ["Urządzenie", t.urzadzenie]],
    coSieStanie: ["Powłoka dostanie sygnał zakończenia, a jeśli nie zareaguje — zostanie zakończona siłą, razem z procesami zostawionymi w tle.", "Potem usługa sprawdzi, że jednostka terminala nie działa."],
    ostrzezenia: [],
    ryzyko: { poziom: Number.isFinite(t.bezczynny_s) && t.bezczynny_s < 60 ? "srednie" : "niskie", powod: "niezapisana praca w terminalu przepadnie." },
    cofniecie: "Nie. Zamkniętego terminala nie da się wznowić; nowy otworzysz z listy.", tytulSukcesu: "Terminal zamknięty",
    poSukcesie: () => connectivityReloadAll("terminals", terminalsServers()),
  };
}

/* Zamknięcie kilku terminali jednym oknem `confirm`: pozycje już zamykane albo zakończone są pominięte z powodem. */
function terminalsCloseMany(rows) {
  bulkConfirm({
    verb: "Zamknij", title: "Zamknąć zaznaczone terminale?", noun: "terminali", danger: true,
    items: rows.map((r) => ({
      id: r.id, label: r.t.id_krotki + " (" + r.t.cel + ")", skip: connectivityTerminalCloseable(r.t) ? null : "Ten terminal już się zamyka albo jest zakończony.",
      run: () => wykonajNaprawe(r.t.serwer, CONNECTIVITY_ACTIONS.closeTerminal, { id: r.t.id }),
    })),
    effects: ["Powłoka każdego terminala dostanie sygnał zakończenia, a procesy zostawione w tle zostaną zakończone.", "Niezapisana praca w tych terminalach przepadnie."],
    risk: { level: "srednie", reason: "niezapisana praca w terminalach przepadnie." }, reversible: { value: "no", note: "Zamkniętych terminali nie da się wznowić; nowe otworzysz z listy." },
    done: () => connectivityReloadAll("terminals", terminalsServers()),
  });
}

function terminalsPanel(t) {
  const state = connectivityTerminalState(t);
  const ctx = kontekstSerwera(t.serwer);
  return {
    title: "Terminal " + t.id_krotki, kicker: state.hint || "Terminal Diagnostic",
    actions: connectivityTerminalCloseable(t) && !ctx.blokada ? [{ id: "connectivity-panel-zamknij", label: "Zamknij terminal", danger: true, onclick: () => otworzOknoAkcji(terminalsCloseContext(t)) }] : [],
    facts: [
      { id: "id", label: "Identyfikator", value: t.id, mono: true }, { id: "jednostka", label: "Jednostka systemd", value: t.jednostka, mono: true }, { id: "serwer", label: "Serwer z jednostką", value: t.serwer }, { id: "cel", label: "Serwer docelowy", value: t.cel },
      { id: "rodzaj", label: "Rodzaj", value: t.typ === "zdalny" ? "ssh do drugiego serwera" : "konsola na tym serwerze" }, { id: "konto", label: "Konto", value: t.konto },
      { id: "stan", label: "Stan", value: t.powod || null, state: { level: state.tone, text: state.text } }, { id: "otwarty", label: "Otwarty", value: Number.isFinite(t.czas_s) ? wiek(t.czas_s) + " temu" : null },
      { id: "bezczynny", label: "Bez wpisywania i wyjścia", value: Number.isFinite(t.bezczynny_s) ? wiek(t.bezczynny_s) : null },
      { id: "strona", label: "Strona czyta wyjście", value: t.polaczony === null || t.polaczony === undefined ? null : (t.polaczony ? "tak" : "nie") },
      { id: "urzadzenie", label: "Urządzenie", value: t.urzadzenie }, { id: "zlecenie", label: "Zlecone z adresu", value: t.zrodlo_zlecenia, mono: true },
      { id: "procesy", label: "Procesy w jednostce", value: Number.isFinite(t.procesy) ? String(t.procesy) : null },
    ].filter((f) => (f.value !== null && f.value !== undefined && f.value !== "") || f.state),
    related: [],
  };
}

function terminalsTable(rows) {
  return dataTable({
    key: "connectivity-terminale", label: "Terminale Diagnostic na obu serwerach", rows, select: true, defaultSort: "-czas", rowLabel: (x) => x.t.id_krotki + " (" + x.t.cel + ")",
    emptyText: "Żaden terminal nie jest teraz otwarty. Otwórz nowy przyciskiem „Nowy terminal”.",
    columns: [
      { id: "terminal", label: "Terminal", priority: 1, main: true, render: (x) => [h("strong", { klucz: "id" }, x.t.id_krotki), connectivityHint(x.t.typ === "zdalny" ? "ssh do drugiego serwera" : "konsola lokalna")] },
      { id: "serwer", label: "Serwer", priority: 3, sortable: true, value: (x) => x.t.serwer, render: (x) => x.t.serwer },
      { id: "cel", label: "Cel", priority: 2, render: (x) => x.t.cel },
      { id: "konto", label: "Konto", priority: 3, sortable: true, value: (x) => x.t.konto || "", render: (x) => x.t.konto || "—" },
      { id: "stan", label: "Stan", priority: 1, render: (x) => { const s = connectivityTerminalState(x.t); return connectivityTone(s.text, s.tone, s.hint); } },
      { id: "czas", label: "Otwarty", priority: 2, sortable: true, numeric: true, value: (x) => (Number.isFinite(x.t.czas_s) ? x.t.czas_s : -1), render: (x) => (Number.isFinite(x.t.czas_s) ? wiek(x.t.czas_s) : "—") },
      { id: "bezczynnosc", label: "Bezczynny", priority: 4, sortable: true, numeric: true, value: (x) => (Number.isFinite(x.t.bezczynny_s) ? x.t.bezczynny_s : -1), render: (x) => (Number.isFinite(x.t.bezczynny_s) ? wiek(x.t.bezczynny_s) : "—") },
      { id: "urzadzenie", label: "Urządzenie", priority: 4, render: (x) => x.t.urzadzenie || "—" },
    ],
    actions: (x) => {
      const items = [{ id: "connectivity-szczegoly", label: "Szczegóły", onclick: () => openDetailPanel(x.id) }];
      if (connectivityTerminalCloseable(x.t) && !kontekstSerwera(x.t.serwer).blokada) {
        return { main: { label: "Zamknij", icon: "zamknij", attrs: { "data-akcja": "connectivity-zamknij", opis: "Zamyka ten terminal po potwierdzeniu." }, onclick: () => otworzOknoAkcji(terminalsCloseContext(x.t)) }, more: items };
      }
      return { main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-akcja": "connectivity-szczegoly", "data-panel-opener": x.id }, onclick: () => openDetailPanel(x.id) } };
    },
    bulk: (wybrane) => [h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", klucz: "connectivity|zamknij-zaznaczone", "data-akcja": "connectivity-zamknij-zaznaczone",
      opis: "Zamyka zaznaczone terminale po jednym potwierdzeniu.", onclick: () => terminalsCloseMany(wybrane) }, "Zamknij zaznaczone")],
  });
}

function terminalsListTab(servers, results) {
  const all = connectivityTerminalRows(results);
  const rows = all.map((t) => ({ id: t.klucz, t }));
  const limits = servers.map((s) => results[s] && results[s].data && results[s].data.limity).find(Boolean);
  const notes = servers.filter((s) => results[s] && results[s].data && results[s].data.terminale_blad).map((s) => komunikat("uwaga", "Serwer " + s + ": nie udało się odczytać terminali — " + results[s].data.terminale_blad));
  const list = filterList({
    key: "terminale", label: "Filtry listy terminali", items: rows, step: 200, emptyText: "Żaden terminal nie jest teraz otwarty. Otwórz nowy przyciskiem „Nowy terminal”.",
    text: (x) => connectivityTerminalText(x.t),
    dimensions: servers.length > 1 ? [
      { id: "serwer", label: "Serwer jednostki", value: (x) => x.t.serwer, options: servers.map((s) => ({ value: s, label: s })) },
      { id: "cel", label: "Serwer docelowy", value: (x) => x.t.cel, options: servers.map((s) => ({ value: s, label: s })) },
    ] : [],
    render: (widoczne) => terminalsTable(widoczne),
  });
  const panel = detailPanel({ key: "terminale", items: rows, getId: (x) => x.id, render: (x) => terminalsPanel(x.t) });
  return [
    ...notes.map((n, i) => h("div", { klucz: "connectivity|uwaga|" + i }, n)),
    section({ key: "terminale-lista", title: "Terminale Diagnostic",
      subtitle: "Terminale otwarte przez Diagnostic na obu serwerach: z pamięci usługi, którą oglądasz, i z jednostek systemd drugiego serwera." + (limits ? " Limit: " + limits.na_sesje + " na sesję logowania, " + limits.ogolem + " ogółem; po " + Math.round(limits.bezczynnosc_s / 60) + " min bez ruchu terminal zamyka się sam." : "") },
    detailLayout(list, panel)),
  ];
}

function terminalsMultiplexersTab(servers, results) {
  const rows = connectivityMultiplexerRows(results).map((r) => ({ id: safeEntryId(r.klucz), r }));
  const reachable = servers.filter((s) => results[s] && results[s].data);
  const notes = reachable.map((s) => results[s].data.multipleksery).filter((m) => m && m.dostepne === false).map((m, i) => h("div", { klucz: "connectivity|multi|blad|" + i }, komunikat("uwaga", "Nie udało się odczytać sesji: " + String(m.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")));
  return [
    ...notes,
    section({ key: "terminale-multipleksery", title: "Sesje tmux i screen kont",
      subtitle: "Wykaz sesji kont serwera, na których działa serwer tmux albo screen. Strona tylko wymienia sesje (tmux list-sessions, screen -ls): nie podłącza się do nich, nie wysyła znaków i niczego w nich nie zmienia." },
    dataTable({
      key: "connectivity-multipleksery", label: "Sesje tmux i screen", rows, rowLabel: (x) => x.r.serwer + " " + x.r.konto, emptyText: "Na obu serwerach nie działa serwer tmux ani screen kont z powłoką logowania.",
      columns: [
        { id: "serwer", label: "Serwer", priority: 1, main: true, render: (x) => x.r.serwer },
        { id: "konto", label: "Konto", priority: 1, render: (x) => x.r.konto },
        { id: "rodzaj", label: "Rodzaj", priority: 2, render: (x) => x.r.rodzaj },
        { id: "sesja", label: "Sesja", priority: 1, render: (x) => (x.r.nazwa ? h("span", { klasa: "mono", klucz: "sesja" }, x.r.nazwa) : (x.r.dostep ? "brak sesji" : "brak dostępu: " + (x.r.powod || "odmowa"))) },
        { id: "okna", label: "Okna", priority: 3, numeric: true, render: (x) => (x.r.okna === null || x.r.okna === undefined ? "—" : String(x.r.okna)) },
        { id: "utworzono", label: "Utworzona", priority: 3, render: (x) => (x.r.utworzono ? (x.r.utworzono.includes("Z") ? connectivityAge(x.r.utworzono) : x.r.utworzono) : "—") },
        { id: "stan", label: "Stan", priority: 1, render: (x) => (x.r.nazwa ? (x.r.podlaczona ? connectivityTone("Podłączona", "info", "Ktoś jest teraz podłączony do tej sesji.") : connectivityTone("Odłączona", "neutralna", "Sesja działa w tle, nikt nie jest podłączony."))
          : (x.r.dostep ? connectivityTone("Bez sesji", "neutralna") : connectivityTone("Brak dostępu", "uwaga", x.r.powod || null))) },
      ],
    })),
  ];
}

export function terminalsView(t) {
  const tab = connectivityTab(t, CONNECTIVITY_TERMINAL_TABS);
  const connected = serviceConnected();
  const servers = terminalsServers();
  const results = {};
  for (const s of servers) {
    results[s] = connectivityResource("terminals", s);
    if (connected && terminalsReachable(s)) connectivityLoad("terminals", s, false);
  }
  const defaultServer = servers.find((s) => terminalsReachable(s)) || servers[0] || null;
  const base = {
    kicker: topicLabelOfState(t), h1: "Terminale", lead: "Terminale otwarte przez Diagnostic na obu serwerach, sesje tmux i screen kont oraz zamykanie terminali. Nowy terminal otwiera się na wybranym serwerze.",
    refresh: () => connectivityReloadAll("terminals", servers.filter(terminalsReachable)),
    freshness: { at: Math.max(0, ...servers.map((s) => results[s].fetchedAt)) || null, source: "manual", connected },
    tabs: connectivityTabs("Terminale", routeAddress("terminals"), TERMINAL_TAB_LABELS, tab),
    actions: {
      main: defaultServer ? { id: "nowy-terminal", label: "Nowy terminal", ikona: "terminal", href: routeAddress("terminal", { server: defaultServer }), opis: "Otwiera terminal na serwerze " + defaultServer + "." } : null,
      more: servers.filter((s) => s !== defaultServer).map((s) => ({ id: "terminal-" + s, label: "Nowy terminal na " + s, href: routeAddress("terminal", { server: s }) })),
    },
  };
  if (!connected) return Object.assign(base, { tresc: [komunikat("info", "Terminale są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const data = results;
  const rows = connectivityTerminalRows(data);
  const counts = connectivityTerminalCounts(rows);
  const sessions = connectivityMultiplexerRows(data).filter((r) => r.nazwa).length;
  base.statystyki = [
    { etykieta: "Otwarte", wartosc: String(counts.open), opis: "Terminale w stanie „Działa” na obu serwerach." },
    { etykieta: "Zdalne", wartosc: String(counts.remote), opis: "Terminale z ssh do drugiego serwera." },
    { etykieta: "Tylko jednostki", wartosc: String(counts.unit), opis: "Jednostki systemd terminali bez wpisu w pamięci tej usługi." },
    { etykieta: "tmux i screen", wartosc: String(sessions), opis: "Sesje kont serwerów." },
  ];
  const allEmpty = servers.length > 0 && servers.every((s) => data[s].data === null);
  const first = servers.map((s) => data[s]).find((r) => !r.error) || data[servers[0]];
  const failed = servers.filter((s) => data[s].error && data[s].data === null && !allEmpty).map((s) => h("div", { klucz: "connectivity|blad|" + s },
    connectivityView("connectivity|blad|" + s, data[s], () => connectivityLoad("terminals", s, true), { what: "terminali serwera " + s, height: 80 })));
  const unreachable = servers.filter((s) => !terminalsReachable(s)).map((s) => h("div", { klucz: "connectivity|niedostepny|" + s }, komunikat("uwaga", "Serwer " + s + " nie odpowiada, więc jego terminali nie widać.")));
  const content = allEmpty
    ? [connectivityView("connectivity|terminale", first, () => connectivityReloadAll("terminals", servers), { what: "listy terminali", height: 240 })]
    : [...unreachable, ...failed, ...(tab === "terminale" ? terminalsListTab(servers, data) : terminalsMultiplexersTab(servers, data))];
  return Object.assign(base, { tresc: [h("div", { klasa: "connectivity-tresc", klucz: "connectivity|terminale|" + tab }, content)] });
}
