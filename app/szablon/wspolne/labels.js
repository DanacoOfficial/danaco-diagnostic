/* ---------- Słownik etykiet wspólnych czasowników (jedna lista; czysta logika bez DOM) ----------
   Rzecz wynika z kontekstu strony, więc etykieta nie ma wariantów typu „Odśwież koszty”. W etapie A używa go szkielet strony (Wstecz, Odśwież, Więcej, karty);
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
  undo: "Cofnij",
  confirmation: "Potwierdzenie",
  risk: "Ryzyko",
  undoable: "Czy da się cofnąć",
  wasWillBe: "Było → będzie",
  working: "Wykonuję…",
  up: "W górę",
  breadcrumbs: "Ścieżka",
  recentPages: "Ostatnio odwiedzone",
};

/* Komunikaty zasobu z danymi (etap B1): rzecz („co”) wynika z kontekstu strony i wchodzi w treść zdania, np. „Nie udało się pobrać listy usług: brak odpowiedzi.” */
export const MESSAGES = {
  noReason: "brak odpowiedzi",
  loading: (what) => "Wczytuję " + what + "…",
  loadFailed: (what, reason) => "Nie udało się pobrać " + what + ": " + reason + ".",
  empty: (what) => "Brak " + what,
  dataAge: (age) => "dane sprzed " + age,
};

/* Nazwy stanów odczytu przy tytule strony: jeden zestaw w całym programie (bieżący, ręczny, nieaktualny, brak połączenia). */
export const FRESHNESS_STATES = {
  current: "bieżący odczyt",
  manual: "odczyt ręczny",
  stale: "nieaktualny odczyt",
  offline: "brak połączenia",
};
