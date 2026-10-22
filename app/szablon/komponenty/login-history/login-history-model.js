/* ---------- Historia logowań: dane widoku bez DOM (testy w `testy/modele_js/login-history-model.test.mjs`) ----------
   Filtry listy żyją w adresie strony po „?” (`usluga`, `wynik`, `okres`, `konto`, `adres`, `sort`, `strona`, `panel`); model zamienia je na parametry odczytu `logowania`
   i z powrotem, układa kolumny, etykiety i opisy zdarzeń oraz decyduje, czy dla adresu wolno przygotować blokadę w zaporze. Moduł niczego nie importuje.
   Pakiet na żądanie „login-history” skleja moduły w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „loginHistory”. */
export const LOGIN_HISTORY_READ = "logowania";
export const LOGIN_HISTORY_PAGE_SIZE = 50;

export const LOGIN_HISTORY_SERVICES = [
  { id: "dostep", label: "Logowania", description: "SSH, konsola i Diagnostic: kto uzyskał dostęp do serwera albo strony." },
  { id: "wszystkie", label: "Wszystkie", description: "Wszystkie źródła razem, także sudo i su." },
  { id: "ssh", label: "SSH", description: "Logowania przez SSH z dziennika systemu." },
  { id: "diagnostic", label: "Diagnostic", description: "Logowanie właściciela do strony i zmiany w profilu." },
  { id: "konsola", label: "Konsola", description: "Logowania na terminalach serwera (tty)." },
  { id: "sudo", label: "sudo", description: "Polecenia wykonane z uprawnieniami administratora." },
  { id: "su", label: "su", description: "Przełączenia na inne konto poleceniem su." },
];

export const LOGIN_HISTORY_RESULTS = [
  { id: "", label: "Wszystkie" },
  { id: "ok", label: "Udane" },
  { id: "failed", label: "Nieudane" },
  { id: "info", label: "Informacje" },
];

export const LOGIN_HISTORY_PERIODS = [
  { id: "1h", label: "1 godzina" },
  { id: "6h", label: "6 godzin" },
  { id: "24h", label: "24 godziny" },
  { id: "7d", label: "7 dni" },
  { id: "30d", label: "30 dni" },
];

export const LOGIN_HISTORY_COLUMNS = [
  { id: "czas", label: "Czas" },
  { id: "usluga", label: "Usługa" },
  { id: "konto", label: "Konto" },
  { id: "metoda", label: "Metoda" },
  { id: "adres", label: "Adres" },
  { id: "wynik", label: "Wynik" },
];

const LOGIN_HISTORY_DEFAULT_SERVICE = "dostep";
const LOGIN_HISTORY_DEFAULT_PERIOD = "7d";
const LOGIN_HISTORY_DEFAULT_SORT = { field: "czas", descending: true };
const LOGIN_HISTORY_SERVICE_IDS = LOGIN_HISTORY_SERVICES.map((s) => s.id);
const LOGIN_HISTORY_PERIOD_IDS = LOGIN_HISTORY_PERIODS.map((p) => p.id);
const LOGIN_HISTORY_RESULT_IDS = ["ok", "failed", "info"];
const LOGIN_HISTORY_COLUMN_IDS = LOGIN_HISTORY_COLUMNS.map((c) => c.id);
const LOGIN_HISTORY_OWN_ADDRESS_REASON = "To adres własny (sieć prywatna, tunel, serwer Danaco albo adres właściciela): blokada odcięłaby własny dostęp.";
const LOGIN_HISTORY_COMMENT_MAX = 80;
const LOGIN_HISTORY_CONTROL_CHARS = /[\u0000-\u001f\u007f]/g;

