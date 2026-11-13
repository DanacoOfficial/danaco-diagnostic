# Raport końcowy — audyt, naprawa i zakończenie konfiguracji Code CLI (11.10.2026)

Zamknięcie: weryfikator (jedyny weryfikator, `claude-opus-5-5`, sesja 16aa8826), ok. 18:15 UTC. Szczegóły: `plan-naprawczy.md`,
`raporty-agentow/` (agenci wykonawcy: etap audytu, etap realizacji i etap debugowania; raport weryfikatora z etapu weryfikacji). Etykiety: [p] prawdziwa droga, [k] z kodu/plików.

## 1. Wstrzymane i odstępstwa (najpierw)

| Co | Dlaczego | Decyzja |
|---|---|---|
| Faza 4 — żadne usunięcie (stary układ `danaco-<projekt>/`, `profile/`, uruchamiacz, oba `claude-code`, `/usr/local/bin/claude`, jednostki `danaco-claude-*`, `opcje/silnik.json`, `safe.directory`, 818 katalogów `code-cli-test-*`) | brak zgody na dokładną listę; lista z kolejnością: `faza-4-lista.md` | decyzja „faza 4 po zgodzie na dokładną listę” |
| Skrypty skilli `weryfikatory-dyscypliny`, `standardy-nazewnictwa` wskazują usunięte `skills/shared/scripts` | naprawa = przywrócenie usuniętych plików | decyzja „zakaz przywracania usuniętych skilli” |
| Miejsca e-kancelarii (4) nie dają się złożyć: katalog domowy konta `ekancelaria-silnik` (`/var/lib/ekancelaria-silnik`) usunęła równoległa sesja porządkująca e-kancelarię (16:29–16:41) | dalej działa złożenie sprzed workflow; usługi e-kancelarii działają [p]; obszar e-kancelarii poza naprawami | decyzja „audyt bez e-kancelaria-app i danych LEX” |
| Przydział programów Console w nowym miejscu (naprawa „przydział programów Console”) | wymaga zmiany walidatora, która zmienia sesje Console; Console działa na dotychczasowym pliku | decyzje „pozycje niewybrane ustawiane z panelu Diagnostic” i „faza 4 po zgodzie na dokładną listę” |
| Przełączenie usług na nakładkę usług `claude-z-miejsca` (lex-pl, lex, e-kancelaria, Nexus) | brak równoważności z dzisiejszą piaskownicą (lex-pl), sprawy otwarte (lex), potrzebna zmiana kodu i wydanie (e-kancelaria, Nexus) | decyzja „wydanie dopiero po całym zadaniu”, decyzja „zawężenie publicznego asystenta lex” i interpretacja „usługi wołające binarkę wprost” |
| Wydanie panelu Diagnostic | jedno wydanie programu robi sesja d606bd24 (uzgodnienie); gałąź przekazana | decyzje „debugowanie programu diagnostic w 3 częściach”, „wydanie dopiero po całym zadaniu” i „najpierw budowa, potem wydanie” |
| Publikacja zmian panelu na danaco-nexus | włączenie po wydaniu panelu; łatka gotowa `batch-c-archive/k16-publikacja-panelu.patch` | decyzja „układ danaco-config z konfiguracją generowaną z panelu Diagnostic” |
| Atrybucja jako jedna pozycja `attribution` (wariant A), nie dwie (nazwa, e-mail) | spełnia „pozycja w Diagnostic, nie w kodzie”; wariant pełny wymaga zmiany składania | decyzja „adres e-mail i nazwa podpisu jako zmienne Diagnostic” |
| Łata 28 bajtów w binarce i warunek w kodzie pobierania | bez zmian | decyzje „binarka 2.1.296 bez zmian” i „binarka oryginalna a łata limitu agentów” |
| Model wykonawców: wszyscy Sonnet 5-5; weryfikator = sesja koordynatora | limit tygodniowy konta admin (16:29, odnowienie 17.10 06:00) wyłączył agentów jako osobne procesy; podagenci tej sesji mają wymuszony Sonnet 5-5 (decyzja 15:10); Opus 4-8 niedostępny | decyzje „przełączenie profili, limit tur i wybieralny model podagentów” oraz „wykonawcy Sonnet 5-5 i Opus 4-8, weryfikator Opus 5-5” |
| Commity innej sesji na danaco-nexus (`87b2ff5` AppArmor gs/qpdf, `5ecd8e5`) niewypchnięte | wypycha się tylko własne commity; zachowane w gałęzi `lokalne-nexus-87b2ff5`, zmiana gs/qpdf zostaje w drzewie nexusa | decyzja „zasady wpisywane w polecenia agentów” |
| naprawa „wyjątek permissions.defaultMode w dwóch plikach” (tryb uprawnień w jednym pliku) cofnięte w etapie debugowania | zmieniłoby flagę usług z `dontAsk` na `bypassPermissions` | decyzje „zmiany funkcji Code CLI tylko po zatwierdzeniu” i „pozycje niewybrane ustawiane z panelu Diagnostic” |

