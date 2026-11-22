// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock API strony „Chmura” w serwerze próbnym (stub-api.cjs): odczyty `/api/cloud/…` z odpowiedzi wyliczonych prawdziwym kodem usługi (plik `cloud-fixtures.json` z
// `tests/cloud_browser_data.py`), listowanie zasobników z paginacją na kopii zawartości w pamięci, pobranie obiektu jednorazowym tokenem oraz akcje `cloud.object.*`
// (przygotuj → token „cloud-…” → wykonaj; usunięcie wymaga hasła „haslo-probne”). Tylko testy i tryb deweloperski: plik nie trafia do strony ani do usługi.
// Akcje `cloud.dns.*` (dodanie, zmiana, usunięcie, proxy) działają na kopii rekordów stref w pamięci: przygotowanie z porównaniem przed/po i ryzykiem, wykonanie tylko z hasłem,
// historia z cofnięciem (`/api/cloud/dns/historia`). Prawdziwego DNS ani API Cloudflare nie dotyka nic.
// Warianty w scenariusz.chmura: "ok", "brak-kluczy" (503 chmura-brak-danych), "nieaktualne" (ostatni odczyt po przekroczeniu limitu zapytań), "pusto" (bez udziałów i zasobników),
// "bez-dns" (token bez prawa edycji DNS: stan „nie” w odczycie Cloudflare i odmowa przy przygotowaniu zmiany).
const fs = require("fs");
const path = require("path");

const HASLO = "haslo-probne";
const PAGE = 200;
let fixtures = null;
let state = null;

function load(katalog) {
  if (!fixtures) fixtures = JSON.parse(fs.readFileSync(path.join(katalog, "cloud-fixtures.json"), "utf8"));
  if (!state) state = { objects: JSON.parse(JSON.stringify(fixtures.obiekty)), tokens: new Map(), downloads: new Map(), number: 0, dns: new Map(), history: [], historyNumber: 0, recordNumber: 0 };
  return fixtures;
}

/* ---------- DNS: rekordy stref w pamięci ---------- */
const DNS_LABELS = { typ: "Typ", nazwa: "Nazwa", wartosc: "Wartość", ttl: "TTL", proxy: "Proxy", priorytet: "Priorytet", komentarz: "Komentarz" };
const DNS_EDITABLE = ["nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz"];
const DNS_PROXIABLE = ["A", "AAAA", "CNAME"];
const DNS_PROTECTED = { "mail.e-kancelaria.app": "poczta (cel sprawdzania serwera pocztowego)", "www.e-kancelaria.app": "witryna lub usługa obsługiwana przez Caddy" };

const zoneOf = (id) => (fixtures.cloudflare.dane.strefy || []).find((z) => z.id === id) || null;

function dnsRecords(zoneId) {
  if (!state.dns.has(zoneId)) state.dns.set(zoneId, JSON.parse(JSON.stringify(((fixtures.strefy[zoneId] || {}).dane || {}).dns.dane.rekordy || [])));
  return state.dns.get(zoneId);
}

const toFields = (r) => ({ typ: r.typ, nazwa: r.nazwa, wartosc: r.wartosc, ttl: r.ttl === "auto" ? 1 : r.ttl, proxy: r.proxy === null || r.proxy === undefined ? null : !!r.proxy,
  priorytet: r.priorytet === undefined ? null : r.priorytet, komentarz: r.komentarz || null });
const toView = (f, id) => ({ id, typ: f.typ, nazwa: f.nazwa, wartosc: f.wartosc, proxy: DNS_PROXIABLE.includes(f.typ) ? !!f.proxy : null, ttl: f.ttl === 1 ? "auto" : f.ttl, priorytet: f.typ === "MX" ? f.priorytet : null, komentarz: f.komentarz || null });

function fullName(name, zone) {
  const low = String(name).trim().toLowerCase();
  return low === "@" || low === zone ? zone : (low.endsWith("." + zone) ? low : low + "." + zone);
}

