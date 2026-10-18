# Bazowy przebieg testów jednostkowych — 18.10.2026, commit 240fe30, przed zmianami

Środowisko: kontener Linux, Python 3.13.16, Node 22.22.0, ruff 0.16.8, konto `root` (UID 0), **brak konta `admin`**, brak `rsync`,
brak systemd, brak serwerów Danaco, `/tmp` na innym systemie plików niż repozytorium. Polecenie:
`cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe --procesy 3` (pełny dziennik w scratchpadzie orkiestratora).

## Wynik
| Pole | Wartość |
|---|---|
| Testów | 4 235 w 680 grupach |
| Czas | 135 s (3 procesy) |
| Pominięte | 27 |
| Nieudane grupy | 28 |
| `ruff check app` | 12 błędów (E741 ×2, F401 ×3, RUF100 ×4, E402, B017 ×2) |

## Klasyfikacja nieudanych grup
| Grupa | Przyczyna | Rodzaj |
|---|---|---|
| `test_asystent.*` (4), `test_asystent_api.*` (3), `test_asystent_ustawienia.*` (4), `test_asystent_ustawienia_api.*` (2), `test_dostepy.TestKluczy`, `test_danaco_code_cli_sessions.TestZbieraniaSesji` | `KeyError: getpwnam(): name not found: 'admin'` (46 wystąpień) — testy zakładają istnienie konta `admin` na maszynie | **środowisko**; zadłużenie testów: twarda zależność od konta systemowego (A10) |
| `test_instalator_serwer_akcji.TestOpcjiSerwerAkcjiInstalatora` (4 testy) | `rsync: command not found` | środowisko |
| `test_serwer.TestCaddyPrzezGniazdo.test_bez_roota_zmienia_tylko_grupe_i_daje_0660` | test działa jako root, oczekuje konta bez roota | środowisko |
| `test_kopiowanie.TestMiejscaKataloguRoboczego` (2), `test_wyscigi_dowiazan.*` (5 grup), `test_akcje.TestProcesow.test_zombie…`, `test_usuniecie_katalogu.TestUsunieciaKataloguZPomiaru` | kosz i katalog roboczy na innym systemie plików / montowania w kontenerze, zombie w kontenerze | środowisko (do potwierdzenia na serwerze testów danaco-nexus) |
| `test_pamiec_procesu.TestPamieciProcesu.test_prawdziwa_glibc…` | `14028 not less than or equal to 14020` — pomiar pamięci po `malloc_trim` zależny od środowiska | kruchy test (próg) |
| `test_modele_js.TestModeliJs.test_modele_widokow_w_node` | `node --test <katalog>` — Node 22 nie przyjmuje katalogu jako wejścia (`Cannot find module …/testy/modele_js`) | **błąd testu** (zależność od wersji Node) |
| `test_pakiety_na_zadanie.PakietyNaZadanie.test_kazda_funkcja_najwyzszego_poziomu_ma_jedna_kopie…` | funkcje `kluczSzkicu`, `zapiszSzkic` zdefiniowane dwukrotnie: w programie głównym i w pakiecie na żądanie | **błąd programu** (duplikat kodu w interfejsie) |

Wniosek dla planisty i wykonawców: za „zielone” w tym środowisku uznajemy stan, w którym nieudane pozostają wyłącznie grupy
z przyczyną „środowisko” z tabeli wyżej; pozostałe (Node 22, duplikat `kluczSzkicu`/`zapiszSzkic`, próg pamięci) mają zostać naprawione.
Każdy wykonawca uruchamia testy swoich modułów przed commitem; pełny przebieg równoległy robi orkiestrator po scaleniu.
