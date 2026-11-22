// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { describeServiceError } from "../../common/service-error.js";

/* ---------- Sprzedaż: klient API `/api/sales/…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, timeoutMs }) }`, który zwraca obietnicę `{ network, timeout, status, data }`. Strona podaje transport HTTP usługi, a testy w Node mock w pamięci.
   Usługa zwraca błędy w formacie `{ ok: false, kod, komunikat }`; komunikat jest już po polsku, a kod pozwala widokowi wskazać kartę „Źródła”. */
const SALES_TIMEOUT_MS = 100000;

const SALES_KEY_CODES = ["stripe-no-key", "stripe-full-key", "stripe-bad-key"];

const SALES_ERROR_OPTIONS = { notFound: "Usługa diagnostyki nie zna jeszcze strony „Sprzedaż”. Potrzebne jest wydanie programu z tą funkcją." };

/* `keyProblem` (kod problemu z kluczem Stripe) dochodzi tylko do komunikatu podanego przez usługę, jak dotąd. */
export function salesError(response) {
  const opis = describeServiceError(response, SALES_ERROR_OPTIONS);
  const data = response && response.data;
  const zKomunikatem = !!data && typeof data === "object" && !Array.isArray(data) && typeof data.komunikat === "string" && data.komunikat !== "";
  return zKomunikatem ? Object.assign(opis, { keyProblem: SALES_KEY_CODES.includes(opis.code) }) : opis;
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
  const get = (name, params) => transport.request("/api/sales/" + name + salesQueryText(params), { method: "GET", timeoutMs: SALES_TIMEOUT_MS }).then(salesResult);
  return {
    overview: (period, force) => get("overview", { okres: period, wymus: force ? "1" : "" }),
    transactions: (params, force) => get("transactions", Object.assign({}, params, { wymus: force ? "1" : "" })),
    subscriptions: (period, force) => get("subscriptions", { okres: period, wymus: force ? "1" : "" }),
    sources: () => get("sources", {}),
    conversion: (period, force) => get("conversion", { okres: period, wymus: force ? "1" : "" }),
  };
}
