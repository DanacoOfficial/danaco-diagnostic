/* ---------- Chmura: dane widoków bez DOM (testy w node: testy/modele_js/cloud-model.test.mjs) ----------
   Pakiet na żądanie „cloud”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „cloud”.
   Koperta odczytu z usługi (`GET /api/cloud/<dostawca>`): `{ ok, dostawca, dane, odczytano, wiek_s, wazne_s, z_pamieci, nieaktualne, blad?, alarmy[], limity }`. */

export const CLOUD_PROVIDERS = [
  { id: "ovh", label: "OVH", lead: "Serwery, domeny, udziały i rachunki." },
  { id: "cloudflare", label: "Cloudflare", lead: "Strefy DNS, workery, certyfikaty i ruch." },
  { id: "huggingface", label: "Hugging Face", lead: "Zasobniki S3: rozmiar, obiekty i przesyłanie." },
  { id: "magazyny", label: "Magazyny sieciowe", lead: "Udziały, rclone i kopie zapasowe." },
];

export const CLOUD_OVERVIEW_TABS = [
  { id: "przeglad", label: "Przegląd" }, { id: "alarmy", label: "Alarmy" }, { id: "koszty", label: "Koszty" }, { id: "limity", label: "Limity" },
];

export const CLOUD_PROVIDER_TABS = {
  ovh: [{ id: "serwery", label: "Serwery" }, { id: "domeny", label: "Domeny" }, { id: "magazyny", label: "Magazyny" }, { id: "rachunki", label: "Rachunki" }],
  cloudflare: [{ id: "strefy", label: "Strefy" }, { id: "workery", label: "Workery" }, { id: "ruch", label: "Ruch" }],
  huggingface: [{ id: "zasobniki", label: "Zasobniki" }, { id: "obiekty", label: "Obiekty" }],
  magazyny: [{ id: "udzialy", label: "Udziały" }, { id: "rclone", label: "Rclone" }, { id: "kopie", label: "Kopie" }],
};

export const CLOUD_MAX_DELETE_BATCH = 10;
const CLOUD_BUCKET = /^[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$/;
const CLOUD_LEVELS = { krytyczny: 0, ostrzezenie: 1, informacja: 2 };
const CLOUD_MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"];

export function cloudProvider(id) {
  return CLOUD_PROVIDERS.find((p) => p.id === id) || null;
}

/* Karta z adresu (`?karta=`): znana albo domyślna (pierwsza). */
export function cloudTab(tabs, requested) {
  return tabs.some((t) => t.id === requested) ? requested : tabs[0].id;
}

export function cloudAlertTone(level) {
  return level === "krytyczny" ? "krytyczne" : (level === "ostrzezenie" ? "uwaga" : "info");
}

export function cloudAlertLabel(level) {
  return { krytyczny: "Krytyczny", ostrzezenie: "Ostrzeżenie", informacja: "Informacja" }[level] || "Informacja";
}

/* Zajętość: ton plakietki i miernika według progów usługi (domyślnie 85 % i 90 %). */
export function cloudUsageTone(percent, warn, critical) {
  if (!Number.isFinite(percent)) return "neutralna";
  return percent >= (critical || 90) ? "krytyczne" : (percent >= (warn || 85) ? "uwaga" : "ok");
}

export function cloudMeterLevel(tone) {
  return tone === "krytyczne" || tone === "uwaga" ? tone : "neutralne";
}

/* Odnowienie usługi z `serviceInfos`: ton, krótki tekst i opis do dymka. */
export function cloudRenewalView(renewal) {
  const r = renewal && typeof renewal === "object" ? renewal : {};
  const auto = r.automatyczne ? "Odnowienie automatyczne włączone." : "Odnowienie automatyczne wyłączone — trzeba odnowić ręcznie.";
  if (r.ocena === "wygasla") return { tone: "krytyczne", text: "Wygasła " + Math.abs(r.dni_do) + " dni temu", detail: "Data wygaśnięcia: " + r.wygasa + ". " + auto };
  if (r.ocena === "wkrotce") return { tone: r.automatyczne ? "info" : "uwaga", text: "Za " + r.dni_do + " dni", detail: "Data wygaśnięcia: " + r.wygasa + ". " + auto };
  if (r.ocena === "ok") return { tone: "ok", text: r.wygasa, detail: "Wygasa za " + r.dni_do + " dni. " + auto };
  return { tone: "neutralna", text: "brak daty", detail: r.blad || "OVH nie podał daty wygaśnięcia." };
}

const CLOUD_SERVER_STATES = {
  ok: ["ok", "Działa"], running: ["ok", "Działa"], active: ["ok", "Działa"], stopped: ["uwaga", "Zatrzymany"], stopping: ["uwaga", "Zatrzymuje się"], starting: ["info", "Uruchamia się"],
  rebooting: ["uwaga", "Restartuje"], installing: ["info", "Instalacja"], rescue: ["uwaga", "Tryb ratunkowy"], hacked: ["krytyczne", "Włamanie"], hackedblocked: ["krytyczne", "Zablokowany po włamaniu"],
};

export function cloudServerState(state) {
  return CLOUD_SERVER_STATES[String(state || "").toLowerCase()] ? { tone: CLOUD_SERVER_STATES[String(state).toLowerCase()][0], text: CLOUD_SERVER_STATES[String(state).toLowerCase()][1] }
    : { tone: "neutralna", text: state ? String(state) : "nieznany" };
}

export function cloudMoney(value, currency) {
  if (!Number.isFinite(value)) return null;
  return value.toFixed(2).replace(".", ",") + " " + (currency || "");
}

/* „2026-10” → „październik 2026”. */
export function cloudMonthLabel(month) {
  const m = /^(\d{4})-(\d{2})$/.exec(String(month || ""));
  return m && Number(m[2]) >= 1 && Number(m[2]) <= 12 ? CLOUD_MONTHS[Number(m[2]) - 1] + " " + m[1] : String(month || "");
}

export function cloudBytes(value) {
  if (!Number.isFinite(value)) return null;
  const units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"];
  let v = Math.abs(value);
  let i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1; }
  const places = i === 0 ? 0 : (v >= 100 ? 0 : (v >= 10 ? 1 : 2));
  return v.toFixed(places).replace(".", ",") + " " + units[i];
}

