// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Słownik etykiet wspólnych czasowników (jedna lista; czysta logika bez DOM) ----------
   Rzecz wynika z kontekstu strony, więc etykieta nie ma wariantów typu „Odśwież koszty”. Używa go szkielet strony (Wstecz, Odśwież, Więcej, karty);
   etykiety w pozostałych widokach przechodzą na słownik razem z ich przebudową. */
export const LABELS = {
  back: "Wstecz",
  refresh: "Odśwież",
  retry: "Spróbuj ponownie",
  apply: "Zastosuj",
  restoreValues: "Przywróć wartości",
  cancel: "Anuluj",
  close: "Zamknij",
  delete: "Usuń",
  more: "Więcej",
  current: "Bieżący",
  undo: "Cofnij",
  confirmation: "Potwierdzenie",
  ownerPassword: "Hasło Danaco Official",
  risk: "Ryzyko",
  undoable: "Czy da się cofnąć",
  wasWillBe: "Było → będzie",
  working: "Wykonuję…",
  tiles: "Kafelki",
  list: "Lista",
  view: "Widok",
  sortBy: "Sortuj",
  search: "Szukaj",
  clear: "Wyczyść",
  repairSelected: "Napraw zaznaczone",
  clearSelection: "Odznacz",
  select: "Zaznacz",
  sortState: "Stan",
  sortName: "Nazwa",
  sortChanged: "Ostatnia zmiana",
  whatToDo: "Co możesz zrobić",
  facts: "Fakty",
  related: "Powiązane",
  openAsPage: "Otwórz jako stronę",
  up: "W górę",
  breadcrumbs: "Ścieżka",
  recentPages: "Ostatnio odwiedzone",
};

/* Komunikaty zasobu z danymi: rzecz („co”) wynika z kontekstu strony i wchodzi w treść zdania, np. „Nie udało się pobrać listy usług: brak odpowiedzi.” */
/* Liczba mnoga po polsku: 1 → „jedna”, 2–4 (poza 12–14) → „kilka”, reszta → „wiele” (np. 1 zmiana, 2 zmiany, 5 zmian). */
export function pluralPl(n, one, few, many) {
  const abs = Math.abs(n);
  if (abs === 1) return one;
  const last = abs % 10;
  const lastTwo = abs % 100;
  return last >= 2 && last <= 4 && !(lastTwo >= 12 && lastTwo <= 14) ? few : many;
}

export const MESSAGES = {
  noReason: "brak odpowiedzi",
  changeCount: (n) => (n === 0 ? "Brak zmian" : n + " " + pluralPl(n, "zmiana", "zmiany", "zmian")),
  selectedCount: (n) => "Zaznaczone: " + n,
  showMore: (n) => "Pokaż jeszcze " + n + " w normie",
  hideMore: "Ukryj elementy w normie",
  noMatches: "Nic nie pasuje do filtrów.",
  itemGone: "Tej pozycji już nie ma.",
  allNormal: "Wszystko w normie.",
  unratedOf: (n, all) => "Bez oceny: " + n + " z " + all,
  stateCount: (label, n) => label + ": " + n,
  countOf: (shown, all) => shown + " z " + all,
  required: "To pole jest wymagane.",
  invalidEmail: "Podaj poprawny adres e-mail.",
  invalidNumber: "Podaj liczbę.",
  tooSmall: (min) => "Wartość nie może być mniejsza niż " + min + ".",
  tooLarge: (max) => "Wartość nie może być większa niż " + max + ".",
  tooLong: (max) => "Najwyżej " + max + " " + pluralPl(max, "znak", "znaki", "znaków") + ".",
  invalidFormat: "Wartość ma niepoprawny format.",
  formErrors: (n) => (n === 1 ? "Formularz ma 1 błąd." : "Formularz ma " + n + " " + pluralPl(n, "błąd", "błędy", "błędów") + "."),
  loading: (what) => "Wczytuję " + what + "…",
  loadFailed: (what, reason) => "Nie udało się pobrać " + what + ": " + reason + ".",
  empty: (what) => "Brak " + what,
  dataAge: (age) => "dane sprzed " + age,
};

/* Zespół agentów w tle (Zlecenia) i ocena reguł hooków: nazwy według funkcji (zamiast dawnych określeń technicznych). */
export const TEAM_LABELS = { queue: "Kolejka zespołu", inQueue: "W kolejce zespołu" };
export const HOOK_LABELS = { evaluationUnavailable: "Ocena reguł niedostępna" };

/* Stany oceny obszaru i elementu listy: te same nazwy w kafelkach, filtrach i plakietkach. */
export const STATE_LABELS = { krytyczne: "Wymaga reakcji", uwaga: "Wymaga uwagi", info: "Informacja", ok: "W normie", neutralna: "Bez oceny" };

/* Nazwy stanów odczytu przy tytule strony: jeden zestaw w całym programie (bieżący, ręczny, nieaktualny, brak połączenia). */
export const FRESHNESS_STATES = {
  current: "bieżący odczyt",
  manual: "odczyt ręczny",
  stale: "nieaktualny odczyt",
  offline: "brak połączenia",
};
