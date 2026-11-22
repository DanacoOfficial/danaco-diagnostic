<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Faza 4 — zweryfikowana lista do usunięcia (rozpoznanie 11.10, tylko odczyt)

„oba” = ten sam stan w klonach `/danaco-server/danaco-config` i `/danaco-nexus/danaco-config`. Ścieżki względne = `danaco-code-cli-config/…`.

| serwer | pozycja | istnieje | kto korzysta (blokery) | git | usunięcie | gotowe |
|---|---|---|---|---|---|---|
| oba | 1.1 `danaco-console/` | tak | B1, B2; B3: `programy-konsoli.json` żywy w 3 drop-inach `danaco-console{,-studio,-podglad}.service.d/programy-mcp.conf:5`, brak odpowiednika w nowym układzie | śledzone | `git rm -r` po commicie nowego układu | nie |
| oba | 1.2 `danaco-diagnostic/` | tak | B1, B2; odpowiednik `danaco-diagnostic-config/asystent/` | śledzone | `git rm -r` | nie |
| oba | 1.3 `danaco-e-kancelaria/` | tak | B1, B2; odpowiedniki analiza, czat, wyszukiwanie, lexarena (zamiast 3× lexarena-*; czas rundy 50→54 s); kontrola-kont → `kontrola-kont/danaco-server.json`; `danaco-e-kancelaria-config/` bez README | śledzone | `git rm -r` | nie |
| oba | 1.4 `danaco-lynx/` | tak | B1, B2; odpowiednik `danaco-lynx-config/ai/` | śledzone | `git rm -r` | nie |
| oba | 1.5 `danaco-nexus/` | tak | B1, B2; odpowiedniki szybkie-pytanie, tlumacz; kontrola-kont → `kontrola-kont/danaco-nexus.json`; nowe `agent` bez starego odpowiednika | śledzone | `git rm -r` | nie |
| oba | 1.6 `danaco-pilot/` | tak | B1, B2; 4 odpowiedniki | śledzone | `git rm -r` | nie |
| oba | 1.7 `danaco-wlasciciel/` | tak | B1, B2; 5 miejsc w `-config` | śledzone | `git rm -r` | nie |
| oba | 1.8 `profile/` | tak | tylko stary układ (`code-cli/miejsca.py:237-249,446,931`); `profile/sesja-wlasciciela-prosta/profil.json` zmieniony lokalnie i różny między klonami | śledzone | `git rm -r` | nie |
| server | 2.1 `miejsca/e-kancelaria/kontrola-kont` | tak | alarm `ekancelaria-alarm.py:44,265` woła je; `danaco-code-cli:1013-1036` ma zastępstwo z `kontrola-kont/danaco-server.json` | poza gitem | `sudo rm -r` | tak, po W2 |
| server | 2.2–2.4 `miejsca/e-kancelaria/lexarena-{runda,skrypt,ocena}` | tak | brak odbiorców | poza gitem | `sudo rm -r` | tak |
| nexus | 2.5 `miejsca/nexus/kontrola-kont` | tak | produkcja Nexusa nie czyta; korekta A2 (A-W6-27): w `HEAD` backendu nie ma odwołań do ciągu `kontrola-kont` (`git grep` pusty), `doctor.py` używa tylko `settings.claude_bin` — bloker po stronie kodu Nexusa nie istnieje; zastępstwo `danaco-nexus.json` nie ma konsumenta | poza gitem | `sudo rm -r` | tak, po W2 |
| server | 3.1 `/usr/local/sbin/danaco-uruchamiacz-aplikacji` | tak (dowiązanie) | nic; wzmianki AppArmor (B4), `danaco-claude-code-pilnuj:48` | poza gitem | `sudo rm` | tak |
| nexus | 3.2 to samo | tak | jak 3.1 | poza gitem | `sudo rm` | tak |
| oba | 3.3 `code-cli/uruchamiacz-aplikacji` | tak | jedyny kod z zapasem `claude-code` (`:486`); B4; stała `danaco-code-cli:139` zostaje | śledzone | `git rm` | tak, z W3 |
| oba | 3.4 `code-cli/tests/test_uruchamiacz.py` | tak | testuje tylko 3.3 | śledzone | `git rm` | tak, z 3.3 |
| server | 4.1 `/danaco-server/danaco-services/claude-code` (963 MiB) | tak | B6, B7, zapas 3.3, jednostka 5.1, wpis 7.1; usługi przepięte na magazyn: lex-silnik, lex-asystent, e-kancelaria, hub, lynx-ai, eadmin-core | poza gitem | `sudo rm -r` (bez kosza) | nie |
| nexus | 4.2 `/danaco-nexus/danaco-services/claude-code` (246 MiB) | tak | brak odbiorców; zapas 3.3; `/etc/danaco/przeprowadzka-montowania.tsv:3-7`; README: „nie usuwa się; tylko na polecenie właściciela” | poza gitem | `sudo rm -r` | tak, po 3.3, 5.2 i poleceniu właściciela |
| server | 4.3 `/usr/local/bin/claude` → `claude-uslugi` 2.1.284 | tak | B6 | poza gitem | `sudo rm` | nie |
| oba | 4.4 `danaco-serwer-config/claude-code/` | tak | cele dowiązań `aktualizuj.sh`, `danaco-claude-code-pilnuj`; B5 | śledzone | `git rm -r` na końcu | nie (kolejność) |
| server | 5.1 `danaco-claude-aktualizacja.{service,timer}` | tak (disabled/static, inactive) | nic | kopie w `serwer-config/claude-code/systemd/server/` | `sudo rm` + `daemon-reload` | tak |
| nexus | 5.2 `danaco-claude-code-{pilnuj.path,pilnuj.service,pilnuj.timer,najnowsza.service,najnowsza.timer}` | tak (disabled/static, inactive) | nic | kopie w `serwer-config/claude-code/systemd/` | `sudo rm` + `daemon-reload` | tak |
| nexus | 5.3 `/usr/local/sbin/danaco-claude-code-pilnuj` | tak | tylko 5.2 | cel śledzony | `sudo rm` | tak, po 5.2 |
| server | 6.1 `wersje/2.1.296/claude.przed-lata-tozsamosci` (257 MB) | tak | identyczny z `claude`; brak odwołań | poza gitem | `sudo rm` | tak |
| server | 6.2 `code-cli/bin/__pycache__/` | tak | nic; może wracać (B8) | poza gitem | `sudo rm -r` | tak |
| server | 6.3 `…/accounts/admin/tmp/code-cli-test-*` (818 katalogów, ~520 MB) | tak | brak; wyciek z `test_danaco_code_cli.py:43` mimo tearDown (B8) | poza gitem | `rm -r` bez sudo | tak |
| oba | 6.4 `danaco-system-prompt-config/pilot/hub-czat/instrukcja.md` | tak | brak; treść jest w `instrukcja.json` `dopisek_wlasciciela` | nieśledzone | `sudo rm` | tak |
| oba | 6.5 `opcje/silnik.json` | tak | identyczny z `code-cli.json`; zapas w walidatorze `konfiguracja_miejsca.py:39,245` i panelu `config_katalog.py:186,245` | nieśledzone | `sudo rm` (po usunięciu zapasu z kodu) | tak |
| server | 7.1 `/etc/gitconfig:2` `safe.directory …/claude-code/danaco-plugin` | tak | katalog nie istnieje | bez źródła | `sudo git config --system --unset safe.directory '<ścieżka>'` | tak |
| nexus | 7.2 `/etc/gitconfig:3` (to samo) | tak | jak 7.1 | bez źródła | jak 7.1 | tak |