export function cloudSpeed(bytesPerSecond) {
  return Number.isFinite(bytesPerSecond) ? cloudBytes(bytesPerSecond) + "/s" : null;
}

export function cloudPercent(value) {
  return Number.isFinite(value) ? String(Math.round(value * 10) / 10).replace(".", ",") + " %" : null;
}

export function cloudCount(value) {
  return Number.isFinite(value) ? new Intl.NumberFormat("pl-PL").format(value) : null;
}

/* Wiek odczytu z koperty: znacznik czasu (ms) do opisu świeżości, dopisek o nieaktualnych danych i o limicie zapytań. */
export function cloudFreshness(envelopes) {
  const list = envelopes.filter((e) => e && typeof e.odczytano === "string");
  const times = list.map((e) => Date.parse(e.odczytano)).filter(Number.isFinite);
  const stale = list.filter((e) => e.nieaktualne);
  const note = stale.length ? (stale[0].blad ? "dane nieaktualne: " + stale[0].blad.komunikat.replace(/\.$/, "") : "dane nieaktualne") : null;
  return { at: times.length ? Math.min(...times) : null, note };
}

/* Kafelek dostawcy na przeglądzie: stan odczytu, kilka liczb i liczba alarmów. */
export function cloudProviderSummary(id, resource) {
  const env = resource && resource.env;
  if (!env) return { state: resource && resource.error ? "blad" : "ladowanie", facts: [], alerts: 0, error: resource && resource.error ? resource.error.text : null };
  const data = env.dane || {};
  const alerts = Array.isArray(env.alarmy) ? env.alarmy : [];
  const worst = alerts.reduce((w, a) => Math.min(w, CLOUD_LEVELS[a.poziom] === undefined ? 2 : CLOUD_LEVELS[a.poziom]), 3);
  const base = { state: env.nieaktualne ? "nieaktualne" : "ok", alerts: alerts.length, worst: worst === 3 ? null : Object.keys(CLOUD_LEVELS)[worst], error: null };
  if (id === "ovh") {
    const servers = (data.serwery && data.serwery.elementy) || [];
    const domains = (data.domeny && data.domeny.elementy) || [];
    const renewals = servers.concat(domains).filter((x) => x.odnowienie && (x.odnowienie.ocena === "wkrotce" || x.odnowienie.ocena === "wygasla")).length;
    const stores = (data.magazyny && data.magazyny.elementy) || [];
    const used = stores.map((s) => s.uzycie_proc).filter(Number.isFinite);
    return Object.assign(base, { facts: [["Serwery", String(servers.length)], ["Domeny", String(domains.length)], ["Odnowienia ≤ 30 dni", String(renewals)],
      ["Najpełniejszy udział", used.length ? cloudPercent(Math.max(...used)) : "—"]] });
  }
  if (id === "cloudflare") {
    const zones = data.strefy || [];
    const blocked = data.analityka && data.analityka.zablokowane && data.analityka.zablokowane.stan === "ok" ? data.analityka.zablokowane.liczba : null;
    const traffic = data.analityka && data.analityka.ruch ? data.analityka.ruch.dzisiaj.zapytania : null;
    return Object.assign(base, { facts: [["Strefy", String(zones.length)], ["Workery", String(((data.workery && data.workery.elementy) || []).length)],
      ["Żądania dziś", cloudCount(traffic) || "—"], ["Zablokowane (24 h)", blocked === null ? "—" : cloudCount(blocked)]] });
  }
  if (id === "huggingface") {
    return Object.assign(base, { facts: [["Zasobniki", String((data.zasobniki || []).length)], ["Obiekty", cloudCount(data.obiektow) || "—"], ["Rozmiar", cloudBytes(data.suma_b) || "—"]] });
  }
  const mounts = data.magazyny || [];
  const used = mounts.map((m) => m.uzycie_proc).filter(Number.isFinite);
  return Object.assign(base, { facts: [["Udziały", String(mounts.length)], ["Najpełniejszy", used.length ? cloudPercent(Math.max(...used)) : "—"],
    ["Zdalne rclone", String(((data.rclone && data.rclone.zdalne) || []).length)]] });
}

