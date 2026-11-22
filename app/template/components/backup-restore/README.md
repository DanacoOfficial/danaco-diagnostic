<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# backup-restore

## Cel
Strona „Przywracanie” (`#/przywracanie`, temat Utrzymanie) i bloki obszaru „Kopie zapasowe” (`#/serwer/<serwer>/kopie`): oś czasu kopii obu serwerów (obraz maszyny Veeam i kopie plikowe zadań systemd), filtry, przeglądanie zawartości kopii, podgląd i porównanie pliku z obecnym, szukanie pliku we wszystkich kopiach, przywracanie wielu wpisów jednym oknem potwierdzenia, uruchomienie zadania kopii od razu i historia przywróceń. Dane pochodzą z API `/api/backup-restore/*` (`danaco_diagnostic/backup_restore.py`), a przywracanie idzie akcją `przywroc-z-kopii` (`backup_restore_actions.py`).

## Kto korzysta
- Pakiet na żądanie `backup-restore` (`PAKIETY_NA_ZADANIE` w `interface_assembly.py`); widok `widokPrzywracania` wskazuje trasa `backup-restore` w `common/route-registry.js`.
- Obszar „Kopie zapasowe” (`components/backups/backups.js`) dokłada bloki `blokiKopii`, gdy pakiet jest załadowany.
- Publiczny interfejs (eksporty): `widokPrzywracania`, `blokiKopii`; model bez DOM: `backup-restore-model.js` (testy `tests/js_models/backup-restore-model.test.mjs`).
- Klocki: tabele to `data-table` (zadania, źródła, punkty kopii, wpisy kopii i wyniki szukania z zaznaczaniem oraz działaniami zbiorczymi w pasku tabeli, historia), sekcje to `section`, lista wpisów katalogu ma `filter-list`, wczytywanie i błąd to `Resource` (przez `alerts/area-entry.js`). Filtry osi czasu są własnym paskiem (`?q`, `?zrodlo`, `?okres`, `?stan`), bo strona obszaru Kopie ma też własny `filter-list` z `?q` (zgłoszenie: wiele list na jednej stronie). Po przywróceniu zaznaczenie znika przez zmianę klucza tabel (`epoch`; zgłoszenie zaznaczenia w tabelach po odświeżeniu).
- Punkty styku: klasy z przedrostkiem `backup-restore-` należą wyłącznie do tego komponentu; nazwy najwyższego poziomu w modułach mają przedrostek `br` (pakiet jest sklejany w jeden skrypt).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `backup-restore.js` | widok strony, bloki obszaru, komunikacja z API i okno przywracania | danaco-official | tak |
| `backup-restore-model.js` | filtry, oś czasu, macierz dni, ścieżki do przywrócenia, cel akcji (czysta logika) | danaco-official | tak |
| `backup-restore.css` | arkusz stylów komponentu | danaco-official | tak |

## Sprzątanie
Nic nie przyrasta po stronie przeglądarki; stan widoku jest w pamięci strony i w adresie (`?serwer=`, `?karta=`, `?panel=`, `?katalog=`, `?q=`, `?zrodlo=`, `?okres=`, `?stan=`).
