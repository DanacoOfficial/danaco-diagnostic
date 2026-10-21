// Testy modelu strony „Chmura” bez DOM: karty, tony, odnowienia, formaty, kafelki dostawców, alarmy, koszty, limity, panel obiektów i formularz wysyłania.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../szablon/komponenty/cloud/cloud-model.js";

const NB = " "; // twarda spacja między liczbą a jednostką

const ovhEnv = (over) => ({
  odczytano: "2026-10-21T18:00:00Z", nieaktualne: false, alarmy: [
    { id: "ovh:serwer:a:wkrotce", poziom: "ostrzezenie", dostawca: "ovh", tekst: "Serwer wygasa" }, { id: "ovh:domena:x:wygasla", poziom: "krytyczny", dostawca: "ovh", tekst: "Domena wygasła" }],
  dane: {
    serwery: { elementy: [{ odnowienie: { ocena: "wkrotce" } }, { odnowienie: { ocena: "ok" } }] }, domeny: { elementy: [{ odnowienie: { ocena: "wygasla" } }] },
    magazyny: { elementy: [{ uzycie_proc: 91 }, { uzycie_proc: 40 }, { uzycie_proc: null }] },
    rachunki: { miesiecznie: [{ miesiac: "2026-10", waluta: "PLN", suma: 150.5, rachunkow: 2 }] },
  }, ...over,
});

test("karta z adresu: znana albo pierwsza", () => {
  assert.equal(m.cloudTab(m.CLOUD_OVERVIEW_TABS, "koszty"), "koszty");
  assert.equal(m.cloudTab(m.CLOUD_OVERVIEW_TABS, "nie-ma"), "przeglad");
  assert.equal(m.cloudTab(m.CLOUD_PROVIDER_TABS.huggingface, undefined), "zasobniki");
  assert.deepEqual(m.CLOUD_PROVIDERS.map((p) => p.id), ["ovh", "cloudflare", "huggingface", "magazyny"]);
  assert.equal(m.cloudProvider("ovh").label, "OVH");
  assert.equal(m.cloudProvider("x"), null);
});

test("tony alarmów i zajętości według progów", () => {
  assert.deepEqual(["krytyczny", "ostrzezenie", "informacja", "inny"].map(m.cloudAlertTone), ["krytyczne", "uwaga", "info", "info"]);
  assert.deepEqual([null, 50, 85, 89.9, 90, 100].map((p) => m.cloudUsageTone(p)), ["neutralna", "ok", "uwaga", "uwaga", "krytyczne", "krytyczne"]);
  assert.equal(m.cloudUsageTone(80, 70, 95), "uwaga");
  assert.equal(m.cloudMeterLevel("ok"), "neutralne");
  assert.equal(m.cloudMeterLevel("uwaga"), "uwaga");
});

test("odnowienie: wygasła, wkrótce (ręczne i automatyczne), ok i brak daty", () => {
  assert.deepEqual(m.cloudRenewalView({ ocena: "wygasla", dni_do: -12, wygasa: "2026-10-10", automatyczne: false }).text, "Wygasła 12 dni temu");
  const manual = m.cloudRenewalView({ ocena: "wkrotce", dni_do: 14, wygasa: "2026-11-05", automatyczne: false });
  assert.deepEqual([manual.tone, manual.text], ["uwaga", "Za 14 dni"]);
  assert.match(manual.detail, /wyłączone — trzeba odnowić ręcznie/);
  const auto = m.cloudRenewalView({ ocena: "wkrotce", dni_do: 14, wygasa: "2026-11-05", automatyczne: true });
  assert.equal(auto.tone, "info");
  assert.deepEqual(m.cloudRenewalView({ ocena: "ok", dni_do: 90, wygasa: "2027-02-01", automatyczne: true }).text, "2027-02-01");
  assert.equal(m.cloudRenewalView(null).tone, "neutralna");
  assert.equal(m.cloudRenewalView({ ocena: "brak-danych", blad: "OVH odmówił" }).detail, "OVH odmówił");
});

test("stan serwera OVH: znane stany i nieznany", () => {
  assert.deepEqual(m.cloudServerState("ok"), { tone: "ok", text: "Działa" });
  assert.deepEqual(m.cloudServerState("running"), { tone: "ok", text: "Działa" });
  assert.deepEqual(m.cloudServerState("hackedBlocked"), { tone: "krytyczne", text: "Zablokowany po włamaniu" });
  assert.deepEqual(m.cloudServerState("dziwny"), { tone: "neutralna", text: "dziwny" });
  assert.deepEqual(m.cloudServerState(null), { tone: "neutralna", text: "nieznany" });
});

