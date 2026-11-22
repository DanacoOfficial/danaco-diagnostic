<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Pełna konfiguracja Code CLI — podział pracy na dwa serwery

> **Dokument historyczny z 11.10.2026 13:39.** Stan bieżący, rejestr decyzji (D-01…D-154), plan naprawczy i raporty: `audyt-2026-10-11/`. Od tego czasu: miejsca przełączono na nowy układ
> (21 miejsc: danaco-server 18, danaco-nexus 9, część wspólna); binarka magazynu to oryginał z jedną standardową zmianą limitu agentów (28 bajtów, decyzja D-134 otwarta); pakiety
> poniżej są archiwalne (zbudowane przed przełączeniem); siedem pozycji „do decyzji” rozstrzyga plan naprawczy (K-05 i interpretacja I-12), nie tabela w tym dokumencie; limit opisu
> serwera MCP `danaco-programs` to 50 000 znaków (D-65); model podagentów sesji właściciela: `claude-sonnet-5-5` z `FORCE=1` (D-66, D-131 otwarte).

## Zasada właściciela (2026-10-11) — obowiązuje przed wszystkim poniżej

- **Wszystkie pozycje wykazu** (zmienne, klucze ustawień, flagi, narzędzia, hooki, pola profilu i miejsca) są ustawiane wyborem
  z poziomu interfejsu Danaco Diagnostic (zakładka Danaco Config) **dla każdego projektu i użytkownika, który wywołuje Code CLI**.
  Nic nie jest wpisane na stałe poza panelem; nie ma podziału na „stałe” i „z panelu”.
- Wartości startowe: wybory właściciela (plik `/danaco-server/danaco-cloud/from-owner/wybory-zmiennych-silnika-cli-2026-10-11-1534.json`,
  141 pozycji), a dla pozostałych — zalecenia z wykazu. Właściciel zmienia je w panelu w dowolnej chwili.
- Panel nie dopuszcza wartości zabronionych (np. `CLAUDE_CODE_EXTRA_BODY` z polem `system` — API odrzuca zapytania bez bloku tożsamości;
  pozycje z decyzją `zabronione` mają w panelu blokadę z powodem).
- Pakiety `pakiet-<serwer>.tsv` zbudowano przed tą zasadą — nie są poleceniem wdrożenia; konfigurację wprowadza panel.

Stan na 2026-10-11, Code CLI 2.1.296 (binarka oryginalna, bez łat). Wykaz wszystkich pozycji z zaleceniami:
`diagnostic-config/code-cli-config-index.json` (1178 pozycji). Ten dokument dzieli jego wdrożenie na dwóch agentów:
jeden konfiguruje **danaco-server**, drugi **danaco-nexus**. Repozytorium konfiguracji (`danaco-code-cli-config`) i indeksy są
na obu serwerach te same; różnią się miejsca i ich obecne wartości.

## Wykaz w liczbach

| Rodzaj | Pozycji | Opis |
|---|---|---|
| zmienna środowiskowa Code CLI | 494 | 364 z indeksu walidatora, 80 nieudokumentowanych czytanych przez binarkę, reszta ze specyfikacji Diagnostic |
| zmienna ogólna | 227 | chmury, CI, proxy, terminal, Node — prawie wszystkie „nie dotyczy” |
| klucz ustawień | 243 | settings.json i managed-settings.json |
| flaga CLI | 79 | |
| zdarzenie hooka | 33 | |
| narzędzie wbudowane | 46 | |
| pole profilu rodzaju | 28 | `profile/<rodzaj>/profil.json` |
| pole pliku miejsca | 28 | plik miejsca |

| Decyzja | Pozycji | Znaczenie |
|---|---|---|
| `ustawic` | 176 | ustawić wartość z pola `wartosc` (sesje właściciela) albo `wartosc_aplikacji` (miejsca aplikacji) w podanej warstwie |
| `domyslna` | 475 | nie ustawiać, zostaje wartość Code CLI |
| `nie_dotyczy` | 405 | nie dotyczy serwerów Danaco |
| `ustawia_silnik` | 54 | ustawia Code CLI albo uruchamiacz w czasie działania |
| `zabronione` | 61 | nie wolno ustawiać (psuje logowanie, guardy, start sesji albo wysyła dane poza serwery) |
| `do_decyzji` | 7 | czeka na decyzję właściciela — **nie wdrażać** do czasu decyzji |

## Pakiety

| Pakiet | Serwer | Miejsca | Wierszy | Pozycji |
|---|---|---|---|---|
| `pakiet-danaco-server.tsv` | danaco-server | 19: `wlasciciel/*` (5), `console/kanal-glowny`, `diagnostic/asystent`, `e-kancelaria/*` (7), `lynx/ai`, `pilot/*` (4) | 1385 | 116 |
| `pakiet-danaco-nexus.tsv` | danaco-nexus | 9: `wlasciciel/*` (5), `nexus/{kontrola-kont,szybkie-pytanie,tlumacz}`, `diagnostic/asystent` | 604 | 103 |

Kolumny pakietu: `serwer`, `miejsce`, `rodzaj_miejsca` (`wlasciciel`, `aplikacja`, `polityka`), `czynnosc`, `rodzaj`, `nazwa`,
`obecnie`, `docelowo`, `decyzja`, `warstwa`, `uzasadnienie`. Czynności:

- `ustawic` — dziś nieustawione, zalecenie przewiduje wartość;
- `zmienic` — dziś inna wartość niż zalecana;
- `wg_miejsca` — zalecenie opisowe zależne od profilu miejsca (np. `--tools`, `--strict-mcp-config`, `hooks`): agent ustala wartość
  z profilu rodzaju i wywołania aplikacji;
