# komunikat-aplikacji

## Cel
Komunikaty aplikacji u dołu ekranu: nowa wersja programu i propozycja powiadomień.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `komunikat-aplikacji-*` budują moduły strony (kontener w `index.html`).
- Punkty styku: klasy z przedrostkiem `komunikat-aplikacji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `komunikat-aplikacji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `komunikat-aplikacji.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
