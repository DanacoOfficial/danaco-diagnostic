# narzedzia

## Cel
Narzędzia pracy nad repozytorium (nieinstalowane na serwerach, nieużywane przez program): przenoszenie modułów Pythona do
podpakietów z aliasem zgodności, analiza grafu importów na potrzeby testów architektury i raportów migracji, generator strony
z manifestu interfejsu, ekstraktor kontraktu tras API oraz narzędzia dokumentacji (podział README, tabele z plików kontraktu).

## Kto korzysta
Wykonawcy pakietów naprawy i migracji (fale 1–3 planu `docs/audyt-2026-10-18/P1-plan-naprawczy.md`); uruchamiane z korzenia
repozytorium systemowym `/usr/bin/python3`, bez zależności spoza biblioteki standardowej.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przenies_modul.py` | `git mv` modułu do podpakietu, alias zgodności w dawnej ścieżce, przepisanie importów względnych przeniesionego modułu | administrator | tak |
| `architektura/` | graf importów pakietu: fan-in, fan-out, cykle (opis w `architektura/README.md`) | administrator | tak |
| `dokumentacja/` | podział dawnego `README.md` korzenia na dokumenty tematyczne i kontrola, że nie zgubił treści (`podziel_readme.py`); opis i mapa nagłówków: `dokumentacja/README.md` | administrator | tak |
| `interfejs/` | narzędzia interfejsu: wpisy `app/szablon/index.html` z `manifest.json` (`generuj_index.py`, `--sprawdz`), zmiana nazwy komponentu (`przenies_komponent.py`), części zmienne README komponentów i zamrożone importy interfejsu (`readme_komponentow.py`); opis: `interfejs/README.md` | administrator | tak |
| `kontrakt/` | odczyt kontraktu zewnętrznego API z kodu i porównanie z plikami `app/testy/kontraktowe/kontrakt/*.json`: tablica tras z rejestru `http/rejestr_tras` (`trasy_api.py`, `--zapisz`, `--sprawdz`); opis pól kontraktu: `kontrakt/README.md` | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; narzędzia nie tworzą plików poza zmianami w drzewie repozytorium, które pokazuje `git status`.
