# app/danaco_diagnostic/domeny/konfiguracja_code_cli/hooki

## Cel
Podpakiet domeny Danaco Config (warstwa 4) dla hooków Code CLI: edytor reguł hooków (`danaco-server-config/hooks/work-mode/hook-rules.json`) —
odczyt, sprawdzenie schematem i przez program reguł, podgląd różnic i ryzyka, próby na zdarzeniu i na zapisach rozmów z 24 h, stan wykonania,
wyłącznik awaryjny i wznowienie reguły; adapter do programu reguł `hook_rules.py` z `danaco-config` (panel nie powtarza logiki oceny) oraz
przegląd zainstalowanych hooków i ich wywołań z ostatnich 24 godzin.

## Kto korzysta
`config_usluga.py` (W07: `read_hooks`, `validate`, `trial`, `trial_24h`, `trial_24h_result`, `scope`, `journal`, `notifications`, `statystyki`,
`zainstalowane`), `config_akcje.py` (W07: `commit_requires_password`, `proposal_requires_password`, `RODZAJ`, `IDENTYFIKATOR`), `config_zasoby.py`
(W07: `build_hooks`), `akcje_zarzadzania.py` (W04: `config_hooks_akcje.AKCJE`), `odczyty_zarzadzania.py` (W04: `statystyki`). Do fali 3 także przez
aliasy w korzeniu pakietu (`danaco_diagnostic/config_hooks.py`, `config_hooks_akcje.py`, `hook_engine.py`, `config_hooki_zainstalowane.py`) i blok
aliasów nazw angielskich na końcu `reguly.py`. Testy używają atrapy `testy/pomoce/atrapa_regul.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring podpakietu, `KODY_BLEDOW` (kody odmów hooków → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `reguly.py` | edytor reguł: schemat (z `danaco-config` albo plik startowy), sprawdzenia panelu, cele nieblokowalne, ocena zmiany (`ocen`, `sprawdz`, `zbuduj_zmiane`), odczyt karty (`wczytaj_hooki`), stan wykonania, dziennik i powiadomienia, próby (`proba`, `proba_24h`, `wynik_proby_24h`), wyłącznik awaryjny (warstwa 4) | administrator | tak |
| `akcje.py` | akcje `rules-kill-switch` i `rule-resume`: cel, okno skutków, zapis stanu wykonania (warstwa 4) | administrator | tak |
| `adapter.py` | `AdapterRegul` (protokół) i `AdapterRegulCli`: wywołania CLI `hook_rules.py` (`validate`, `trial`, `replay` w osobnej jednostce z limitem pamięci), pliki prób 24 h, sprzątanie (warstwa 4) | administrator | tak |
| `zainstalowane.py` | hooki zarejestrowane w ustawieniach zarządzanych według serwera i miejsca, nazwy programów hooków w obu pisowniach, statystyki wywołań z 24 h (warstwa 4) | administrator | tak |

## Sprzątanie
Stan wykonania reguł leży poza repozytorium w `/<serwer>/danaco-cache/system/hook-rules/` (`counters.json`, `auto-disabled.json`, `kill-switch.json`,
`journal-<konto>.jsonl`, `notifications.jsonl`) i piszą go program reguł oraz hooki; panel zapisuje tylko `kill-switch.json` i czyści wpisy
w `auto-disabled.json`. Pliki prób 24 h adaptera (wejścia i wyniki w jego katalogu prób, tryb 0700) usuwa `sprzatnij_proby(k, u)` dla plików starszych
niż doba — woła ją wątek `sprzatanie-prob` usługi (`usluga/__init__.py`, `usluga/kompozycja.py`) raz na godzinę (`PRZERWA_SPRZATANIA_S`).
