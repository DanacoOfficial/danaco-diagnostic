<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/danaco_diagnostic/resources/printer

## Cel
Zasoby modułu „Drukarka” dołączane do programu: skrypt odtworzenia ustawień komputera biurowego, przez który serwer
łączy się z drukarką HP (po reinstalacji Windows albo awarii komputera).

## Kto korzysta
`printer_backup.restore_checklist()` (lista kroków w widoku „Kopie konfiguracji”, z nazwą i sumą SHA-256 skryptu)
oraz człowiek wykonujący odtworzenie w sesji odblokowanej przez Danaco Official.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `office-computer-restore.ps1` | PowerShell jako administrator: konta `skany` i `hpbackup` (ukryte), udziały `Skany` i `HPBackup` (`C:\ProgramData\HPPrinterBackup\files`), reguły zapory dla portów 8080 i 631 tylko od 10.77.0.1 i 10.77.0.2, przekierowania `netsh portproxy` do drukarki, SFTP konta `hpbackup` w chroot z własnym plikiem kluczy; hasła i klucz publiczny podawane plikami (`-SkanyPasswordFile`, `-BackupPasswordFile`, `-BackupPublicKeyFile`), żadnych sekretów w skrypcie | danaco-official | tak |

## Uwagi
- Kroki ręczne poza skryptem (ICS, profil sieci, WireGuard, nowy klucz hosta w `backup-sftp.known_hosts`, hasło
  konta `skany` w szybkim zestawie drukarki) wypisuje `restore_checklist()`.
- Skrypt jest kopią wersji sprawdzonej przy konfiguracji drukarki (21.10.2026); zmiany na komputerze wprowadzaj
  najpierw tutaj.
