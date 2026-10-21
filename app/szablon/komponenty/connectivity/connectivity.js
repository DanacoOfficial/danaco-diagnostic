import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, tablica, wiek } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { adresObszaru, adresUslugi, zParametrami, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { nawiguj } from "../../wspolne/historia-przegladarki.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { kolejnoscSerwerow, kontekstSerwera, wylaczony } from "../../wspolne/serwery.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { linkWiersza, tabela } from "../tabela/tabela.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { KOMUNIKATY_BLEDOW, kontekstAkcjiUslugi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { testujPolaczenia, wynikTestuPolaczen } from "../polaczenia/polaczenia-ladowanie.js";
import { nadtytulStanu } from "../obszary/obszary-model.js";
import { CONNECTIVITY_ACTIONS, connectivityApiClient } from "./connectivity-api.js";
import {
  CONNECTIVITY_SORTS,
  CONNECTIVITY_TERMINAL_TABS,
  CONNECTIVITY_TUNNEL_TABS,
  connectivityFilterTerminals,
  connectivityForwardText,
  connectivityKeyTone,
  connectivityLatency,
  connectivityMultiplexerRows,
  connectivityPeerState,
  connectivityRepairEntries,
  connectivityRepairVerdict,
  connectivityRestartAllowed,
  connectivitySortTerminals,
  connectivityTerminalCloseable,
  connectivityTerminalCounts,
  connectivityTerminalRows,
  connectivityTerminalState,
  connectivityTunnelSummary,
  connectivityUnitState,
} from "./connectivity-model.js";

/* ---------- Łączność: strony „Tunel SSH” (`#/serwer/<serwer>/tunel`) i „Terminale” (`#/terminale`) ----------
   Pakiet na żądanie „connectivity”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „connectivity”, „tunnel” albo „terminals”.
   Oba widoki tylko czytają (`POST /api/connectivity/…`); zmiany — restart jednostki tunelu i tunelu WireGuard oraz zamknięcie terminala — idą wyłącznie przez okno
   potwierdzenia i akcje usługi (`restart-uslugi`, `uruchom-ponownie-tunel`, `zamknij-terminal`), z weryfikacją po wykonaniu. */
const CONNECTIVITY_MAX_AGE_MS = 20000;
const TUNNEL_TAB_LABELS = { wireguard: "Tunel WireGuard", ssh: "Tunele SSH", klucze: "Klucze SSH", komputer: "Komputer", test: "Test połączeń" };
const TERMINAL_TAB_LABELS = { terminale: "Terminale", multipleksery: "tmux i screen" };
const CONNECTIVITY_MAX_PANEL_LENGTH = 256;

OPISY.kolumny.connectivityPeery = {
  peer: "Węzeł tunelu 10.77.0.0/24: drugi serwer albo komputer właściciela, z adresem w tunelu.",
  stan: "Czy uzgodnienie WireGuard jest świeże (progi z ustawień usługi).",
  uzgodnienie: "Kiedy peer ostatnio uzgodnił połączenie. Komputer sam nawiązuje połączenie, więc jego uzgodnienie bywa starsze.",
  transfer: "Bajty odebrane i wysłane przez tunel od startu interfejsu.",
  opoznienie: "Trzy pakiety ICMP przez tunel: średni czas i ewentualna strata.",
  punkt: "Adres, z którego peer ostatnio się połączył (zmienny dla komputera za NAT), i odstęp keepalive.",
};
OPISY.kolumny.connectivityRestarty = {
  kiedy: "Kiedy usługa wykonała albo odrzuciła restart tunelu.",
  wynik: "Wynik zapisany w dzienniku akcji usługi: udany, częściowy albo nieudany (odmowa systemu, błąd polecenia).",
  szczegoly: "Komunikat usługi z dziennika akcji, np. przyczyna odmowy.",
};
OPISY.kolumny.connectivityJednostki = {
  jednostka: "Jednostka systemd pasująca do wzorców *tunnel* albo *autossh*; link prowadzi do jej strony w Usługach.",
  stan: "Stan jednostki: działa, zatrzymana albo błąd.",
  od: "Od kiedy jednostka jest w tym stanie.",
  przekierowania: "Przekierowania SSH rozpoznane w poleceniu jednostki: lokalne (-L), zdalne (-R) i SOCKS (-D).",
  cel: "Serwer i konto, do których łączy się tunel, oraz plik klucza (-i).",
  restarty: "Ile razy system sam uruchomił jednostkę ponownie.",
  akcja: "Ponowne uruchomienie jednostki: okno potwierdzenia, a po wykonaniu sprawdzenie, że usługa wróciła.",
};
OPISY.kolumny.connectivityProcesy = {
  pid: "Numer procesu ssh albo autossh z przekierowaniem (-L, -R, -D) albo bez polecenia (-N).",
  rodzaj: "Przekierowanie albo trwałe połączenie bez polecenia.",
  konto: "Konto, na którym działa proces.",
  cel: "Cel połączenia i przekierowania portów.",
  od: "Od kiedy proces działa i do jakiej jednostki należy.",
};
OPISY.kolumny.connectivityKlucze = {
  sciezka: "Ścieżka pliku klucza prywatnego. Treść klucza nie jest odczytywana ani pokazywana.",
  odcisk: "Odcisk SHA256 z pliku klucza publicznego (.pub).",
  prawa: "Prawa i właściciel pliku klucza prywatnego.",
  uzycie: "Połączenia, które używają tego klucza: drugi serwer, terminal, asystent, jednostki tunelu i procesy ssh.",
  stan: "Ocena klucza: plik istnieje, ma odcisk i nie ma uwag.",
};
OPISY.kolumny.connectivityPorty = {
  port: "Port komputera właściciela widziany z tego serwera przez tunel.",
  opis: "Do czego służy port: SSH komputera albo przekierowanie portu do drukarki (netsh portproxy po stronie komputera).",
  przekierowanie: "Dokąd komputer przekierowuje port (adres drukarki w sieci biurowej).",
  stan: "Wynik połączenia TCP z tego serwera. Strona niczego nie zmienia na komputerze.",
};
OPISY.kolumny.connectivityTest = {
  polaczenie: "Połączenie z testu serwera: SSH, sieć prywatna, tunel i komputer właściciela.",
  stan: "Wynik ostatniego testu z modułu Połączenia.",
  wynik: "Co zwrócił test (bez haseł i tokenów).",
  czas: "Ile trwał test połączenia.",
};
OPISY.kolumny.connectivityTerminale = {
  terminal: "Krótki identyfikator terminala i jego rodzaj: lokalna konsola albo ssh do drugiego serwera.",
  serwer: "Serwer, na którym działa jednostka systemd terminala (usługa, która go otworzyła).",
  cel: "Serwer, na którym pracuje powłoka.",
  konto: "Konto, na którym działa powłoka (konto terminala z ekranu Dostępy).",
  stan: "Stan terminala w pamięci usługi albo, bez niej, stan jednostki systemd.",
  czas: "Jak długo terminal jest otwarty. Po 12 godzinach zamyka się sam.",
  bezczynnosc: "Czas bez wpisywania i bez wyjścia programu. Po godzinie terminal zamyka się sam.",
  urzadzenie: "Urządzenie sesji logowania, która otworzyła terminal.",
  akcja: "Zamknięcie terminala: okno potwierdzenia, a po wykonaniu sprawdzenie, że jednostka nie działa.",
};
OPISY.kolumny.connectivityMultipleksery = {
  serwer: "Serwer, na którym działa tmux albo screen.",
  konto: "Konto, do którego należy serwer tmux albo screen.",
  rodzaj: "tmux albo screen.",
  sesja: "Nazwa sesji. Strona tylko wymienia sesje: nie podłącza się do nich i niczego w nich nie zmienia.",
  okna: "Liczba okien sesji tmux.",
  utworzono: "Kiedy sesja powstała.",
  stan: "Czy do sesji ktoś jest podłączony.",
};

/* ---------- Dane: odczyty z usługi (po jednym zasobie na serwer) ---------- */
function connectivityConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

const connectivityClient = connectivityApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs })
    .then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

