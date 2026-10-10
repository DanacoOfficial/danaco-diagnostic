# asystent

## Cel
Asystent AI: panel boczny, pływający pasek z polem pytania, dyktowaniem i rozmową głosową, rozmowa z modelem i jego propozycje napraw.

## Kto korzysta
- Moduły importujące: `komponenty/naglowek/naglowek.js`, `komponenty/nowa-wersja/nowa-wersja.js`, `komponenty/pasek-wierzch/pasek-wierzch.js`, `komponenty/stan-polaczenia/stan-polaczenia.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `ASYST_KROK_PRZESUNIECIA`, `ASYST_LIMITY`, `ASYST_SZEROKOSC`, `ASYST_DYKTOWANIE_MIN_B`, `ASYST_ZALACZNIKI`, `ASYST_PARAMETR_ROZMOWY`, `ASYST_BLEDY`, `ASYST`, `asystZapiszUstawienia`, `zamaskujTekst`, `asystSkroc`, `asystPlanujKontekst`, `asystZadanie`, `asystBlad` i inne.
- Punkty styku: klasy z przedrostkiem `asystent-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `asystent.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `asystent.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
