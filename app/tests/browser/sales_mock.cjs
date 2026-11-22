// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock API strony „Sprzedaż” w serwerze próbnym (stub-api.cjs): trasy GET `/api/sales/…` w kształcie odpowiedzi usługi. Dane (`sales.json`) zapisuje test
// z prawdziwego kodu (`Sales` na mocku Stripe i NBP); mock tylko filtruje, sortuje i dzieli na strony listę transakcji. Tylko testy: plik nie trafia do strony ani do usługi.
// Warianty w scenariusz.sales: "ok" (domyślny), "test" (tryb testowy Stripe), "no-key" (503 stripe-no-key), "error" (502 stripe-denied), "stale"
// (odczyt sprzed 10 min i błąd odświeżenia), "empty" (bez płatności), "slow" (opóźnienie odpowiedzi 1,2 s), "no-visits" (konwersja bez danych o odwiedzinach).
const fs = require("fs");
const path = require("path");

let dane = null;

function wczytaj(katalog) {
  if (!dane && fs.existsSync(path.join(katalog, "sales.json"))) dane = JSON.parse(fs.readFileSync(path.join(katalog, "sales.json"), "utf8"));
  return dane;
}

function zeruj() {
  dane = null;
}

const STATUSY_UDANE = ["udana", "zwrocona", "zwrot_czesciowy", "spor"];

function swiezosc(wariant) {
  const teraz = Date.now() / 1000;
  const pobrano = wariant === "stale" ? teraz - 600 : teraz - 20;
  return { pobrano, wiek_s: Math.round(teraz - pobrano), waznosc_s: 150, stan: wariant === "stale" ? "stale" : "current", z_pamieci: wariant === "stale" };
}

function meta(wariant) {
  return {
    serwer: "danaco-nexus", tryb: wariant === "test" ? "test" : "live", waluta: "PLN", okno_dni: 70, swiezosc: swiezosc(wariant),
    blad_odswiezenia: wariant === "stale" ? "Stripe nie odpowiedział na czas." : null, ostrzezenia: wariant === "warnings" ? ["NBP: brak odpowiedzi dla EUR."] : [],
  };
}