const connectivityStore = { tunnel: new Map(), terminals: new Map(), history: new Map() };
const connectivityView = { sort: "najstarsze", server: "wszystkie" };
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
  if (resource.loading || !connectivityConnected()) return;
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
  if (resource.loading || !connectivityConnected()) return;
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

/* Zasób jeszcze bez danych: ładowanie albo błąd z ponowieniem; z danymi (nawet nieświeżymi) zwraca null. */
function connectivityWaiting(resource, label, retry, key) {
  if (resource.data !== null) return null;
  if (resource.error) return bladPobierania(resource.error.text, retry, key + "|blad");
  return ladowanie("Wczytuję " + label + "…", key + "|ladowanie");
}

function connectivityFacts(rows, key) {
  const items = rows.filter((r) => r[1] !== null && r[1] !== undefined && r[1] !== "");
  return h("dl", { klasa: "connectivity-fakty", klucz: key }, items.map((r, i) => h("div", { klucz: key + "|" + i }, h("dt", null, r[0]), h("dd", { klasa: r[2] === "mono" ? "mono" : null }, r[1]))));
}

function connectivityTone(text, tone, hint, key) {
  return plakietka(tone, text, hint || null, key);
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

function tunnelHistoryBlock(server) {
  const resource = connectivityResource("history", server);
  const entries = connectivityRepairEntries(resource.data);
  return blok({ klucz: "tunel-restarty", tytul: "Historia restartów tunelu", klasaTytulu: "k-tytul-karty",
    podtytul: "Wpisy dziennika akcji usługi (akcja „Uruchom ponownie tunel”), także z napraw połączeń i drugiego serwera. Wynik zapisuje usługa; po restarcie z tej strony strona sprawdza tunel osobnym odczytem." },
  resource.data === null && resource.error ? komunikat("uwaga", "Nie udało się odczytać historii restartów: " + resource.error.text)
    : (resource.data === null ? ladowanie("Wczytuję historię restartów…", "connectivity|historia|ladowanie") : tabela({
      id: "connectivity-tabela-restartow", rejestr: "connectivityRestarty", etykieta: "Historia restartów tunelu serwera " + server, zaznaczanie: false,
      kolumny: [{ id: "kiedy", naglowek: "Kiedy", glowna: true }, { id: "wynik", naglowek: "Wynik" }, { id: "szczegoly", naglowek: "Komunikat usługi", szeroka: true }],
      wiersze: entries.map((e, i) => ({
        klucz: String(i) + "|" + (e.at || ""),
        komorki: { kiedy: { tresc: e.at ? czasZWiekiem(e.at) : "—" }, wynik: { tresc: connectivityTone(e.text, e.tone, e.raw === "ok" ? null : e.raw) }, szczegoly: e.detail || "—" },
      })),
      pusty: "Na serwerze " + server + " nie zapisano jeszcze restartu tunelu.",
    })));
}

function tunnelUnitRestart(server, unit) {
  otworzOknoAkcji(Object.assign(kontekstAkcjiUslugi(CONNECTIVITY_ACTIONS.restartService, unit, server), {
    kicker: "Tunel SSH", poSukcesie: () => connectivityLoad("tunnel", server, true),
  }));
}

function tunnelPeersBlock(wg, server) {
  const peers = tablica(wg.peery);
  return blok({ klucz: "tunel-peery", tytul: "Peery", klasaTytulu: "k-tytul-karty", podtytul: "Drugi serwer i komputer właściciela w tunelu 10.77.0.0/24. Opóźnienie to trzy pakiety ICMP." },
    tabela({
      id: "connectivity-tabela-peerow", rejestr: "connectivityPeery", etykieta: "Peery tunelu na serwerze " + server, zaznaczanie: false,
      kolumny: [{ id: "peer", naglowek: "Peer", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "uzgodnienie", naglowek: "Ostatnie uzgodnienie", priorytet: 2 },
        { id: "transfer", naglowek: "Transfer", priorytet: 3 }, { id: "opoznienie", naglowek: "Opóźnienie", priorytet: 2 }, { id: "punkt", naglowek: "Punkt końcowy", priorytet: 4 }],
      wiersze: peers.map((p, i) => {
        const s = connectivityPeerState(p);
        const lat = connectivityLatency(p);
        return {
          klucz: String(p.nazwa || p.adres || i),
          komorki: {
            peer: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, p.nazwa || "nieznany peer"), h("span", { klasa: "connectivity-druga-linia mono" }, p.adres || "—")] },
            stan: { tresc: connectivityTone(s.text, s.tone, s.hint) },
            uzgodnienie: p.uzgodnienie ? { tresc: czasZWiekiem(p.uzgodnienie) } : "nie było",
            transfer: { tresc: connectivityTransfer(p) },
            opoznienie: { tresc: connectivityTone(lat.text, lat.tone) },
            punkt: { tresc: p.punkt_koncowy ? h("span", { klasa: "mono connectivity-adres" }, p.punkt_koncowy + (p.keepalive_s ? " · keepalive " + p.keepalive_s + " s" : "")) : "—" },
          },
        };
      }),
      pusty: "Interfejs nie ma żadnych peerów.",
    }));
}

