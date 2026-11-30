<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# ustawienia-asystenta

## Cel
Okno ustawień asystenta: historia i pamięć rozmów, głos, mikrofon, instrukcja i model na wspólnych klockach. Zakładki (`tablist`) zostają w oknie; treść to formularze `form` + `form-actions` (walidacja przy opuszczeniu pola, licznik zmian, „Zastosuj” z oknem `confirm` i podglądem „było → będzie”), sekcje `section`, fakty `fact-list`, rozmowy i wersje instrukcji w `data-table` (zbiorcze usuwanie jednym oknem) oraz odczyty jako zasoby `Resource`. Selektory testów: `#form-assistant-<formularz>-<pole>`, `data-form-actions`, `data-table` (`assistant-rozmowy`, `assistant-wersje`), `data-fact` (`diag-*`, `model` …), `data-ustawienia="stan"`, `data-akcja` (`conversations-remove-all`, `conversations-remove-selected`, `instruction-default`, `instruction-reload`, `mic-defaults`, `diagnosis-check`, `diagnosis-mic`).

## Kto korzysta
- Moduły importujące: `components/assistant/assistant.js`, `components/login/login.js`, `components/header/header.js`.
- Publiczny interfejs (eksporty): `ustawieniaAsystentaWartosc`, `ustawieniaAsystentaCzytajTekst`, `ustawieniaAsystentaMikrofon`, `ustawieniaAsystentaAudio`, `ustawieniaAsystentaOtworz`, `ustawieniaAsystentaUruchom`, `asystAnulujDyktowanie`, `asystRysujZalaczniki`, `asystZamknijMenu`, `asystUstawSzerokosc`, `asystBudujPanel`, `asystBudujOkno`, `asystSledzZmianyKontekstu`, `asystPoZmianieSesji`.
- Punkty styku: klasy z przedrostkiem `ustawienia-asystenta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `assistant-settings.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `assistant-settings.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
