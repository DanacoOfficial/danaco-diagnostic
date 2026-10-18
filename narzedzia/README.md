# narzedzia

## Cel
Narzędzia pracy nad repozytorium (nieinstalowane na serwerach, nieużywane przez program): przenoszenie modułów Pythona do
podpakietów z aliasem zgodności oraz analiza grafu importów na potrzeby testów architektury i raportów migracji.

## Kto korzysta
Wykonawcy pakietów naprawy i migracji (fale 1–3 planu `docs/audyt-2026-10-18/P1-plan-naprawczy.md`); uruchamiane z korzenia
repozytorium systemowym `/usr/bin/python3`, bez zależności spoza biblioteki standardowej.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przenies_modul.py` | `git mv` modułu do podpakietu, alias zgodności w dawnej ścieżce, przepisanie importów względnych przeniesionego modułu | administrator | tak |
| `architektura/` | graf importów pakietu: fan-in, fan-out, cykle (opis w `architektura/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; narzędzia nie tworzą plików poza zmianami w drzewie repozytorium, które pokazuje `git status`.
