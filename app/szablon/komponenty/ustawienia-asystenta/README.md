# ustawienia-asystenta

## Cel
Okno ustawień asystenta: historia i pamięć rozmów, głos, mikrofon, instrukcja systemowa, podgląd modelu z miejsca Code CLI i diagnoza toru rozmowy
głosowej. Budowa widoków asystenta (panel, pasek, okno, menu, załączniki, dyktowanie) jest w `komponenty/asystent/asystent-widok.js`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/asystent`, `komponenty/logowanie`, `komponenty/naglowek`, `komponenty/nowa-wersja`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ustawieniaAsystentaWartosc(nazwa)`
  - `ustawieniaAsystentaCzytajTekst()`
  - `ustawieniaAsystentaMikrofon()` — Ustawienia mikrofonu z tej przeglądarki; wynik jest trzymany w pamięci, bo pętla wykrywania mowy pyta o próg co 40 ms.
  - `ustawieniaAsystentaAudio(podstawa)`
  - `ustawieniaAsystentaOtworz(zakladka, zrodlo)` — zrodlo: element, na który wraca fokus po zamknięciu (pozycja menu albo panelu znika razem z nim, więc wołający podaje przycisk, który zostaje).
  - `ustawieniaAsystentaUruchom()`
  - `asystPoZmianieSesji()`
<!-- koniec -->
- `asystPoZmianieSesji` (reakcja na zalogowanie i wylogowanie: zamyka okno ustawień i czyści stan asystenta) zostaje w tym komponencie, bo importuje ją `komponenty/logowanie`.
- Punkty styku: klasy z przedrostkiem `ustawienia-asystenta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`)
  albo własne klasy-aliasy w swoich arkuszach. Moduł nie używa klas `asystent-*`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `ustawienia-asystenta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `ustawienia-asystenta.js` | moduł ES komponentu: okno ustawień (zakładki, zapis ustawień właściciela, rozmowy, instrukcja z wersjami, mikrofon, model, diagnoza) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
