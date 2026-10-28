/* ---------- Łączność: dane widoków „Tunel SSH” i „Terminale” bez DOM (stany, filtry, sortowanie, spłaszczanie odpowiedzi serwerów) ----------
   Moduł nie importuje niczego z programu głównego, więc działa w testach Node (`tests/js_models/connectivity-model.test.mjs`). */
export const CONNECTIVITY_TUNNEL_TABS = ["wireguard", "ssh", "klucze", "komputer", "test"];
export const CONNECTIVITY_TERMINAL_TABS = ["terminale", "multipleksery"];
export const CONNECTIVITY_SORTS = [["najstarsze", "Najstarsze"], ["najnowsze", "Najnowsze"], ["serwer", "Serwer"], ["konto", "Konto"], ["bezczynnosc", "Bezczynność"]];

const CONNECTIVITY_PEER_STATES = {
  ok: { tone: "ok", text: "Połączony", hint: "Uzgodnienie WireGuard jest świeże." },
  stare: { tone: "uwaga", text: "Uzgodnienie stare", hint: "Ostatnie uzgodnienie jest starsze niż próg ostrzeżenia; ruch może jeszcze iść, ale tunel wymaga uwagi." },
  brak: { tone: "krytyczne", text: "Brak połączenia", hint: "Peer nie uzgodnił połączenia albo nie ma go w interfejsie." },
};

export function connectivityPeerState(peer) {
  return CONNECTIVITY_PEER_STATES[peer && peer.stan] || CONNECTIVITY_PEER_STATES.brak;
}

export function connectivityDecimal(value, digits) {
  return Number.isFinite(value) ? value.toFixed(digits === undefined ? 1 : digits).replace(".", ",") : null;
}

/* Opóźnienie i strata peera: „2,0 ms”, „2,0 ms · strata 33 %” albo „brak odpowiedzi”. */
export function connectivityLatency(peer) {
  if (!peer || peer.adres === null || peer.adres === undefined) return { tone: "neutralna", text: "nie dotyczy" };
  const loss = Number.isFinite(peer.strata_proc) ? peer.strata_proc : null;
  if (!Number.isFinite(peer.opoznienie_ms)) return { tone: loss === null ? "neutralna" : "krytyczne", text: loss === null ? "nie zmierzono" : "brak odpowiedzi" };
  const base = connectivityDecimal(peer.opoznienie_ms, peer.opoznienie_ms < 10 ? 1 : 0) + " ms";
  if (loss) return { tone: "uwaga", text: base + " · strata " + connectivityDecimal(loss, 0) + " %" };
  return { tone: peer.opoznienie_ms > 50 ? "uwaga" : "ok", text: base };
}

export function connectivityForwardText(forward) {
  const kinds = { L: "lokalne", R: "zdalne", D: "SOCKS" };
  return (kinds[forward && forward.rodzaj] || "przekierowanie") + " " + String((forward && forward.specyfikacja) || "");
}

/* Stan jednostki tunelu w słowniku plakietek strony (to samo co `STANY_USLUG`). */
export function connectivityUnitState(unit) {
  const states = { dziala: ["ok", "Działa"], zatrzymana: ["neutralna", "Zatrzymana"], awaria: ["krytyczne", "Błąd"], uruchamia: ["info", "Uruchamia się"], zatrzymuje: ["info", "Zatrzymuje się"] };
  return states[unit && unit.stan] || ["neutralna", String((unit && unit.stan) || "nieznany")];
}

export function connectivityRestartAllowed(unit) {
  return !!unit && unit.restart_dozwolony === true && typeof unit.jednostka === "string";
}

/* Ogólna ocena tunelu do statystyk: liczba peerów w normie i najgorszy stan. */
export function connectivityTunnelSummary(wireguard) {
  const peers = wireguard && Array.isArray(wireguard.peery) ? wireguard.peery : [];
  const ok = peers.filter((p) => p.stan === "ok").length;
  const worst = peers.some((p) => p.stan === "brak") ? "brak" : (peers.some((p) => p.stan === "stare") ? "stare" : (peers.length ? "ok" : "brak"));
  return { total: peers.length, ok, worst, tone: wireguard && wireguard.skonfigurowany === false ? "neutralna" : CONNECTIVITY_PEER_STATES[worst].tone };
}