## Blokery
- **B1 git**: na obu klonach nieśledzone `danaco-*-config/`, `kontrola-kont/`, `opcje/`, `szablony/`, `danaco-system-prompt-config/`, moduły `code-cli/{konfiguracja_miejsca,skladanie_miejsca,porownanie_miejsc,kontrola_kont}.py`, `claude-nakladka`; `/usr/local/sbin/danaco-code-cli` wskazuje niezacommitowany kod; 526 niezacommitowanych usunięć (`skills/`, `tests/`), ~70 zmian; klony: server behind 2, nexus ahead 2 / behind 1; różne 3 pliki (`danaco-lex-pl-config/silnik/{miejsce.json,roznice-ze-startem.md}`, `profile/sesja-wlasciciela-prosta/profil.json`).
- **B2 panel produkcji** (366f9bf) zna tylko stary układ — usunięcie przed wydaniem gałęzi `funkcja-silnik-panel` opróżni panel.
- **B3 `programy-konsoli.json`**: żywy w 3 jednostkach Console; sprzeczne README (`danaco-console-config` vs `przydzialy/`) — przeniesienie bez zmiany treści przydziału.
- **B4 AppArmor**: `danaco-agent-sesja:48-49` reguła `ix` na uruchamiacz — usunąć w repo razem z 3.3.
- **B5**: `serwer-config/claude-code/systemd/server/danaco-haslo-wyslij.*` duplikaty kopii z `systemd/server/` (te w manifeście, nieśledzone) — najpierw `git add` właściwych.
- **B6 `/usr/local/bin/claude`**: możliwy konsument z PATH — Console studio/podglad; wymaga ustawienia PATH Console na `code-cli/bin` albo próby.
- **B7**: `danaco-pilot/.../mcp-eadmin.json:18` martwe odwołanie do wtyczki w `claude-code`.
- **B8**: wyciek `code-cli-test-*` i `__pycache__` — przyczyna nieustalona.
- **B9**: martwe stałe/opisy: `serwer.py:971` (e-kancelaria), `guards/straz_konfiguracji.py:35-37`, README `/usr/local/bin`, `/usr/local/sbin`, `/etc/systemd/system`, `code-cli-config/README.md`, `roznice-ze-startem.md`, `/etc/danaco/przeprowadzka-montowania.tsv:3-7`.
- **B10**: `sudo rm` kasuje bez kosza — wymaga wyraźnego polecenia właściciela.
- **W2**: po 2.1/2.5 — `danaco-code-cli polecenie <projekt>/kontrola-kont` i przebieg alarmu e-kancelarii. **W3**: AppArmor w tym samym commicie co 3.3/3.4.

