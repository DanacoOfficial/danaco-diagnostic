# ustawienia-asystenta

## Cel
Okno ustawień asystenta: historia i pamięć rozmów, głos, mikrofon, instrukcja systemowa, podgląd modelu z miejsca Code CLI i diagnoza toru rozmowy
głosowej. Budowa widoków asystenta (panel, pasek, okno, menu, załączniki, dyktowanie) jest w `komponenty/asystent/asystent-widok.js`.

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/asystent/asystent-widok.js`, `komponenty/logowanie/logowanie.js`,
  `komponenty/naglowek/naglowek.js`, `komponenty/nowa-wersja/nowa-wersja.js`.
- Publiczny interfejs (eksporty): `ustawieniaAsystentaWartosc`, `ustawieniaAsystentaCzytajTekst`, `ustawieniaAsystentaMikrofon`, `ustawieniaAsystentaAudio`,
  `ustawieniaAsystentaOtworz`, `ustawieniaAsystentaUruchom`, `asystPoZmianieSesji` (reakcja na zalogowanie i wylogowanie: zamyka okno ustawień i czyści stan
  asystenta; zostaje tutaj, bo importuje ją `komponenty/logowanie/logowanie.js`).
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
