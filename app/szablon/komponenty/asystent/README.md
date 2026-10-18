# asystent

## Cel
Asystent AI: panel boczny, pływający pasek z polem pytania, dyktowaniem i rozmową głosową, rozmowa z modelem i jego propozycje napraw.
`asystent.js` trzyma stan rozmowy (`ASYST`), łączność z usługą (`/api/asystent/*`), tryby widoku i mowę; `asystent-widok.js` buduje widoki
(panel, pasek, okno głosowe), menu „+”, załączniki, dyktowanie do pola, przeciąganie i zmianę szerokości panelu.

## Kto korzysta
- Moduły importujące `asystent.js`: `komponenty/asystent/asystent-widok.js`, `komponenty/naglowek/naglowek.js`, `komponenty/nowa-wersja/nowa-wersja.js`,
  `komponenty/pasek-wierzch/pasek-wierzch.js`, `komponenty/stan-polaczenia/stan-polaczenia.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`, `wspolne/uruchomienie.js`.
- Moduły importujące `asystent-widok.js`: `komponenty/asystent/asystent.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`.
- Publiczny interfejs `asystent.js` (eksporty): `ASYST_KROK_PRZESUNIECIA`, `ASYST_LIMITY`, `ASYST_SZEROKOSC`, `ASYST_DYKTOWANIE_MIN_B`, `ASYST_ZALACZNIKI`,
  `ASYST_PARAMETR_ROZMOWY`, `ASYST_BLEDY`, `ASYST`, `asystZapiszUstawienia`, `zamaskujTekst`, `asystSkroc`, `asystPlanujKontekst`, `asystZadanie`, `asystBlad`,
  `asystPobierzStan`, `asystZapamietajRozmowe`, `asystWiadomoscZHistorii`, `asystDostepny`, `asystWidok`, `asystZmienWidok`, `asystWyslij`, `asystNowaRozmowa`,
  `asystBladMikrofonu`, `asystMikrofonMozliwy`, `asystTypNagrania` i pozostałe funkcje `asyst…` używane przez `asystent-widok.js` oraz okno ustawień.
- Publiczny interfejs `asystent-widok.js` (eksporty): `asystAnulujDyktowanie`, `asystRysujZalaczniki`, `asystZamknijMenu`, `asystUstawSzerokosc`, `asystBudujPanel`,
  `asystBudujOkno`, `asystSledzZmianyKontekstu`.
- Znacznik `<input type="file" id="asystent-plik-wejscie">` z komponentu `asystent-plik-wejscie` obsługuje `asystent-widok.js` (załączniki).
- Punkty styku: klasy z przedrostkiem `asystent-` należą wyłącznie do tego komponentu (oba moduły, arkusz `asystent.css`); inne komponenty dostają zmiany
  wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach. Stałe rozmowy głosowej wspólne z oknem ustawień leżą w `wspolne/asystent-stale.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `asystent.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `asystent.js` | moduł ES: stan rozmowy, łączność z usługą, tryby widoku, mowa (rozmowa głosowa, czytanie odpowiedzi) | administrator | tak |
| `asystent-widok.js` | moduł ES: budowa panelu, paska i okna głosowego, menu „+”, załączniki, dyktowanie do pola, przeciąganie, szerokość panelu, śledzenie kontekstu ekranu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
