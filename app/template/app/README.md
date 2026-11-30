<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/template/app

## Cel
Pliki, dzięki którym diagnostykę można zainstalować jak aplikację na telefonie (Android, iPhone) i komputerze oraz
dostawać powiadomienia push. Usługa podaje je pod adresami `/manifest.webmanifest`, `/service-worker.js` i `/ikony/<plik>.png`
(`danaco_diagnostic/app.py`), bez logowania, bo nie zawierają żadnych danych właściciela.

## Kto korzysta
Przeglądarka właściciela (manifest, ikony, rejestracja service workera przez stronę `index.html`), `danaco_diagnostic/app.py`,
testy (`tests/test_server.py`, `tests/test_service_worker.py`, scenariusz przeglądarkowy telefonu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `manifest.webmanifest` | nazwa „Danaco Diagnostyka”, tryb `standalone`, adres startowy, kolory jasnego motywu, ikony, skrót „Rozmowa głosowa” (`/?rozmowa=glosowa`, menu ikony aplikacji) | danaco-official | tak |
| `service-worker.js` | service worker: tylko push, kliknięcie w powiadomienie i strona „Brak połączenia”; bez pamięci podręcznej; w pierwszym wierszu wersja programu wstawiana przy podawaniu, więc każde wydanie zmienia jego bajty; strona rejestruje go z `updateViaCache: "none"` i odświeża przy powrocie na pierwszy plan | danaco-official | tak |
| `icons/` | ikony PNG i ich źródło `mark-source.png` (opis i polecenia: `icons/README.md`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Zmiana manifestu albo skryptu wchodzi z najbliższym wydaniem programu.