function lista(d, params, wariant) {
  const okres = params.get("okres") || "30";
  const okno = okres === "wszystko" ? [0, Infinity] : d.windows[okres];
  let wiersze = wariant === "empty" ? [] : d.transactions.filter((t) => t.ts >= okno[0] && t.ts <= okno[1]);
  for (const pole of ["status", "rodzaj", "platforma", "produkt"]) if (params.get(pole)) wiersze = wiersze.filter((t) => t[pole] === params.get(pole));
  const q = (params.get("q") || "").toLowerCase();
  if (q) wiersze = wiersze.filter((t) => (t.produkt + " " + t.klient + " " + t.id + " " + t.platforma_nazwa).toLowerCase().includes(q));
  const sortuj = params.get("sortuj") || "-ts";
  const pole = sortuj.replace(/^-/, "");
  const klucz = (t) => (pole === "kwota_pln" ? (t.kwota_pln === null ? -1 : t.kwota_pln) : (["produkt", "platforma", "status", "waluta"].includes(pole) ? String(t[pole]).toLowerCase() : t.ts));
  wiersze.sort((a, b) => (klucz(a) < klucz(b) ? -1 : klucz(a) > klucz(b) ? 1 : (a.ts - b.ts) || (a.id < b.id ? -1 : 1)));
  if (sortuj.startsWith("-")) wiersze.reverse();
  const naStronie = Number(params.get("na_stronie") || 25);
  const strona = Number(params.get("strona") || 1);
  const udane = wiersze.filter((t) => STATUSY_UDANE.includes(t.status));
  return {
    ok: true, filtr: { okres, status: params.get("status") || "", rodzaj: params.get("rodzaj") || "", platforma: params.get("platforma") || "", produkt: params.get("produkt") || "", q, sortuj },
    razem: wiersze.length, strona, na_stronie: naStronie, suma_pln: udane.reduce((s, t) => s + (t.kwota_pln || 0), 0), udane: udane.length, bez_kursu: udane.filter((t) => t.kwota_pln === null).length,
    transakcje: wiersze.slice((strona - 1) * naStronie, strona * naStronie), produkty: d.products, platformy: d.platforms, ...meta(wariant),
  };
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  if (!adres.startsWith("/api/sales/")) return false;
  const log = licznik.sales = licznik.sales || { zadania: [] };
  const parametry = new URLSearchParams(zadanie.url.split("?")[1] || "");
  const nazwa = adres.slice("/api/sales/".length);
  log.zadania.push(zadanie.method + " " + nazwa + "?" + parametry.toString());
  const wariant = scenariusz.sales || "ok";
  const d = wczytaj(pomocnicy.katalog);
  if (!d) { odpowiedz(zadanie, wynik, 503, { ok: false, kod: "stripe-no-key", komunikat: "Brak danych próbnych sprzedaży." }); return true; }
  const wyslij = () => {
    if (zadanie.method !== "GET") return odpowiedz(zadanie, wynik, 405, { ok: false, kod: "zla-metoda", komunikat: "Ta ścieżka nie obsługuje tej metody." });
    if (wariant === "no-key" && nazwa !== "sources") return odpowiedz(zadanie, wynik, 503, { ok: false, kod: "stripe-no-key", komunikat: "Brak klucza Stripe tylko do odczytu na serwerze danaco-nexus (plik nie istnieje)." });
    if (wariant === "error" && nazwa !== "sources") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "stripe-denied", komunikat: "Stripe odmówił dostępu temu kluczowi." });
    const okres = parametry.get("okres") || "30";
    if (nazwa === "overview") {
      if (!d.overview[okres]) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "dane-niepoprawne", komunikat: "Nieznany okres." });
      const p = JSON.parse(JSON.stringify(d.overview[okres]));
      if (wariant === "empty") {
        for (const o of Object.values(p.okresy)) for (const k of Object.keys(o.biezace)) o.biezace[k] = k === "sredni_koszyk" ? null : 0;
        p.wg_platform = []; p.wg_produktu = []; p.szereg.punkty.forEach((x) => { x.przychod = 0; x.transakcje = 0; x.poprzedni = 0; });
      }
      return odpowiedz(zadanie, wynik, 200, Object.assign(p, meta(wariant)));
    }
    if (nazwa === "transactions") return odpowiedz(zadanie, wynik, 200, lista(d, parametry, wariant));
    if (nazwa === "subscriptions") return odpowiedz(zadanie, wynik, 200, Object.assign(JSON.parse(JSON.stringify(d.subscriptions[okres] || d.subscriptions["30"])), meta(wariant)));
    if (nazwa === "sources") {
      const z = JSON.parse(JSON.stringify(d.sources));
      const stripe = z.zrodla.find((x) => x.id === "stripe");
      if (wariant === "no-key") Object.assign(stripe, { stan: "stripe-no-key", tryb: null, klucz_ograniczony: null, opis: "Brak klucza Stripe tylko do odczytu na serwerze danaco-nexus (plik nie istnieje).", decyzja: d.key_decision });
      stripe.tryb = wariant === "test" ? "test" : "live";
      return odpowiedz(zadanie, wynik, 200, z);
    }
    if (nazwa === "conversion") {
      const k = JSON.parse(JSON.stringify(d.conversion[okres] || d.conversion["30"]));
      if (wariant === "no-visits") {
        k.uwagi = ["Brak danych o odwiedzinach: Statystyki odwiedzin są niedostępne na tym serwerze."];
        for (const p of k.platformy) Object.assign(p, { odwiedziny: null, goscie: null, konwersja_proc: null, przychod_na_odwiedziny: null, malo_odwiedzin: false });
      }
      return odpowiedz(zadanie, wynik, 200, Object.assign(k, { tryb: wariant === "test" ? "test" : "live" }));
    }
    return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiego zestawienia." });
  };
  if (wariant === "slow") setTimeout(wyslij, 1200);
  else wyslij();
  return true;
}

module.exports = { obsluz, zeruj };
