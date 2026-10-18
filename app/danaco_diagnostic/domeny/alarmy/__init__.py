"""Domena alarmów: akcje wyciszania alarmów na czas (`wyciszenia_akcje`) i powiadomienia o alarmach e-mailem oraz na telefon (`powiadomienia`).
Reguły alarmów i odczyt wyciszeń są zbieraczami (`zbieracze.alarmy`, `zbieracze.wyciszenia_alarmow`); ta domena tylko zmienia i wysyła."""

from http import HTTPStatus

# Akcje tej domeny odpowiadają wyłącznie kodami ogólnymi (`zle-zadanie`, `cel-niedozwolony`, `cel-zmienil-sie`, `blad-wykonania`),
# które mapuje warstwa HTTP; domena nie wprowadza własnych kodów błędów (W11 scala słowniki domen w fali 2).
KODY_BLEDOW: dict[str, HTTPStatus] = {}

__all__ = ["KODY_BLEDOW", "powiadomienia", "wyciszenia_akcje"]
