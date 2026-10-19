# app/danaco_diagnostic/zbieracze

## Cel
Warstwa 3 programu: zbieracze stanu serwera. Każdy moduł czyta jedno źródło (`/proc`, `/sys`, systemd, gniazdo Dockera, broker maszyn, pliki,
agent kopii Veeam, apt, smartctl) i oddaje jedną sekcję stanu serwera; `SEKCJE` w `__init__.py` wylicza sekcje w kolejności zbierania,
a `stan.zbierz_serwer` iteruje tablicę przez `bezpiecznie()` (błąd jednego źródła to sekcja `niedostepne`, nie przerwana próbka) i składa
pola pochodne, alarmy i trend. Kształt wyniku pilnuje `testy/kontraktowe/kontrakt/stan-ksztalt.json`.

Zasady warstwy (P0 B.1, C.5): zbieracz importuje tylko warstwy 0–2 (`kontekst`, `ustawienia`, `dziennik`, `pliki`, moduły wspólne) i inne
zbieracze; nie importuje domen ani akcji (odwrócona zależność alarmy → akcja wyciszeń usunięta: akcje są w `domeny/alarmy/wyciszenia_akcje.py`,
a zadanie instalacji w `domeny/aktualizacje/zadanie.py`). Pamięć między próbkami tylko przez `Kontekst.pamiec(klucz, fabryka)`. W fali 1 moduły
importują pozostałe moduły z korzenia pakietu (aliasy tożsamościowe); przepisanie na nowe ścieżki robi W21 (fala 3).

## Kto korzysta
- `usluga/probka.py` (próbka co kilkanaście sekund: `stan.zbierz_serwer`) i `polecenia/stan.py` (podpolecenie pojedynczej próbki);
- pakiet `akcje/` (`odczyty.py`, `rejestr.py`, `wykonanie.py`: odczyty i nazwy akcji, np. `aktualizacje.odczytaj_historie`, `historia_alarmow.odczytaj`, `kopie`)
  i moduły akcji domen (`domeny/alarmy/wyciszenia_akcje.py` czyta model z `wyciszenia_alarmow`, `domeny/aktualizacje/` stan zadania i `KOMUNIKAT_ZAJETEGO_APT`);
- domeny `domeny/alarmy/`, `domeny/aktualizacje/` (model wyciszeń, pliki stanu zadania instalacji);
- testy: `testy/test_*.py` 17 zbieraczy (do fali 3 w `app/testy/`), `testy/kontraktowe/test_stan_ksztalt.py`, `testy/jednostkowe/zbieracze/`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | warstwa 3; `Sekcja`, `SEKCJE` (tablica sekcji stanu w kolejności zbierania), `z_kontekstu`, `POLA_ZASOBOW` | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `stan.py` | warstwa 3; złożenie stanu serwera (`zbierz_serwer`, `zbierz_sekcje`) i stanu zbiorczego `GET /api/stan` (`zbiorczy`) | administrator | tak |
| `trend.py` | warstwa 3; punkty trendu (procesor, pamięć, swap, obciążenie, PSI) co minutę, plik `trend.json` w katalogu stanu | administrator | tak |
| `zasoby.py` | warstwa 3; procesor, pamięć, swap, dyski, rozruch, jądro, system (dawne `system.py`) | administrator | tak |
| `procesy.py` | warstwa 3; tabela procesów z `/proc`, rozpoznanie sesji Claude (`czy_claude`), klasyfikacja, ocena zakończenia, migawki procesora | administrator | tak |
| `uslugi.py` | warstwa 3; usługi systemd (stan, ważność, pamięć, ponowne uruchomienia) | administrator | tak |
| `kontenery.py` | warstwa 3; kontenery Docker przez gniazdo uniksowe (`PolaczenieUnixowe`); bez gniazda sekcja z pustą listą i `uwaga` | administrator | tak |
| `maszyny.py` | warstwa 3; maszyny wirtualne stref (broker) | administrator | tak |
| `siec.py` | warstwa 3; interfejsy, WireGuard, osiągalność sąsiadów, odczyt monitoringu sieci | administrator | tak |
| `sesje.py` | warstwa 3; sesje Claude Code z procesów i katalogów sesji (`rekordy`, `rekord_procesu`, `ostatni_slad`, `czy_aktywna`) | administrator | tak |
| `kosz.py` | warstwa 3; rozmiar i wpisy kosza (pomiar w wątku), termin czyszczenia (`NAZWY_TIMERA_CZYSZCZENIA`, `termin_z_timera`) | administrator | tak |
| `kopie.py` | warstwa 3; kopie zapasowe z agenta Veeam (zadania, sesje, punkty) | administrator | tak |
| `zadania.py` | warstwa 3; zadania zaplanowane (jednostki `.timer`): harmonogram, przebiegi, zaległość | administrator | tak |
| `aktualizacje.py` | warstwa 3; poprawki apt z symulacji, restart, blokada apt, automatyczne aktualizacje, stan zadania instalacji, historia (`odczytaj_historie`), komunikat o zajętej blokadzie apt (`KOMUNIKAT_ZAJETEGO_APT`); API zadania instalacji jest w `domeny/aktualizacje/zadanie.py` | administrator | tak |
| `zdrowie_dyskow.py` | warstwa 3; macierze RAID z `/proc/mdstat` i dyski ze `smartctl` (brak programu ≠ błąd uruchomienia) | administrator | tak |
| `kontrole_zewnetrzne.py` | warstwa 3; wyniki monitorów aplikacji z plików | administrator | tak |
| `porzadek.py` | warstwa 3; powiązanie procesów z sesjami, grupy, bezczynność i pozostałości (migawki jako krotka) | administrator | tak |
| `alarmy.py` | warstwa 3; reguły alarmów ze stanu i progów, wyciszenia (odczyt), historia (zapis przebiegu) | administrator | tak |
| `historia_alarmow.py` | warstwa 3; plik historii minionych alarmów (`HistoriaAlarmow`, odczyt `alarmy-historia`) | administrator | tak |
| `wyciszenia_alarmow.py` | warstwa 3; model wyciszeń (`OstatnieAlarmy`, `aktywne`, `koniec_wyciszenia`), nazwy akcji (`WYCISZ`, `ZDEJMIJ`); akcje są w `domeny/alarmy/wyciszenia_akcje.py` | administrator | tak |

Pliki danych zapisywane przez zbieracze (w katalogach usługi, nie w repozytorium): `trend.json` (katalog stanu), `historia-alarmow.json` (katalog danych),
`aktualizacje-widziane.json` (katalog profilu właściciela); `aktualizacja.json` i `aktualizacja.log` zapisuje domena aktualizacji, zbieracz je czyta.

## Sprzątanie
Nic nie przyrasta w repozytorium. Pliki danych: `trend.json` i `historia-alarmow.json` są przycinane przy zapisie (ograniczona liczba punktów
i wpisów); `aktualizacje-widziane.json` traci wpisy zainstalowanych poprawek. Aliasy tożsamościowe w korzeniu pakietu
(`danaco_diagnostic/<nazwa>.py`) usuwa W21 w fali 3.
