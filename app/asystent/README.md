# app/asystent

## Cel
Zasoby asystenta AI diagnostyki: instrukcja systemowa, profil Code CLI (ustawienia i zmienne według `danaco-code-cli-config`) i minimalna
konfiguracja zarządzana, która w jednostce asystenta zastępuje `/etc/claude-code` serwera (tylko w jej przestrzeni montowań: bez hooków, straży
i instrukcji właściciela serwera; prawdziwy katalog zostaje bez zmian).

## Kto korzysta
`danaco_diagnostic/asystent.py`: składa instrukcję, podaje profil procesowi i kopiuje `zarzadzane/` do `dane/asystent/zarzadzane/` (stamtąd montowane
w jednostce asystenta). `danaco_diagnostic/asystent_proces.py`: czyta `konfiguracja-cli/zmienne.txt`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `instrukcja.txt` | instrukcja systemowa asystenta: część stała, wiersz `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` i część zależna od rozmowy (`{konto}`, `{serwery}`, `{plik_stanu}`, `{lista_napraw}`, `{styl_glosowy}`) | admin | tak |
| `instrukcja-glos.txt` | dopisek instrukcji dla rozmowy głosowej | admin | tak |
| `konfiguracja-cli/` | profil Code CLI asystenta: nakładka, generator, wynik (`ustawienia.json`, `zmienne.txt`), szablon flag i raport listy kontrolnej — opis w `konfiguracja-cli/README.md` | admin | tak |
| `zarzadzane/managed-settings.json` | konfiguracja zarządzana asystenta, montowana tylko do odczytu na `/etc/claude-code` w jednostce asystenta | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
