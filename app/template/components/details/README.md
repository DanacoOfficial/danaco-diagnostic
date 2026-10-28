# szczegoly

## Cel
Strony szczegółów: proces, usługa, kontener, maszyna, sesja, alarm i grupa.

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/containers/containers.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/services/services.js`, `components/sites/sites.js`, `components/tasks/tasks.js`.
- Publiczny interfejs (eksporty): `faktySzczegolow`, `sekcjaSzczegolow`, `zapamietajWidziany`, `zniknal`, `szkieletSzczegolow`, `alarmyElementu`, `widokProces`, `widokUsluga`, `widokKontener`, `widokMaszyna`, `widokSesja`, `widokAlarm`, `widokGrupa`.
- Punkty styku: klasy z przedrostkiem `szczegoly-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `details.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `details.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
