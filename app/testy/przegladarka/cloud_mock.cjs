// Mock API strony „Chmura” w serwerze próbnym (stub-api.cjs): odczyty `/api/cloud/…` z odpowiedzi wyliczonych prawdziwym kodem usługi (plik `cloud-fixtures.json` z
// `testy/cloud_browser_data.py`), listowanie zasobników z paginacją na kopii zawartości w pamięci, pobranie obiektu jednorazowym tokenem oraz akcje `cloud.object.*`
// (przygotuj → token „cloud-…” → wykonaj; usunięcie wymaga hasła „haslo-probne”). Tylko testy i tryb deweloperski: plik nie trafia do strony ani do usługi.
// Warianty w scenariusz.chmura: "ok", "brak-kluczy" (503 chmura-brak-danych), "nieaktualne" (ostatni odczyt po przekroczeniu limitu zapytań), "pusto" (bez udziałów i zasobników).
const fs = require("fs");
const path = require("path");

const HASLO = "haslo-probne";
const PAGE = 200;
let fixtures = null;
let state = null;

function load(katalog) {
  if (!fixtures) fixtures = JSON.parse(fs.readFileSync(path.join(katalog, "cloud-fixtures.json"), "utf8"));
  if (!state) state = { objects: JSON.parse(JSON.stringify(fixtures.obiekty)), tokens: new Map(), downloads: new Map(), number: 0 };
  return fixtures;
}

function zeruj() {
  state = null;
}

const now = () => new Date().toISOString().replace(/\.\d+Z$/, "Z");

function envelope(source, variant) {
  const copy = JSON.parse(JSON.stringify(source));
  copy.odczytano = now();
  copy.wiek_s = 0;
  if (variant === "nieaktualne") {
    copy.wiek_s = 612;
    copy.odczytano = new Date(Date.now() - 612000).toISOString().replace(/\.\d+Z$/, "Z");
    copy.nieaktualne = true;
    copy.blad = { kod: "chmura-limit", komunikat: "Strona wyczerpała limit 60 zapytań na minutę do dostawcy „" + copy.dostawca + "”. Spróbuj za 41 s." };
  }
  return copy;
}

function bucketStats(name) {
  const objects = state.objects[name] || {};
  return { liczba: Object.keys(objects).length, rozmiar_b: Object.values(objects).reduce((a, b) => a + b, 0) };
}

function huggingface(variant) {
  const copy = envelope(fixtures.huggingface, variant);
  if (variant === "pusto") {
    Object.assign(copy.dane, { zasobniki: [], suma_b: 0, obiektow: 0 });
    return copy;
  }
  for (const bucket of copy.dane.zasobniki) Object.assign(bucket, bucketStats(bucket.nazwa));
  copy.dane.suma_b = copy.dane.zasobniki.reduce((a, b) => a + b.rozmiar_b, 0);
  copy.dane.obiektow = copy.dane.zasobniki.reduce((a, b) => a + b.liczba, 0);
  return copy;
}

function listing(bucket, prefix, token) {
  const objects = state.objects[bucket];
  if (!objects) return null;
  const keys = Object.keys(objects).filter((k) => k.startsWith(prefix)).sort();
  const folders = [];
  const files = [];
  for (const key of keys) {
    const rest = key.slice(prefix.length);
    if (rest.includes("/")) {
      const folder = prefix + rest.split("/")[0] + "/";
      if (!folders.includes(folder)) folders.push(folder);
    } else files.push(key);
  }
  const entries = folders.map((f) => ["d", f]).concat(files.map((f) => ["f", f]));
  const start = Number(token || 0);
  const page = entries.slice(start, start + PAGE);
  const more = start + PAGE < entries.length;
  return {
    zasobnik: bucket, prefiks: prefix, katalogi: page.filter((e) => e[0] === "d").map((e) => ({ nazwa: e[1] })),
    pliki: page.filter((e) => e[0] === "f").map((e) => ({ klucz: e[1], rozmiar_b: objects[e[1]], zmieniono: "2026-10-20T10:00:00Z", etag: "abc" })), dalej: more ? String(start + PAGE) : null,
  };
}

function size(bytes) {
  return bytes < 1024 ? bytes + " B" : (bytes / 1024).toFixed(1).replace(".", ",") + " KiB";
}

