# nowa-wersja

## Cel
Wykrywanie nowej wersji programu i przeładowanie strony. Etap C8: przycisk „Odśwież teraz” przeładowuje od razu, gdy nic nie trwa; gdy przeładowanie zniszczyłoby niezapisaną pracę (formularz klocka `form`, plik, terminal, rozmowa), pyta w oknie `confirm` (ryzyko średnie, „Czy da się cofnąć: Nie”).

## Kto korzysta
- Moduły importujące: `komponenty/pasek-wierzch/pasek-wierzch.js`, `komponenty/telefon/telefon.js`, `wspolne/komunikacja.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `AKTUALIZACJA`, `sprawdzWersjeProgramu`, `przygotujSprawdzanieWersji`.
- Punkty styku: klasy z przedrostkiem `nowa-wersja-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `nowa-wersja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
