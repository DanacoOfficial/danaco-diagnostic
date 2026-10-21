/* ---------- Chmura: klient API `/api/cloud/…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, body, timeoutMs }) }` zwracający obietnicę `{ network, timeout, status, data }`. Strona podaje transport HTTP usługi,
   a testy w Node (testy/modele_js/cloud-api.test.mjs) mock w pamięci. Klucze dostawców nigdy nie trafiają do strony: usługa czyta je z plików i zwraca same dane usług. */
const CLOUD_TIMEOUT_MS = 30000;
const CLOUD_SLOW_TIMEOUT_MS = 90000;

const CLOUD_ERRORS = {
  "chmura-brak-danych": "Usługa diagnostyki nie ma kluczy tego dostawcy albo nie może ich odczytać.",
  "chmura-odmowa": "Dostawca odmówił dostępu: klucz nie ma uprawnień do tego odczytu.",
  "chmura-limit": "Strona wyczerpała limit zapytań do dostawcy. Spróbuj za chwilę.",
  "chmura-niedostepny": "Dostawca chmury nie odpowiada. Spróbuj za chwilę.",
  "chmura-nie-ma": "Dostawca nie ma takiego zasobu.",
  "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
};

export function cloudError(response) {
  if (!response || !response.network) {
    return { code: "network", text: response && response.timeout ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki." };
  }
  const data = response.data && typeof response.data === "object" && !Array.isArray(response.data) ? response.data : {};
  const code = typeof data.kod === "string" ? data.kod : null;
  if (typeof data.komunikat === "string" && data.komunikat) return { code: code || "service", text: data.komunikat };
  if (code && CLOUD_ERRORS[code]) return { code, text: CLOUD_ERRORS[code] };
  if (response.status === 404) return { code: "not_found", text: "Usługa diagnostyki nie ma jeszcze strony Chmura." };
  return { code: code || "unexpected", text: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie (HTTP " + response.status + ")." };
}

function cloudOk(response) {
  if (!response || !response.network || response.status < 200 || response.status >= 300) return false;
  const d = response.data;
  return !(d && typeof d === "object" && d.ok === false);
}

function cloudResult(response) {
  return cloudOk(response) ? { ok: true, data: response.data } : { ok: false, error: cloudError(response) };
}

export function cloudApiClient(transport) {
  const query = (params) => {
    const entries = Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== "");
    return entries.length ? "?" + new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString() : "";
  };
  const get = (path, params, timeoutMs) => transport.request(path + query(params || {}), { method: "GET", timeoutMs: timeoutMs || CLOUD_TIMEOUT_MS }).then(cloudResult);
  const post = (path, body) => transport.request(path, { method: "POST", body, timeoutMs: CLOUD_TIMEOUT_MS }).then(cloudResult);
  const refresh = (force) => (force ? { odswiez: "1" } : {});
  return {
    ovh: (force) => get("/api/cloud/ovh", refresh(force), CLOUD_SLOW_TIMEOUT_MS),
    cloudflare: (force) => get("/api/cloud/cloudflare", refresh(force), CLOUD_SLOW_TIMEOUT_MS),
    cloudflareZone: (id, force) => get("/api/cloud/cloudflare/strefa", Object.assign({ id }, refresh(force)), CLOUD_SLOW_TIMEOUT_MS),
    huggingface: (force) => get("/api/cloud/huggingface", refresh(force), CLOUD_SLOW_TIMEOUT_MS),
    objects: (bucket, prefix, token, force) => get("/api/cloud/obiekty", Object.assign({ zasobnik: bucket, prefiks: prefix, token }, refresh(force))),
    storage: (force) => get("/api/cloud/magazyny", refresh(force)),
    limits: () => get("/api/cloud/limity"),
    downloadToken: (bucket, key) => post("/api/cloud/obiekt/pobierz", { zasobnik: bucket, klucz: key }),
  };
}

/* Adres pobrania obiektu: jednorazowy token w adresie (link otwiera przeglądarka bez nagłówka Authorization). */
export function cloudDownloadUrl(base, token) {
  return base + "/api/cloud/obiekt/plik?t=" + encodeURIComponent(token);
}

/* Czynności z potwierdzeniem idą oknem akcji (`akcje/przygotuj` → `akcje/wykonaj`); tu tylko nazwy i cele z kontraktu. */
export const CLOUD_ACTIONS = {
  upload: (path, bucket, key, overwrite) => ({ akcja: "cloud.object.upload", cel: { dostawca: "huggingface", zasobnik: bucket, klucz: key, sciezka: path, nadpisz: !!overwrite } }),
  remove: (bucket, keys) => ({ akcja: "cloud.object.delete", cel: { dostawca: "huggingface", zasobnik: bucket, klucze: keys } }),
};
