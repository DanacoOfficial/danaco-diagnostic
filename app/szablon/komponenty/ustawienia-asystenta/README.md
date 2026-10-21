# ustawienia-asystenta

## Cel
Okno ustawień asystenta (etap C8): historia i pamięć rozmów, głos, mikrofon, instrukcja i model na wspólnych klockach. Zakładki (`tablist`) zostają w oknie; treść to formularze `form` + `form-actions` (walidacja przy opuszczeniu pola, licznik zmian, „Zastosuj” z oknem `confirm` i podglądem „było → będzie”), sekcje `section`, fakty `fact-list`, rozmowy i wersje instrukcji w `data-table` (zbiorcze usuwanie jednym oknem) oraz odczyty jako zasoby `Resource`. Selektory testów: `#form-assistant-<formularz>-<pole>`, `data-form-actions`, `data-table` (`asystent-rozmowy`, `asystent-wersje`), `data-fact` (`diag-*`, `model` …), `data-ustawienia="stan"`, `data-akcja` (`conversations-remove-all`, `conversations-remove-selected`, `instruction-default`, `instruction-reload`, `mic-defaults`, `diagnosis-check`, `diagnosis-mic`).

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/logowanie/logowanie.js`, `komponenty/naglowek/naglowek.js`.
- Publiczny interfejs (eksporty): `ustawieniaAsystentaWartosc`, `ustawieniaAsystentaCzytajTekst`, `ustawieniaAsystentaMikrofon`, `ustawieniaAsystentaAudio`, `ustawieniaAsystentaOtworz`, `ustawieniaAsystentaUruchom`, `asystAnulujDyktowanie`, `asystRysujZalaczniki`, `asystZamknijMenu`, `asystUstawSzerokosc`, `asystBudujPanel`, `asystBudujOkno`, `asystSledzZmianyKontekstu`, `asystPoZmianieSesji`.
- Punkty styku: klasy z przedrostkiem `ustawienia-asystenta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `ustawienia-asystenta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `ustawienia-asystenta.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
