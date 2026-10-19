# app/danaco_diagnostic/domeny/alarmy

## Cel
Domena alarmów (warstwa 4): to, co zmienia stan albo wysyła wiadomości — akcje wyciszania alarmów na czas (`wycisz-alarm`,
`zdejmij-wyciszenie-alarmu`) i powiadomienia o alarmach e-mailem oraz na telefon. Reguły alarmów, odczyt wyciszeń i historia są zbieraczami
(`zbieracze/alarmy.py`, `zbieracze/wyciszenia_alarmow.py`, `zbieracze/historia_alarmow.py`); domena importuje zbieracz, nigdy odwrotnie.

## Kto korzysta
- rejestr akcji `akcje/rejestr.py` (`REJESTR`: `wycisz-alarm`, `zdejmij-wyciszenie-alarmu`) — wprost z `domeny.alarmy.wyciszenia_akcje`; zbieracz
  `wyciszenia_alarmow` trzyma tylko model (nazwy akcji, odczyt pliku) i niczego stąd nie reeksportuje;
- `usluga/kompozycja.py` i `usluga/probka.py` (powiadomienia po każdej próbce: `PowiadomieniaAlarmow`) — w fali 1 przez alias `danaco_diagnostic.powiadomienia_alarmow`;
- testy `testy/test_alarmy_dzialania.py`, `testy/test_powiadomienia_alarmow.py`, `testy/test_alarmy_zadan.py` (do fali 3 w `app/testy/`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | warstwa 4; docstring, `KODY_BLEDOW = {}` (domena odpowiada kodami ogólnymi), `__all__` | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `wyciszenia_akcje.py` | warstwa 4; `AKCJE`, `waliduj_cel`, `przygotuj`, `wykonaj`, `ustaw`, `zdejmij`: zapis pliku wyciszeń (atomowy, 0600, pod blokadą) | administrator | tak |
| `powiadomienia.py` | warstwa 4; e-mail i push o alarmach krytycznych z karencją i przypomnieniem, pliki kanałów w katalogu danych (dawne `powiadomienia_alarmow.py`) | administrator | tak |

Pliki danych (katalog danych serwera): `wyciszenia-alarmow.json` (zapisuje `wyciszenia_akcje`, czyta zbieracz), pliki stanu powiadomień zapisywane przez `powiadomienia.py`.

## Sprzątanie
Wygasłe wyciszenia są pomijane przy odczycie i usuwane przy kolejnym zapisie; powiadomienia trzymają tylko bieżące alarmy. Aliasy w korzeniu pakietu
usuwa W21 (fala 3).