function prepare(body) {
  const cel = body.cel || {};
  const token = "cloud-" + (++state.number);
  const noTrash = "W chmurze nie ma kosza ani wersji obiektów: usunięty albo nadpisany obiekt znika bezpowrotnie.";
  const base = [{ etykieta: "Dostawca", wartosc: "Hugging Face (S3)" }, { etykieta: "Zasobnik", wartosc: cel.zasobnik }];
  if (body.akcja === "cloud.object.delete") {
    const keys = cel.klucze || [];
    const missing = keys.filter((k) => !(state.objects[cel.zasobnik] || {})[k]);
    if (missing.length) return [404, { ok: false, kod: "chmura-nie-ma", komunikat: "Nie ma już w zasobniku " + cel.zasobnik + ": " + missing[0] + ". Odśwież listę." }];
    state.tokens.set(token, { akcja: body.akcja, cel, haslo: true });
    const many = keys.length > 1;
    return [200, { ok: true, token, opis: "Usunąć " + (many ? keys.length + " obiektów" : "obiekt " + keys[0]) + " z zasobnika " + cel.zasobnik + "?", ostrzezenia: ["Obiekty zostaną skasowane w magazynie Hugging Face.", noTrash],
      ryzyko: "wysokie", ryzyko_opis: "Wysokie ryzyko — usunięcie z chmury jest nieodwracalne i omija każdy kosz.", odwracalne: "nie", cofniecie: "Nie. W chmurze nie ma kosza ani wersji; obiekt można tylko wysłać od nowa z kopii na serwerze.",
      szczegoly: base.concat([{ etykieta: "Liczba obiektów", wartosc: String(keys.length) }, { etykieta: "Łączny rozmiar", wartosc: size(keys.reduce((a, k) => a + state.objects[cel.zasobnik][k], 0)) }]),
      krytyczne: (many ? "Obiekty zostaną trwale usunięte" : "Obiekt zostanie trwale usunięty") + " z chmury — bez kosza i bez możliwości przywrócenia.", wymaga_hasla: true, wygasa_s: 120 }];
  }
  const exists = !!(state.objects[cel.zasobnik] || {})[cel.klucz];
  if (exists && !cel.nadpisz) return [409, { ok: false, kod: "istnieje", komunikat: "Obiekt " + cel.klucz + " już jest w zasobniku " + cel.zasobnik + ". Zmień klucz albo zaznacz nadpisanie." }];
  if (!String(cel.sciezka).startsWith("/danaco-server/danaco-cloud/")) return [403, { ok: false, kod: "sciezka-chroniona", komunikat: "Wysyłać do chmury wolno tylko pliki z katalogów: /danaco-server/danaco-cloud." }];
  state.tokens.set(token, { akcja: body.akcja, cel, haslo: false });
  return [200, { ok: true, token, opis: "Wysłać plik " + String(cel.sciezka).split("/").pop() + " do zasobnika " + cel.zasobnik + "?",
    ostrzezenia: ["Plik zostanie skopiowany z tego serwera do zewnętrznego magazynu S3 Hugging Face; po wysłaniu sprawdzimy jego rozmiar w chmurze."].concat(exists ? ["Istniejący obiekt zostanie nadpisany. " + noTrash] : []),
    ryzyko: "srednie", ryzyko_opis: "Średnie ryzyko — plik opuszcza serwer i trafia do usługi zewnętrznej.", odwracalne: "tak", cofniecie: "Wysłany obiekt można usunąć z chmury (czynność z hasłem).",
    szczegoly: base.concat([{ etykieta: "Klucz obiektu", wartosc: cel.klucz }, { etykieta: "Plik na serwerze", wartosc: cel.sciezka }, { etykieta: "Rozmiar", wartosc: "12,0 KiB" }]), krytyczne: null, wymaga_hasla: false, wygasa_s: 120 }];
}

