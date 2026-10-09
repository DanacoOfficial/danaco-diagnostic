# app/asystent

## Cel
Zasoby asystenta AI (Claude Code) w diagnostyce: instrukcja systemowa, ustawienia procesu i minimalna konfiguracja zarządzana, która w jednostce asystenta
zastępuje `/etc/claude-code` serwera (tylko w jej przestrzeni montowań: bez hooków, straży i instrukcji właściciela serwera).

## Kto korzysta
`danaco_diagnostic/asystent.py`: składa instrukcję, podaje ustawienia i kopiuje `zarzadzane/` do `dane/asystent/zarzadzane/` (stamtąd montowane w jednostce asystenta).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `instrukcja.txt` | instrukcja systemowa asystenta z miejscami `{plik_stanu}`, `{serwery}`, `{lista_napraw}`, `{styl_glosowy}` | admin | tak |
| `instrukcja-glos.txt` | dopisek instrukcji dla rozmowy głosowej | admin | tak |
| `ustawienia-claude.json` | ustawienia procesu Claude Code (`--settings`): tryb uprawnień, bez pamięci automatycznej i łączników | admin | tak |
| `zarzadzane/managed-settings.json` | konfiguracja zarządzana asystenta, montowana tylko do odczytu na `/etc/claude-code` w jednostce asystenta | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
