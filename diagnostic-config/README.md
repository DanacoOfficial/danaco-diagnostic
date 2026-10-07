# diagnostic-config

## Cel
Konfiguracja programu diagnostycznego serwera: żywe ustawienia tego serwera (`ustawienia.json`) oraz wartości
startowe serwerów (danaco-nexus, danaco-server, wyłączone VPS i nowy serwer), z których instalator tworzy żywy plik przy pierwszej instalacji.

## Kto korzysta
- Usługa `danaco-diagnostic.service` — czyta `ustawienia.json` przy starcie (dowiązanie
  `/etc/danaco/danaco-diagnostic/ustawienia.json` wskazuje ten plik).
- Instalator `app/danaco-diagnostic-zainstaluj` — tworzy `ustawienia.json` z wartości startowych i ustawia w nim
  pola `wyjscie` i `serwer`.
- Właściciel — edytuje `ustawienia.json` (progi alarmów, listy usług, adresy); zmiana działa po restarcie usługi
  (`systemctl restart danaco-diagnostic`). Błąd w pliku wyłącza start usługi, a powód trafia do dziennika
  (`journalctl -t danaco-diagnostic`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `ustawienia.json` | żywe ustawienia tego serwera; ścieżka wyjścia programu jest tylko w polu `wyjscie` | instalator (z pliku startowego), właściciel (edycja) | tak (tylko w katalogu wyjścia, nie w repozytorium) |
| `ustawienia-danaco-nexus.json` | wartości startowe danaco-nexus (serwer naprawczy: hasło, maszyny wirtualne) | admin | tak |
| `ustawienia-danaco-server.json` | wartości startowe danaco-server (bez hasła; naprawy zleca danaco-nexus) | admin | tak |
| `ustawienia-danaco-system.json` | wartości startowe danaco-system (VPS bez sieci prywatnej; stan i naprawy przez SSH z danaco-nexus) | admin | tak |
| `ustawienia-danaco-web.json` | wartości startowe danaco-web (VPS bez sieci prywatnej; stan i naprawy przez SSH z danaco-nexus) | admin | tak |
| `ustawienia-danaco-data.json` | wartości startowe danaco-data (VPS bez sieci prywatnej; stan i naprawy przez SSH z danaco-nexus) | admin | tak |
| `ustawienia-nowy-serwer.json` | wartości startowe serwera dodanego ze strony (przycisk „Dodaj serwer”); interfejs publiczny wykrywa instalator | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Instalator nigdy nie nadpisuje `ustawienia.json` (zmienia w nim tylko pola
`wyjscie` i `serwer`); pliki startowe są nadpisywane wersją z repozytorium.
