# pasek-wierzch

## Cel
Pasek rozmowy głosowej w osobnym oknie zawsze na wierzchu (Document Picture-in-Picture).

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/asystent/asystent-widok.js` (opis i przełącznik w menu „+” oraz w oknie głosowym),
  `komponenty/nowa-wersja/nowa-wersja.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`.
- Publiczny interfejs (eksporty): `PASEK_WIERZCH_OPIS`, `PASEK_WIERZCH`, `pasekWierzchDostepny`, `pasekWierzchPrzelacz`, `pasekWierzchOtworz`, `pasekWierzchZamknij`,
  `pasekWierzchUstawZdanie`, `pasekWierzchKomunikat`, `pasekWierzchOdswiez`, `pasekWierzchUruchom`.
- Punkty styku: klasy z przedrostkiem `pasek-wierzch-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pasek-wierzch.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pasek-wierzch.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