## 2. Błędy znalezione (skrót; pełny rejestr `rejestr-bledow.md`, błędy (łącznie 49))
Krytyczne wcześniejsze: łaty binarki i padające sesje (10:17, 11:04), `/haslo` w bwrap i stare hooki polityki, obejście straży
przez zmienne powłoki, praca na niezatwierdzonej i rozjechanej konfiguracji, wartości startowe groźne dla usług publicznych.
W tym workflow: start 7 agentów bez sprawdzenia limitu konta (błąd „start workflow na wyczerpanym limicie konta”); 249 testów uruchomionych przez podagenta audytu po zakazie
(błąd „wielokrotne przebiegi testów”; polecenie dostał przed zakazem); ujawnienie dwóch sekretów przez agenta aplikacji w zapisie podagenta (naprawione rotacją); propozycja
Naprawa „wyjątek permissions.defaultMode w dwóch plikach” zmieniająca tryb usług (wykryta w etapie debugowania, cofnięta).

## 3. Wykonane naprawy (z decyzjami)

| Naprawa | Dowód | Decyzje |
|---|---|---|
| Jeden commit całości `danaco-config` `fcae991` + scalenie origin `65e6f46`, wypchnięty; oba klony: 1621 plików, różnice tylko gs/qpdf (cudze) | [p] sumy plików, `push a2b2379..65e6f46` | decyzje „jeden commit i wydanie po całości”, „jeden commit danaco-config na obu serwerach”, „jedno monorepozytorium danaco-config” oraz „zasady wpisywane w polecenia agentów” |
| Katalog `opcje/code-cli.json`: 1193 pozycje (z `DANACO_*`, polami izolacji, opisu, `usun`), `Workflow` edytowalne (start wyłączony), 60 powodów blokad prostym językiem, starty poprawione, 0× „silnik” | [p] identyczny na obu serwerach | decyzja „nazwa Code CLI we wszystkich tekstach”, decyzja „pozycje niewybrane ustawiane z panelu Diagnostic”, decyzja „wszystkie pozycje ustawialne z panelu”, decyzja „wypełnienie wartości startowych wszystkich pozycji”, decyzja „prosty i krótki język odpowiedzi” oraz interpretacja „narzędzie Workflow” |
| Nakładka sesji: komunikaty „Code CLI”; nakładka usług `claude-z-miejsca` w magazynach (bez przełączania usług) | [p] start sesji admin/agent na obu serwerach: model, tryb, nowy komunikat | decyzje „nazwa Code CLI we wszystkich tekstach”, „funkcje launchera w katalogu danaco-code-cli-config” i „wrapper w code-cli zamiast launchera” |
| `danaco-mcp-config` → `danaco-mcp-programs-config`: repozytorium, drop-iny Console, MCP kont, 19 miejsc złożonych, restart 3 usług Console | [p] `zloz` próba zgodna, usługi active, 0 starej ścieżki | decyzja „nazwa katalogu danaco-mcp-programs-config” |
| Straż konfiguracji: rozwijanie zmiennych powłoki (luka zamknięta); hooki `PermissionRequest` (tylko miejsca właściciela), `CwdChanged`, `PostToolUseFailure` (tryb po-bledzie); manifest i dowiązania | [p] `--sprawdz` 0 różnic | decyzje „hook PermissionRequest do zaprojektowania”, „doradca i dodatkowe narzędzia koordynatora”, „luka w straży konfiguracji” oraz „odblokowanie sesji hasłem /haslo” |
| Rotacja `LEX_SILNIK_SEKRET` i `SILNIK_SEKRET` (6 zmiennych, 5 plików), restart 6 usług | [p] usługi active, e-kancelaria.app 200, silnik 200, alarm success | zasady sekretów |
| Kontrola Nexusa w repozytorium zgodna z działającą jednostką | [p] `--sprawdz` 0 | decyzja „sekrety w /etc/danaco/secrets bez dowiązań” |
| Panel (gałąź `funkcja-silnik-panel` `f57bc52`): edytory instrukcji, MCP/programów, polityki serwera, nowe miejsce z szablonu, publikacja; kopia próbna z sąsiednimi repozytoriami; stary edytor zna nowy układ; ostrzeżenie przy izolacji; komunikaty bez terminala | [k] (testów nie uruchamiano) | decyzje „układ danaco-config z konfiguracją generowaną z panelu Diagnostic”, „treść instrukcji profili zakładana z Diagnostic”, „instrukcja profilu jako pole tekstowe w panelu”, „pozycje niewybrane ustawiane z panelu Diagnostic”, „wszystkie pozycje ustawialne z panelu”, „bez haseł i blokad w interfejsach”, „czynności administracyjne wykonuje asystent” oraz „prosty i krótki język odpowiedzi” |
| Gałęzie projektów (bez wydań): e-kancelaria `585d000`, `d6f1c94` (jedno miejsce LexAreny, kontrola kont z pliku, ścieżki sekretów), lex-pl `dfbc875`, pilot `28eadc4`, `3d1084b` (bez `DISABLE_GIT_INSTRUCTIONS`, atrybucji pilota, martwego MCP) | [k] | decyzje „sekrety w /etc/danaco/secrets bez dowiązań”, „adres e-mail i nazwa podpisu jako zmienne Diagnostic” oraz „46 pozycji zgodnych z rekomendacją” |
| Dokumentacja: 19 nowych README, schemat drzewa konfiguracji, rejestr błędów, przekazania oznaczone jako historyczne | [k] | decyzja „schemat graficzny planu w markdown”, standard katalogów |

