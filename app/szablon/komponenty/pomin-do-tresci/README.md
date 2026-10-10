# pomin-do-tresci

## Cel
Odnośnik pomijający nawigację dla czytników ekranu i klawiatury.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `pomin-do-tresci-*` budują moduły strony (kontener w `index.html`).
- Punkty styku: klasy z przedrostkiem `pomin-do-tresci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pomin-do-tresci.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pomin-do-tresci.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
