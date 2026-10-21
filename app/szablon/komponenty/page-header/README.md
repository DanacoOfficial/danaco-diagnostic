# page-header

## Cel
Szkielet strony: pasek `[← Wstecz]` + okruszki z rejestru tras (na telefonie przyklejony pod nagłówkiem programu, dwa ostatnie poziomy), pasmo z tytułem i plakietką, świeżością odczytu z ⟳ (komponent `freshness`) w prawym górnym rogu, opisem, jednym miejscem akcji (akcja główna + „Więcej ▾” z `action-menu`), kartami (`page-tabs`) i kartą „w skrócie”.
Opis widoku (`w`) ma pola szkieletu: `actions` (`{ main, more }`), `tabs`, `back`, `freshness`, `refresh` (`false` wyłącza element); `zlozWidok` uzupełnia je domyślnie z rejestru tras, więc widok bez zmian treści dostaje Wstecz, okruszki i odświeżanie. Stany odczytu: bieżący, ręczny, nieaktualny, brak połączenia.
Komponent nazywał się `naglowek-strony` (zmiana nazwy w etapie A′ — katalog i pliki). Klasy CSS z przedrostkiem `naglowek-strony-` oraz nazwy eksportów zostały bez zmian, żeby widoki i testy z innych gałęzi działały bez przepisywania; selektory `data-*` (`data-akcja`, `data-karta`, `data-stan-odczytu`) są niezmienne.

## Kto korzysta
- Moduły importujące: `komponenty/pulpit/pulpit.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/strony/strony.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/zadania/zadania.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `kartaSkrotu`, `naglowekStrony`, `navigationBar`.
- Punkty styku: klasy z przedrostkiem `naglowek-strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `page-header.css` | arkusz stylów komponentu (klasy z przedrostkiem `naglowek-strony-`) | administrator | tak |
| `page-header.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