function tunnelWireguardTab(data, server, resource) {
  const wg = data.wireguard || {};
  if (wg.dostepne === false) return [komunikat("uwaga", "Nie udało się odczytać tunelu: " + String(wg.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")];
  if (wg.skonfigurowany === false) return [pustyKomunikat("Tunel WireGuard nie jest używany na serwerze " + server + ".", "info")];
  if (wg.dostepny === false) return [komunikat("uwaga", String(wg.powod || "Nie udało się odczytać stanu tunelu.")), tunnelHistoryBlock(server)];
  const problems = tablica(wg.problemy);
  return [
    tunnelRepairBanner(server, resource, wg),
    wg.jest === false ? komunikat("krytyczne", problems[0] || ("Interfejsu " + wg.interfejs + " nie ma w systemie.")) : null,
    wg.jest !== false && wg.poziom && wg.poziom !== "ok" ? komunikat(wg.poziom === "krytyczne" ? "krytyczne" : "uwaga", problems.join(" ") || String(wg.tekst || "Tunel wymaga uwagi.")) : null,
    wg.jest === false ? null : blok({ klucz: "tunel-interfejs", tytul: "Interfejs", klasaTytulu: "k-tytul-karty" }, connectivityFacts([
      ["Nazwa", wg.interfejs, "mono"], ["Stan łącza", wg.stan_lacza === "UNKNOWN" ? "bez stanu nośnika (normalne dla WireGuard)" : wg.stan_lacza], ["Port nasłuchu", wg.port ? String(wg.port) : null],
      ["Podsieć", wg.podsiec, "mono"], ["Adres serwera", tablica(wg.adresy).join(", "), "mono"], ["MTU", wg.mtu ? wg.mtu + " B" : null],
      ["Progi uzgodnienia", wg.progi_uzgodnienia_s ? "ostrzeżenie po " + wiek(wg.progi_uzgodnienia_s.ostrzezenie) + ", błąd po " + wiek(wg.progi_uzgodnienia_s.blad) : null],
    ], "connectivity|interfejs")),
    wg.jest === false ? null : tunnelPeersBlock(wg, server),
    tunnelHistoryBlock(server),
  ];
}

function tunnelForwards(list, key) {
  return connectivityList(tablica(list).map((f) => connectivityForwardText(f)), key);
}

function tunnelUnitsBlock(data, server, ctx) {
  const units = tablica(data.jednostki);
  const error = data.jednostki_blad ? komunikat("uwaga", "Nie udało się odczytać jednostek: " + String(data.jednostki_blad).replace(/\.$/, "") + ".") : null;
  return blok({ klucz: "tunel-jednostki", tytul: "Jednostki tunelu SSH", klasaTytulu: "k-tytul-karty",
    podtytul: "Usługi systemd o nazwie pasującej do *tunnel* albo *autossh*. Restart idzie istniejącą akcją usług: okno potwierdzenia, a po wykonaniu sprawdzenie stanu." },
  error, tabela({
    id: "connectivity-tabela-jednostek", rejestr: "connectivityJednostki", etykieta: "Jednostki tunelu SSH na serwerze " + server, zaznaczanie: false,
    kolumny: [{ id: "jednostka", naglowek: "Jednostka", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "od", naglowek: "Od", priorytet: 3 }, { id: "przekierowania", naglowek: "Przekierowania", priorytet: 2 },
      { id: "cel", naglowek: "Cel i klucz", priorytet: 2 }, { id: "restarty", naglowek: "Restarty", priorytet: 4, liczba: true }, { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze: units.map((u) => {
      const [tone, text] = connectivityUnitState(u);
      return {
        klucz: u.jednostka,
        komorki: {
          jednostka: { tresc: [linkWiersza(u.jednostka, adresUslugi(server, u.jednostka)), u.opis ? h("span", { klasa: "connectivity-druga-linia" }, u.opis) : null] },
          stan: { tresc: connectivityTone(text, tone, u.uwaga || null) },
          od: u.od ? { tresc: czasZWiekiem(u.od) } : "—",
          przekierowania: { tresc: tunnelForwards(u.przekierowania, "connectivity|przek|" + u.jednostka) || "brak" },
          cel: { tresc: [u.ssh && u.ssh.cel ? h("span", { klasa: "mono connectivity-adres" }, (u.ssh.uzytkownik ? u.ssh.uzytkownik + "@" : "") + u.ssh.cel + (u.ssh.port ? ":" + u.ssh.port : "")) : "—",
            tablica(u.klucze).map((k, i) => h("span", { klasa: "connectivity-druga-linia mono", klucz: "k|" + u.jednostka + "|" + i }, k))] },
          restarty: u.restarty === null || u.restarty === undefined ? "—" : String(u.restarty),
          akcja: connectivityRestartAllowed(u) ? przyciskAkcji({
            klucz: "connectivity|restart|" + u.jednostka, tekst: "Uruchom ponownie", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
            etykietaDostepna: "Uruchom ponownie " + u.jednostka, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Zatrzymuje jednostkę i uruchamia ją od nowa po potwierdzeniu; potem sprawdza, że działa.",
            dziala: () => tunnelUnitRestart(server, u),
          }) : null,
        },
      };
    }),
    pusty: "Na serwerze " + server + " nie ma jednostek tunelu SSH (nazwa z „tunnel” albo „autossh”). Tunel między serwerami to WireGuard — jest na karcie „Tunel WireGuard”.",
  }));
}

function tunnelProcessesBlock(data, server) {
  const processes = tablica(data.procesy);
  const error = data.procesy_blad ? komunikat("uwaga", "Nie udało się odczytać procesów: " + String(data.procesy_blad).replace(/\.$/, "") + ".") : null;
  return blok({ klucz: "tunel-procesy", tytul: "Przekierowania i połączenia ssh", klasaTytulu: "k-tytul-karty", podtytul: "Działające procesy ssh i autossh z przekierowaniem portów (-L, -R, -D) albo bez polecenia (-N). Zwykłe sesje i terminale są pominięte." },
  error, tabela({
    id: "connectivity-tabela-procesow", rejestr: "connectivityProcesy", etykieta: "Procesy ssh z przekierowaniami na serwerze " + server, zaznaczanie: false,
    kolumny: [{ id: "pid", naglowek: "Proces", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "konto", naglowek: "Konto", priorytet: 3 }, { id: "cel", naglowek: "Cel i przekierowania" }, { id: "od", naglowek: "Od", priorytet: 3 }],
    wiersze: tablica(processes).map((p) => ({
      klucz: String(p.pid),
      komorki: {
        pid: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, "PID " + p.pid), h("span", { klasa: "connectivity-druga-linia" }, p.program)] },
        rodzaj: p.rodzaj === "przekierowanie" ? "przekierowanie portów" : "połączenie trwałe",
        konto: p.konto || "—",
        cel: { tresc: [p.cel ? h("span", { klasa: "mono connectivity-adres" }, (p.uzytkownik ? p.uzytkownik + "@" : "") + p.cel + (p.port ? ":" + p.port : "")) : "—", tunnelForwards(p.przekierowania, "connectivity|pp|" + p.pid)] },
        od: { tresc: [p.start ? czasZWiekiem(p.start) : "—", p.jednostka ? h("span", { klasa: "connectivity-druga-linia", klucz: "pj|" + p.pid }, linkWiersza(p.jednostka, adresUslugi(server, p.jednostka))) : null] },
      },
    })),
    pusty: "Na serwerze " + server + " nie działa żaden proces ssh z przekierowaniem portów ani połączenie trwałe (-N).",
  }));
}

function tunnelKeysTab(data) {
  const keys = data.klucze && data.klucze.dostepne === false ? null : tablica(data.klucze && data.klucze.klucze);
  if (keys === null) return [komunikat("uwaga", "Nie udało się odczytać kluczy: " + String(data.klucze.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")];
  const problems = tablica(data.klucze && data.klucze.problemy);
  return [
    ...problems.map((p, i) => h("div", { klucz: "connectivity|klucze|problem|" + i }, komunikat("uwaga", p))),
    blok({ klucz: "tunel-klucze", tytul: "Klucze SSH połączeń", klasaTytulu: "k-tytul-karty", podtytul: "Ścieżki i odciski kluczy używanych przez połączenia tego serwera. Treść kluczy prywatnych nie jest odczytywana ani pokazywana." },
      tabela({
        id: "connectivity-tabela-kluczy", rejestr: "connectivityKlucze", etykieta: "Klucze SSH połączeń", zaznaczanie: false,
        kolumny: [{ id: "sciezka", naglowek: "Klucz", glowna: true }, { id: "odcisk", naglowek: "Odcisk", priorytet: 2 }, { id: "prawa", naglowek: "Prawa", priorytet: 3 }, { id: "uzycie", naglowek: "Używany przez" }, { id: "stan", naglowek: "Stan" }],
        wiersze: keys.map((k) => {
          const ocena = connectivityKeyTone(k);
          return {
            klucz: k.sciezka,
            komorki: {
              sciezka: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza mono connectivity-adres" }, k.sciezka), k.typ ? h("span", { klasa: "connectivity-druga-linia" }, k.typ + (k.komentarz ? " · " + k.komentarz : "")) : null] },
              odcisk: { tresc: k.odcisk ? h("span", { klasa: "mono connectivity-adres" }, k.odcisk) : "—" },
              prawa: k.prawa ? (k.prawa + (k.wlasciciel ? " · " + k.wlasciciel : "")) : "—",
              uzycie: { tresc: connectivityList(tablica(k.uzycia), "connectivity|uzycie|" + k.sciezka) || "—" },
              stan: { tresc: [connectivityTone(ocena.text, ocena.tone), connectivityList(tablica(k.uwagi), "connectivity|uwagi|" + k.sciezka)] },
            },
          };
        }),
        pusty: "Ustawienia połączeń tego serwera nie wskazują żadnych plików kluczy.",
      })),
  ];
}

function tunnelComputerTab(data) {
  const c = data.komputer;
  if (c && c.dostepne === false) return [komunikat("uwaga", "Nie udało się sprawdzić komputera: " + String(c.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")];
  if (!c || c.skonfigurowany === false) return [pustyKomunikat("Komputer właściciela nie jest w ustawieniach tunelu tego serwera.", "info")];
  const state = connectivityPeerState({ stan: c.stan_tunelu });
  return [
    blok({ klucz: "tunel-komputer", tytul: "Komputer Danaco Official w tunelu", klasaTytulu: "k-tytul-karty", podtytul: c.uwaga },
      connectivityFacts([["Adres w tunelu", c.adres, "mono"], ["Uzgodnienie WireGuard", c.uzgodnienie ? czasZWiekiem(c.uzgodnienie) : "nie było"], ["Stan", state.text],
        ["Opóźnienie", connectivityLatency({ adres: c.adres, opoznienie_ms: c.opoznienie_ms }).text]], "connectivity|komputer")),
    blok({ klucz: "tunel-porty", tytul: "Porty i przekierowania komputera", klasaTytulu: "k-tytul-karty",
      podtytul: "Połączenie TCP z tego serwera przez tunel. Przekierowania portów (netsh portproxy) są na komputerze — ta strona ich tylko sprawdza." },
    tabela({
      id: "connectivity-tabela-portow", rejestr: "connectivityPorty", etykieta: "Porty komputera w tunelu", zaznaczanie: false,
      kolumny: [{ id: "port", naglowek: "Port", glowna: true, liczba: true }, { id: "opis", naglowek: "Do czego" }, { id: "przekierowanie", naglowek: "Przekierowanie na", priorytet: 3 }, { id: "stan", naglowek: "Stan" }],
      wiersze: tablica(c.porty).map((p) => ({
        klucz: String(p.port),
        komorki: {
          port: String(p.port), opis: p.opis, przekierowanie: p.przekierowanie_na ? { tresc: h("span", { klasa: "mono connectivity-adres" }, p.przekierowanie_na) } : "—",
          stan: { tresc: p.otwarty ? connectivityTone("Odpowiada", "ok", p.czas_ms ? p.czas_ms + " ms" : null) : connectivityTone("Nie odpowiada", "uwaga", p.powod || null) },
        },
      })),
      pusty: "Brak portów do sprawdzenia.",
    })),
  ];
}

function tunnelTestTab(server) {
  const w = wynikTestuPolaczen(server);
  if (!w.pobrano && !w.trwa) testujPolaczenia(server, false);
  const wanted = tablica(w.dane && w.dane.polaczenia).filter((p) => p.id === "tunel" || p.id === "komputer" || String(p.id).startsWith("ssh:") || String(p.id).startsWith("siec:"));
  return [
    blok({ klucz: "tunel-test", tytul: "Test połączeń tunelu", klasaTytulu: "k-tytul-karty",
      podtytul: "Wyniki testu z modułu Połączenia (SSH, sieć prywatna, tunel i komputer). Ten sam test, bez kopii: naprawa i pozostałe połączenia są w obszarze Połączenia." + (w.dane && w.dane.sprawdzono ? " Sprawdzono: " + dataGodzina(w.dane.sprawdzono) + "." : ""),
      akcja: przyciskAkcji({ klucz: "connectivity|testuj", tekst: w.trwa ? "Testuję…" : "Testuj ponownie", ikona: "odswiez", maly: false, wariant: "przycisk-obrys", dostepna: !w.trwa, powodBlokady: "Test właśnie trwa.",
        opis: "Sprawdza połączenia tego serwera od nowa. Niczego nie zmienia i nie trafia do dziennika napraw.", dziala: () => testujPolaczenia(server, true) }) },
    w.blad ? komunikat("krytyczne", "Test się nie udał: " + w.blad) : null,
    w.trwa && !wanted.length ? ladowanie("Testuję połączenia serwera " + server + "…", "connectivity|test|ladowanie") : tabela({
      id: "connectivity-tabela-testu", rejestr: "connectivityTest", etykieta: "Test połączeń tunelu serwera " + server, zaznaczanie: false,
      kolumny: [{ id: "polaczenie", naglowek: "Połączenie", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "wynik", naglowek: "Wynik", priorytet: 2 }, { id: "czas", naglowek: "Czas", priorytet: 4, liczba: true }],
      wiersze: wanted.map((p) => ({
        klucz: p.id,
        komorki: {
          polaczenie: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, p.nazwa), h("span", { klasa: "connectivity-druga-linia mono" }, p.cel)] },
          stan: { tresc: p.stan === "ok" ? connectivityTone("Działa", "ok") : connectivityTone(p.stan === "uwaga" ? "Nie odpowiada" : "Nie działa", p.stan === "uwaga" ? "uwaga" : "krytyczne", p.rada || null) },
          wynik: p.wynik, czas: Number.isFinite(p.czas_ms) ? Math.round(p.czas_ms) + " ms" : null,
        },
      })),
      pusty: "Test nie zwrócił połączeń tunelu dla tego serwera.",
    })),
    h("p", { klasa: "connectivity-dalej", klucz: "connectivity|test|dalej" }, h("a", { klasa: "link-strzalka", href: adresObszaru(server, "polaczenia") }, "Wszystkie połączenia i naprawa")),
  ];
}

export function tunnelView(t) {
  const server = t.serwer;
  const tab = connectivityTab(t, CONNECTIVITY_TUNNEL_TABS);
  const connected = connectivityConnected();
  const resource = connectivityResource("tunnel", server);
  if (connected) { connectivityLoad("tunnel", server, false); connectivityLoadHistory(server, false); }
  const ctx = kontekstSerwera(server);
  const data = resource.data;
  const wg = data && data.wireguard && typeof data.wireguard === "object" ? data.wireguard : null;
  const summary = connectivityTunnelSummary(wg);
  const base = {
    kicker: nadtytulStanu(t), h1: "Tunel SSH", lead: "Tunel WireGuard między serwerami, tunele i przekierowania SSH, klucze połączeń i komputer właściciela. Zmiany tylko przez okno potwierdzenia.",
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
  const waiting = tab === "test" ? null : connectivityWaiting(resource, "dane tunelu", () => connectivityLoad("tunnel", server, true), "connectivity|tunel");
  let content;
  if (waiting) content = [waiting];
  else if (tab === "test") content = tunnelTestTab(server);
  else if (tab === "wireguard") content = tunnelWireguardTab(data, server, resource);
  else if (tab === "ssh") content = [tunnelUnitsBlock(data, server, ctx), tunnelProcessesBlock(data, server)];
  else if (tab === "klucze") content = tunnelKeysTab(data);
  else content = tunnelComputerTab(data);
  return Object.assign(base, { tresc: [h("div", { klasa: "connectivity-tresc", klucz: "connectivity|tunel|" + tab }, [resource.error && data ? komunikat("uwaga", "Ostatni odczyt się nie udał: " + resource.error.text + " Pokazuję poprzednie dane.") : null].concat(content))] });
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

function terminalsBulkActions() {
  return [{
    id: "zamknij", tekst: "Zamknij", niszczaca: true, tytul: "Zamknąć zaznaczone terminale?", pytanie: "Zamknąć terminale", przycisk: "Zamknij", ryzyko: "srednie",
    opis: "Zamyka zaznaczone terminale po jednym potwierdzeniu: każdy dostaje sygnał zakończenia, a potem usługa sprawdza, że jego jednostka nie działa.",
    coSieStanie: ["Powłoka każdego terminala dostanie sygnał zakończenia, a procesy zostawione w tle zostaną zakończone.", "Niezapisana praca w tych terminalach przepadnie."],
    cofniecie: "Nie. Zamkniętych terminali nie da się wznowić; nowe otworzysz z listy.",
    dostepnaDla: (el) => (connectivityTerminalCloseable(el.dane) ? true : "Ten terminal już się zamyka albo jest zakończony."),
    wykonaj: (el) => wykonajNaprawe(el.dane.serwer, CONNECTIVITY_ACTIONS.closeTerminal, { id: el.dane.id }),
    poZakonczeniu: () => connectivityReloadAll("terminals", terminalsServers()),
  }];
}

function terminalsFilterBar(t, servers, rowCount, totalCount) {
  const q = (t.parametry && t.parametry.q) || "";
  const setQuery = (value) => { zmienParametryAdresu({ q: value || null }); odswiezWidok(); };
  return h("div", { klasa: "connectivity-filtry", klucz: "connectivity|filtry", rola: "search", "aria-label": "Filtry listy terminali" },
    h("div", { klasa: "connectivity-pole connectivity-pole-szukaj", klucz: "connectivity|filtr|q" }, h("span", { klasa: "connectivity-pole-etykieta" }, "Szukaj"),
      h("div", { klasa: "pole-szukaj-opakowanie", klucz: "connectivity|szukaj-opak" }, ikona("lupa"),
        h("input", { type: "search", klasa: "pole-szukaj", klucz: "connectivity|szukaj", placeholder: "Identyfikator, konto, serwer, urządzenie", "aria-label": "Szukaj terminala", wartosc: q, autocomplete: "off",
          opis: "Zawęża listę do terminali, których identyfikator, konto, serwer albo urządzenie zawierają wpisany tekst. Stan filtra jest w adresie strony.",
          oninput: (e) => setQuery(e.target.value.slice(0, 100)) }))),
    h("label", { klasa: "connectivity-pole", klucz: "connectivity|filtr|serwer" }, h("span", { klasa: "connectivity-pole-etykieta" }, "Serwer"),
      h("select", { klasa: "filtry-lista", klucz: "connectivity|wybor-serwera", "aria-label": "Serwer terminala", opis: "Pokazuje terminale, które działają na wybranym serwerze albo na nim pracują.",
        onchange: (e) => { connectivityView.server = e.target.value; odswiezWidok(); } },
      [["wszystkie", "Wszystkie"]].concat(servers.map((s) => [s, s])).map(([v, tekst]) => h("option", { value: v, selected: v === connectivityView.server ? true : null, klucz: "connectivity|opcja-serwera|" + v }, tekst)))),
    h("label", { klasa: "connectivity-pole", klucz: "connectivity|filtr|sort" }, h("span", { klasa: "connectivity-pole-etykieta" }, "Kolejność"),
      h("select", { klasa: "filtry-lista", klucz: "connectivity|wybor-sortowania", "aria-label": "Kolejność terminali", opis: "Zmienia kolejność wierszy listy.",
        onchange: (e) => { connectivityView.sort = e.target.value; odswiezWidok(); } },
      CONNECTIVITY_SORTS.map(([v, tekst]) => h("option", { value: v, selected: v === connectivityView.sort ? true : null, klucz: "connectivity|opcja-sortu|" + v }, tekst)))),
    q || connectivityView.server !== "wszystkie" ? h("button", { type: "button", klasa: "filtry-wyczysc", klucz: "connectivity|wyczysc", opis: "Usuwa filtry listy terminali.",
      onclick: () => { connectivityView.server = "wszystkie"; setQuery(""); } }, "Wyczyść") : null,
    h("span", { klasa: "connectivity-licznik", "aria-live": "polite", klucz: "connectivity|licznik" }, rowCount === totalCount ? ilosc(totalCount, "terminal", "terminale", "terminali") : rowCount + " z " + totalCount));
}

function terminalsPanel(row) {
  const state = connectivityTerminalState(row);
  const address = zParametrami(routeAddress("terminals"), { q: null, panel: null });
  return blok({ klucz: "terminale-panel", tytul: "Terminal " + row.id_krotki, klasaTytulu: "k-tytul-karty", podtytul: state.hint,
    akcja: h("span", { klasa: "connectivity-przyciski", klucz: "connectivity|panel|przyciski" },
      connectivityTerminalCloseable(row) ? przyciskAkcji({ klucz: "connectivity|panel|zamknij", tekst: "Zamknij terminal", maly: true, wariant: "przycisk-niebezpieczny", dostepna: !kontekstSerwera(row.serwer).blokada,
        powodBlokady: kontekstSerwera(row.serwer).blokada, opis: "Zamyka ten terminal po potwierdzeniu.", dziala: () => otworzOknoAkcji(terminalsCloseContext(row)) }) : null,
      h("a", { klasa: "przycisk przycisk-obrys przycisk-maly", href: address, klucz: "connectivity|panel|zwin" }, "Zamknij podgląd")) },
  connectivityFacts([
    ["Identyfikator", row.id, "mono"], ["Jednostka systemd", row.jednostka, "mono"], ["Serwer z jednostką", row.serwer], ["Serwer docelowy", row.cel], ["Rodzaj", row.typ === "zdalny" ? "ssh do drugiego serwera" : "konsola na tym serwerze"],
    ["Konto", row.konto], ["Stan", state.text + (row.powod ? " (" + row.powod + ")" : "")], ["Otwarty", Number.isFinite(row.czas_s) ? wiek(row.czas_s) + " temu" : null],
    ["Bez wpisywania i wyjścia", Number.isFinite(row.bezczynny_s) ? wiek(row.bezczynny_s) : null], ["Strona czyta wyjście", row.polaczony === null || row.polaczony === undefined ? null : (row.polaczony ? "tak" : "nie")],
    ["Urządzenie", row.urzadzenie], ["Zlecone z adresu", row.zrodlo_zlecenia, "mono"], ["Procesy w jednostce", Number.isFinite(row.procesy) ? String(row.procesy) : null],
  ], "connectivity|panel|fakty"));
}

function terminalsTable(rows) {
  return tabela({
    id: "connectivity-tabela-terminali", rejestr: "connectivityTerminale", etykieta: "Terminale Diagnostic na obu serwerach",
    zaznaczanie: { nazwa: "terminale", akcje: terminalsBulkActions(), dostepny: (t) => (connectivityTerminalCloseable(t) ? true : "Ten terminal już się zamyka albo jest zakończony."), etykieta: (t) => t.id_krotki + " (" + t.cel + ")" },
    kolumny: [{ id: "terminal", naglowek: "Terminal", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 3 }, { id: "cel", naglowek: "Cel", priorytet: 2 }, { id: "konto", naglowek: "Konto", priorytet: 3 },
      { id: "stan", naglowek: "Stan" }, { id: "czas", naglowek: "Otwarty", priorytet: 2 }, { id: "bezczynnosc", naglowek: "Bezczynny", priorytet: 4 }, { id: "urzadzenie", naglowek: "Urządzenie", priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze: rows.map((t) => {
      const s = connectivityTerminalState(t);
      const ctx = kontekstSerwera(t.serwer);
      return {
        klucz: t.klucz, dane: t,
        komorki: {
          terminal: { tresc: [linkWiersza(t.id_krotki, zParametrami(routeAddress("terminals"), { panel: t.klucz }), "Pokazuje szczegóły terminala poniżej listy."),
            h("span", { klasa: "connectivity-druga-linia" }, t.typ === "zdalny" ? "ssh do drugiego serwera" : "konsola lokalna")] },
          serwer: t.serwer, cel: t.cel, konto: t.konto || "—",
          stan: { tresc: connectivityTone(s.text, s.tone, s.hint) },
          czas: Number.isFinite(t.czas_s) ? wiek(t.czas_s) : "—", bezczynnosc: Number.isFinite(t.bezczynny_s) ? wiek(t.bezczynny_s) : "—", urzadzenie: t.urzadzenie || "—",
          akcja: connectivityTerminalCloseable(t) ? przyciskAkcji({
            klucz: "connectivity|zamknij|" + t.klucz, tekst: "Zamknij", maly: true, wSiatce: true, wariant: "przycisk-niebezpieczny", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
            etykietaDostepna: "Zamknij terminal " + t.id_krotki, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Zamyka ten terminal po potwierdzeniu.", dziala: () => otworzOknoAkcji(terminalsCloseContext(t)),
          }) : null,
        },
      };
    }),
    pusty: "Żaden terminal nie jest teraz otwarty. Otwórz nowy przyciskiem „Nowy terminal”.",
  });
}

function terminalsListTab(t, servers, results) {
  const all = connectivityTerminalRows(results);
  const q = (t.parametry && t.parametry.q) || "";
  const rows = connectivitySortTerminals(connectivityFilterTerminals(all, { text: q, server: connectivityView.server }), connectivityView.sort);
  const panelKey = t.parametry && t.parametry.panel && t.parametry.panel.length <= CONNECTIVITY_MAX_PANEL_LENGTH ? t.parametry.panel : null;
  const panelRow = panelKey ? all.find((r) => r.klucz === panelKey) : null;
  const limits = servers.map((s) => results[s] && results[s].data && results[s].data.limity).find(Boolean);
  const notes = servers.filter((s) => results[s] && results[s].data && results[s].data.terminale_blad).map((s) => komunikat("uwaga", "Serwer " + s + ": nie udało się odczytać terminali — " + results[s].data.terminale_blad));
  return [
    ...notes,
    blok({ klucz: "terminale-lista", tytul: "Terminale Diagnostic", klasaTytulu: "k-tytul-karty",
      podtytul: "Terminale otwarte przez Diagnostic na obu serwerach: z pamięci usługi, którą oglądasz, i z jednostek systemd drugiego serwera." + (limits ? " Limit: " + limits.na_sesje + " na sesję logowania, " + limits.ogolem + " ogółem; po " + Math.round(limits.bezczynnosc_s / 60) + " min bez ruchu terminal zamyka się sam." : "") },
    terminalsFilterBar(t, servers, rows.length, all.length), terminalsTable(rows)),
    panelKey && !panelRow ? komunikat("info", "Terminala z podglądu już nie ma na liście. Mógł się zamknąć.") : null,
    panelRow ? terminalsPanel(panelRow) : null,
  ];
}

function terminalsMultiplexersTab(servers, results) {
  const rows = connectivityMultiplexerRows(results);
  const reachable = servers.filter((s) => results[s] && results[s].data);
  const notes = reachable.map((s) => results[s].data.multipleksery).filter((m) => m && m.dostepne === false).map((m, i) => h("div", { klucz: "connectivity|multi|blad|" + i }, komunikat("uwaga", "Nie udało się odczytać sesji: " + String(m.powod || "źródło nie odpowiada").replace(/\.$/, "") + ".")));
  return [
    ...notes,
    blok({ klucz: "terminale-multipleksery", tytul: "Sesje tmux i screen kont", klasaTytulu: "k-tytul-karty",
      podtytul: "Wykaz sesji kont serwera, na których działa serwer tmux albo screen. Strona tylko wymienia sesje (tmux list-sessions, screen -ls): nie podłącza się do nich, nie wysyła znaków i niczego w nich nie zmienia." },
    tabela({
      id: "connectivity-tabela-multiplekserow", rejestr: "connectivityMultipleksery", etykieta: "Sesje tmux i screen", zaznaczanie: false,
      kolumny: [{ id: "serwer", naglowek: "Serwer", glowna: true }, { id: "konto", naglowek: "Konto" }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "sesja", naglowek: "Sesja" }, { id: "okna", naglowek: "Okna", priorytet: 3, liczba: true },
        { id: "utworzono", naglowek: "Utworzona", priorytet: 3 }, { id: "stan", naglowek: "Stan" }],
      wiersze: rows.map((r) => ({
        klucz: r.klucz,
        komorki: {
          serwer: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, r.serwer) }, konto: r.konto, rodzaj: r.rodzaj,
          sesja: r.nazwa ? { tresc: h("span", { klasa: "mono" }, r.nazwa) } : (r.dostep ? "brak sesji" : "brak dostępu: " + (r.powod || "odmowa")),
          okna: r.okna === null || r.okna === undefined ? "—" : String(r.okna),
          utworzono: r.utworzono ? { tresc: r.utworzono.includes("Z") ? czasZWiekiem(r.utworzono) : r.utworzono } : "—",
          stan: { tresc: r.nazwa ? (r.podlaczona ? connectivityTone("Podłączona", "info", "Ktoś jest teraz podłączony do tej sesji.") : connectivityTone("Odłączona", "neutralna", "Sesja działa w tle, nikt nie jest podłączony."))
            : (r.dostep ? connectivityTone("Bez sesji", "neutralna") : connectivityTone("Brak dostępu", "uwaga", r.powod || null)) },
        },
      })),
      pusty: "Na obu serwerach nie działa serwer tmux ani screen kont z powłoką logowania.",
    })),
  ];
}

export function terminalsView(t) {
  const tab = connectivityTab(t, CONNECTIVITY_TERMINAL_TABS);
  const connected = connectivityConnected();
  const servers = terminalsServers();
  const results = {};
  for (const s of servers) {
    results[s] = connectivityResource("terminals", s);
    if (connected && terminalsReachable(s)) connectivityLoad("terminals", s, false);
  }
  const defaultServer = servers.find((s) => terminalsReachable(s)) || servers[0] || null;
  const base = {
    kicker: nadtytulStanu(t), h1: "Terminale", lead: "Terminale otwarte przez Diagnostic na obu serwerach, sesje tmux i screen kont oraz zamykanie terminali. Nowy terminal otwiera się na wybranym serwerze.",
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
  const waiting = servers.length && servers.every((s) => data[s].data === null)
    ? connectivityWaiting(servers.map((s) => data[s]).find((r) => !r.error) || data[servers[0]], "listę terminali", () => connectivityReloadAll("terminals", servers), "connectivity|terminale") : null;
  const failed = servers.filter((s) => data[s].error && data[s].data === null && !waiting).map((s) => h("div", { klucz: "connectivity|blad|" + s }, bladPobierania("Serwer " + s + ": " + data[s].error.text, () => connectivityLoad("terminals", s, true), "connectivity|blad-serwera|" + s)));
  const unreachable = servers.filter((s) => !terminalsReachable(s)).map((s) => h("div", { klucz: "connectivity|niedostepny|" + s }, komunikat("uwaga", "Serwer " + s + " nie odpowiada, więc jego terminali nie widać.")));
  const content = waiting ? [waiting] : [...unreachable, ...failed, ...(tab === "terminale" ? terminalsListTab(t, servers, data) : terminalsMultiplexersTab(servers, data))];
  return Object.assign(base, { tresc: [h("div", { klasa: "connectivity-tresc", klucz: "connectivity|terminale|" + tab }, content)] });
}
