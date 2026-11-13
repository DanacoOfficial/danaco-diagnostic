# bez-javascriptu

## Cel
Komunikat dla przeglądarki z wyłączonym JavaScriptem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `bez-javascriptu-*` budują moduły strony (kontener w `index.html`).
- Punkty styku: klasy z przedrostkiem `bez-javascriptu-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `without-javascript.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `without-javascript.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