/* Filtry z parametrów adresu (`t.parametry`): nieznane wartości wracają do domyślnych. */
export function loginHistoryFilters(params) {
  const p = params && typeof params === "object" ? params : {};
  const sort = typeof p.sort === "string" ? p.sort : "";
  const descending = sort ? sort.startsWith("-") : LOGIN_HISTORY_DEFAULT_SORT.descending;
  const field = sort ? sort.replace(/^-/, "") : LOGIN_HISTORY_DEFAULT_SORT.field;
  const page = Number.parseInt(p.strona, 10);
  return {
    service: LOGIN_HISTORY_SERVICE_IDS.includes(p.usluga) ? p.usluga : LOGIN_HISTORY_DEFAULT_SERVICE,
    result: LOGIN_HISTORY_RESULT_IDS.includes(p.wynik) ? p.wynik : "",
    period: LOGIN_HISTORY_PERIOD_IDS.includes(p.okres) ? p.okres : LOGIN_HISTORY_DEFAULT_PERIOD,
    account: typeof p.konto === "string" ? p.konto : "",
    address: typeof p.adres === "string" ? p.adres : "",
    sortField: LOGIN_HISTORY_COLUMN_IDS.includes(field) ? field : LOGIN_HISTORY_DEFAULT_SORT.field,
    descending: LOGIN_HISTORY_COLUMN_IDS.includes(field) ? descending : LOGIN_HISTORY_DEFAULT_SORT.descending,
    page: Number.isFinite(page) && page >= 1 ? Math.min(page, 10000) : 1,
    panel: typeof p.panel === "string" && p.panel ? p.panel : null,
  };
}

/* Parametry odczytu `logowania` dla filtrów. */
export function loginHistoryRequest(filters) {
  const request = {
    okres: filters.period, usluga: filters.service === "wszystkie" ? "" : filters.service, wynik: filters.result, konto: filters.account, adres: filters.address,
    sortuj: filters.sortField, kierunek: filters.descending ? "malejaco" : "rosnaco", strona: filters.page, na_stronie: LOGIN_HISTORY_PAGE_SIZE,
  };
  return request;
}

/* Parametry adresu dla filtrów: wartości domyślne nie trafiają do adresu. */
export function loginHistoryParams(filters) {
  const defaultSort = filters.sortField === LOGIN_HISTORY_DEFAULT_SORT.field && filters.descending === LOGIN_HISTORY_DEFAULT_SORT.descending;
  return {
    usluga: filters.service === LOGIN_HISTORY_DEFAULT_SERVICE ? null : filters.service,
    wynik: filters.result || null,
    okres: filters.period === LOGIN_HISTORY_DEFAULT_PERIOD ? null : filters.period,
    konto: filters.account || null,
    adres: filters.address || null,
    sort: defaultSort ? null : (filters.descending ? "-" : "") + filters.sortField,
    strona: filters.page > 1 ? String(filters.page) : null,
    panel: filters.panel,
  };
}

/* Zmiana filtra: każda zmiana poza stroną i panelem wraca na pierwszą stronę i zamyka panel szczegółów. */
export function loginHistoryChange(filters, change) {
  const next = Object.assign({}, filters, change);
  const pagingOnly = Object.keys(change).every((key) => key === "page" || key === "panel");
  if (!pagingOnly) Object.assign(next, { page: 1, panel: null });
  if (Object.keys(change).includes("page") && !Object.keys(change).includes("panel")) next.panel = null;
  return next;
}

/* Kolejność listy (liczy ją usługa) jako jedna wartość listy wyboru: „kolumna” rosnąco albo „-kolumna” malejąco (jak `?sort=` w adresie); czas domyślnie od najnowszych. */
export const LOGIN_HISTORY_ORDERS = [{ id: "-czas", label: "Czas: od najnowszych" }, { id: "czas", label: "Czas: od najstarszych" }]
  .concat(LOGIN_HISTORY_COLUMNS.filter((c) => c.id !== "czas").map((c) => ({ id: c.id, label: c.label + " (A–Z)" })), LOGIN_HISTORY_COLUMNS.filter((c) => c.id !== "czas").map((c) => ({ id: "-" + c.id, label: c.label + " (Z–A)" })));

export function loginHistoryOrder(filters) {
  return (filters.descending ? "-" : "") + filters.sortField;
}

/* Zmiana kolejności wraca na pierwszą stronę i zamyka panel; nieznana kolumna nic nie zmienia. */
export function loginHistoryOrderChange(filters, order) {
  const text = String(order);
  const column = text.replace(/^-/, "");
  if (!LOGIN_HISTORY_COLUMN_IDS.includes(column)) return filters;
  return loginHistoryChange(filters, { sortField: column, descending: text.startsWith("-") });
}

