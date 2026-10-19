"""Domena aktualizacji systemu: akcje strony (`akcje`: sprawdzenie listy poprawek i instalacja), zadanie instalacji uruchamiane poza usługą
diagnostyki (`zadanie`, podpolecenie `aktualizuj`) i wstrzymywanie pakietów (`wstrzymanie_pakietow`). Lista poprawek, blokada apt i stan zadania
to zbieracz (`zbieracze.aktualizacje`)."""

from http import HTTPStatus

# Akcje tej domeny odpowiadają wyłącznie kodami ogólnymi (`zle-zadanie`, `cel-niedozwolony`, `cel-zmienil-sie`, `blad-wykonania`),
# które mapuje warstwa HTTP; domena nie wprowadza własnych kodów błędów (W11 scala słowniki domen w fali 2).
KODY_BLEDOW: dict[str, HTTPStatus] = {}

__all__ = ["KODY_BLEDOW", "akcje", "wstrzymanie_pakietow", "zadanie"]
