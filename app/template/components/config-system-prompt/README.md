<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-instrukcja

## Cel
Okno „Instrukcja” w zakładce Danaco Config: właściciel wpisuje treść podstawy instrukcji miejsca i dopisek, wybiera sposób i drogę podania oraz bloki wspólne miejsca,
a w drugiej karcie edytuje bloki wspólne (`danaco-system-prompt-config/common`). Blok zwykły zapisuje się wprost, blok będący dowiązaniem do zasad serwera zapisuje plik docelowy
(dowiązania panel nie usuwa), a blok generowany zapisuje dwa źródła i odtwarza kopię generatorem. Zmiana przechodzi podgląd (`config-podglad-zasobu`), okno potwierdzenia
z jednym przyciskiem i zapis z próbą złożenia wszystkich miejsc, które czytają zmieniany plik.

Instrukcja konta w obecnym układzie (`system-prompt.json`) jest jedną uporządkowaną listą `source` (pliki Markdown pod `danaco-system-prompt-config`; model renderu nie wyróżnia
w niej podstawy ani bloków). Okno edytuje treść własnego pliku konta (`<projekt>/<miejsce>/system-prompt.md`, tworzonego przy pierwszej zmianie treści i dopisywanego na początek listy)
oraz listę `source` (dodanie, usunięcie, kolejność; pusta lista jest poprawna). Konto z `layer` jest w tym oknie tylko do odczytu: jego instrukcję edytuje edytor bloków warstwy.
Żądanie podglądu dla konta: pola `tresc` i `zrodlo` (pełne ścieżki).

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescInstrukcji(raport)`; `raport` to odpowiedź `GET /api/danaco-config/raport` (lista miejsc, `serwer_zapisu`).
- Dane: `GET /api/danaco-config/instrukcja?id=`, `GET /api/danaco-config/bloki`, `GET /api/danaco-config/blok?nazwa=`, `POST /api/danaco-config/podglad-zasobu` (rodzaje `instrukcja` i `blok`).
- Punkty styku: klasy z przedrostkiem `config-instrukcja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-system-prompt.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-system-prompt.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
