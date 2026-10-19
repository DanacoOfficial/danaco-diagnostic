# config-podagenci

## Cel
Podkarta „Podagenci w tle” karty „Instrukcje i polityka”: modele i limity podagentów w tle z podglądem i zapisem przez okno potwierdzenia. Zakres: edycja konfiguracji podagentów w tle (`danaco-server-config/hooks/work-mode/agenci.json`), którą usługa podagentów (`danaco-agents`) czyta przy każdym uruchomieniu podagenta: model domyślny i wymuszony dla każdego typu podagenta oraz limity i czasy w granicach podanych przez usługę. Konta, wzorce miejsc, lista modeli, polecenie Code CLI i katalog kluczy dostępu kont są pokazane tylko do odczytu. Zapis przechodzi podgląd i okno potwierdzenia; inny serwer Danaco dostaje zmianę po publikacji.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescPodagentow(raport)`
<!-- koniec -->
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
