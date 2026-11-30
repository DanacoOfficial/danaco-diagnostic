<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Schemat drzewa konfiguracji Code CLI (markdown)

Stan: 11.10.2026, po etapie A2 workflow. Dokument spełnia polecenie właściciela o schemacie graficznym w markdown (drzewo konfiguracji i etapów). Aktualizowany przy każdej zmianie struktury.
Oznaczenia: `[dawny]` = układ zastąpiony, zostaje do fazy 4 (usunięcie tylko po zgodzie właściciela na dokładną listę); `[nowy]` = układ docelowy.

## 1. Repozytorium `danaco-config` (na każdym serwerze: `/<serwer>/danaco-config`)

```
danaco-config/
├─ danaco-code-cli-config/
│   ├─ danaco-<projekt>-config/<miejsce>/     [nowy] jedna konfiguracja modelu = jeden katalog
│   │     projekty: wlasciciel (5 miejsc), diagnostic, e-kancelaria (4), lex, lex-pl, lynx, nexus (3), pilot (4), console
│   │     w każdym miejscu: profile.json  zmienne.json  ustawienia.json  flagi.json  narzedzia.json
│   │                       hooki.json  skille.json  instrukcja.json  [polityka.json]  [agenci/]  roznice-ze-startem.md
│   ├─ kontrola-kont/<serwer>.json            [nowy] kontrola kont modeli (nie jest konfiguracją modelu)
│   ├─ szablony/<szablon>/                    [nowy] wartości startowe dla nowego miejsca z panelu
│   ├─ opcje/code-cli.json                    [nowy] katalog zmiennych i opcji (+ opcje/silnik.json = zapas, do usunięcia)
│   ├─ code-cli/                              skrypt danaco-code-cli, składanie, nakładka, walidator-ustawien/, testy
│   ├─ managed/<serwer>/                      polityka zarządzana serwera (wdrażana do /etc/claude-code)
│   ├─ konta/  skills/  agents/  commands/  templates/  sources/  docs/  deploy/  tests/
│   ├─ profile/  przydzialy/                  [dawny]
│   └─ danaco-<projekt>/<miejsce>/            [dawny] profile.json + tresc/
├─ danaco-system-prompt-config/
│   ├─ <projekt>/<miejsce>/instrukcja.md      treść instrukcji miejsca
│   └─ wspolne/                               bloki współdzielone (zasady serwera, podstawa sesji właściciela)
├─ danaco-mcp-config/                         serwer MCP programów (docelowa nazwa: danaco-mcp-programs-config)
└─ danaco-server-config/                      hooki (m.in. zgoda_uprawnien.py, zmiana_katalogu.py), guardy, systemd, AppArmor, wdrożenie,
                                              wykazy README, okno-c/ (zmiany przygotowane do okna restartów, do kosza po oknie)
```

## 2. Miejsce — z czego powstaje działająca konfiguracja

```
danaco-<projekt>-config/<miejsce>/
        profile.json ──────────┐  tożsamość, model, wysiłek, limity, terytorium, izolacja, konta modelu
        zmienne.json ──────────┤  zmienne środowiska Code CLI
        ustawienia.json ───────┤  klucze ustawień (plik --settings)
        flagi.json ────────────┼─► danaco-code-cli zloz ─► /<serwer>/danaco-services/code-cli/profiles/<projekt>/<miejsce>/
        narzedzia.json ────────┤        (walidator + próba system/init;          polecenie.json  ustawienia.json  mcp.json
        hooki.json ────────────┤         przy niezgodności powrót                  instrukcja.txt  wtyczka/  przydzial.json
        skille.json ───────────┤         do poprzedniej wersji)                    odcisk.json
        instrukcja.json ───────┤◄── danaco-system-prompt-config/<projekt>/<miejsce>/instrukcja.md + wspolne/
        polityka.json ─────────┘
```

## 3. Przepływ: zapis z panelu i start sesji

```
Panel Danaco Diagnostic → zakładka Danaco Config
   │  zapis (kontrola przed zapisem, historia, cofnięcie)
   ▼
danaco-config (repozytorium na serwerze; ten sam stan na obu serwerach)
   │  danaco-code-cli zloz <projekt/miejsce>
   ▼
/<serwer>/danaco-services/code-cli/profiles/<projekt>/<miejsce>/polecenie.json (+ pozostałe pliki wyniku)
   │
   ├─ sesja właściciela (aplikacja, terminal) ─► nakładka claude-nakladka ─┐
   └─ usługa aplikacji ─► nakładka usług claude-z-miejsca (zmienna DANACO_PROFILE_SERVICE; po przełączeniu w oknie zamknięcia, dziś żadna usługa) ─┤
                                                                          ▼
                                    /<serwer>/danaco-services/code-cli/wersje/<wersja>/claude (binarka Code CLI, bez zmian)
```

## 4. Etapy workflow (audyt, naprawa, zakończenie)

```
A1 AUDYT (tylko odczyt)  ─► raporty W1…W7, plan naprawczy
A2 REALIZACJA            ─► własność plików: W1 dane i katalog · W2 infrastruktura · W3 i W4 panel · W5 kod i guardy · W6 aplikacje · W7 dokumentacja
B1 WERYFIKACJA           ─► jedyny weryfikator (Opus 5-5): wykonanie wobec planu i rejestru decyzji
B2 DEBUGOWANIE           ─► wyłącznie czytanie i poprawianie, bez testów
C  ZAMKNIĘCIE            ─► jeden przebieg testów przed commitem · jeden commit · wydanie · raport końcowy
```
