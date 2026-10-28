# konfiguracja-drzewo

## Cel
Drzewo plików repozytorium konfiguracji `/<serwer>/danaco-config`: rozwijane katalogi z liczbą plików, wyszukiwanie po fragmencie ścieżki, oznaczenie plików z niezatwierdzonymi zmianami i podświetlenie wybranego pliku.

## Kto korzysta
- Moduły importujące: `components/configuration-repository`.
- Publiczny interfejs (eksporty): `drzewoPlikow(serwer, wybrana, zmianyStanu)`.
- Dane: lista plików z `POST /api/konfiguracja/pliki` przez `common/configuration-data.js`; drzewo budowane w `common/configuration-model.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-drzewo-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-tree.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-tree.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
