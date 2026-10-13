# Zasady opracowania zaleceń wykazu konfiguracji Code CLI

Opracowujesz zalecenia Danaco dla jednej paczki pozycji wykazu konfiguracji Code CLI 2.1.296
(binarka `/danaco-server/danaco-services/code-cli/wersje/2.1.296/claude`, oryginalna, bez łat — nie wolno jej zmieniać).
Pracujesz wyłącznie badawczo: czytasz i piszesz jeden plik wynikowy TSV. Nie zmieniasz konfiguracji serwerów,
profili, miejsc, binarki ani niczego w `/danaco-server/danaco-config`. Nie wysyłasz zapytań do prawdziwego API.

## Środowisko Danaco (fakty)

- Dwa serwery z tym samym Code CLI i tym samym repozytorium konfiguracji `danaco-code-cli-config`: **danaco-server**
  (miejsca: `wlasciciel/{admin-aplikacja,admin-terminal,agent-aplikacja,agent-terminal,diagnostic-terminal}`,
  `console/kanal-glowny`, `diagnostic/asystent`, `e-kancelaria/*` (7), `lynx/ai`, `pilot/*` (4)) i **danaco-nexus**
  (`wlasciciel/*` (5), `nexus/{kontrola-kont,szybkie-pytanie,tlumacz}`, `diagnostic/asystent`).
- Konfiguracja warstwami: profil rodzaju `profile/<rodzaj>/profil.json` (pola `zmienne`, `ustawienia`, `argumenty`,
  pola sterujące) → plik miejsca (pola `zmienne`, `ustawienia`, model, wysiłek, reguły…) → złożone
  `miejsca/<projekt>/<miejsce>/{polecenie.json,ustawienia.json}` → polityka zarządzana serwera
  `managed/<serwer>/managed-settings.json` (hooki guardów, `env`). Sesje właściciela mają `DANACO_BEZ_POLITYKI_ZARZADZANEJ=1`
  (Code CLI nie widzi `/etc/claude-code`; hooki i zmienne przejęte do profilu).
- Profile rodzajów: `sesja-wlasciciela-prosta` (terminal i aplikacja Claude właściciela, kont admin/agent),
  `sesja-wlasciciela-diagnostic`, `aplikacja-wlasciciela` i `aplikacja-wlasciciela-z-programami` (Hub, Console),
  `asystent-aplikacji` (rozmowa użytkownika aplikacji, stream-json), `agent-kodu`, `agent-serwerowy` (bez rozmowy, -p),
  `krotka-odpowiedz` (jedno pytanie bez narzędzi).
- „Miejsca aplikacji” = wszystko poza `wlasciciel/*`: e-kancelaria, pilot, lynx, console, nexus, diagnostic/asystent.
  Gdy zalecenie dla nich jest inne niż dla sesji właściciela, wpisz je w kolumnie `wartosc_aplikacji`.
- Uwierzytelnianie: subskrypcja (OAuth, `~/.claude/.credentials.json`), nie klucz API konsoli. Dostawca: wyłącznie
  bezpośrednie API Anthropic. Bedrock, Vertex, Foundry, Azure, AWS, GCP, Mantle — nie dotyczy (włączenie blokuje start).
- Wersje Code CLI przypina `danaco-code-cli` (staging → produkcja; w danych `danaco-code-cli` etap staging nosi dotąd nazwę przedsionek); autoaktualizacja wyłączona (`DISABLE_AUTOUPDATER=1`).
- Serwery bez interfejsu graficznego; sesje uruchamia uruchamiacz (`danaco-uruchamiacz-aplikacji`) w `bwrap`.
- Modele: główny wybiera aplikacja/miejsce (Opus); podagenci właściciela mają chodzić na Sonnecie.
- Prywatność: telemetria, ankiety, zgłoszenia błędów i ruch nieistotny do dostawcy — wyłączone, chyba że wyłączenie psuje działanie.

## Ustalenia z pomiarów (2026-10-11) — obowiązują

- **Blok tożsamości w `system[0]` musi zostać.** Przy OAuth API odrzuca zapytanie bez tożsamości (429). Każda zmienna lub
  ustawienie, które usuwa albo podmienia tożsamość (`CLAUDE_CODE_EXTRA_BODY` z polem `system`, łaty binarki) → `zabronione`.
- `CLAUDE_CODE_EXTRA_BODY` z kluczem `system` zastępuje całe `system[]` i usuwa `cache_control` → `zabronione`.
  Ogólnie `CLAUDE_CODE_EXTRA_BODY` → `domyslna`.
