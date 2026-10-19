# Danaco Config (zaplecze zakładki)
Zaplecze zakładki Danaco Config (temat Narzędzia): niezależny wykaz uruchomień Claude na wszystkich serwerach, rejestr miejsc Code CLI jako dane,
porównanie stanu faktycznego z konfiguracją, dane wersji Code CLI oraz odczyt i bezpieczny zapis konfiguracji miejsc. Interfejs (zakładka i widok repozytorium) jest zbudowany z komponentów na tym API (opis w części [Interfejs](#interfejs) niżej); moduły leżą w `domeny/konfiguracja_code_cli/` (podpakiety `miejsca/`, `zasoby/`, `uruchomienia/`, `hooki/`, opis w jego README). Treści
miejsc (tożsamość, zasady, instrukcje) program nie zawiera: właściciel wpisuje je w polach i sekcjach, a program je zapisuje w repozytorium.

## Źródła prawdy
Rejestr miejsc to pliki `danaco-<projekt>/<miejsce>/profile.json` i `tresc/*.md` w `<korzen>/danaco-code-cli-config`
(`danaco_config.korzen`); identyfikator miejsca to `<projekt>/<miejsce>`, a projekt `danaco-official` zachowuje przedrostek w identyfikatorze (`danaco-official/asystent`) we wszystkich edytorach; konfiguracja złożona, odcisk (`odcisk.json`), wiersz polecenia (`polecenie.json`) i `stan-automatu.json` leżą
w magazynie Code CLI serwera (`danaco_config.magazyn`). Format jest umową z `danaco-code-cli` (to samo wypisują `danaco-code-cli miejsca`
i `polecenie`), więc program czyta pliki wprost, a składanie i walidację zawsze zleca `danaco-code-cli`. Wyjątki od zasady Code CLI:
pole `wyjatek` w pliku miejsca oraz plik `danaco-code-cli-config/wyjatki.json` (lista `{nazwa, rodzaj, powod, zatwierdzono, sciezki[]}`;
wyjątki całych projektów bez miejsca w rejestrze, np. Nexus 2.0).

## Wychwytywanie uruchomień
Moduły `domeny/konfiguracja_code_cli/uruchomienia/przechwytywanie.py`, `domeny/konfiguracja_code_cli/uruchomienia/rozpoznanie.py`, `domeny/konfiguracja_code_cli/uruchomienia/dziennik_uruchomien.py`; działają na każdym serwerze, niezależnie
od rejestru i agentów. Dwie warstwy: (1) zdarzenia jądra z konektora procesów (`NETLINK_CONNECTOR`, `PROC_EVENT_EXEC`/`EXIT`) — jądro zgłasza
każdy `exec`, więc kilkusekundowe uruchomienie (np. `claude --version`) nie umyka między próbkami; zaraz po zdarzeniu usługa czyta
`/proc/<pid>/{exe,cmdline,environ,cgroup,cwd,root}`; (2) przegląd `/proc` co 5 s jako siatka bezpieczeństwa (procesy z czasu, gdy usługa nie
działała, przepełnienie bufora gniazda, brak uprawnień do konektora — wtedy `tryb` to `skan` i statystyki mówią, że krótkie procesy mogą
umknąć). Odrzucone: `auditd` (pakiet spoza listy dozwolonych i zmiana `/etc/audit`) oraz eBPF/`bpftrace` (osobna usługa i ładowanie
programów do jądra, bez zysku względem konektora). Rekord uruchomienia: konto, binarka (rodzaj `code-cli`/`aplikacja-claude`/`standardowa`/`npm`/
`sdk`/`inna`, wersja, etap), flagi (model, wysiłek, tryb uprawnień, `--setting-sources`, `--settings`, narzędzia, MCP, instrukcja), polecenie
(sekrety zamaskowane), katalog roboczy, jednostka systemd, projekt, kategoria (`miejsce`, `asystent`, `wlasciciel-aplikacja`, `wlasciciel-terminal`,
`aplikacja`, `podagent`, `proba`, `informacyjne`, `inne`), miejsce z rejestru (ze ścieżek plików złożonych i ze zmiennej `DANACO_PROFILE`,
z oznaczeniem sprzeczności), zmienne środowiska z przedrostków `CLAUDE*`, `ANTHROPIC_`, `DANACO_`, `DISABLE_`, `MCP_` (bez nazw z TOKEN, KEY,
SECRET, PASSWORD, CREDENTIAL), sposób uwierzytelnienia (`token-oauth`, `klucz-api`, `nieznane` — po samych nazwach zmiennych) i skrót
polityki widzianej przez proces. Dziennik: `data/danaco-config/uruchomienia/RRRR-MM-DD.jsonl` (0600, katalog 0700; wiersze `start`
i `koniec`, plik doby do 256 MiB (`MAKS_ROZMIAR_DOBY_B`), retencja `retencja_dni`, klucze znanych uruchomień wracają po restarcie usługi); statystyki
(`przechwytywanie.json`: tryb, zdarzenia `exec`, rozpoznane, `bez_odczytu` — Claude zniknął w trakcie odczytu, `nieodczytane_zdarzenia` — proces zniknął, zanim dało się go
odczytać, więc mógł być krótkim Claude, przepełnienia bufora, `zywe` — klucze uruchomień działających według ostatniego przeglądu `/proc`) co 30 s; miejsce z działającym procesem
jest w raporcie „używane teraz” (`trwajace`), choćby proces wystartował dawno.
Próby `danaco-code-cli` (katalogi konfiguracji z przedrostkami `znaczniki_prob`), wywołania bez modelu (`--version`, `doctor`) i podagenci
(proces potomny Claude) są zapisywane, ale nie oceniane i nie tworzą wierszy raportu. Bezpośrednie wywołania API nie są procesami Claude:
wykrywa je przeszukanie kodu.

## Zgodność
Moduł `domeny/konfiguracja_code_cli/uruchomienia/zgodnosc.py`. Dla uruchomienia przyznającego się do miejsca z rejestru program porównuje piętnaście elementów profilu
(instrukcja systemowa, ustawienia i ich źródła, tryb uprawnień, sandbox, narzędzia, serwery MCP, hooki, model, wysiłek, zmienne środowiska,
katalog konfiguracji i pamięć, polityka zarządzana, skille i pluginy, podagenci i orkiestracja, konta i klucze dostępu) z konfiguracją złożoną
(`polecenie.json`, `odcisk.json`) i plikiem miejsca. Wynik elementu: `zgodny`, `niezgodny`, `nie_dotyczy`, `nieweryfikowalny`, każdy z powodem.
Hooki i skille sprawdza integralność pliku ustawień (skrót z odcisku), politykę własną miejsca — plik `/etc/claude-code/managed-settings.json`
widziany przez proces (`/proc/<pid>/root`). Status uruchomienia: `zgodne`, `niezgodne`, `wyjatek`, `poza-rejestrem`, `nieoceniane`; binarka spoza
magazynu Code CLI jest niezgodnością (proces na starszej wersji niż przypięta — tylko uwaga). Konfiguracja złożona starsza od plików miejsca
w repozytorium (`nieaktualne`) jest podawana w raporcie, nie w alarmie.
Oba układy miejsca są oceniane tak samo (`pola_oceny`): w nowym układzie rodzaj to `uruchomienie`, konta to `konta_modelu`, a polityka zarządzana jest
własna miejsca, gdy jest `izolacja.ukryj_polityke_anthropic` albo niepusty `polityka.json` (jak w `pola_zgodne` składania; pole izolacji zostaje
w wierszu raportu). Źródło instrukcji wynika z `instrukcja.json` (pusty = ustala aplikacja, `przez: hook` = nieweryfikowalna z procesu, `sposob: dopisz` =
oczekiwana instrukcja dopisana), źródła ustawień z `zrodla_ustawien` (brak pola = decyduje aplikacja), a `--strict-mcp-config` z `mcp_tylko_z_miejsca`.
Nazwy opcji Code CLI w powodach zgodności to nazwy cudze i znaczą: `--setting-sources` — z jakich plików Code CLI wczytuje ustawienia, `--settings` — plik ustawień podany przy uruchomieniu,
`--tools` — lista narzędzi dostępnych modelowi, `--strict-mcp-config` — tylko serwery narzędzi Danaco (MCP) z miejsca.
Dla nakładki na wywołanie aplikacji (miejsce bez modelu) oczekiwane flagi obejmują też flagi wymuszone i plik ustawień z `polecenie.json`; zmienne z listy
`usun` w `zmienne.json` nie mogą być w środowisku procesu. Wiersz raportu niesie `uklad`, `polityka` (`wlasna` albo `serwera`) i `ukryj_polityke_anthropic`.

## Alarmy
Obszar `config` w istniejącym mechanizmie alarmów: zbiorczo `poza-rejestrem` i `binarka-spoza-code-cli`, osobno `inaczej:<miejsce>`
(tylko uruchomienia z ostatniej doby), `kod-tresc` i `kod-wywolania` (z przeszukania kodu), `przechwytywanie` (tryb bez zdarzeń jądra) oraz
alarmy wersji `wersje:*` (błąd automatu, test niezaliczony albo wersja wycofana — krytyczne z e-mailem i push; przetestowana, a niewdrożona
wersja — ostrzeżenie po dobie, krytyczny po 3 dobach; stan automatu starszy niż 2 doby; produkcja czeka na kontrolę po cofnięciu). Poziom
alarmów zgodności i kodu ustawia `poziom_alarmow` (domyślnie `ostrzezenie`, bo dopóki miejsca nie są przepięte na Code CLI, większość uruchomień
jest poza rejestrem; `wylaczone` je wyłącza).

## Przeszukanie kodu
Moduł `domeny/konfiguracja_code_cli/uruchomienia/kod.py`; co `co_ile_skanu_kodu_s`, wynik w `data/danaco-config/kod.json`. Chodzi po `katalogi_kodu` (pierwszy
poziom pod nimi to projekt), czyta pliki znanych rozszerzeń do 1 MiB, nie wchodzi w dowiązania ani w katalogi zależności, kopii, gałęzi
roboczych, testów i dokumentacji. Szuka: wywołań CLI (`claude` jako program procesu, zmienne typu `NEXUS_CLAUDE_BIN`), Agent SDK, bezpośredniego
API (`api.anthropic.com`, biblioteki `anthropic`) oraz treści zaszytej w kodzie (`--system-prompt` z tekstem, `SYSTEM_PROMPT = "…"`, model
wpisany literałem). Plik odwołujący się do `danaco-code-cli` jest zgodny. Wynik: liczniki na projekt i kilka zamaskowanych przykładów.
Ograniczenie: przeszukiwane są tylko katalogi z ustawienia (domyślnie `/<serwer>/danaco-projects`), nie katalogi produkcyjne usług.

## Wersje Code CLI
Moduł `domeny/konfiguracja_code_cli/uruchomienia/wersje.py`. Dane z pierwszego istniejącego z plików `autoupdate-state.json` i `stan-automatu.json` (format 1): wersje staging i produkcji, poprzednia produkcja,
wersje wycofane (`wycofane`), wynik automatu (`wdrozona`, `wycofana`, `blad`, `niezaliczona`, `aktualne`), ostatni test staging z pozycjami do
uwagi, ocena aktualizacji. „Zainstaluj” nie istnieje (automat wdraża po zaliczonym teście bez karencji); akcje: `wroc-wersje-code-cli` („Wróć do
poprzedniej”) i `przypnij-wersje-code-cli` (ręczne przypięcie przetestowanej wersji).

## Odczyt i zapis konfiguracji miejsc
Katalog opcji (`domeny/konfiguracja_code_cli/miejsca/katalog.py`) składa listy wyboru z `opcje/` (modele z wersją minimalną i
wysiłkami z `opcje/modele.json`, narzędzia wbudowane z `opcje/narzedzia.json` — zapas w kodzie tylko na brak pliku, więc nowy model dopisuje się w repozytorium konfiguracji, nie w programie — serwery MCP, dalsze pliki `hooki.json`, `skille.json`, `terytorium.json` po ich dodaniu w etapie 7), z profili wzorcowych,
kont systemu, kont płatnika (nazwy plików z kluczami dostępu) i dziedzin katalogu programów; pole bez katalogu opcji jest nieedytowalne z powodem. Zmiana
wartości jest sprawdzana wobec katalogu (`domeny/konfiguracja_code_cli/miejsca/zmiany.py`), plik miejsca zapisuje się w układzie repozytorium (jedno pole w wierszu), a
sekcje tekstu zachowują szkielet (nagłówek i opis pola). Kontrola przed zapisem to `danaco-code-cli render <miejsce> --no-trial` na nakładce
(`domeny/konfiguracja_code_cli/miejsca/nakladka.py`: kopia układu repozytorium, w której zmienione jest tylko jedno miejsce, i osobny magazyn próbny), więc obowiązują te same
reguły co przy zastosowaniu, a podgląd pokazuje dokładnie pliki, które powstaną. Zapis (`domeny/konfiguracja_code_cli/miejsca/zapis.py`): propozycja z podglądu (plik w
`data/danaco-config/propozycje/`, 0600, 30 min, treść nie trafia do dziennika) → akcja z oknem potwierdzenia → blokada (jeden zapis
naraz), kontrola stanu repozytorium i znacznika wersji miejsca → ponowne złożenie kandydata → zapis plików → zatwierdzenie (autor w stopce
`Zmienil: wlasciciel|agent`, `Zatwierdzil: wlasciciel`; tożsamość „Danaco Config (właściciel|agent)”) → `danaco-code-cli render <miejsce>` z próbą Code CLI →
publikacja (wysłanie do GitHuba). Git działa na koncie usługi przez wspólny moduł `wspolne/git_repozytorium.py` (repozytorium otwierane bez dowiązań, odrzucane przy filtrach, sterownikach scalania, programach różnic i programach transportu w `.git/config`, bez haków i monitora systemu plików); polecenia sieciowe dodatkowo zastępują pomocnika poświadczeń i program haseł z repozytorium. Błąd na dowolnym kroku przed zatwierdzeniem nie zostawia śladu; błąd próby Code CLI cofa zmianę zatwierdzeniem odwracającym, a
`danaco-code-cli` zostawia poprzednią działającą konfigurację złożoną. Historia (`domeny/konfiguracja_code_cli/miejsca/historia.py`): zatwierdzenia dotykające katalogów miejsc
z autorem (stopka `Zmienil`, a dla zmian spoza strony `Co-Authored-By: Claude` = agent, inaczej `poza-panelem`), znacznikami `cofniete` i
`mozna_cofnac` i `utworzone` (pliki, które zatwierdzenie utworzyło); cofnięcie odwraca zmianę na bieżących plikach (konflikt z późniejszymi zmianami:
odmowa). Historia i cofnięcie znają też katalog kont `danaco-users-config/<konto>-config`. Zmiana, która utworzyła plik miejsca w nowym układzie (np. pierwszy zapis `polityka.json`), jest cofana usunięciem tego pliku w nowym zatwierdzeniu
(składanie czyta brakujący plik jako pusty, czyli stan sprzed utworzenia); nie jest cofana zmiana, która utworzyła `profile.json` albo jakikolwiek plik
dawnego układu (powód w `powod_blokady`). Historia zasobów (instrukcje, bloki, MCP, polityka serwera, nowe miejsca) oznacza tak samo zmianę, która utworzyła plik, jako niemożliwą do cofnięcia, z powodem.

## Code CLI w zakładce
Kontrakt zakładki: [code-cli-panel-kontrakt.md](code-cli-panel-kontrakt.md); gałąź budowy nosiła nazwę `funkcja-silnik-panel`. Każda pozycja konfiguracji Code CLI jest ustawialna
z zakładki Danaco Config dla każdego miejsca (projekt + konto); w Danaco Diagnostic nie jest wpisane na stałe nic poza katalogiem. Źródłem jest katalog
`opcje/code-cli.json` (`danaco-code-cli-config`, format 1, 1178 pozycji: zmienne, ustawienia, flagi, narzędzia, zdarzenia hooków, pola profilu i miejsca;
pole najwyższego poziomu `grupy` daje polskie tytuły grup w `code_cli.grupy[].tytul`).
Pozycja ma `id` w postaci `<rodzaj>:<nazwa>`, plik i ścieżkę w konfiguracji miejsca, `typ` (`logiczny`, `wybor`, `liczba`, `tekst`, `json`) z listą wartości albo
zakresem, prosty opis dla właściciela (`co_robi`, `polecam`, `dlaczego`), grupę, decyzję, blokadę (`zabronione` z `powod`) i wartość startową osobno dla miejsc projektu
`wlasciciel` oraz dla miejsc aplikacji. Adres pola w API i interfejsie to `code-cli:<id>` (np. `code-cli:zmienna:DISABLE_TELEMETRY`); opis pola (klucz `code_cli` odpowiedzi katalogu opcji) niesie plik,
ścieżkę, typ, opcje, powód blokady, wartość startową i bieżącą. Konfiguracja miejsca w układzie nowym to osiem plików i dziewiąty, opcjonalny w katalogu
`danaco-code-cli-config/danaco-<projekt>-config/<miejsce>/`: `profile.json`, `zmienne.json`, `ustawienia.json`, `flagi.json`, `narzedzia.json`, `hooki.json`, `skille.json`,
`instrukcja.json` i `polityka.json` (polityka zarządzana miejsca; brak pliku = pusta; schemat: `dokumentacja/danaco-code-cli-config/schemat-konfiguracji-miejsca.md`); każda pozycja żyje w dokładnie jednym z nich, a zmiana pola
zmienia tylko ten plik (wartości zmiennych zawsze tekstem; narzędzie wbudowane to nazwa na liście `wbudowane`; polecenia hooków z `/usr/local/sbin/` albo z katalogu `danaco-server-config` repozytorium konfiguracji serwera). Odrzucane są
pozycje zabronione (61), pola wyliczane przez składanie z innego pola (35; np. `--model` z `model` w `profile.json`, pokazywane przy polu źródłowym), pozycje
nieedytowalne (153) oraz wartości zakazane (`CLAUDE_CODE_EXTRA_BODY` z kluczem `system`, `NODE_TLS_REJECT_UNAUTHORIZED` równe `0`); odmowa niesie powód z katalogu
(`cel-niedozwolony`). Wartości startowe pochodzą z wyborów właściciela (decyzja D-120, 66 pozycji), pozostałe z zaleceń; pozycje oznaczone jako niedotyczące
albo ustawiane przez Code CLI (decyzja `ustawia_silnik` w katalogu) są w interfejsie widoczne domyślnie (przełącznik „Pokaż ukryte” je chowa). Zapis idzie istniejącą drogą (podgląd, okno potwierdzenia, blokada, kandydat, `danaco-code-cli render <miejsce>` z próbą,
zatwierdzenie, publikacja) i obejmuje wszystkie zmienione pliki miejsca. Miejsca w dawnym układzie (`danaco-<projekt>/<miejsce>/profile.json` z `tresc/`) pokazują pozycje
Code CLI tylko do odczytu z powodem „miejsce czeka na przeniesienie do nowego układu”; przeniesienie miejsca do nowego układu odbywa się w repozytorium konfiguracji, poza stroną.
Moduły: `domeny/konfiguracja_code_cli/miejsca/katalog.py`, `domeny/konfiguracja_code_cli/miejsca/zmiany.py` (katalog i zmiany), `domeny/konfiguracja_code_cli/miejsca/rejestr.py`, `domeny/konfiguracja_code_cli/miejsca/nakladka.py`, `domeny/konfiguracja_code_cli/miejsca/zapis.py` (obraz miejsca w pamięci, nakładka i zapis),
Poziom polityki: 905 pozycji katalogu (ustawienia i zmienne; pola `plik_polityki` i `sciezka_polityki`: klucz ustawienia albo `env.<NAZWA>`) może stać w pliku
podstawowym (poziom „miejsce”) albo w `polityka.json` (poziom „polityka”), nigdy w obu. Wartość bieżąca to wartość z pliku podstawowego, a gdy jej tam nie ma — z polityki;
zmiana zostaje w pliku, w którym pozycja jest (domyślnie w podstawowym), a pole `poziomy` żądania podglądu (`{"code-cli:<id>": "miejsce" | "polityka"}`) przenosi pozycję między
plikami w jednej zmianie (bez nowej wartości przenosi bieżącą). Zablokowane pozycje i wartości zakazane są sprawdzane na obu poziomach, a zmiana polityki ma ocenę ryzyka „średnie”.
Pola miejsca `izolacja.bwrap` i `izolacja.ukryj_polityke_anthropic` (miejsca właściciela mają to drugie ustawione) są polami formularza zmiany konfiguracji i zostają nietknięte przy
zmianie innych pól. Składanie `polityka.json` należy do `danaco-code-cli`; gdy jego wersja go nie obsługuje, próba Code CLI przy zapisie takiego pliku kończy się odmową i cofnięciem zmiany.
Komponent `config-code-cli` w `config-miejsce` (sekcja „Code CLI”: grupy, wyszukiwarka, filtr „zmienione / wszystkie”, przycisk „Wartość startowa”, poziom pozycji i przełącznik „Na poziomie polityki”). Podgląd pokazuje ryzyko
(niskie, średnie, wysokie), wartości „było → będzie” z plików miejsca i różnice złożonych plików. Ocena ryzyka jest średnia także dla pozycji zapisanych w `profile.json` pod polami
bezpieczeństwa (konto, terytorium, izolacja, szablon, wyjątek). Wartości JSON są ograniczone do 32 poziomów zagnieżdżenia; tekst zakazanej zmiennej, którego nie da się sprawdzić
(zbyt głębokie zagnieżdżenie), jest odrzucany, a klucz zakazany w katalogu (np. `system`) jest rozpoznawany bez względu na wielkość liter.

## Wdrożenie na inny serwer Danaco
Historię prowadzi serwer naprawczy. Po zapisie (`szczegoly.nastepne`) strona wywołuje `wdroz-konfiguracje-miejsca` na
pozostałych serwerach miejsca: `git pull --ff-only` z repozytorium zdalnego i `danaco-code-cli render <miejsce>` z próbą. Publikacja do GitHuba jest
domyślnie wyłączona (`danaco_config.publikacja.wlaczona`): włącza ją właściciel po ustawieniu poświadczeń — `klucz_ssh` (klucz wdrożeniowy
repozytorium, gdy zdalne to `git@github.com:…`; usługa działa jako `danaco-diagnostic-service`, więc klucz musi być dla niej czytelny) albo `gh_config_dir`
(pomocnik `gh auth git-credential`, HTTPS). Te same poświadczenia służą do `git pull` przy wdrożeniu. Bez nich zmiana zostaje na serwerze naprawczym,
a wynik zapisu mówi o tym wprost.

## Interfejs
Zakładka `#/danaco-config[/<zakładka>]` (temat Narzędzia) ma osiem kart jako linki (`KARTY_CONFIG`): Uruchomienia (przechwytywanie na serwerach, grupy z filtrami,
szczegóły uruchomień poza rejestrem), Alarmy (karty z przejściem do alarmu `config:<klucz>:<poziom>`, kod w projektach, wyjątki), Raport, Wersje Code CLI (przyciski
„Przypnij” i „Wróć do” z oknem potwierdzenia), Konfiguracja (miejsca z rejestru; `#/danaco-config/miejsce/<id>` pokazuje 15 elementów zgodności, pola, treść, konfigurację
złożoną i historię, a `…/edycja` formularz z listami wyboru, kolejnością kont przyciskami ↑↓, kontrolą pól, wyborem autora wlasciciel/agent i podglądem) oraz Historia zmian
(różnice zatwierdzenia, „Cofnij”, „Wyślij zmiany do GitHuba”), a także Instrukcje i polityka (treść instrukcji, narzędzia Danaco, polityka serwera, nowe miejsce, wysyłanie zmian na inny serwer Danaco) i Hooki (reguły hooków jako dane: lista z przełącznikami, formularz, podgląd różnic, próba, dziennik i wyłącznik awaryjny). Zapis, cofnięcie, publikacja i wdrożenie idą zawsze przez okno potwierdzenia (`/api/akcje/przygotuj` i `/wykonaj`);
po zapisie okno oferuje krok „Wdróż na <serwer>” z `szczegoly.nastepne`. Widok repozytorium `#/serwer/<serwer>/konfiguracja[/<ścieżka>]` (parametry `karta=tresc|roznice|historia|edycja`
i `rewizja=<skrót>`) ma drzewo plików, panel pliku z kartami (treść, różnice, historia, edycja), niezatwierdzone zmiany, historię repozytorium oraz wdrożenia i testy
katalogów; edycja pokazuje kontrolę składni i ryzyka z `/api/konfiguracja/sprawdz`, a zatwierdzenie przy ryzyku odbywa się przyciskiem: pierwsze naciśnięcie pokazuje listę ryzyk w oknie, kolejne (albo zapis po sprawdzeniu zmiany, które już ją pokazało) wysyła `potwierdzam`; żadnego pola do zaznaczenia ani wpisywania i żadnej blokady przycisku.
Niepowodzenie wdrożenia i testów (`ok: false` z wyjściem) jest wynikiem do pokazania, nie błędem żądania. Różnice (`komponenty/roznice`) oznaczają dodanie i usunięcie
znakiem oraz tekstem dla czytnika, nie tylko kolorem. Nie ma jeszcze tworzenia, usuwania i zmiany nazwy plików z interfejsu (API tworzenia nowego pliku działa).
Komponenty: `zakladka-config`, `config-uruchomienia`, `config-alarmy`, `config-raport`, `config-wersje`, `config-miejsce`, `config-edycja`, `config-zmiany`,
`repozytorium-konfiguracji`, `konfiguracja-drzewo`, `konfiguracja-plik`, `konfiguracja-historia`, `konfiguracja-edycja`, `konfiguracja-wdrozenie`, `roznice`,
`rozwijany-blok`; logika bez DOM w `wspolne/{config-model,config-dane,config-akcje,elementy-config,konfiguracja-model,konfiguracja-dane,roznice-model}.js`.
Testy: `testy/test_modele_js.py` (modele w Node), `testy/test_dane_config.py` (dane z prawdziwego zaplecza na próbnych repozytoriach), scenariusze przeglądarkowe
`testy/test_danaco_config_przegladarka.py` i `testy/test_repozytorium_konfiguracji_przegladarka.py` (axe-core przy 1366 i 400 px).