function showDns(key, value) {
  if (value === null || value === undefined || value === "") return "—";
  if (key === "ttl") return value === 1 ? "automatyczny" : value + " s";
  if (key === "proxy") return value ? "włączone" : "wyłączone";
  return String(value);
}

function diffRows(before, after) {
  const rows = [];
  for (const key of ["typ", "nazwa", "wartosc", "ttl", "proxy", "priorytet", "komentarz"]) {
    const old = before ? before[key] : null;
    const next = after ? after[key] : null;
    if ((old === null || old === undefined) && (next === null || next === undefined) && ["proxy", "priorytet", "komentarz"].includes(key)) continue;
    if (!before) rows.push({ etykieta: DNS_LABELS[key], wartosc: "nowy: " + showDns(key, next) });
    else if (!after) rows.push({ etykieta: DNS_LABELS[key], wartosc: "usuwany: " + showDns(key, old) });
    else if (old !== next) rows.push({ etykieta: DNS_LABELS[key], wartosc: showDns(key, old) + " → " + showDns(key, next) });
    else rows.push({ etykieta: DNS_LABELS[key], wartosc: "bez zmian: " + showDns(key, old) });
  }
  return rows;
}

function criticalReasons(f, zone) {
  const reasons = [];
  const low = String(f.wartosc || "").trim().replace(/^"|"$/g, "").toLowerCase();
  if (f.typ === "MX") reasons.push("rekord MX: wskazuje serwer przyjmujący pocztę domeny — błąd zatrzyma odbiór poczty");
  if (f.typ === "TXT" && low.startsWith("v=spf1")) reasons.push("rekord SPF: zmiana może sprawić, że poczta firmy trafi do spamu albo zostanie odrzucona");
  if (f.typ === "TXT" && (f.nazwa.startsWith("_dmarc.") || low.startsWith("v=dmarc1"))) reasons.push("rekord DMARC: steruje polityką odrzucania poczty");
  if (["A", "AAAA", "CNAME"].includes(f.typ)) {
    if (DNS_PROTECTED[f.nazwa]) reasons.push("host " + f.nazwa + ": " + DNS_PROTECTED[f.nazwa]);
    else if (f.nazwa === zone) reasons.push("wierzchołek strefy: adres głównej domeny");
  }
  return reasons;
}

function inverse(entry) {
  if (entry.cofnieto_w) return null;
  const base = { strefa_id: entry.strefa_id, cofniecie_wpisu: entry.id, sprawdz_dns: true };
  const keep = (f) => ({ typ: f.typ, nazwa: f.nazwa, wartosc: f.wartosc, ttl: f.ttl, proxy: f.proxy, priorytet: f.priorytet, komentarz: f.komentarz });
  if (entry.akcja === "cloud.dns.create" && entry.po) return { akcja: "cloud.dns.delete", cel: Object.assign({}, base, { rekord_id: entry.po.id }) };
  if (entry.akcja === "cloud.dns.delete" && entry.przed) return { akcja: "cloud.dns.create", cel: Object.assign({}, base, keep(entry.przed)) };
  if (entry.akcja === "cloud.dns.proxy-toggle" && entry.przed && entry.po) return { akcja: "cloud.dns.proxy-toggle", cel: Object.assign({}, base, { rekord_id: entry.po.id, proxy: !!entry.przed.proxy }) };
  if (entry.akcja === "cloud.dns.update" && entry.przed && entry.po) {
    const fields = {};
    for (const key of DNS_EDITABLE) fields[key] = entry.przed[key];
    return { akcja: "cloud.dns.update", cel: Object.assign({}, base, { rekord_id: entry.po.id }, fields) };
  }
  return null;
}

