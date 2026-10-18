# app/szablon/aplikacja

## Cel
Pliki, dzięki którym diagnostykę można zainstalować jak aplikację na telefonie (Android, iPhone) i komputerze oraz
dostawać powiadomienia push. Usługa podaje je pod adresami `/manifest.webmanifest`, `/service-worker.js` i `/ikony/<plik>.png`
(`danaco_diagnostic/aplikacja.py`), bez logowania, bo nie zawierają żadnych danych właściciela.

## Kto korzysta
Przeglądarka właściciela (manifest, ikony, rejestracja service workera przez stronę `index.html`), `danaco_diagnostic/aplikacja.py`,
testy (`testy/test_serwer.py`, `testy/test_service_worker.py`, scenariusz przeglądarkowy telefonu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `manifest.webmanifest` | nazwa „Stan serwerów Danaco” (krótka nazwa ikony „Diagnostyka”), tryb `standalone`, adres startowy, kolory jasnego motywu, ikony, skrót „Rozmowa głosowa” (`/?rozmowa=glosowa`, menu ikony aplikacji) | administrator | tak |
| `service-worker.js` | service worker: tylko push, kliknięcie w powiadomienie i strona „Brak połączenia”; bez pamięci podręcznej; w pierwszym wierszu wersja programu wstawiana przy podawaniu, więc każde wydanie zmienia jego bajty; strona rejestruje go z `updateViaCache: "none"` i odświeża przy powrocie na pierwszy plan | administrator | tak |
| `ikony/` | ikony PNG i ich źródło `znak-zrodlo.png` (opis i polecenia: `ikony/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Zmiana manifestu albo skryptu wchodzi z najbliższym wydaniem programu.