export function loginHistoryActiveFilters(filters) {
  const active = [];
  if (filters.service !== LOGIN_HISTORY_DEFAULT_SERVICE) active.push({ id: "service", text: "Usługa: " + loginHistoryServiceLabel(filters.service), reset: { service: LOGIN_HISTORY_DEFAULT_SERVICE } });
  if (filters.result) active.push({ id: "result", text: "Wynik: " + loginHistoryResultView(filters.result).text, reset: { result: "" } });
  if (filters.period !== LOGIN_HISTORY_DEFAULT_PERIOD) active.push({ id: "period", text: "Okres: " + (LOGIN_HISTORY_PERIODS.find((p) => p.id === filters.period) || { label: filters.period }).label, reset: { period: LOGIN_HISTORY_DEFAULT_PERIOD } });
  if (filters.account) active.push({ id: "account", text: "Konto: " + filters.account, reset: { account: "" } });
  if (filters.address) active.push({ id: "address", text: "Adres: " + filters.address, reset: { address: "" } });
  return active;
}

export function loginHistoryResourceKey(server, filters) {
  return server + "|" + JSON.stringify(loginHistoryRequest(filters));
}

export function loginHistoryServiceLabel(id) {
  return (LOGIN_HISTORY_SERVICES.find((s) => s.id === id) || { label: String(id) }).label;
}

const LOGIN_HISTORY_SERVICE_NAMES = { ssh: "SSH", diagnostic: "Diagnostic", konsola: "Konsola", sudo: "sudo", su: "su" };

export function loginHistoryServiceName(id) {
  return LOGIN_HISTORY_SERVICE_NAMES[id] || String(id);
}

/* Wynik zdarzenia: poziom plakietki i tekst. */
export function loginHistoryResultView(result) {
  if (result === "ok") return { level: "ok", text: "Udane", description: "Logowanie albo polecenie zakończone powodzeniem." };
  if (result === "failed") return { level: "krytyczne", text: "Nieudane", description: "Odmowa: błędne dane, nieznane konto albo przerwane połączenie." };
  return { level: "neutralna", text: "Informacja", description: "Zdarzenie pośrednie albo zmiana w profilu, która nie jest próbą dostępu." };
}

export function loginHistoryAddressType(type) {
  if (type === "wewnetrzny") return { text: "adres własny", description: "Sieć prywatna, tunel albo adres serwera Danaco z ustawień (adresy wewnętrzne)." };
  if (type === "wlasciciel") return { text: "adres właściciela", description: "Adres, z którego właściciel logował się do Diagnostic w ostatnich 30 dniach." };
  return null;
}

/* Miejsce adresu: „Polska, Warszawa” albo pusty tekst, gdy baz lokalizacji nie ma lub adres jest własny. */
export function loginHistoryPlace(row) {
  const parts = [row.kraj_nazwa || row.kraj, row.miasto].filter((x) => typeof x === "string" && x);
  return parts.join(", ");
}

export function loginHistoryProvider(row) {
  if (!row.firma) return "";
  return row.asn ? row.firma + " (AS" + row.asn + ")" : row.firma;
}

/* Cztery liczniki z podsumowania logowań (24 h i 7 dni) i liczba nowych adresów. */
export function loginHistoryTiles(summary) {
  const s = summary && typeof summary === "object" ? summary : {};
  const l = s.logowania || {};
  const count = (period, key) => (l[period] && Number.isFinite(l[period][key]) ? l[period][key] : null);
  return [
    { label: "Udane · 24 h", value: count("24h", "ok"), hint: "Udane logowania przez SSH, konsolę i Diagnostic w ostatniej dobie. Polecenia sudo i su są w tabeli usług." },
    { label: "Nieudane · 24 h", value: count("24h", "failed"), hint: "Nieudane próby logowania w ostatniej dobie: błędne dane, nieznane konta i połączenia zamknięte przed uwierzytelnieniem.", bad: true },
    { label: "Udane · 7 dni", value: count("7d", "ok"), hint: "Udane logowania w ostatnich 7 dniach." },
    { label: "Nieudane · 7 dni", value: count("7d", "failed"), hint: "Nieudane próby logowania w ostatnich 7 dniach.", bad: true },
    { label: "Nowe adresy", value: Number.isFinite(s.nowe_adresy_razem) ? s.nowe_adresy_razem : null, hint: "Adresy, które w ostatniej dobie pojawiły się w logowaniach po raz pierwszy w oknie 30 dni." },
  ];
}