function dnsPlan(cel, akcja) {
  const zone = zoneOf(cel.strefa_id);
  if (!zone) return { error: [404, { ok: false, kod: "chmura-nie-ma", komunikat: "Nie ma takiej strefy w Cloudflare." }] };
  const records = dnsRecords(cel.strefa_id);
  if (akcja === "cloud.dns.create") {
    const after = { typ: cel.typ, nazwa: fullName(cel.nazwa, zone.nazwa), wartosc: String(cel.wartosc).trim(), ttl: cel.ttl === undefined ? 1 : cel.ttl,
      proxy: DNS_PROXIABLE.includes(cel.typ) ? !!cel.proxy : null, priorytet: cel.typ === "MX" ? cel.priorytet : null, komentarz: cel.komentarz || null };
    if (records.some((r) => r.typ === after.typ && r.nazwa === after.nazwa && r.wartosc === after.wartosc)) return { error: [409, { ok: false, kod: "istnieje", komunikat: "Taki rekord już jest w strefie " + zone.nazwa + "." }] };
    return { zone: zone.nazwa, before: null, after, recordId: null };
  }
  const record = records.find((r) => r.id === cel.rekord_id);
  if (!record) return { error: [404, { ok: false, kod: "chmura-nie-ma", komunikat: "Nie ma już takiego rekordu w strefie " + zone.nazwa + ". Odśwież listę." }] };
  const before = toFields(record);
  if (akcja === "cloud.dns.delete") return { zone: zone.nazwa, before, after: null, recordId: record.id };
  const after = Object.assign({}, before);
  if (akcja === "cloud.dns.proxy-toggle") Object.assign(after, { proxy: !!cel.proxy, ttl: cel.proxy ? 1 : before.ttl });
  else for (const key of DNS_EDITABLE) if (key in cel) after[key] = key === "nazwa" ? fullName(cel[key], zone.nazwa) : cel[key];
  if (!DNS_EDITABLE.some((key) => before[key] !== after[key])) return { error: [409, { ok: false, kod: "brak-zmian", komunikat: "Rekord ma już takie wartości — nie ma czego zmieniać." }] };
  return { zone: zone.nazwa, before, after, recordId: record.id };
}

function prepareDns(body, variant, token) {
  const cel = body.cel || {};
  if (variant === "bez-dns") return [403, { ok: false, kod: "chmura-odmowa", komunikat: "Token bez prawa edycji DNS: Cloudflare odmówił zapisu. Utwórz token z uprawnieniem „Zone → DNS → Edit”." }];
  const plan = dnsPlan(cel, body.akcja);
  if (plan.error) return plan.error;
  if (cel.cofniecie_wpisu) {
    const entry = state.history.find((e) => e.id === cel.cofniecie_wpisu);
    if (!entry || entry.cofnieto_w) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Tego wpisu historii nie da się już cofnąć (nie istnieje albo został cofnięty)." }];
  }
  const reasons = [];
  for (const side of [plan.before, plan.after]) if (side) for (const reason of criticalReasons(side, plan.zone)) if (!reasons.includes(reason)) reasons.push(reason);
  const target = plan.after || plan.before;
  const high = reasons.length > 0 || body.akcja === "cloud.dns.delete";
  const verbs = { "cloud.dns.create": "Dodać rekord", "cloud.dns.update": "Zmienić rekord", "cloud.dns.delete": "Usunąć rekord", "cloud.dns.proxy-toggle": "Przełączyć proxy rekordu" };
  const warnings = ["Zmiana zadziała w internecie po wygaśnięciu pamięci resolwerów (TTL rekordu: " + showDns("ttl", (plan.before || plan.after).ttl) + ")."].concat(reasons.map((r) => "Rekord krytyczny — " + r + "."));
  if (plan.after && plan.after.proxy && DNS_PROTECTED[plan.after.nazwa] && DNS_PROTECTED[plan.after.nazwa].startsWith("poczta")) warnings.push("Włączenie proxy dla hosta poczty przerwie SMTP i IMAP: proxy Cloudflare przepuszcza tylko ruch HTTP i HTTPS.");
  if (body.akcja === "cloud.dns.delete") warnings.push("Usunięty rekord przestaje odpowiadać; stan sprzed usunięcia zostaje w historii zmian DNS i można go odtworzyć (nowy identyfikator).");
  state.tokens.set(token, { akcja: body.akcja, cel, haslo: true });
  const details = [{ etykieta: "Strefa", wartosc: plan.zone }, { etykieta: "Rekord", wartosc: plan.recordId || "nowy (identyfikator nada Cloudflare)" }].concat(diffRows(plan.before, plan.after),
    [{ etykieta: "Sprawdzenie w DNS", wartosc: cel.sprawdz_dns === false ? "nie" : "tak (1.1.1.1)" }], reasons.length ? [{ etykieta: "Rekord krytyczny", wartosc: "tak: " + reasons.join("; ") }] : []);
  return [200, { ok: true, token, opis: verbs[body.akcja] + " " + target.typ + " " + target.nazwa + "?", ostrzezenia: warnings,
    ryzyko: high ? "wysokie" : "srednie", ryzyko_opis: (high ? "Wysokie ryzyko — " : "Średnie ryzyko — ") + (reasons.length ? "rekord krytyczny: błąd w nim może zatrzymać pocztę albo witrynę firmy." : (high ? "usunięty rekord przestaje działać w internecie od razu po wygaśnięciu pamięci resolwerów." : "zmiana DNS działa na wszystkich użytkowników domeny po wygaśnięciu pamięci resolwerów (TTL).")),
    odwracalne: "tak", cofniecie: "Tak: poprzedni stan rekordu zapisujemy w historii zmian DNS; przycisk „Cofnij” otwiera to samo okno (z hasłem) z akcją odwrotną.",
    szczegoly: details, krytyczne: reasons.length ? "Rekord krytyczny: " + reasons.join("; ") + "." : null, wymaga_hasla: true, wygasa_s: 120 }];
}

