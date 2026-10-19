# config-podagenci

## Cel
Okno „Podagenci w tle” w zakładce Danaco Config: edycja konfiguracji podagentów w tle (`danaco-server-config/hooks/work-mode/agenci.json`), którą usługa podagentów
(`danaco-agents`) czyta przy każdym uruchomieniu podagenta: model domyślny i wymuszony dla każdego typu podagenta oraz limity i czasy w granicach podanych
przez usługę. Konta, wzorce miejsc, lista modeli, polecenie Code CLI i katalog kluczy dostępu kont są pokazane tylko do odczytu. Zapis przechodzi podgląd i okno
potwierdzenia; inny serwer Danaco dostaje zmianę po publikacji.

## Kto korzysta
- Moduły importujące: `komponenty/config-zasoby`.
- Publiczny interfejs (eksporty): `trescPodagentow(raport)`.
- Dane: `GET /api/danaco-config/podagenci`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `podagenci`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-podagenci-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-podagenci.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-podagenci.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
