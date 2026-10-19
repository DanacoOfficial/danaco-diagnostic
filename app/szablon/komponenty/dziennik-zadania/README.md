# dziennik-zadania

## Cel
Blok z wierszami dziennika (wynik zadania, usługi, kontenera) o stałej wysokości z przewijaniem.
Wiersze dziennika usługi, kontenera i przebiegu zadania buduje `dziennikZadania(wpisy, o)` z `wspolne/zarzadzanie.js`; dziennik kopii i aktualizacji ma własny tekst.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `dziennik-zadania-*` budują moduły `komponenty/aktualizacje/aktualizacje.js`, `komponenty/kontenery/kontenery.js`, `komponenty/kopie/kopie.js`, `komponenty/uslugi/uslugi.js`, `komponenty/zadania/zadania.js`.
- Punkty styku: klasy z przedrostkiem `dziennik-zadania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dziennik-zadania.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