## Aktualizacja A2 (W2, 11.10.2026 ok. 17:30 UTC) — faza 4 nadal WSTRZYMANA (D-120), lista nie jest wykonywana

Stan potwierdzony odczytem: wszystkie pozycje 1.1–7.2 nadal istnieją; żaden proces nie używa `claude-code` (ps na obu serwerach). Sekcje poniżej uzupełniają tabelę, nie zastępują jej.

### Kolejność wykonania (po zgodzie na dokładną listę, po commicie etapu C i po wydaniu panelu)
| Krok | Pozycje | Warunek |
|---|---|---|
| K0 | commit etapu C na obu klonach, panel `funkcja-silnik-panel` wydany (B1, B2), okno C wykonane (zmiana nazwy MCP, przydział Console, drop-iny usług) | brak zgody = stop |
| K1 | 2.1 i 2.5 (`kontrola-kont`), potem 2.2–2.4 | przed 2.1: `danaco-code-cli polecenie e-kancelaria/kontrola-kont` ma zwrócić wiersz z `kontrola-kont/danaco-server.json`; po 2.1 jedno wymuszone uruchomienie alarmu e-kancelarii |
| K2 | 3.1–3.4 uruchamiacz + reguła AppArmor `danaco-agent-sesja:48-49` (w tym samym commicie co 3.3) | po W5; stała `NAZWY_DAWNEGO_URUCHAMIACZA` w `danaco-code-cli:139` zostaje |
| K3 | 5.1–5.3 jednostki i skrypt starej instalacji | nie ma ich w `deploy/manifest.tsv` (wdrożone poza repozytorium): `sudo rm` + `daemon-reload`; kopie w `claude-code/systemd/` do `git rm` w K6 |
| K4 | 6.1–6.5 porządki | 6.5 po odcięciu kodu od zapasu (K-11, W5/W3); 6.3 `rm` bez sudo |
| K5 | 1.1–1.8 stary układ, `profile/`, `przydzialy/` | 1.1 dopiero po oknie C (przydział Console z `console/kanal-glowny`); `templates/` NIE wchodzi: `czat.json` i `kod.json` są dowiązane z repozytorium Nexusa 1.0 (`danaco-code-cli-config/deploy/manifest.tsv`) |
| K6 | 4.1–4.4, 7.1–7.2, wpisy `przeprowadzka-montowania.tsv:3-7` (nexus) | na końcu; 4.1 po poprawce `ODCZYT_W_PIASKOWNICY` (`serwer.py:971`) i `mcp-eadmin.json:18` (W6) |

