# telefon

## Cel
Instalacja aplikacji na telefonie i powiadomienia z przeglądarki.

## Kto korzysta
- Moduły importujące: `komponenty/nowa-wersja/nowa-wersja.js`, `komponenty/profil/profil.js`, `komponenty/propozycja-powiadomien/propozycja-powiadomien.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `skryptPowiadomienPrzegladarki`, `powiadomieniaWPrzegladarce`, `uruchomionoJakoAplikacje`, `zarejestrujSkryptPowiadomien`, `przygotujInstalacjeAplikacji`, `pobierzTelefon`, `wlaczPowiadomienia`, `blokTelefon`.
- Punkty styku: klasy z przedrostkiem `telefon-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `telefon.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `telefon.js` | program główny: skrypt powiadomień, instalacja aplikacji, odnowienie subskrypcji, odczyt urządzeń i czynności (włącz, wyłącz, próba, instalacja) | administrator | tak |
| `phone-view.js` | sekcja „Telefon i powiadomienia” (etap C8; pakiet „profile”): zasób `Resource`, `data-table` urządzeń, czynności przez `confirm` | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
