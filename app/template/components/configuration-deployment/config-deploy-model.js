// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Wdrożenie katalogów repozytorium konfiguracji: plan, jego ważność i opisy wyniku (czysta logika bez DOM; testy w node) ----------
   Plan to wynik „Sprawdź plan” (narzędzie wdrożenia w trybie `sprawdz`: porównuje zatwierdzone pliki katalogu z tym, co jest wdrożone, i niczego nie zmienia).
   Plan jest ważny, dopóki repozytorium ma to samo ostatnie zatwierdzenie i te same niezatwierdzone zmiany; potem trzeba sprawdzić go od nowa. */
export const DEPLOY_OUTPUT_LINES = 12;

/* Klucz stanu repozytorium: ostatnie zatwierdzenie, liczba i lista niezatwierdzonych plików. Inny klucz = inny plan. */
export function deployPlanKey(stan) {
  const head = stan && stan.glowa ? stan.glowa.rewizja || "" : "";
  const changes = stan && Array.isArray(stan.zmiany) ? stan.zmiany.map((z) => z.rodzaj + ":" + z.sciezka).sort().join(",") : "";
  return head + "|" + (stan && Number.isFinite(stan.liczba_zmian) ? stan.liczba_zmian : 0) + "|" + changes;
}

/* Stan planu katalogu: none (nie sprawdzono), current (ważny), stale (repozytorium zmieniło się po sprawdzeniu). */
export function planFreshness(plan, key) {
  if (!plan) return "none";
  return plan.key === key ? "current" : "stale";
}

/* Plakietka planu: poziom i tekst dla stanu katalogu (zgodny, niezgodny, nieaktualny, nie sprawdzono, trwa). */
export function planBadge(plan, key, busy) {
  if (busy === "sprawdz") return { level: "info", text: "Sprawdzam…" };
  const freshness = planFreshness(plan, key);
  if (freshness === "none") return { level: "neutralna", text: "Nie sprawdzono" };
  if (freshness === "stale") return { level: "uwaga", text: "Plan nieaktualny" };
  const result = plan.dane || {};
  if (result.przekroczono_czas) return { level: "krytyczne", text: "Przekroczono czas" };
  if (result.ok) return { level: "ok", text: "Zgodne" };
  return { level: "uwaga", text: "Niezgodne" + (Number.isFinite(result.kod) ? " (kod " + result.kod + ")" : "") };
}

/* Początek wyjścia narzędzia do okna potwierdzenia: pierwsze wiersze bez pustych na końcu; reszta jest w widoku wyniku. */
export function outputExcerpt(text, maxLines) {
  const limit = Number.isFinite(maxLines) ? maxLines : DEPLOY_OUTPUT_LINES;
  const lines = String(text === null || text === undefined ? "" : text).replace(/\r\n/g, "\n").split("\n");
  while (lines.length && lines[lines.length - 1].trim() === "") lines.pop();
  if (!lines.length) return "(narzędzie nic nie wypisało)";
  return lines.length > limit ? lines.slice(0, limit).join("\n") + "\n… (jeszcze " + (lines.length - limit) + " wierszy)" : lines.join("\n");
}

/* Zdanie o planie do okna potwierdzenia wdrożenia. */
export function planSentence(plan) {
  if (!plan || !plan.dane) return "Plan nie był sprawdzony.";
  const result = plan.dane;
  if (result.przekroczono_czas) return "Sprawdzenie zgodności przekroczyło limit czasu.";
  if (result.ok) return "Pliki katalogu są zgodne z wdrożonymi albo narzędzie nie zgłasza rozbieżności.";
  return "Narzędzie zgłasza rozbieżność lub błąd" + (Number.isFinite(result.kod) ? " (kod " + result.kod + ")" : "") + ".";
}

/* Katalogi do wdrożenia: tylko te z narzędziem wdrożenia; `only` zawęża do jednego katalogu (karta pliku). */
export function deployCatalogs(stan, only) {
  const all = Array.isArray(stan && stan.katalogi) ? stan.katalogi : [];
  return only ? all.filter((k) => k.nazwa === only) : all;
}
