# pasek-wierzch

## Cel
Pasek rozmowy głosowej w osobnym oknie zawsze na wierzchu (Document Picture-in-Picture).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/asystent`, `komponenty/nowa-wersja`, `komponenty/ustawienia-asystenta`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `PASEK_WIERZCH_OPIS`
  - `PASEK_WIERZCH`
  - `pasekWierzchDostepny()`
  - `pasekWierzchPrzelacz()`
  - `async pasekWierzchOtworz(automatycznie)` — Otwarcie wymaga kliknięcia albo skrótu; bez gestu przeglądarka pozwala na nie tylko z działania „enterpictureinpicture” (automatycznie = true).
  - `pasekWierzchZamknij()`
  - `pasekWierzchUstawZdanie(tekst)`
  - `pasekWierzchKomunikat(tekst)`
  - `pasekWierzchOdswiez()` — Stan okna i przycisków, które je otwierają; wołane przy każdej zmianie rozmowy (asystRysujSterowanie) i zdania.
  - `pasekWierzchUruchom()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `pasek-wierzch-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pasek-wierzch.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pasek-wierzch.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