export function connectivityKeyTone(key) {
  if (!key || key.istnieje === false) return { tone: "krytyczne", text: "Brak pliku" };
  if (!key.odcisk) return { tone: "uwaga", text: "Bez odcisku" };
  if (Array.isArray(key.uwagi) && key.uwagi.length) return { tone: "uwaga", text: "Do sprawdzenia" };
  return { tone: "ok", text: "W porządku" };
}

/* ---------- Restart tunelu: rzetelny stan ----------
   Wynik restartu zapisuje usługa (wpis dziennika akcji `uruchom-ponownie-tunel`: „ok”, odmowa albo błąd z komunikatem); strona dodaje do niego osobny odczyt tunelu po restarcie,
   więc „powodzenie” akcji bez skutku (tunel nadal bez uzgodnienia) jest widoczne od razu. */
export function connectivityRepairEntries(data) {
  const list = data && Array.isArray(data.wpisy) ? data.wpisy : [];
  return list.filter((w) => w && typeof w === "object" && w.akcja === "uruchom-ponownie-tunel").map((w) => {
    const result = String(w.wynik || "");
    return {
      at: typeof w.czas === "string" ? w.czas : null, tone: result === "ok" ? "ok" : (result === "czesciowo" ? "uwaga" : "krytyczne"),
      text: result === "ok" ? "Udany" : (result === "czesciowo" ? "Częściowy" : "Nieudany"), detail: typeof w.komunikat === "string" && w.komunikat ? w.komunikat : null, raw: result,
    };
  });
}

/* Werdykt odczytu po restarcie: tylko odczyt zrobiony po restarcie (`fetchedAt` nie wcześniejszy niż restart) może powiedzieć, że tunel działa. */
export function connectivityRepairVerdict(repair, wireguard, fetchedAt) {
  if (!repair || !fetchedAt || fetchedAt < repair.at) return null;
  if (wireguard && wireguard.jest === true && wireguard.poziom === "ok") return { tone: "ok", text: "Odczyt po restarcie potwierdza, że tunel działa: każdy peer ma świeże uzgodnienie." };
  const reason = wireguard && typeof wireguard.tekst === "string" && wireguard.tekst ? ": " + wireguard.tekst : "";
  return { tone: "uwaga", text: "Restart zgłosił powodzenie, ale odczyt po nim pokazuje, że tunel nadal nie jest w normie" + reason + ". Sprawdź kartę „Test połączeń” i historię restartów." };
}

/* ---------- Terminale ---------- */
export function connectivityTerminalState(t) {
  if (!t) return { tone: "neutralna", text: "Nieznany", hint: "" };
  if (t.stan === "zakonczony") return { tone: "neutralna", text: "Zakończony", hint: "Terminal zakończył pracę; wpis znika z listy po chwili." };
  if (t.stan === "zamykany") return { tone: "info", text: "Zamyka się", hint: "Powłoka dostała sygnał zakończenia." };
  if (t.pochodzenie && t.pochodzenie !== "usluga") {
    const hints = { osierocona: "Jednostka działa, ale ta usługa jej nie zna (po restarcie usługi).", "inna-usluga": "Jednostka należy do innej usługi diagnostyki (inny port).", jednostka: "Jednostka systemd bez wpisu w pamięci usługi tego procesu." };
    return { tone: "uwaga", text: "Tylko jednostka", hint: hints[t.pochodzenie] || hints.jednostka };
  }
  if (t.polaczony === false) return { tone: "info", text: "Bez strony", hint: "Żadna strona nie czyta wyjścia tego terminala; zamknie się po krótkiej chwili bez połączenia." };
  return { tone: "ok", text: "Działa", hint: "Powłoka działa, a strona czyta jej wyjście." };
}

/* Wiersze listy terminali z odpowiedzi obu serwerów (`/api/connectivity/terminals`): klucz = serwer + id; wpisy bez id i obce typy pomijane. */
export function connectivityTerminalRows(results) {
  const rows = [];
  for (const [server, result] of Object.entries(results || {})) {
    const list = result && result.data && Array.isArray(result.data.terminale) ? result.data.terminale : [];
    for (const t of list) {
      if (!t || typeof t !== "object" || typeof t.id !== "string" || !t.id) continue;
      rows.push(Object.assign({}, t, { serwer: typeof t.serwer === "string" ? t.serwer : server, klucz: server + "|" + t.id }));
    }
  }
  return rows;
}

