<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# konfiguracja-drzewo

## Cel
Drzewo plików repozytorium konfiguracji `/<serwer>/danaco-config` w sekcji (`section`, zwijana; na telefonie z otwartym plikiem domyślnie zwinięta): rozwijane katalogi z liczbą plików, wyszukiwanie po fragmencie ścieżki, przełącznik „Tylko zmienione”, oznaczenie plików z niezatwierdzonymi zmianami i podświetlenie wybranego pliku. Lista plików ma stany `Resource`.

## Kto korzysta
- Moduły importujące: `components/configuration-repository`.
- Publiczny interfejs (eksporty): `drzewoPlikow(serwer, wybrana, zmianyStanu, opcje)`.
- Dane: lista plików z `POST /api/konfiguracja/pliki` przez `common/configuration-data.js`; drzewo budowane w `common/configuration-model.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-drzewo-` należą wyłącznie do tego komponentu. Stan rozwinięcia i szukania jest w module, nie w adresie (adres ma filtry list).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-tree.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-tree.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
