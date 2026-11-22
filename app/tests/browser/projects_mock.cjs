// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock API stron „Projekty” i „Repozytoria” w serwerze próbnym (stub-api.cjs): trasy GET `/api/projects`, `/api/projects/detail`, `/api/repositories`, `/api/repositories/detail`.
// Odpowiedzi czyta z pliku `projects-api.json` obok stanu (zapisuje go test z wyniku prawdziwego kodu backendu: `projects_browser_data.py`); bez pliku nic nie obsługuje.
// Warianty w scenariusz.projekty: "ok", "pusto" (brak projektów i repozytoriów), "github-blad" (GitHub niedostępny), "serwer-blad" (drugi serwer nie odpowiada),
// "blad" (500 na każdej trasie), "wygasla" (401).
const fs = require("fs");
const path = require("path");

let dane = null;

function wczytaj(katalog) {
  if (dane === null) {
    const plik = path.join(katalog, "projects-api.json");
    dane = fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : false;
  }
  return dane;
}

function zeruj() {
  dane = null;
}

function wariant(odpowiedz, wariantNazwa) {
  const kopia = JSON.parse(JSON.stringify(odpowiedz));
  if (wariantNazwa === "pusto") {
    if (kopia.projects) kopia.projects = [];
    if (kopia.repositories) kopia.repositories = [];
  }
  if (wariantNazwa === "serwer-blad") {
    const blad = { code: "serwer-niedostepny", message: "Brak połączenia SSH z serwerem danaco-nexus." };
    if (kopia.servers) kopia.servers = kopia.servers.map((s) => (s.server === "danaco-nexus" ? { server: s.server, ok: false, error: blad, collected: null } : s));
    if (kopia.projects) kopia.projects = kopia.projects.filter((p) => p.server !== "danaco-nexus");
    if (kopia.repositories) kopia.repositories = kopia.repositories.map((r) => Object.assign(r, { clones: r.clones.filter((c) => c.server !== "danaco-nexus") }));
  }
  if (wariantNazwa === "github-blad" && kopia.repositories) {
    const blad = { code: "siec", message: "GitHub nie odpowiada (TimeoutError)." };
    kopia.github = { ok: false, error: blad, collected: null, rate_limit_remaining: null };
    kopia.repositories = kopia.repositories.filter((r) => r.clones.length).map((r) => Object.assign(r, { github: null, github_error: blad }));
  }
  return kopia;
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  if (!adres.startsWith("/api/projects") && !adres.startsWith("/api/repositories")) return false;
  const { odpowiedz, licznik, scenariusz, katalog } = pomocnicy;
  const zrodlo = wczytaj(katalog);
  if (!zrodlo) return false;
  const log = licznik.projekty = licznik.projekty || { requests: [] };
  log.requests.push(zadanie.method + " " + zadanie.url);
  const nazwa = scenariusz.projekty || "ok";
  if (nazwa === "wygasla") { odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się na stronie diagnostyki." }); return true; }
  if (nazwa === "blad") { odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wystąpił nieoczekiwany błąd. Szczegóły są w dzienniku usługi." }); return true; }
  const parametry = new URLSearchParams(zadanie.url.split("?")[1] || "");
  if (zadanie.method !== "GET") { odpowiedz(zadanie, wynik, 405, { ok: false, kod: "zla-metoda", komunikat: "Ta ścieżka nie obsługuje tej metody." }); return true; }
  let odp = null;
  if (adres === "/api/projects") odp = zrodlo.lista_projektow;
  else if (adres === "/api/projects/detail") odp = zrodlo.szczegoly_projektow[parametry.get("server") + ":" + parametry.get("id")];
  else if (adres === "/api/repositories") odp = zrodlo.lista_repozytoriow;
  else if (adres === "/api/repositories/detail") {
    odp = zrodlo.szczegoly_repozytoriow[parametry.get("id")];
    if (odp && nazwa === "github-blad") {
      odp = JSON.parse(JSON.stringify(odp));
      odp.repository.github = null;
      odp.repository.github_error = { code: "siec", message: "GitHub nie odpowiada (TimeoutError)." };
    }
  }
  if (!odp) { odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiego projektu albo repozytorium." }); return true; }
  odpowiedz(zadanie, wynik, 200, adres.endsWith("/detail") ? odp : wariant(odp, nazwa));
  return true;
}

module.exports = { obsluz, zeruj };
