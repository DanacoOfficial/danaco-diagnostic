# okno

## Cel
Powłoka okna dialogowego: nagłówek, treść, stopka i komunikaty w oknie.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `okno-*` budują moduły `components/alert-actions/alert-actions.js`, `components/assistant/assistant.js`, `components/editor/editor.js`, `components/explorer/explorer.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/header/header.js`, `components/repair-window/repair-window.js`, `components/top-bar/top-bar.js`, `components/mail/mail.js`.
- Punkty styku: klasy z przedrostkiem `okno-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `window.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
