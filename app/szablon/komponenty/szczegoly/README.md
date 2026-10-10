# szczegoly

## Cel
Strony szczegółów: proces, usługa, kontener, maszyna, sesja, alarm i grupa.

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/kontenery/kontenery.js`, `komponenty/kosz/kosz.js`, `komponenty/maszyny/maszyny.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/uslugi/uslugi.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`.
- Publiczny interfejs (eksporty): `faktySzczegolow`, `sekcjaSzczegolow`, `zapamietajWidziany`, `zniknal`, `szkieletSzczegolow`, `alarmyElementu`, `widokProces`, `widokUsluga`, `widokKontener`, `widokMaszyna`, `widokSesja`, `widokAlarm`, `widokGrupa`.
- Punkty styku: klasy z przedrostkiem `szczegoly-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `szczegoly.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `szczegoly.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