### Nowe pozycje do zatwierdzenia przez właściciela (propozycja W2)
| Poz. | Serwer | Co | Powód | Usunięcie |
|---|---|---|---|---|
| 8.1 | oba | `danaco-code-cli-config/deploy/generator-nexusa/` (dowiązania do skasowanych `skills/scripts`, `skills`) | martwe po commicie I-17 (A-W2-03) | `git rm -r` |
| 8.2 | oba | `danaco-code-cli-config/commands/audyt-konfiguracji.md`, `agents/audytor-konfiguracji.md` | wskazują skasowane `skills/scripts/*` | `git rm` |
| 8.3 | oba | `opcje/silnik.json` pozostaje jak w 6.5; `diagnostic-config/code-cli-config-variables.json`, `zrodla/__pycache__` (repozytorium danaco-diagnostic) | A-W1-32, 37, 41, 42 | `rm` kosza |
| 8.4 | nexus | `/usr/local/sbin/danaco-straz-pakietow-claude` (plik poza repozytorium i manifestem, niepodpięty w polityce) | A-W2-19; do decyzji właściciela | `sudo rm` |
| 8.5 | nexus | referencje `refs/scalenie/{etap-10,etap-11,nazwa,porzadek,ps}` w klonie | pozostałość po scalaniu 10.10; dopiero po commicie etapu C | `git update-ref -d` |
| 8.6 | oba | `__pycache__` w `/usr/local/sbin` (A-W7-18) | ślad uruchamiania skryptów | `rm -r` kosza |

### Korekty opisów blokerów
- B1: prawdziwy `origin/main` = `a2b2379`; danaco-server za nim o 4 commity; procedura uzgodnienia klonów bez utraty `87b2ff5` — `W2-A2.md`, sekcja „Procedura uzgodnienia klonów”.
- B3: konkretna droga — W1 wpisuje 30 programów do `danaco-console-config/kanal-glowny/narzedzia.json` (`programy`), po złożeniu miejsca drop-iny Console wskazują `…/miejsca/console/kanal-glowny/przydzial.json` (łatka `okno-c/k14-przydzial-console.patch`, okno C).
- B6: dziś żaden proces nie woła `claude` po nazwie; `/usr/local/bin/claude` wygrywa tylko w `sudo` (`secure_path`).
- B7: potwierdzone — ścieżka z `mcp-eadmin.json:18` nie istnieje.
- `danaco-nexus-kontrola.service` (opis `nexus-cli.sh:87`): właściwe miejsce domyślnej ścieżki sekretów to `deploy/uklad.sh:11`; jednostka ma już `NEXUS_SEKRETY_DIR`, repozytorium `danaco-serwer-config` doprowadzone do stanu żywego (K-08).

## Poza listą
- nexus `code-cli/wersje/2.1.289` (nieprzypięta) — `danaco-code-cli sprzataj`.
- `code-cli-config/przydzialy/` po B3.
- Dowiązania kont: bez odstępstw (wszystkie → `claude-nakladka`).
