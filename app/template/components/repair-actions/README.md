<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# repair-actions

## Cel
Przyciski „Przygotuj naprawę” w karcie alarmu dla nowych akcji napraw: kopia Veeam (uruchomienie zadania, katalog pamięci różnicowej), zombie, sprzątanie dysku i opróżnienie kosza, ograniczenie zapisu na dysk, proces zajmujący pamięć i wdrożenie obszaru konfiguracji. Każdy przycisk otwiera zwykłe okno naprawy (`przygotuj → potwierdzenie → wykonaj`); opis, dokładne polecenie, ryzyko i cofnięcie podaje usługa, a po wykonaniu okno proponuje cofnięcie (przebieg z wyniku) i kroki wynikające z wyniku.

## Kto korzysta
- Moduł programu głównego: `repair-actions-loading.js` (importowany przez `components/alert-actions/alert-actions.js`); rozpoznaje rodzaje alarmów i ładuje pakiet na żądanie `repairs` (`GET /api/pakiet?nazwa=repairs`) przy pierwszym takim alarmie.
- Pakiet na żądanie: `repair-actions.js` (przyciski, odczyty wyboru celu przez `/api/zarzadzanie/odczyt`: `io-throttle-select`, `memory-consumer-select`, `config-deploy-areas`) i `repair-actions-model.js` (model bez DOM: cele akcji, kontekst okna, kroki po naprawie; testy w Node: `tests/js_models/repair-actions-model.test.mjs`).
- Publiczny interfejs (eksporty): `przyciskiNaprawyAlarmu` (program główny), `przyciskiNaprawy` (pakiet).
- Punkty styku: bez własnych klas CSS; używa klas przycisków i okna naprawy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repair-actions-loading.js` | rozpoznanie alarmu i ładowanie pakietu (program główny) | administrator | tak |
| `repair-actions.js` | przyciski i odczyty wyboru (pakiet na żądanie) | administrator | tak |
| `repair-actions-model.js` | model napraw bez DOM (pakiet na żądanie) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