Interpretacje spraw otwartych (interpretacje (łącznie 21)) i rozstrzygnięcia koordynatora (naprawy (łącznie 18)): `plan-audytu-naprawy-i-zakonczenia.md`
sekcja 3, `plan-naprawczy.md` sekcja 1.

## 4. Weryfikacja (weryfikator)
Wykonanie zgodne z planem i rejestrem; usterki „permissions.defaultMode w dwóch plikach”, usterkę „brak hooków PermissionRequest i CwdChanged w profilach” oraz usterkę „brak wierszy manifestu dla hooków zgody i katalogu” poprawione przed etapem debugowania (tryb uprawnień w dwóch miejscach, hooki
w miejscach właściciela, manifest hooków), usterka „zablokowana instalacja reguly.py”, usterka „instalacja zmian tekstowych wrappera” i usterka „złożenie wszystkich profili” wykonane w C (instalacja `reguly.py`, nakładki, złożenie miejsc).
Końcowo: `zloz --sprawdz` wszystkich miejsc na obu serwerach poprawne; `danaco-config-wdroz --sprawdz` 0 różnic (server 380,
nexus 317); usługi active (14 + 4); jedyna jednostka failed na nexusie (`danaco-zapis-kontrola`) była zepsuta wcześniej.

## 5. Debugowanie (tylko czytanie i poprawki)
Agent danych konfiguracji (zmiany agenta poprawek panelu, agenta nowych edytorów panelu, agenta aplikacji i agenta dokumentacji danaco-config): klucz pola wielowierszowego w katalogu, lista hooków chronionych (`programy`), powrót do domyślnej
instrukcji, etykieta przycisku, ścieżki sekretów w alarmie i 24 plikach gałęzi e-kancelarii, martwe wpisy pilota, README.
Agent dokumentacji danaco-config (zmiany agenta danych konfiguracji, agenta infrastruktury oraz agenta kodu Code CLI i hooków): łatka naprawy „przydział programów Console” zostawiłaby Console bez programów (pominięta), regresja trybu `dontAsk` → `bypassPermissions`
(cofnięte naprawa „wyjątek permissions.defaultMode w dwóch plikach”), opisy hooków i `roznice-ze-startem.md`, stała `SILNIK` → `PROGRAM_CODE_CLI`, README magazynu, 15 poprawek
dokumentacji. Weryfikator: nieaktualny opis trybu w dwóch miejscach po cofnięciu naprawa „wyjątek permissions.defaultMode w dwóch plikach”.

## 6. Testy
W workflow nie uruchomiono żadnego testu. Jedyny dozwolony przebieg należy do wydania programu diagnostic (sesja d606bd24).
Kontrole użyte w etapie realizacji/zamknięcia to wdrożeniowe próby `system/init` (`zloz`) i stan usług, nie testy.

## 7. Do zrobienia po stronie właściciela lub innych sesji
Zgoda na listę fazy 4; wydanie panelu (d606bd24) i włączenie publikacji na nexusa; wypchnięcie `87b2ff5` przez sesję-autora;
katalog domowy konta `ekancelaria-silnik` (sesja e-kancelarii) i ponowne złożenie 4 miejsc; decyzje otwarte decyzje od „narzędzia i limit tur publicznych usług e-kancelarii” do „sekcja o sandboxie sesji w zasadach serwera” oraz decyzja „zakres zasady o nazwach katalogów”.