export function connectivityFilterTerminals(rows, filter) {
  const text = String((filter && filter.text) || "").trim().toLowerCase();
  const server = filter && filter.server && filter.server !== "wszystkie" ? filter.server : null;
  return rows.filter((t) => {
    if (server && t.serwer !== server && t.cel !== server) return false;
    if (!text) return true;
    return [t.id, t.id_krotki, t.serwer, t.cel, t.konto, t.urzadzenie, t.jednostka, t.typ, t.stan].some((v) => typeof v === "string" && v.toLowerCase().includes(text));
  });
}

export function connectivitySortTerminals(rows, sort) {
  const age = (t) => (Number.isFinite(t.czas_s) ? t.czas_s : -1);
  const idle = (t) => (Number.isFinite(t.bezczynny_s) ? t.bezczynny_s : -1);
  const text = (a, b) => String(a || "").localeCompare(String(b || ""), "pl");
  const order = {
    najstarsze: (a, b) => age(b) - age(a), najnowsze: (a, b) => age(a) - age(b), serwer: (a, b) => text(a.serwer, b.serwer) || text(a.cel, b.cel) || age(b) - age(a),
    konto: (a, b) => text(a.konto, b.konto) || age(b) - age(a), bezczynnosc: (a, b) => idle(b) - idle(a),
  };
  return rows.slice().sort(order[sort] || order.najstarsze);
}

export function connectivityTerminalCounts(rows) {
  const open = rows.filter((t) => t.stan === "dziala");
  return { all: rows.length, open: open.length, closing: rows.filter((t) => t.stan === "zamykany").length, remote: open.filter((t) => t.typ === "zdalny").length, unit: rows.filter((t) => t.pochodzenie && t.pochodzenie !== "usluga").length };
}

export function connectivityTerminalCloseable(t) {
  return !!t && t.mozna_zamknac === true && t.stan === "dziala" && typeof t.id === "string" && /^[0-9a-f]{32}$/.test(t.id);
}

/* ---------- tmux i screen ---------- */
export function connectivityMultiplexerRows(results) {
  const rows = [];
  for (const [server, result] of Object.entries(results || {})) {
    const accounts = result && result.data && result.data.multipleksery && Array.isArray(result.data.multipleksery.konta) ? result.data.multipleksery.konta : [];
    for (const account of accounts) {
      for (const kind of Array.isArray(account.serwery) ? account.serwery : []) {
        const sessions = Array.isArray(kind.sesje) ? kind.sesje : [];
        if (!sessions.length) rows.push({ klucz: [server, account.konto, kind.rodzaj, "-"].join("|"), serwer: server, konto: account.konto, rodzaj: kind.rodzaj, nazwa: null, dostep: kind.dostep !== false, powod: kind.powod || null });
        for (const s of sessions) {
          rows.push({ klucz: [server, account.konto, kind.rodzaj, s.nazwa].join("|"), serwer: server, konto: account.konto, rodzaj: kind.rodzaj, nazwa: s.nazwa, okna: s.okna === undefined ? null : s.okna,
            utworzono: s.utworzono || null, podlaczona: s.podlaczona === true, stan: s.stan || null, dostep: true, powod: null });
        }
      }
    }
  }
  return rows.sort((a, b) => a.serwer.localeCompare(b.serwer, "pl") || a.konto.localeCompare(b.konto, "pl") || a.rodzaj.localeCompare(b.rodzaj) || String(a.nazwa).localeCompare(String(b.nazwa), "pl"));
}

/* ---------- Odpowiedzi API ---------- */
/* Powód błędu odczytu w jednym zdaniu: komunikat usługi, a bez niego opis braku łączności. */
export function connectivityErrorText(response) {
  if (!response || response.siec === false) return "Usługa diagnostyki nie odpowiedziała.";
  const data = response.dane;
  if (data && typeof data.komunikat === "string" && data.komunikat) return data.komunikat;
  return "Odczyt nie powiódł się (kod " + (response.status || "brak") + ").";
}

export function connectivityIsStale(fetchedAt, now, maxAgeMs) {
  return !fetchedAt || now - fetchedAt >= maxAgeMs;
}
