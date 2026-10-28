# tabela-plikow

## Cel
Tabela plików i wpisów z kolumnami nazwy, daty, uprawnień, liczby i działań.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `tabela-plikow-*` budują moduły `components/updates/updates.js`, `components/access/access.js`, `components/explorer/explorer.js`, `components/backups/backups.js`, `components/trash/trash.js`, `components/mail/mail.js`, `components/backup-point-restore/backup-point-restore.js`, `components/permissions/permissions.js`.
- Punkty styku: klasy z przedrostkiem `tabela-plikow-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `files-table.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
