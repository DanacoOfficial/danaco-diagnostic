/* ---------- Sprzedaż: klient API `/api/sprzedaz/…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, timeoutMs }) }`, który zwraca obietnicę `{ network, timeout, status, data }`. Strona podaje transport HTTP usługi, a testy w Node mock w pamięci.
   Usługa zwraca błędy w formacie `{ ok: false, kod, komunikat }`; komunikat jest już po polsku, a kod pozwala widokowi wskazać kartę „Źródła”. */
const SALES_TIMEOUT_MS = 100000;

const SALES_KEY_CODES = ["stripe-brak-klucza", "stripe-klucz-pelny", "stripe-klucz-niepoprawny"];

export function salesError(response) {
  if (!response || !response.network) {
    return { code: "network", text: response && response.timeout ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki." };
  }
  const data = response.data && typeof response.data === "object" && !Array.isArray(response.data) ? response.data : {};
  const code = typeof data.kod === "string" ? data.kod : null;
  if (typeof data.komunikat === "string" && data.komunikat) return { code: code || "service", text: data.komunikat, keyProblem: SALES_KEY_CODES.includes(code) };
  if (response.status === 404) return { code: "not_found", text: "Usługa diagnostyki nie zna jeszcze strony „Sprzedaż”. Potrzebne jest wydanie programu z tą funkcją." };
  return { code: code || "unexpected", text: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie (HTTP " + response.status + ")." };
}

function salesResult(response) {
  const ok = response && response.network && response.status >= 200 && response.status < 300 && response.data && response.data.ok === true;
  return ok ? { ok: true, data: response.data } : { ok: false, error: salesError(response) };
}

function salesQueryText(params) {
  const entries = Object.entries(params || {}).filter(([, value]) => value !== "" && value !== null && value !== undefined);
  return entries.length ? "?" + new URLSearchParams(entries.map(([key, value]) => [key, String(value)])).toString() : "";
}

export function salesApiClient(transport) {
  const get = (name, params) => transport.request("/api/sprzedaz/" + name + salesQueryText(params), { method: "GET", timeoutMs: SALES_TIMEOUT_MS }).then(salesResult);
  return {
    overview: (period, force) => get("przeglad", { okres: period, wymus: force ? "1" : "" }),
    transactions: (params, force) => get("transakcje", Object.assign({}, params, { wymus: force ? "1" : "" })),
    subscriptions: (period, force) => get("subskrypcje", { okres: period, wymus: force ? "1" : "" }),
    sources: () => get("zrodla", {}),
    conversion: (period, force) => get("konwersja", { okres: period, wymus: force ? "1" : "" }),
  };
}