test("formaty: pieniądze, miesiące, bajty, szybkość, procent, liczby (twarda spacja przed jednostką)", () => {
  assert.equal(m.cloudMoney(150.5, "PLN"), "150,50" + NB + "PLN");
  assert.equal(m.cloudMoney(NaN, "PLN"), null);
  assert.equal(m.cloudMonthLabel("2026-10"), "październik 2026");
  assert.equal(m.cloudMonthLabel("zły"), "zły");
  assert.equal(m.cloudBytes(0), "0" + NB + "B");
  assert.equal(m.cloudBytes(5000), "4,88" + NB + "KiB");
  assert.equal(m.cloudBytes(910 * 1024 ** 3), "910" + NB + "GiB");
  assert.equal(m.cloudBytes(null), null);
  assert.equal(m.cloudSpeed(20 * 1024 * 1024), "20,0" + NB + "MiB/s");
  assert.equal(m.cloudSpeed(undefined), null);
  assert.equal(m.cloudPercent(91), "91" + NB + "%");
  assert.equal(m.cloudPercent(91.26), "91,3" + NB + "%");
  assert.equal(m.cloudCount(12345), new Intl.NumberFormat("pl-PL").format(12345));
  assert.equal(m.cloudCount(1234), "1234");
});

test("świeżość: najstarszy odczyt i dopisek o danych nieaktualnych", () => {
  const info = m.cloudFreshness([{ odczytano: "2026-10-21T18:00:00Z" }, { odczytano: "2026-10-21T17:00:00Z", nieaktualne: true, blad: { kod: "chmura-limit", komunikat: "Limit zapytań wyczerpany." } }, null]);
  assert.equal(info.at, Date.parse("2026-10-21T17:00:00Z"));
  assert.equal(info.note, "dane nieaktualne: Limit zapytań wyczerpany");
  assert.deepEqual(m.cloudFreshness([null]), { at: null, note: null });
});

test("kafelek OVH: liczby, odnowienia i najpełniejszy udział; stany ładowania i błędu", () => {
  const s = m.cloudProviderSummary("ovh", { env: ovhEnv(), error: null });
  assert.equal(s.state, "ok");
  assert.deepEqual(s.facts, [["Serwery", "2"], ["Domeny", "1"], ["Odnowienia ≤ 30 dni", "2"], ["Najpełniejszy udział", "91" + NB + "%"]]);
  assert.deepEqual([s.alerts, s.worst], [2, "krytyczny"]);
  assert.equal(m.cloudProviderSummary("ovh", { env: ovhEnv({ nieaktualne: true }), error: null }).state, "nieaktualne");
  assert.equal(m.cloudProviderSummary("ovh", { env: null, error: null }).state, "ladowanie");
  const blad = m.cloudProviderSummary("ovh", { env: null, error: { text: "Brak kluczy." } });
  assert.deepEqual([blad.state, blad.error], ["blad", "Brak kluczy."]);
});

test("kafelki Cloudflare, Hugging Face i magazynów", () => {
  const cf = m.cloudProviderSummary("cloudflare", { env: { alarmy: [], dane: { strefy: [{}, {}], workery: { elementy: [{}] }, analityka: { zablokowane: { stan: "ok", liczba: 45 }, ruch: { dzisiaj: { zapytania: 1234 } } } } } });
  assert.deepEqual(cf.facts, [["Strefy", "2"], ["Workery", "1"], ["Żądania dziś", "1234"], ["Zablokowane (24 h)", "45"]]);
  const cfBlad = m.cloudProviderSummary("cloudflare", { env: { alarmy: [], dane: { strefy: [], analityka: { stan: "brak-uprawnien" } } } });
  assert.deepEqual(cfBlad.facts[2], ["Żądania dziś", "—"]);
  const hf = m.cloudProviderSummary("huggingface", { env: { alarmy: [], dane: { zasobniki: [{}, {}], obiektow: 36, suma_b: 12475 } } });
  assert.deepEqual(hf.facts, [["Zasobniki", "2"], ["Obiekty", "36"], ["Rozmiar", "12,2" + NB + "KiB"]]);
  const mag = m.cloudProviderSummary("magazyny", { env: { alarmy: [{ poziom: "ostrzezenie" }], dane: { magazyny: [{ uzycie_proc: 91 }], rclone: { zdalne: [{}, {}] } } } });
  assert.deepEqual(mag.facts, [["Udziały", "1"], ["Najpełniejszy", "91" + NB + "%"], ["Zdalne rclone", "2"]]);
  assert.equal(mag.worst, "ostrzezenie");
});