function executeDns(entry) {
  const cel = entry.cel;
  const plan = dnsPlan(cel, entry.akcja);
  if (plan.error) return plan.error[1];
  const records = dnsRecords(cel.strefa_id);
  let recordId = plan.recordId;
  if (entry.akcja === "cloud.dns.create") {
    recordId = (++state.recordNumber).toString(16).padStart(32, "d");
    records.push(toView(plan.after, recordId));
  } else if (entry.akcja === "cloud.dns.delete") records.splice(records.findIndex((r) => r.id === recordId), 1);
  else records[records.findIndex((r) => r.id === recordId)] = toView(plan.after, recordId);
  const target = plan.after || plan.before;
  const lookupKinds = ["A", "AAAA", "MX"];
  const dns = cel.sprawdz_dns === false ? null : (lookupKinds.includes(target.typ) && !(target.proxy && entry.akcja !== "cloud.dns.delete")
    ? { sprawdzono: true, resolwer: "1.1.1.1", odpowiedz: [target.wartosc], zgodne: true, uwaga: "Resolwer zwraca nową wartość." }
    : { sprawdzono: false, resolwer: "1.1.1.1", uwaga: lookupKinds.includes(target.typ) ? "Rekord z włączonym proxy: publiczny DNS zwraca adresy Cloudflare, nie wartość rekordu." : "Zapytanie DNS obsługuje typy A, AAAA, MX; rekord został sprawdzony w API Cloudflare." });
  const id = (++state.historyNumber).toString(16).padStart(16, "0");
  state.history.push({ id, czas: now(), akcja: entry.akcja, strefa_id: cel.strefa_id, strefa: plan.zone, rekord_id: recordId,
    przed: plan.before ? Object.assign({ id: recordId }, plan.before) : null, po: plan.after ? Object.assign({ id: recordId }, plan.after) : null,
    weryfikacja: { api: true, uwagi: [], dns }, cofniecie_wpisu: cel.cofniecie_wpisu || null, cofnieto_w: null });
  if (cel.cofniecie_wpisu) state.history.find((e) => e.id === cel.cofniecie_wpisu).cofnieto_w = id;
  const done = { "cloud.dns.create": "dodany", "cloud.dns.update": "zmieniony", "cloud.dns.delete": "usunięty", "cloud.dns.proxy-toggle": "przełączony (proxy)" }[entry.akcja];
  return { ok: true, komunikat: "Rekord " + target.typ + " " + target.nazwa + " został " + done + "; odczyt z API Cloudflare potwierdza stan po zmianie.", wiersze: dns && dns.uwaga ? [dns.uwaga] : [],
    szczegoly: { strefa: plan.zone, rekord: recordId, wpis_historii: id, sprawdzenie_api: "zgodne", sprawdzenie_dns: dns && dns.sprawdzono ? "zgodne" : "pominięte" } };
}