/* Alarmy ze wszystkich wczytanych dostawców: od najpoważniejszych, w obrębie poziomu według dostawcy i opisu. */
export function cloudAllAlerts(resources) {
  const out = [];
  for (const [provider, resource] of Object.entries(resources)) {
    const env = resource && resource.env;
    if (env && Array.isArray(env.alarmy)) for (const a of env.alarmy) out.push(Object.assign({}, a, { dostawca: a.dostawca || provider, nieaktualny: !!env.nieaktualne }));
  }
  return out.sort((a, b) => (CLOUD_LEVELS[a.poziom] ?? 9) - (CLOUD_LEVELS[b.poziom] ?? 9) || a.dostawca.localeCompare(b.dostawca) || a.tekst.localeCompare(b.tekst));
}

/* Koszty miesięczne z API dostawców: wiersze i uczciwa informacja, czego API nie podaje. */
export function cloudCostRows(resources) {
  const rows = [];
  const notes = [];
  const ovh = resources.ovh && resources.ovh.env && resources.ovh.env.dane;
  if (ovh) {
    const months = (ovh.rachunki && ovh.rachunki.miesiecznie) || [];
    for (const m of months) rows.push({ provider: "OVH", item: "Rachunki z " + m.rachunkow + " fakt.", period: cloudMonthLabel(m.miesiac), amount: m.suma, currency: m.waluta, key: "ovh|" + m.miesiac + "|" + m.waluta });
    if (!months.length) notes.push(ovh.rachunki && ovh.rachunki.stan && ovh.rachunki.stan !== "ok" ? "OVH: " + (ovh.rachunki.komunikat || "brak odczytu rachunków.") : "OVH: brak rachunków z ostatnich miesięcy.");
  } else {
    notes.push("OVH: koszty pojawią się po wczytaniu danych dostawcy.");
  }
  const cf = resources.cloudflare && resources.cloudflare.env && resources.cloudflare.env.dane;
  if (cf && cf.koszty && cf.koszty.stan === "ok") {
    for (const item of cf.koszty.elementy || []) rows.push({ provider: "Cloudflare", item: item.pozycja, period: "miesięcznie (plan)", amount: item.kwota, currency: item.waluta, key: "cf|" + item.pozycja });
  } else if (cf) {
    notes.push("Cloudflare: " + ((cf.koszty && cf.koszty.komunikat) || "API nie podaje kosztów."));
  } else {
    notes.push("Cloudflare: koszty pojawią się po wczytaniu danych dostawcy.");
  }
  const hf = resources.huggingface && resources.huggingface.env && resources.huggingface.env.dane;
  notes.push(hf && hf.koszty ? "Hugging Face: " + hf.koszty.komunikat : "Hugging Face: magazyn S3 nie podaje kosztów przez API.");
  const totals = {};
  for (const row of rows) if (Number.isFinite(row.amount)) totals[row.currency || ""] = Math.round(((totals[row.currency || ""] || 0) + row.amount) * 100) / 100;
  return { rows, notes, totals };
}

export function cloudLimitRows(limits) {
  const names = { ovh: "OVH", cloudflare: "Cloudflare", huggingface: "Hugging Face" };
  return Object.entries((limits && limits.limity) || {}).map(([id, l]) => ({
    id, label: names[id] || id, perMinute: l.limit_na_minute, used: l.uzyto_w_oknie, left: l.zostalo, resetIn: l.reset_za_s, total: l.lacznie, denied: l.odrzucone,
    lastRead: limits.ostatnie_odczyty ? limits.ostatnie_odczyty[id] || null : null, tone: l.zostalo === 0 ? "krytyczne" : (l.zostalo <= Math.max(3, l.limit_na_minute * 0.15) ? "uwaga" : "ok"),
  }));
}