test("alarmy ze wszystkich dostawców: od najpoważniejszych, w obrębie poziomu według dostawcy", () => {
  const list = m.cloudAllAlerts({
    ovh: { env: { nieaktualne: false, alarmy: [{ id: "a", poziom: "informacja", tekst: "b" }, { id: "c", poziom: "krytyczny", tekst: "z" }] } },
    cloudflare: { env: { nieaktualne: true, alarmy: [{ id: "d", poziom: "krytyczny", tekst: "a", dostawca: "cloudflare" }] } }, huggingface: { env: null }, magazyny: { env: { alarmy: [{ id: "e", poziom: "ostrzezenie", tekst: "x", dostawca: "magazyny" }] } },
  });
  assert.deepEqual(list.map((a) => a.id), ["d", "c", "e", "a"]);
  assert.equal(list[0].nieaktualny, true);
  assert.equal(list[1].dostawca, "ovh");
});

test("koszty: rachunki OVH, plany Cloudflare, uczciwe uwagi o tym, czego API nie podaje", () => {
  const costs = m.cloudCostRows({
    ovh: { env: ovhEnv() },
    cloudflare: { env: { dane: { koszty: { stan: "ok", elementy: [{ pozycja: "Workers Paid", kwota: 10, waluta: "USD" }] } } } },
    huggingface: { env: { dane: { koszty: { dostepne: false, komunikat: "Magazyn S3 Hugging Face nie podaje kosztów przez API." } } } },
  });
  assert.deepEqual(costs.rows.map((r) => [r.provider, r.period, r.amount, r.currency]), [["OVH", "październik 2026", 150.5, "PLN"], ["Cloudflare", "miesięcznie (plan)", 10, "USD"]]);
  assert.deepEqual(costs.totals, { PLN: 150.5, USD: 10 });
  assert.deepEqual(costs.notes, ["Hugging Face: Magazyn S3 Hugging Face nie podaje kosztów przez API."]);
  const empty = m.cloudCostRows({ ovh: { env: null }, cloudflare: { env: null }, huggingface: { env: null } });
  assert.equal(empty.rows.length, 0);
  assert.equal(empty.notes.length, 3);
  const denied = m.cloudCostRows({ ovh: { env: ovhEnv({ dane: { rachunki: { stan: "brak-uprawnien", komunikat: "OVH odmówił dostępu", miesiecznie: [] } } }) }, cloudflare: { env: { dane: { koszty: { stan: "brak-uprawnien", komunikat: "Token bez uprawnień do subskrypcji." } } } }, huggingface: { env: null } });
  assert.match(denied.notes[0], /^OVH: OVH odmówił dostępu/);
  assert.match(denied.notes[1], /^Cloudflare: Token bez uprawnień/);
});

test("limity zapytań: wiersze i ton według pozostałej liczby zapytań", () => {
  const rows = m.cloudLimitRows({ limity: { ovh: { limit_na_minute: 60, uzyto_w_oknie: 60, zostalo: 0, reset_za_s: 12, lacznie: 100, odrzucone: 3 }, cloudflare: { limit_na_minute: 60, uzyto_w_oknie: 55, zostalo: 5, reset_za_s: 30, lacznie: 9, odrzucone: 0 },
    huggingface: { limit_na_minute: 60, uzyto_w_oknie: 1, zostalo: 59, reset_za_s: 50, lacznie: 2, odrzucone: 0 } }, ostatnie_odczyty: { ovh: "2026-10-21T18:00:00Z", cloudflare: null } });
  assert.deepEqual(rows.map((r) => [r.id, r.label, r.tone, r.lastRead]), [["ovh", "OVH", "krytyczne", "2026-10-21T18:00:00Z"], ["cloudflare", "Cloudflare", "uwaga", null], ["huggingface", "Hugging Face", "ok", null]]);
  assert.deepEqual(m.cloudLimitRows(null), []);
});

