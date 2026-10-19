# config-podglad-zasobu

## Cel
Wspólny podgląd zmiany spoza katalogu miejsca: ryzyko, różnice, złożone pliki miejsc i przycisk zapisu z oknem potwierdzenia. Zakres: poziom ryzyka z powodem, tabela „było → będzie”, uwagi usługi, różnice złożonych plików każdego dotkniętego miejsca, instrukcja po złożeniu oraz przycisk „Zapisz zmianę…”, który otwiera okno potwierdzenia (`okno-naprawy`, akcja `zapisz-zasob-konfiguracji`). Okno ma tylko przycisk, bez wpisywania potwierdzeń. Zapis czyta podgląd w chwili kliknięcia, więc unieważniony podgląd nie zapisze się po cichu; plakietka ryzyka pochodzi ze wspólnego `plakietkaRyzyka`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-instrukcja`, `komponenty/config-mcp`, `komponenty/config-nowe-miejsce`, `komponenty/config-podagenci`,
  `komponenty/config-polityka`, `komponenty/config-zmienne-danaco`, `komponenty/konta-modelu`, `komponenty/koszty`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `blokPodgladuZasobu(stan, opcje)` — `stan`: `{podglad, trwa, blad, wygasaO}` edytora; `opcje`: `{serwerZapisu, poSukcesie, tytul}`.
<!-- koniec -->
- Parametry `blokPodgladuZasobu(stan, opcje)`: `stan` = `{podglad, trwa, blad, wygasaO}`, `opcje` = `{serwerZapisu, poSukcesie, tytul, klucz}`.
- Dane: odpowiedź `POST /api/danaco-config/podglad-zasobu` (`propozycja`, `rodzaj`, `zakres`, `roznice`, `ryzyko`, `uwagi`, `roznice_zlozone`, `podglad_instrukcji`, `wdrozenie_probne`).
- Punkty styku: klasy z przedrostkiem `config-podglad-zasobu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-podglad-zasobu.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-podglad-zasobu.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
