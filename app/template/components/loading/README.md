# ladowanie

## Cel
Stan ładowania: napis z kręcącym się znacznikiem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `ladowanie-*` budują moduły `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/assistant/assistant.js`, `components/access/access.js`, `components/disks/disks.js`, `components/editor/editor.js`, `components/explorer/explorer.js`, `components/repair-history/repair-history.js`, `components/containers/containers.js`, `components/backups/backups.js`.
- Punkty styku: klasy z przedrostkiem `ladowanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `loading.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