- `przejrzec` — dziś ustawione, zalecenie tego nie przewiduje: sprawdzić, czy to celowe (nie usuwać bez sprawdzenia);
- `usunac` — dziś ustawione, a pozycja jest zabroniona;
- `decyzja_wlasciciela` — pozycja `do_decyzji`: pominąć do decyzji właściciela.

**Zastrzeżenie:** pakiet dzieli miejsca tylko na „właściciela” i „aplikacje”. Część flag oznaczonych dla miejsc aplikacji
(`--print`, `--max-turns`, `--add-dir`, `--model`, `--effort`) podaje sama aplikacja przy wywołaniu albo wynika z profilu
rodzaju (`asystent-aplikacji`, `agent-serwerowy`, `krotka-odpowiedz`, `aplikacja-wlasciciela`). Wiersz pakietu jest wskazaniem do
sprawdzenia, nie poleceniem do przepisania.

## Procedura dla każdego agenta

1. Zmiany wyłącznie przez repozytorium `danaco-code-cli-config` na swoim serwerze: pola `zmienne`, `ustawienia`, `argumenty` i pola
   sterujące profilu rodzaju albo pliku miejsca; polityka zarządzana — `managed/<serwer>/managed-settings.json` i skrypt wdrożenia.
   Pliki repozytorium należą do roota: zapis przez `ssh admin@<serwer>` i `sudo` (w sesjach w bwrap `sudo` nie działa).
2. Grupować zmiany po warstwie: najpierw profil rodzaju (obejmuje wiele miejsc), potem pojedyncze miejsca.
3. Po każdej grupie `sudo danaco-code-cli zloz <projekt/miejsce>` dla każdego dotkniętego miejsca — złożenie robi próbę
   `system/init` i przy niezgodności samo przywraca poprzednią wersję.
4. Kontrola prawdziwą drogą: dla sesji właściciela — pomiar zapytania przez mock API (`system[]`, narzędzia, atrybucja)
   i jedna żywa sesja; dla miejsc aplikacji — wywołanie tak, jak robi to aplikacja (wynik, brak błędów startu).
5. Bez commitów, wydań i zmian binarki; bez pozycji `do_decyzji`; bez wpisywania sekretów (tokeny i klucze tylko jako ścieżki do
   plików w `/etc/danaco/secrets`, i tylko tam, gdzie zalecenie tego wymaga).
6. Raport: co zmienione (plik, pole, wartość), wynik `zloz` każdego miejsca, wynik kontroli, pozycje pominięte z powodem.

## Pozycje wymagające kontroli przed wdrożeniem

- `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` — według binarki wyłącza też pobieranie flag funkcji i bootstrap konta; przed
  wdrożeniem na wszystkie miejsca porównać `system/init` i zapytanie (mock API) z nią i bez niej.
- `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` — polityka ma `50000`, ale sesje właściciela jej nie widzą (bwrap); sprawdzić, czy
  instrukcja serwera `danaco-programs` (~17 000 znaków) nie jest obcinana w sesjach właściciela.
- `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` z `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` — tylko sesje właściciela; sprawdzić żywym
  wywołaniem podagenta, że alias jest przyjmowany.
- `CLAUDE_CODE_PROMPT_CACHE_TTL` / `promptCacheTtl` `1h` — opłacalności nie zmierzono.

## Decyzje właściciela (7)

| Pozycja | Propozycja | Powód |
|---|---|---|
| `CLAUDE_CODE_MAX_RETRIES` | 10 właściciel, 3 aplikacje | krótsze ponawianie w aplikacjach z pulą kont, żeby błąd szybciej trafiał do rotacji |
| `CLAUDE_CODE_ENABLE_TASKS` | `0` | lista `--tools` ma `TodoWrite`; bez `0` Code CLI daje narzędzia `Task*`, których na liście nie ma |
| `CLAUDE_CODE_DISABLE_AGENT_VIEW` | `1` | wyłącza sesje w tle (`--bg`, `/background`); sesje prowadzi uruchamiacz |
| `CLAUDE_CODE_MCP_ALLOWLIST_ENV` | `1` po próbie | serwery MCP bez sekretów sesji w środowisku; `danaco-programs.py` czyta `DANACO_*`, więc trzeba je podać w `env` serwera |
| `autoCompactWindow` | 400000 w aplikacjach | koszt i jakość długich rozmów; brak pomiaru |
| hook `PostToolUseFailure` | dodać `danaco-jednokrotne-testy-hook` | nieudany test nie trafia do `PostToolUse`, więc powtórka nieudanego testu nie jest blokowana (hipoteza do pomiaru) |
| narzędzie `SendUserFile` | niedostępne | kopiuje pliki z sesji do czatu claude.ai, poza serwery Danaco |

## Odtworzenie wykazu

Katalog `zrodla/`: `zbierz-stan-serwera.py` (stan miejsc i polityki, uruchamiany przez `sudo` na każdym serwerze →
`stan-<serwer>.json`), `buduj-wykaz.py fakty <napisy-binarki>` (paczki faktów), zalecenia w `zalecenia/*.tsv`
(opracowane według `zasady-zalecen.md`), `buduj-wykaz.py scal <wykaz.json>`, `buduj-pakiety.py <wykaz.json> <katalog>`.
Po zmianie wersji Code CLI: nowe napisy binarki (`strings -n 6 <binarka>`), nowe paczki, uzupełnienie zaleceń dla pozycji
dodanych i ponowne scalenie.
