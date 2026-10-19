# tabela-plikow

## Cel
Tabela plików i wpisów z kolumnami nazwy, daty, uprawnień, liczby i działań.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `tabela-plikow-*` budują moduły `komponenty/aktualizacje/aktualizacje.js`, `komponenty/dostep/dostep.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/kopie/kopie.js`, `komponenty/kosz/kosz.js`, `komponenty/poczta/poczta.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/uprawnienia/uprawnienia.js`.
- Modyfikator `tabela-plikow-zawijana` (tabela z kilkoma krótkimi kolumnami, np. tunel w Dostępie): poniżej 480 px nagłówki kolumn się zawijają, zamiast poszerzać tabelę poza okno.
- Punkty styku: klasy z przedrostkiem `tabela-plikow-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tabela-plikow.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
