/* ---------- Przeglądarka: klient API `/api/przegladarka/…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, body, timeoutMs }) }`; zwraca obietnicę `{ network, timeout, status, data }`. Strona podaje transport HTTP usługi,
   a testy w Node mock w pamięci. Poświadczeń basic-auth strona nigdy nie widzi: dokłada je proxy po stronie serwera. */
const PREVIEW_TIMEOUT_MS = 20000;
const PREVIEW_SHOT_TIMEOUT_MS = 75000;

const PREVIEW_ERRORS = {
  "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
  "brak-dostepu": "Przeglądarka jest dostępna tylko dla administratora.",
  "cel-niedozwolony": "Ten adres nie jest na liście adresów Danaco (konfiguracja Caddy obu serwerów), więc nie można go otworzyć w podglądzie.",
  "adres-niepoprawny": "Adres jest niepoprawny. Podaj adres strony Danaco zaczynający się od https://.",
  "brak-agenta": "Zrzut wymaga przeglądarki na danaco-nexus, a ten serwer nie ma do niej dostępu.",
  "narzedzie-niedostepne": "Na danaco-nexus brakuje przeglądarki potrzebnej do zrzutu.",
  "serwer-niedostepny": "Nie udało się połączyć z serwerem strony albo z danaco-nexus.",
  "limit-czasu": "Strona nie odpowiedziała na czas.",
  "terminal-limit": "Trwa zbyt wiele podglądów naraz. Spróbuj za chwilę.",
  "za-duzy": "Odpowiedź strony jest za duża na podgląd.",
  "bilet-niewazny": "Bilet podglądu wygasł. Odśwież podgląd.",
};

export function previewError(response) {
  if (!response || !response.network) {
    return { code: "network", text: response && response.timeout ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki." };
  }
  const data = response.data && typeof response.data === "object" && !Array.isArray(response.data) ? response.data : {};
  const code = typeof data.kod === "string" ? data.kod : null;
  if (code && PREVIEW_ERRORS[code]) return { code, text: PREVIEW_ERRORS[code] };
  if (typeof data.komunikat === "string" && data.komunikat) return { code: code || "service", text: data.komunikat };
  if (response.status === 404) return { code: "not_found", text: "Usługa diagnostyki nie ma jeszcze modułu Przeglądarka." };
  return { code: code || "unexpected", text: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie (HTTP " + response.status + ")." };
}

function previewResult(response) {
  const good = response && response.network && response.status >= 200 && response.status < 300 && response.data && typeof response.data === "object" && response.data.ok === true;
  return good ? { ok: true, data: response.data } : { ok: false, error: previewError(response) };
}

export function previewApiClient(transport) {
  const get = (path) => transport.request(path, { method: "GET", timeoutMs: PREVIEW_TIMEOUT_MS }).then(previewResult);
  const post = (path, body, timeoutMs) => transport.request(path, { method: "POST", body, timeoutMs: timeoutMs || PREVIEW_TIMEOUT_MS }).then(previewResult);
  return {
    targets: () => get("/api/przegladarka/cele"),
    ticket: (address) => post("/api/przegladarka/bilet", { adres: address }),
    probe: (address) => post("/api/przegladarka/sonda", { adres: address }),
    screenshot: (address, width) => post("/api/przegladarka/zrzut", { adres: address, szerokosc: width }, PREVIEW_SHOT_TIMEOUT_MS),
  };
}