function dnsHistory(zoneId) {
  return { ok: true, wpisy: state.history.filter((e) => !zoneId || e.strefa_id === zoneId).slice().reverse().map((e) => Object.assign({}, JSON.parse(JSON.stringify(e)), { cofnij: inverse(e) })) };
}

/* Szczegóły strefy z aktualnymi (zmienionymi akcjami) rekordami i licznikami. */
function zoneEnvelope(id, variant) {
  const copy = envelope(fixtures.strefy[id], variant);
  const records = dnsRecords(id);
  Object.assign(copy.dane.dns.dane, { rekordy: JSON.parse(JSON.stringify(records)), liczba: records.length, wczytano: records.length });
  return copy;
}

/* Odczyt Cloudflare z prawem edycji DNS zależnym od wariantu (token bez DNS Write → stan „nie”). */
function cloudflareEnvelope(variant) {
  const copy = envelope(fixtures.cloudflare, variant);
  if (variant === "bez-dns") copy.dane.dns_edycja = { stan: "nie", powod: "Cloudflare odmówił zapisu DNS: token nie ma uprawnienia „DNS Write”.", token: "DANACO_CF_API_TOKEN", wygasa: null, dni_do_wygasniecia: null };
  const zones = copy.dane.strefy || [];
  for (const zone of zones) if (zone.dns && state.dns.has(zone.id)) zone.dns.liczba = state.dns.get(zone.id).length;
  return copy;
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
  // Bez pliku z danymi (serwer próbny innego testu niż Chmura) mock niczego nie obsługuje, jak pozostałe mocki stron.
  if (!fs.existsSync(path.join(katalog, "cloud-fixtures.json"))) return false;
  load(katalog);
  const log = licznik.cloud = licznik.cloud || { requests: [], prepared: [], executed: [], downloads: [], odswiezenia: 0 };
  const variant = scenariusz.chmura || "ok";
  const params = new URLSearchParams(zadanie.url.split("?")[1] || "");
  if (adres === "/api/akcje/przygotuj") {
    log.prepared.push({ serwer: cialo.serwer, akcja: cialo.akcja, cel: cialo.cel, pola: Object.keys(cialo).sort() });
    const [status, body] = cialo.akcja.startsWith("cloud.dns.") ? prepareDns(cialo, variant, "cloud-" + (++state.number)) : prepare(cialo);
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
    odpowiedz(zadanie, wynik, 200, entry.akcja.startsWith("cloud.dns.") ? executeDns(entry) : execute(entry));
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
  const table = { "/api/cloud/ovh": () => envelope(fixtures.ovh, variant), "/api/cloud/cloudflare": () => cloudflareEnvelope(variant), "/api/cloud/dns/historia": () => dnsHistory(params.get("strefa")),"/api/cloud/huggingface": () => huggingface(variant),
    "/api/cloud/magazyny": () => {
      const copy = envelope(fixtures.magazyny, variant);
      if (variant === "pusto") Object.assign(copy.dane, { magazyny: [] }), copy.alarmy = [];
      return copy;
    },
    "/api/cloud/limity": () => fixtures.limity,
    "/api/cloud/cloudflare/strefa": () => (fixtures.strefy[params.get("id")] ? zoneEnvelope(params.get("id"), variant) : null),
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