export function loginHistoryPageSummary(list) {
  const l = list && typeof list === "object" ? list : {};
  const total = Number.isFinite(l.razem) ? l.razem : 0;
  const size = Number.isFinite(l.na_stronie) ? l.na_stronie : LOGIN_HISTORY_PAGE_SIZE;
  const count = Array.isArray(l.wiersze) ? l.wiersze.length : 0;
  if (!total || !count) return "Brak zdarzeń";
  const from = (l.strona - 1) * size + 1;
  return "Zdarzenia " + from + "–" + (from + count - 1) + " z " + total;
}

export function loginHistoryPageCount(list) {
  return list && Number.isFinite(list.stron) ? Math.max(1, list.stron) : 1;
}

/* Gdzie adres jest już zablokowany: `blocked` to `{ fail2ban: [więzienia], zapora: tak/nie }` z odczytu albo null. */
export function loginHistoryBlockedWhere(blocked) {
  if (!blocked) return null;
  const parts = [];
  const jails = Array.isArray(blocked.fail2ban) ? blocked.fail2ban : [];
  if (jails.length) parts.push("Fail2ban (" + jails.join(", ") + ")");
  if (blocked.zapora) parts.push("zapora");
  return parts.length ? parts.join(" i ") : null;
}

/* Plakietka „Zablokowany” przy adresie, który Fail2ban albo zapora już odrzucają. */
export function loginHistoryBlockedInfo(blocked) {
  const where = loginHistoryBlockedWhere(blocked);
  return where ? { text: "Zablokowany", description: "Ten adres jest już zablokowany: " + where + "." } : null;
}

/* Powód, dla którego blokada adresu jest niedostępna (albo null): brak adresu, adres własny, adres już zablokowany albo powód z serwera (łączność, naprawy). */
export function loginHistoryBlockReason(address, own, serverReason, blocked) {
  if (!address) return "To zdarzenie nie ma adresu źródłowego.";
  if (own) return LOGIN_HISTORY_OWN_ADDRESS_REASON;
  const where = loginHistoryBlockedWhere(blocked);
  if (where) return "Ten adres jest już zablokowany: " + where + ".";
  return serverReason || null;
}

