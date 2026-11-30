// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { errorReason } from "../../common/resource-model.js";
import { zmienKonfiguracje } from "../../common/configuration-data.js";

/* ---------- Repozytorium konfiguracji: zasób widoku i odczyty na żądanie ----------
   Odczyty widoku idą przez pamięć `common/configuration-data.js` (wpis: dane, blad, kod, trwa, pobrano). `entryResource` daje z wpisu obiekt o kształcie `Resource`,
   więc stany ładowania, odświeżania, błędu i braku danych rysuje wspólny `resourceView`. Odczyt wiersza rozwijanego tabeli jest obietnicą (`readConfigRepo`). */
export const CONFIG_REPO_LABELS = {
  newFile: "Nowy plik", edit: "Edytuj", deleteFile: "Usuń plik", gitPage: "Strona Git", gitOpen: "Otwórz w Git", checkPlan: "Sprawdź plan", runTests: "Uruchom testy", deploy: "Wdróż",
  revert: "Cofnij zmianę", revertAndDeploy: "Cofnij i wdróż", olderEntries: "Wczytaj starsze", loadCurrent: "Wczytaj aktualną", fullFile: "Cały plik", changesOnly: "Tylko zmiany",
  showDiff: "Różnice", showContent: "Treść", fileVersion: "Wersja pliku", currentVersion: "Bieżąca wersja", save: "Zapisz", saveAnyway: "Zapisz mimo błędu", saveRisk: "Zapisz mimo ryzyka", next: "Dalej",
};

/* Wpis pamięci odczytów jako zasób: brak danych i brak błędu to ładowanie, dane z trwającym pobraniem to odświeżanie, błąd zostawia stare dane. `isEmpty` (dane → prawda) wskazuje stan „brak”. */
export function entryResource(entry, retry, isEmpty) {
  const hasData = entry.dane !== null && entry.dane !== undefined;
  let state;
  if (entry.blad && !entry.trwa) state = "error";
  else if (!hasData) state = "loading";
  else if (entry.trwa) state = "refreshing";
  else state = isEmpty && isEmpty(entry.dane) ? "empty" : "ready";
  return { state, data: hasData ? entry.dane : null, error: entry.blad ? { message: errorReason(entry.blad), code: entry.kod || null } : null, fetchedAt: entry.pobrano || null, source: "manual", reload: retry || null };
}

/* Jednorazowy odczyt usługi (wiersz rozwijany tabeli, okno potwierdzenia): dane albo wyjątek z powodem po polsku. */
export async function readConfigRepo(server, operation, body) {
  const r = await zmienKonfiguracje(server, operation, body, false);
  if (!r.ok) throw new Error(r.blad);
  return r.dane;
}

/* Identyfikator wiersza tabeli w adresie (`?row=`): ścieżka pliku, gdy zawiera tylko dozwolone znaki, inaczej numer pozycji. */
export function configRowId(path, index) {
  return /^[A-Za-z0-9_.:@/+-]{1,200}$/.test(path) ? path : "pozycja-" + index;
}
