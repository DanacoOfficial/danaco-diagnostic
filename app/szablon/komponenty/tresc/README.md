# tresc

## Cel
Obszar treści strony, w którym rysowany jest widok.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `tresc-*` budują moduły `komponenty/aktualizacje/aktualizacje.js`, `komponenty/asystent/asystent.js`, `komponenty/baner/baner.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/edytor/edytor.js`, `komponenty/kontenery/kontenery.js`, `komponenty/kopie/kopie.js`, `komponenty/kosz/kosz.js`, `komponenty/lista-stopniowa/lista-stopniowa.js`, `komponenty/logowanie/logowanie.js`.
- Punkty styku: klasy z przedrostkiem `tresc-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tresc.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