/* Opis blokady zapisywany w zaporze: do 80 znaków, bez apostrofu i znaków sterujących (wymaga tego moduł zapory). */
export function loginHistoryBlockComment(text) {
  const clean = String("Historia logowań: " + (text || "")).replace(/'/g, "").replace(LOGIN_HISTORY_CONTROL_CHARS, " ").replace(/\s+/g, " ").trim();
  return clean.length <= LOGIN_HISTORY_COMMENT_MAX ? clean : clean.slice(0, LOGIN_HISTORY_COMMENT_MAX - 1) + "…";
}

export function loginHistorySourceComment(source) {
  const count = source.nieudane_24h || 0;
  return loginHistoryBlockComment(count ? count + " nieudanych prób w 24 h" : source.nieudane_7d + " nieudanych prób w 7 dniach");
}

/* Wiersze szczegółów zdarzenia do listy definicji. Wartości puste są pomijane. */
export function loginHistoryDetailRows(row, revealed) {
  const type = loginHistoryAddressType(row.adres_typ);
  const result = loginHistoryResultView(row.wynik);
  const rows = [
    ["Usługa", loginHistoryServiceName(row.usluga)],
    ["Serwer", row.serwer],
    ["Konto", revealed && row.konto_pelne ? row.konto_pelne : row.konto],
    ["Metoda", row.metoda && row.metoda !== "—" ? row.metoda : null],
    ["Adres", row.adres],
    ["Rodzaj adresu", type ? type.text : (row.adres ? "zewnętrzny" : null)],
    ["Miejsce", loginHistoryPlace(row) || null],
    ["Dostawca", loginHistoryProvider(row) || null],
    ["Wynik", result.text],
    ["Powód", row.powod],
    ["Konto docelowe", row.cel],
    ["Program", row.program],
    ["Terminal", row.terminal],
    ["Port źródłowy", Number.isFinite(row.port) ? String(row.port) : null],
    ["Klucz", row.klucz],
    ["Opis zdarzenia", row.opis],
  ];
  return rows.filter((r) => r[1] !== null && r[1] !== undefined && r[1] !== "");
}

/* Komunikaty o źródłach: ostrzeżenia z odczytu i źródła, których nie udało się odczytać. */
export function loginHistoryNotices(data) {
  const notices = [];
  for (const source of Array.isArray(data && data.zrodla) ? data.zrodla : []) {
    if (source.dostepne === false) notices.push({ level: "uwaga", text: "Nie udało się odczytać źródła „" + source.nazwa + "”: " + String(source.powod || "źródło nie odpowiada").replace(/\.$/, "") + "." });
  }
  for (const warning of Array.isArray(data && data.ostrzezenia) ? data.ostrzezenia : []) notices.push({ level: "info", text: warning });
  const blocks = data && data.blokady && data.blokady.sprawdzone ? data.blokady : null;
  for (const [id, name] of [["fail2ban", "Fail2ban"], ["zapora", "zapory"]]) {
    if (blocks && blocks[id] && blocks[id].dostepne === false) notices.push({ level: "info", text: "Nie sprawdzono blokad " + name + ": " + String(blocks[id].powod || "źródło nie odpowiada").replace(/\.$/, "") + "." });
  }
  return notices;
}

/* ---------- Porcje listy zdarzeń ----------
   Odczyt `logowania` przyjmuje `limit` i `offset` zamiast `strona` i `na_stronie` (nie łączy się z nimi) oraz `before` (koniec przedziału zamrożony na chwili pierwszej porcji, więc nowe zdarzenia
   nie przesuwają starszych). Lista w odpowiedzi ma `total`, `has_more`, `offset`, `limit` i `before` (w trybie stron te pola też są, obok `razem`, `strona`, `na_stronie`, `stron`). */
export const LOGIN_HISTORY_PORTION_SIZE = 50;
export const LOGIN_HISTORY_PORTION_MAX = 200;
export const LOGIN_HISTORY_PORTION_REACH = 20000;

/* Parametry odczytu porcji dla filtrów: jak `loginHistoryRequest`, ale z `limit`, `offset` i `before` zamiast `strona` i `na_stronie`. */
export function loginHistoryPortionRequest(filters, options) {
  const o = options && typeof options === "object" ? options : {};
  const request = Object.assign({}, loginHistoryRequest(filters));
  delete request.strona;
  delete request.na_stronie;
  request.limit = Number.isInteger(o.limit) ? Math.min(LOGIN_HISTORY_PORTION_MAX, Math.max(1, o.limit)) : LOGIN_HISTORY_PORTION_SIZE;
  if (Number.isInteger(o.offset) && o.offset > 0) request.offset = Math.min(LOGIN_HISTORY_PORTION_REACH, o.offset);
  if (typeof o.before === "string" && o.before) request.before = o.before;
  return request;
}

export function loginHistoryPortionLoaded(data) {
  return data && data.lista && Array.isArray(data.lista.wiersze) ? data.lista.wiersze.length : 0;
}

export function loginHistoryPortionHasMore(data) {
  return !!data && !!data.lista && data.lista.has_more === true;
}

/* Odpowiedź usługi z dopisanymi zdarzeniami poprzednich porcji (bez powtórzeń po `id`); `lista.loaded` to liczba zdarzeń na ekranie. */
export function loginHistoryPortionMerge(previous, response) {
  const next = response && typeof response === "object" ? response : {};
  const known = new Set();
  const rows = [];
  for (const list of [previous && previous.lista && Array.isArray(previous.lista.wiersze) ? previous.lista.wiersze : [], next.lista && Array.isArray(next.lista.wiersze) ? next.lista.wiersze : []]) {
    for (const row of list) {
      if (row && typeof row.id === "string") {
        if (known.has(row.id)) continue;
        known.add(row.id);
      }
      rows.push(row);
    }
  }
  return Object.assign({}, next, { lista: Object.assign({}, next.lista, { wiersze: rows, loaded: rows.length }) });
}

/* „50 najnowszych z 183”; gdy wszystkie zdarzenia są na ekranie — „Wszystkie: 7”. */
export function loginHistoryPortionText(data) {
  const loaded = loginHistoryPortionLoaded(data);
  const total = data && data.lista && Number.isInteger(data.lista.total) ? data.lista.total : null;
  if (!loaded) return "Brak zdarzeń";
  if (total === null ? !loginHistoryPortionHasMore(data) : loaded >= total) return "Wszystkie: " + loaded;
  const form = loaded === 1 ? "najnowsze" : (loaded % 10 >= 2 && loaded % 10 <= 4 && (loaded % 100 < 12 || loaded % 100 > 14) ? "najnowsze" : "najnowszych");
  return loaded + " " + form + (total === null ? "" : " z " + total);
}

/* Pobranie porcji: pierwszej (`previous` puste) albo kolejnej (offset z liczby zdarzeń na ekranie, `before` z poprzedniej odpowiedzi). `read` to funkcja wysyłająca żądanie
   (`zapytaniePlikow`: `{ ok, dane }` albo `{ ok: false, blad, kod }`). Wynik: `{ ok: true, data, fetched }` albo `{ ok: false, error, code }`. Gdy nie ma czego doczytać, żądanie nie jest wysyłane. */
export async function loginHistoryPortionLoad(read, server, filters, previous, options) {
  const o = options && typeof options === "object" ? options : {};
  const hasPrevious = !!previous && !!previous.lista && Array.isArray(previous.lista.wiersze);
  if (hasPrevious && !loginHistoryPortionHasMore(previous)) return { ok: true, data: previous, fetched: false };
  const offset = hasPrevious ? loginHistoryPortionLoaded(previous) : 0;
  const limit = Math.min(Number.isInteger(o.limit) ? o.limit : LOGIN_HISTORY_PORTION_SIZE, LOGIN_HISTORY_PORTION_REACH - offset); // lista sięga najwyżej 20000 zdarzeń
  if (limit < 1) return { ok: true, data: previous, fetched: false };
  const before = hasPrevious ? (previous.lista.before || "") : "";
  const parameters = loginHistoryPortionRequest(filters, { limit, offset, before });
  const result = await read("/api/zarzadzanie/odczyt", { serwer: server, odczyt: LOGIN_HISTORY_READ, parametry: parameters }, Number.isFinite(o.timeoutMs) ? o.timeoutMs : 100000);
  if (!result || !result.ok) return { ok: false, error: (result && result.blad) || "Nie udało się pobrać kolejnych zdarzeń.", code: result ? result.kod : undefined };
  return { ok: true, data: loginHistoryPortionMerge(hasPrevious ? previous : null, result.dane), fetched: true };
}

export function loginHistoryNewAddressNote(comparison) {
  const days = comparison && Number.isFinite(comparison.dni) ? comparison.dni : 30;
  const oldest = comparison && comparison.najstarszy_wpis ? comparison.najstarszy_wpis : null;
  return "Adresy, które w ostatniej dobie pojawiły się po raz pierwszy w oknie " + days + " dni" + (oldest ? " (najstarszy wpis w dzienniku: " + oldest.slice(0, 10) + ")" : "") + ".";
}

/* Czy nazwa konta w zdarzeniu jest zastąpiona opisem (nazwa niepodobna do konta Linuksa albo zamaskowana); pełna nazwa jest tylko w szczegółach, po kliknięciu. */
export function loginHistoryAccountHidden(row) {
  return !!row && typeof row.konto_pelne === "string" && row.konto_pelne !== "";
}

/* Zdarzenia na stronie, które da się zablokować: z adresem zewnętrznym. */
export function loginHistoryBlockable(row) {
  return !!row && !!row.adres && !row.adres_wlasny;
}
