<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# kopie

## Cel
Obszar „Kopie”: stan kopii zapasowych, starsze sesje i dziennik sesji kopii.

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `common/areas-registry.js`.
- Widok (`backups-view.js`) jest w pakiecie na żądanie „obszary” i stoi na blokach `data-table` (sesje kopii), `filter-list`, `detail-panel` (dziennik sesji) i `resource-state`; bez połączenia z usługą zostaje lista punktów kopii z zapisanego stanu.
- Publiczny interfejs (eksporty): `ocenaObszaruKopie`, `odczytyNaZadanieDostepne` (alias wspólnego `serviceConnected`; zostaje dla `updates/updates-view.js`, do zamiany przy przebudowie widoku Aktualizacje), `stronaOdczytu`, `pobierzStroneOdczytu`, `trescKopie`.
- Punkty styku: klasy z przedrostkiem `kopie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `backups.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `backups.js` | moduł ES komponentu: ocena kafla, odczyty stronicowane i ładowanie widoku (program główny) | administrator | tak |
| `backups-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
