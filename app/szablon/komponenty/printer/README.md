# printer

## Cel
Karta „Drukarka” (`#/drukarka`, `#/drukarka/<karta>`): stan drukarki biurowej, kopie jej konfiguracji, drukowanie z wariantami, edycja ustawień EWS z historią zmian i zmiana hasła administratora. Karty: Stan (łączność, stan, materiały jako paski, podajniki z formatem i poziomem, alarmy, wykres doby), Kopie konfiguracji (lista, „Zrób kopię”, „Przywróć”, „Usuń”, lista kontrolna po reinstalacji komputera), Drukowanie (wysłanie pliku, wariant z grupami, liczba kopii, „Sprawdź”, „Drukuj”, stan zlecenia), Konfiguracja (grupy i strony, edytor pól z walidacją, historia zmian z cofaniem), Hasło administratora (stan i „Zmień hasło”; hasła panel nigdy nie pokazuje).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `printer` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `wspolne/widoki.js` woła `printerView(t)` przez `wspolne/pakiet-na-zadanie.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Trasy (`PRINTER_TABS`, `printerAddress`) są w `wspolne/trasy.js`, temat „Drukarka” w `komponenty/naglowek/naglowek.js`.
- Publiczny interfejs (eksporty): `printerView(t)`.
- Dane: `GET /api/printer/status`, `/status/history?hours=24`, `/backups`, `/restore-checklist`, `/presets`, `/jobs?id=<id>`, `/config/groups`, `/config/page?path=`, `/config/history`, `/password/status` (pojedyncze obiekty pod kluczami `job`, `page`, `password`, `validation` klient rozpakowuje sam), `POST /api/printer/print/validate`; plik do druku przez `POST /api/pliki/wyslij` (serwer `danaco-server`, katalog z pola `upload_dir` odpowiedzi wariantów albo `PRINTER_UPLOAD_DIR`). Zmiany wyłącznie przez okno potwierdzenia komponentu `okno-naprawy`: akcje `printer.backup.create`, `printer.backup.restore`, `printer.backup.delete`, `printer.print`, `printer.config.apply`, `printer.config.revert`, `printer.password.change`.
- Błędy kontraktu: `503 printer_unavailable`, `502 printer_auth`, `501 not_implemented` oraz błędy usługi w formacie `{kod, komunikat}` (`printer-api.js`, `printerError`).
- Punkty styku: klasy z przedrostkiem `printer-` należą wyłącznie do tego komponentu; z innych komponentów karta używa tylko ich funkcji (`blok`, `tabela`, `miernik`, `wykres`, `plakietka`, `komunikat`, `przyciskAkcji`, `otworzOknoAkcji`) i klas pól formularza (`pole`, `pole-podpowiedz`, `pole-blad`, `pole-wyboru`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `printer.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `printer.js` | moduł ES komponentu: widoki kart i stan karty | administrator | tak |
| `printer-api.js` | klient API `/api/printer/…` z wymiennym transportem, nazwy akcji, mapowanie błędów kontraktu | administrator | tak |
| `printer-model.js` | dane widoków bez DOM: poziomy, formaty, warianty, walidacja pól i plików, historia (testy w `testy/modele_js/printer-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Zaznaczenia listy kontrolnej i formularze żyją tylko w pamięci karty przeglądarki.
