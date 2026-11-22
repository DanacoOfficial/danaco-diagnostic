<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# sessions

## Cel
Strona „Sesje” (`#/sesje`, `#/sesje/:id`): jedno miejsce na wszystkie sesje Code CLI i podagentów obu serwerów. Lista ma karty w adresie (`?karta=drzewo|sesje|podagenci`): drzewo sesja → podagenci, same sesje i sami podagenci; kolumny to nazwa, stan (aktywna, bezczynna, zakończona, z nazwą problemu przy sesji urwanej, osieroconej, przerwanej limitem albo podagencie z błędem), projekt (z katalogu `/danaco-projects/<projekt>`), serwer i konto, aktywność z czasem trwania, koszt z modelem, zasoby (pamięć i procesy) oraz działania. Szukanie i filtry (stan, uwaga, serwer, konto, projekt, model) dają klocek `filter-list` (`?q=`, `?f=stan.active,serwer.danaco-nexus`), sortowanie i rozwijany wiersz klocek `data-table` (`?sort=-koszt`, `?row=`; w drzewie sortowania nie ma, bo kolejność wynika z drzewa). Zaznaczone pozycje obsługuje jedno okno `confirm` dla całej grupy. Szczegóły sesji i podagenta (`?serwer=` wskazuje serwer): metadane (`fact-list`), podagenci sesji, ostatnie kroki (same metadane, bez treści rozmów; stany ładowania i błędu daje `Resource`) i linki do projektu, Gita klonu, terminala, plików, kosztów i zleceń; odnośniki do stron Projekty i Git pojawiają się, gdy ich trasy są w rejestrze.

Strona nie ma własnego wykazu sesji. Sesje zapisane i procesy to dane obszaru „Sesje Claude” (odczyt `sesje-claude`, stan serwera, `wierszeSesjiClaude`), a podagenci, koszt i model sesji pochodzą z odczytu `sesje-dodatki` (`danaco_diagnostic/sessions.py`); ostatnie kroki z `sesje-kroki`. Treści rozmów, zadań agentów i wyników narzędzi nie trafiają do przeglądarki; tytuł z pierwszego pytania rozmowy jest odrzucany.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `sessions` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `sessionsView(t)` i `sessionView(t)` przez `common/on-demand-package.js`. Trasy `sessions` i `session` są w `common/route-registry.js`, parametr adresu `serwer` w `common/routes.js`.
- Z programu głównego pakiet bierze: `code-cli-sessions.js` (`wierszeSesjiClaude`, `kontekstZakonczSesje`, `kontekstUsunSesje`, `poleceniaPrzejecia`), klocki widoków (`data-table`, `filter-list`, `fact-list`, `section`, `resource-state`, `confirm`), adapter potwierdzeń (`potwierdzAkcje`, `przygotujCzynnosc`, `wykonajPrzygotowana`, `zasobZWpisu`), pamięć odczytów (`wpisZarzadzania`, `pobierzOdczytZarzadzania`) i wspólny predykat połączenia (`serviceConnected`).
- Czynności: tylko istniejące — `zakoncz-sesje-claude`, `usun-sesje-claude` i `stop-order` (akcje zleceń); każda przez okno potwierdzenia, zbiorczo jednym oknem z listą „Obejmie” i „Pominie”.
- Odnośniki do strony: z obszarów „Sesje Claude” (`#/sesje`) i „Agenci i konta modelu” (`#/sesje?karta=podagenci`).
- Selektory testów: `data-table` (`sessions-tabela`, `sessions-kroki`, `sessions-podagenci`), `data-row` (`<serwer>:<identyfikator>`), `data-filter-list` (`sessions-lista`), `data-section` (`sessions-metadane`, `sessions-linki`), `data-poziom` (zagnieżdżenie w drzewie), `data-akcja` (`session-open`, `bulk-delete`, `bulk-end`, `bulk-stop-agents`), `data-link` (odnośniki w „Powiązane”).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `sessions.css` | arkusz stylów komponentu (klasy `sessions-`), ładowany z pakietem | administrator | tak |
| `sessions.js` | moduł ES: widok listy i szczegółów sesji oraz podagenta | administrator | tak |
| `sessions-model.js` | dane widoków bez DOM: elementy z wierszy sesji i odczytów, drzewo, wymiary filtrów, tekst do szukania, statystyki, adresy (testy w `tests/js_models/sessions-model.test.mjs`) | administrator | tak |
| `sessions-data.js` | warstwa danych: odczyty `sesje-claude`, `sesje-dodatki`, `sesje-kroki` we wspólnej pamięci odczytów, stan pobierania | administrator | tak |
| `sessions-actions.js` | czynności: konteksty okien potwierdzenia, „Działania” wiersza, pozycje menu, przyciski zbiorcze | administrator | tak |
| `sessions-ui.js` | czas, wiek i odnośniki | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odczyty żyją w pamięci karty przeglądarki; odświeżane co minutę i po każdej czynności.
