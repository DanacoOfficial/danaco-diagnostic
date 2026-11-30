<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# printer

## Cel
Karta „Drukarka” (`#/drukarka`, `#/drukarka/<karta>`): przegląd, drukowanie, skanowanie, konfiguracja, kopie konfiguracji i bezpieczeństwo drukarki biurowej na szkielecie strony i wspólnych klockach widoków. Sześć kart w kolejności: Przegląd (adres `stan`), Drukowanie, Skanowanie (`#/drukarka?karta=skanowanie`, bo rejestr tras nie ma dla niej segmentu), Konfiguracja, Kopie, Bezpieczeństwo (adres `haslo`); adresy dotychczasowych kart nie zmieniły się.
- Przegląd: łączność, stan, alarmy, model, oprogramowanie, czas pracy i liczniki (`fact-list`), alarmy, materiały z prognozą z historii doby (grupy z problemem pierwsze), podajniki i kolejka zadań IPP (`data-table`), historia doby (wykres).
- Drukowanie: wysłanie pliku, „Sprawdź” i „Drukuj” przez okno `confirm`, zlecenie w toku, lista zleceń (`filter-list` + `data-table`: szukanie, grupy Bieżące/Zakończone/Nieudane, zaznaczanie, wiersz rozwijany ze stanem z drukarki, „Anuluj zlecenie” w menu „Więcej ▾”, anulowanie zbiorcze jednym oknem).
- Skanowanie: widok skanera osadzony z pakietu `scanner` (`scannerEmbedded`), ładowany po wejściu na kartę; do czasu załadowania stan ładowania z „Spróbuj ponownie”.
- Konfiguracja: szukanie stron i pól (`?q=`), strona w `?strona=`, formularz `form` z paskiem `form-actions` (zapis przez okno z podglądem „było → będzie”, ochrona przed utratą zmian), mapa pól znanych stron (`PRINTER_FIELD_MAP`), strona chroniona tylko do odczytu, oś czasu zmian (`data-table` z wierszem rozwijanym i cofaniem).
- Kopie: harmonogram i ostatnie kopie, lista kopii (`filter-list` + `data-table`, zgodność z bieżącą konfiguracją), panel szczegółów kopii i porównanie dwóch kopii (`detail-panel`, `?panel=`), usunięcie zbiorcze jednym oknem, lista kontrolna po reinstalacji.
- Bezpieczeństwo: hasło administratora (stan, ostatnia zmiana, ostatnie logowanie usługi), strony chronione, protokoły połączenia; „Zmień hasło” tylko w menu „Więcej ▾”.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `printer` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `printerView(t)` przez `common/on-demand-package.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`). Karta Skanowanie woła `scannerEmbedded` z pakietu `scanner` przez `pakietNaZadanieGotowy` (moduły skanera nie są importowane do tego pakietu: wspólny moduł dwóch pakietów trafiłby do strony głównej).
- Publiczny interfejs (eksporty): `printerView(t)`.
- Dane: `GET /api/printer/status` (pola `printer` z modelem, oprogramowaniem i czasem pracy oraz `counters`), `/status/history?hours=24`, `/backups`, `/restore-checklist`, `/presets`, `/jobs?id=<id>`, `/config/groups`, `/config/page?path=`, `/config/history`, `/password/status`, `POST /api/printer/print/validate`; plik do druku przez `POST /api/pliki/wyslij`. Odczyty, których usługa może jeszcze nie mieć (404 `nie-ma`, 501): `/queue` (kolejka i historia zleceń IPP), `/backups/schedule`, `/backups/compare?a=&b=` — widok pokazuje „jeszcze niedostępne”, nie błąd. Zmiany wyłącznie przez okno `confirm`, które po zgodzie woła `akcje/przygotuj` i `akcje/wykonaj`: `printer.backup.create|restore|delete`, `printer.print`, `printer.job.cancel` (`{ job_ids: [] }`), `printer.config.apply|revert`, `printer.password.change`.
- Błędy kontraktu: `503 printer_unavailable`, `502 printer_auth`, `501 not_implemented` oraz błędy usługi w formacie `{kod, komunikat}` (`printer-api.js`, `printerError` przez wspólny `describeServiceError` z `common/service-error.js`).
- Punkty styku: klasy z przedrostkiem `printer-` należą wyłącznie do tego komponentu; z innych komponentów karta używa klocków (`section`, `fact-list`, `data-table`, `filter-list`, `detail-panel`, `form`, `form-actions`, `confirm`, `resource-state`, `page-tabs` przez szkielet), `common/resource-model.js` i `form-model.js` oraz klas pól `form-*`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `printer.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `printer.js` | moduł ES: widok karty `printerView` (szkielet, karty w adresie, wybór widoku karty) | administrator | tak |
| `printer-api.js` | klient API `/api/printer/…` z wymiennym transportem, nazwy akcji, mapowanie błędów, odczyty opcjonalne | administrator | tak |
| `printer-model.js` | dane widoków bez DOM: karty, poziomy, prognoza, kolejka, mapa pól, układ i wartości formularza, oś czasu, kopie, bezpieczeństwo (testy w `tests/js_models/printer-model.test.mjs`) | administrator | tak |
| `printer-data.js` | zasoby `Resource` karty, transport HTTP, odświeżanie z buforem | administrator | tak |
| `printer-actions.js` | konteksty czynności i okno potwierdzenia przez wspólny `confirmServerAction` (`common/confirm-server-action.js`; pętla przygotuj → wykonaj w `common/server-action.js`) | administrator | tak |
| `printer-ui.js` | drobne elementy widoków: poziom, plakietka, adres karty, pole w stylu `form`, `printerSection` (sekcja z własnym zasobem: wskaźnik świeżości tylko przy odczycie różniącym się od strony o ponad 60 s albo przy błędzie; docelowo zastąpi ją `section` z `Resource` i `reference`) | administrator | tak |
| `printer-overview.js` | karta Przegląd | administrator | tak |
| `printer-print.js` | karta Drukowanie | administrator | tak |
| `printer-scan.js` | karta Skanowanie (osadzenie pakietu `scanner`) | administrator | tak |
| `printer-config.js` | karta Konfiguracja | administrator | tak |
| `printer-backups.js` | karta Kopie | administrator | tak |
| `printer-security.js` | karta Bezpieczeństwo | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Zaznaczenia listy kontrolnej, formularze (stan `form-model`) i zasoby żyją tylko w pamięci karty przeglądarki; szukanie, wybrana strona ustawień, filtry, sortowanie, otwarty panel i wiersz są w adresie.
