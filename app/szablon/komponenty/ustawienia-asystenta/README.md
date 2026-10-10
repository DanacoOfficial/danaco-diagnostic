# ustawienia-asystenta

## Cel
Okno ustawień asystenta: historia i pamięć rozmów, głos, mikrofon, instrukcja i model.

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