/* Zasobnik i prefiks w parametrze `?panel=` (np. „danaco-modele/modele/”). */
export function cloudParsePanel(panel) {
  if (typeof panel !== "string" || !panel) return null;
  const slash = panel.indexOf("/");
  const bucket = slash === -1 ? panel : panel.slice(0, slash);
  const prefix = slash === -1 ? "" : panel.slice(slash + 1);
  return CLOUD_BUCKET.test(bucket) && !/[\u0000-\u001f\u007f]/.test(prefix) && prefix.length <= 200 ? { bucket, prefix } : null;
}

export function cloudPanelFor(bucket, prefix) {
  return bucket + (prefix ? "/" + prefix : "");
}

export function cloudObjectCrumbs(bucket, prefix) {
  const crumbs = [{ label: bucket, prefix: "" }];
  const parts = String(prefix || "").split("/").filter(Boolean);
  parts.forEach((part, i) => crumbs.push({ label: part, prefix: parts.slice(0, i + 1).join("/") + "/" }));
  return crumbs;
}

export function cloudObjectName(key) {
  const parts = String(key).split("/").filter(Boolean);
  return parts.length ? parts[parts.length - 1] : String(key);
}

/* Formularz wysyłania pliku: błędy pól (ścieżka na serwerze i klucz w zasobniku); puste = można przejść do okna potwierdzenia. */
export function cloudUploadErrors(values) {
  const errors = {};
  const path = String(values.path || "").trim();
  const key = String(values.key || "");
  if (!path) errors.path = "Podaj ścieżkę pliku na serwerze.";
  else if (!path.startsWith("/") || /[\u0000-\u001f\u007f]/.test(path) || path.length > 4096) errors.path = "Ścieżka musi być bezwzględna (zaczynać się od „/”).";
  if (!key) errors.key = "Podaj klucz obiektu w zasobniku.";
  else if (/[\u0000-\u001f\u007f]/.test(key) || key.length > 900 || key.startsWith("/")) errors.key = "Klucz nie może zaczynać się od „/” ani zawierać znaków sterujących.";
  if (!CLOUD_BUCKET.test(String(values.bucket || ""))) errors.bucket = "Wybierz zasobnik.";
  return errors;
}

/* Klucz domyślny: prefiks bieżącego katalogu + nazwa pliku ze ścieżki. */
export function cloudSuggestKey(prefix, path) {
  const name = String(path || "").split("/").filter(Boolean).pop() || "";
  return name ? String(prefix || "") + name : "";
}

export function cloudFilterRows(rows, text, pick) {
  const needle = String(text || "").trim().toLowerCase();
  return needle ? rows.filter((row) => String(pick(row)).toLowerCase().includes(needle)) : rows;
}

/* Proxy strefy: ile rekordów A/AAAA/CNAME przechodzi przez Cloudflare. */
export function cloudZoneProxy(zone) {
  const dns = zone && zone.dns;
  if (!dns || dns.blad || !dns.proxy) return { tone: "neutralna", text: "brak danych", detail: dns && dns.blad ? dns.blad : "Rekordów DNS nie odczytano." };
  const on = dns.proxy.wlaczone;
  const off = dns.proxy.wylaczone;
  if (on + off === 0) return { tone: "neutralna", text: "brak rekordów", detail: "Strefa nie ma rekordów A, AAAA ani CNAME." };
  return { tone: off === 0 ? "ok" : "info", text: on + " z " + (on + off), detail: on + " rekordów przechodzi przez proxy Cloudflare, " + off + " łączy się bezpośrednio." + (dns.obciete ? " Policzono pierwsze " + dns.wczytano + " z " + dns.liczba + " rekordów." : "") };
}

export function cloudCertView(cert) {
  if (cert.ocena === "wygasl") return { tone: "krytyczne", text: "Wygasł" };
  if (cert.ocena === "wkrotce") return { tone: "uwaga", text: "Za " + cert.dni_do + " dni" };
  if (cert.ocena === "ok") return { tone: "ok", text: cert.wygasa };
  return { tone: "neutralna", text: "brak daty" };
}

export function cloudStatusTone(status) {
  return status === "active" ? "ok" : (status === "pending" || status === "initializing" ? "uwaga" : "neutralna");
}

/* Ostrzeżenie o braku kosza pokazywane przy każdym usuwaniu obiektów (jedno źródło tekstu dla listy i okna). */
export const CLOUD_NO_TRASH = "W chmurze nie ma kosza ani wersji obiektów: usunięty obiekt znika bezpowrotnie.";

export function cloudDeleteLabel(count) {
  return count === 1 ? "Usuń z chmury" : "Usuń zaznaczone (" + count + ")";
}
