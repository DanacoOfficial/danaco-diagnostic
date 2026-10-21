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
  up: "W górę",
  breadcrumbs: "Ścieżka",
  recentPages: "Ostatnio odwiedzone",
};

/* Nazwy stanów odczytu przy tytule strony: jeden zestaw w całym programie (bieżący, ręczny, nieaktualny, brak połączenia). */
export const FRESHNESS_STATES = {
  current: "bieżący odczyt",
  manual: "odczyt ręczny",
  stale: "nieaktualny odczyt",
  offline: "brak połączenia",
};