- `CLAUDE_CODE_ATTRIBUTION_HEADER=0` — usuwa nagłówek rozliczeniowy z `system[]`; działa, zostaje (`ustawic`, `0`).
- `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS` — **nie ustawiać**: przy `1` model nie dostaje atrybucji Danaco
  (`Co-Authored-By: Danaco Code CLI <support@danaco-group.pl>`, „Przygotowane w Danaco Code CLI” z ustawienia `attribution`);
  bez niej leci atrybucja Danaco i zero `noreply@anthropic.com`. Decyzja: `domyslna`.
- `CLAUDE_CODE_REMOVE_PROMPT_STRINGS` nie działa na blok tożsamości; działa na opisy narzędzi. Właściciel nie chce drążyć
  usuwania „Anthropic/Claude” — `do_decyzji` tylko jeśli realnie coś daje, inaczej `domyslna`.
- `CLAUDE_CODE_USER_EMAIL` i `CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS` nie zmieniły treści zapytania w pomiarze
  (agenci wbudowani i tak zablokowani przez `permissions.deny`) → `domyslna`.
- Obecne zmienne sesji właściciela: `DISABLE_AUTOUPDATER=1`, `CLAUDE_CODE_DISABLE_POLICY_SKILLS=1`,
  `CLAUDE_CODE_SUPPRESS_SESSION_ATTRIBUTION=1`, `CLAUDE_CODE_DISABLE_EXPLORE_PLAN_AGENTS=1`, `CLAUDE_CODE_ATTRIBUTION_HEADER=0`,
  `CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1`, `ENABLE_CLAUDEAI_MCP_SERVERS=false`, `DANACO_*` (własne Danaco).

## Wejście i wyjście

- Wejście: `paczki/<twoja-paczka>.json` — lista pozycji z faktami: `nazwa`, `rodzaj`, `kategoria`, `typ`, `domyslna`,
  `w_binarce` (czy napis występuje w binarce 2.1.296), `opis_pl`, `zastosowanie_pl` (dla kluczy ustawień to gotowe polskie
  zalecenie z indeksu walidatora — traktuj jako główne źródło), `opis_en`, `obecnie` (wartości dziś ustawione na serwerach:
  `{serwer: {miejsce|polityka_zarzadzana: wartość}}`).
- Możesz sprawdzać binarkę (`strings`, `grep -a -o` z kontekstem kilkuset znaków) i indeksy w
  `/danaco-server/danaco-config/danaco-code-cli-config/code-cli/walidator-ustawien/indexes/`. Nie uruchamiaj Code CLI.
- Wyjście: `zalecenia/<twoja-paczka>.tsv`, UTF-8, separator tabulator, nagłówek dokładnie:
  `nazwa	decyzja	wartosc	wartosc_aplikacji	warstwa	zakres	uzasadnienie`
  Jeden wiersz na **każdą** pozycję paczki (żadnej nie pomijaj, `nazwa` dokładnie jak w paczce). Bez tabulatorów i nowych
  linii w polach.
  - `decyzja`: jedno z `ustawic`, `domyslna`, `nie_dotyczy`, `ustawia_silnik`, `zabronione`, `do_decyzji`.
  - `wartosc`: wartość dla sesji właściciela przy `ustawic` (dla `do_decyzji` — proponowana); inaczej puste.
  - `wartosc_aplikacji`: wartość dla miejsc aplikacji, tylko gdy różna od `wartosc`; inaczej puste.
  - `warstwa`: gdzie ustawić: `profil.zmienne`, `profil.ustawienia`, `profil.pole`, `miejsce.zmienne`, `miejsce.ustawienia`,
    `miejsce.pole`, `polityka_zarzadzana`, `flaga`, albo `—` gdy nie ustawiamy.
  - `zakres`: dopuszczalne wartości lub przedział (np. `0|1`, `liczba ms 1000–600000`, `low|medium|high|xhigh|max`,
    `ścieżka`, `JSON obiekt`, `lista nazw`). Wypełnij zawsze, gdy da się ustalić.
  - `uzasadnienie`: jedno, dwa zdania po polsku, konkretnie (co robi i dlaczego taka decyzja dla Danaco).
- Polszczyzna z pełnymi znakami diakrytycznymi. Nie wymyślaj wartości: gdy nie wiesz, co pozycja robi, sprawdź binarkę;
  gdy nadal niejasne — `do_decyzji` z opisem, czego brakuje.
- Pozycje z `w_binarce: false` → zwykle `nie_dotyczy` z adnotacją „brak w 2.1.296”.
- Na końcu zgłoś: liczbę wierszy, rozkład decyzji, listę pozycji `do_decyzji` i `zabronione` z jednozdaniowym powodem.
