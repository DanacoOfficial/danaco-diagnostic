# przycisk

## Cel
Przyciski akcji i ikon, grupy przycisków, powód wyłączenia przycisku napraw (brak logowania, brak połączenia) i opis procesu, któremu sygnał nic nie zrobi (wątek jądra, proces zakończony).

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/konta/konta.js`, `komponenty/kontenery/kontenery.js`, `komponenty/maszyny/maszyny.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/procesy/procesy.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/uslugi/uslugi.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`, `komponenty/zapora/zapora.js`, `wspolne/serwery.js`.
- Publiczny interfejs (eksporty): `powodBlokadyNapraw`, `przyciskAkcji`, `niemozliwoscWKomorce`, `przyciskKopiuj` (przycisk „Kopiuj”: tekst do schowka; używają go widoki sesji i widoki Poczty z pakietu).
- Punkty styku: klasy z przedrostkiem `przycisk-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przycisk.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `przycisk.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