test("panel obiektów: zasobnik i prefiks w adresie, okruszki, nazwy", () => {
  assert.deepEqual(m.cloudParsePanel("danaco-modele/modele/a/"), { bucket: "danaco-modele", prefix: "modele/a/" });
  assert.deepEqual(m.cloudParsePanel("danaco-modele"), { bucket: "danaco-modele", prefix: "" });
  for (const zly of [null, "", "X/", "a/\u0000", "ab/" + "x".repeat(250)]) assert.equal(m.cloudParsePanel(zly), null, String(zly).slice(0, 10));
  assert.equal(m.cloudPanelFor("b-b", "x/"), "b-b/x/");
  assert.equal(m.cloudPanelFor("b-b", ""), "b-b");
  assert.deepEqual(m.cloudObjectCrumbs("zbiory-a", "a/b/"), [{ label: "zbiory-a", prefix: "" }, { label: "a", prefix: "a/" }, { label: "b", prefix: "a/b/" }]);
  assert.equal(m.cloudObjectName("modele/bielik.gguf"), "bielik.gguf");
  assert.equal(m.cloudObjectName("a/b/"), "b");
});

test("formularz wysyłania: ścieżka bezwzględna, klucz bez „/” na początku, zasobnik", () => {
  assert.deepEqual(m.cloudUploadErrors({ path: "/danaco-server/danaco-cloud/a.bin", key: "a/a.bin", bucket: "danaco-modele" }), {});
  const errors = m.cloudUploadErrors({ path: "wzgledna", key: "/x", bucket: "" });
  assert.deepEqual(Object.keys(errors).sort(), ["bucket", "key", "path"]);
  assert.equal(m.cloudUploadErrors({ path: " ", key: "", bucket: "ab-cd" }).path, "Podaj ścieżkę pliku na serwerze.");
  assert.equal(m.cloudUploadErrors({ path: "/a\nb", key: "k", bucket: "ab-cd" }).path.startsWith("Ścieżka musi"), true);
  assert.equal(m.cloudSuggestKey("modele/", "/danaco-server/danaco-cloud/a.bin"), "modele/a.bin");
  assert.equal(m.cloudSuggestKey("", ""), "");
  assert.equal(m.CLOUD_MAX_DELETE_BATCH, 10);
  assert.match(m.CLOUD_NO_TRASH, /nie ma kosza/);
  assert.equal(m.cloudDeleteLabel(1), "Usuń z chmury");
  assert.equal(m.cloudDeleteLabel(0), "Usuń z chmury");
  assert.equal(m.cloudDeleteLabel(3), "Usuń zaznaczone (3)");
});

test("filtr listy, proxy strefy, certyfikaty i stan strefy", () => {
  const rows = [{ n: "Alfa" }, { n: "beta" }];
  assert.deepEqual(m.cloudFilterRows(rows, " AL ", (r) => r.n), [{ n: "Alfa" }]);
  assert.equal(m.cloudFilterRows(rows, "", (r) => r.n).length, 2);
  const proxy = m.cloudZoneProxy({ dns: { proxy: { wlaczone: 2, wylaczone: 1 }, obciete: true, wczytano: 100, liczba: 450 } });
  assert.deepEqual([proxy.tone, proxy.text], ["info", "2 z 3"]);
  assert.match(proxy.detail, /Policzono pierwsze 100 z 450/);
  assert.equal(m.cloudZoneProxy({ dns: { proxy: { wlaczone: 3, wylaczone: 0 } } }).tone, "ok");
  assert.equal(m.cloudZoneProxy({ dns: { proxy: { wlaczone: 0, wylaczone: 0 } } }).text, "brak rekordów");
  assert.equal(m.cloudZoneProxy({ dns: { blad: "403" } }).detail, "403");
  assert.equal(m.cloudZoneProxy({}).text, "brak danych");
  assert.deepEqual(["ok", "wkrotce", "wygasl", "brak-daty"].map((o) => m.cloudCertView({ ocena: o, dni_do: 19, wygasa: "2026-11-10" }).tone), ["ok", "uwaga", "krytyczne", "neutralna"]);
  assert.deepEqual(["active", "pending", "moved"].map(m.cloudStatusTone), ["ok", "uwaga", "neutralna"]);
});