function execute(entry) {
  const cel = entry.cel;
  const objects = state.objects[cel.zasobnik];
  if (entry.akcja === "cloud.object.delete") {
    for (const key of cel.klucze) delete objects[key];
    return { ok: true, komunikat: cel.klucze.length > 1 ? "Usunięto " + cel.klucze.length + " z " + cel.klucze.length + " obiektów z zasobnika " + cel.zasobnik + "." : "Obiekt " + cel.klucze[0] + " został usunięty z zasobnika " + cel.zasobnik + ".",
      wiersze: [], szczegoly: { zasobnik: cel.zasobnik, usunieto: cel.klucze.length, nieudane: 0 } };
  }
  objects[cel.klucz] = 12288;
  return { ok: true, komunikat: "Plik " + String(cel.sciezka).split("/").pop() + " został wysłany do zasobnika " + cel.zasobnik + " jako " + cel.klucz + ".", szczegoly: { zasobnik: cel.zasobnik, klucz: cel.klucz, rozmiar_b: 12288 } };
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, naglowki, licznik, scenariusz, katalog } = pomocnicy;
  const isAction = (adres === "/api/akcje/przygotuj" && cialo && typeof cialo.akcja === "string" && cialo.akcja.startsWith("cloud."))
    || (adres === "/api/akcje/wykonaj" && cialo && typeof cialo.token === "string" && cialo.token.startsWith("cloud-"));
  if (!isAction && !adres.startsWith("/api/cloud/")) return false;
  load(katalog);
  const log = licznik.cloud = licznik.cloud || { requests: [], prepared: [], executed: [], downloads: [], odswiezenia: 0 };
  const variant = scenariusz.chmura || "ok";
  const params = new URLSearchParams(zadanie.url.split("?")[1] || "");
  if (adres === "/api/akcje/przygotuj") {
    log.prepared.push({ serwer: cialo.serwer, akcja: cialo.akcja, cel: cialo.cel, pola: Object.keys(cialo).sort() });
    const [status, body] = prepare(cialo);
    odpowiedz(zadanie, wynik, status, body);
    return true;
  }
  if (adres === "/api/akcje/wykonaj") {
    const entry = state.tokens.get(cialo.token);
    if (!entry) { odpowiedz(zadanie, wynik, 403, { ok: false, kod: "token-niewazny", komunikat: "Czas na potwierdzenie minął." }); return true; }
    if (entry.haslo && cialo.haslo === undefined) { odpowiedz(zadanie, wynik, 403, { ok: false, kod: "haslo-wymagane", komunikat: "Ta zmiana wymaga ponownego podania hasła Danaco Official." }); return true; }
    if (entry.haslo && cialo.haslo !== HASLO) { odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Hasło jest nieprawidłowe." }); return true; }
    state.tokens.delete(cialo.token);
    log.executed.push({ akcja: entry.akcja, cel: entry.cel, haslo_podane: cialo.haslo !== undefined });
    odpowiedz(zadanie, wynik, 200, execute(entry));
    return true;
  }
  log.requests.push(zadanie.method + " " + zadanie.url);
  if (params.get("odswiez") === "1") log.odswiezenia += 1;
  if (adres === "/api/cloud/obiekt/plik" && zadanie.method === "GET") {
    const entry = state.downloads.get(params.get("t"));
    if (!entry) { odpowiedz(zadanie, wynik, 410, { ok: false, kod: "bilet-niewazny", komunikat: "Link do pobrania wygasł albo został już użyty." }); return true; }
    state.downloads.delete(params.get("t"));
    log.downloads.push(entry);
    const body = Buffer.alloc(entry.rozmiar, "x");
    wynik.writeHead(200, Object.assign({}, naglowki(zadanie), { "Content-Type": "application/octet-stream", "Content-Length": String(body.length), "Content-Disposition": 'attachment; filename="' + entry.nazwa + '"' }));
    wynik.end(body);
    return true;
  }
  if (variant === "brak-kluczy" && adres === "/api/cloud/ovh") {
    odpowiedz(zadanie, wynik, 503, { ok: false, kod: "chmura-brak-danych", komunikat: "Brak pliku z kluczami /etc/danaco/secrets/api/ovh.env." });
    return true;
  }
  if (zadanie.method === "POST" && adres === "/api/cloud/obiekt/pobierz") {
    const known = (state.objects[cialo.zasobnik] || {})[cialo.klucz];
    if (!known) { odpowiedz(zadanie, wynik, 404, { ok: false, kod: "chmura-nie-ma", komunikat: "Nie ma takiego obiektu w zasobniku." }); return true; }
    const token = "pobranie-" + (++state.number);
    const entry = { zasobnik: cialo.zasobnik, klucz: cialo.klucz, rozmiar: known, nazwa: cialo.klucz.split("/").pop() };
    state.downloads.set(token, entry);
    odpowiedz(zadanie, wynik, 200, { ok: true, token, wygasa_s: 120, rozmiar_b: known, nazwa: entry.nazwa });
    return true;
  }
  if (zadanie.method !== "GET") return false;
  const table = { "/api/cloud/ovh": () => envelope(fixtures.ovh, variant), "/api/cloud/cloudflare": () => envelope(fixtures.cloudflare, variant), "/api/cloud/huggingface": () => huggingface(variant),
    "/api/cloud/magazyny": () => {
      const copy = envelope(fixtures.magazyny, variant);
      if (variant === "pusto") Object.assign(copy.dane, { magazyny: [] }), copy.alarmy = [];
      return copy;
    },
    "/api/cloud/limity": () => fixtures.limity,
    "/api/cloud/cloudflare/strefa": () => (fixtures.strefy[params.get("id")] ? envelope(fixtures.strefy[params.get("id")], variant) : null),
    "/api/cloud/obiekty": () => {
      const data = listing(params.get("zasobnik"), params.get("prefiks") || "", params.get("token"));
      return data && { ok: true, dostawca: "huggingface", dane: data, odczytano: now(), wiek_s: 0, wazne_s: 60, z_pamieci: false, nieaktualne: false, alarmy: [], limity: {} };
    } };
  const build = table[adres];
  const body = build ? build() : null;
  if (!body) odpowiedz(zadanie, wynik, 404, { ok: false, kod: "chmura-nie-ma", komunikat: "Nie ma takiego zasobu chmury." });
  else odpowiedz(zadanie, wynik, 200, body);
  return true;
}

module.exports = { obsluz, zeruj, HASLO };
