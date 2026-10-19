# config-polityka

## Cel
Podkarta „Polityka serwera” karty „Instrukcje i polityka”: ustawienia środowiska, język odpowiedzi, wykluczenia i hooki polityki zarządzanej. Zakres: edycja polityki zarządzanej Code CLI serwera (`danaco-code-cli-config/managed/<serwer>/managed-settings.json`): ustawienia środowiska, język odpowiedzi, wykluczenia plików CLAUDE.md i hooki (programy, które Code CLI uruchamia przy zdarzeniach). Zabezpieczenia: ustawienia zabronione w katalogu Code CLI i wzorce sekretów są odrzucane, hooki chronione (straże i hooki sesji) są zablokowane, nowy hook musi mieć program z `/usr/local/sbin` i wiersz w manifeście, a przed zapisem polityka przechodzi wdrożenie próbne. Wdrożenie do `/etc/claude-code` jest osobnym krokiem z oknem potwierdzenia (jeden przycisk, bez wpisywania potwierdzeń).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescPolityki(raport)`
<!-- koniec -->
- Dane: `GET /api/danaco-config/polityka-serwera?serwer=`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `polityka-serwera`), akcje `zapisz-zasob-konfiguracji` i `wdroz-polityke-serwera`.
- Punkty styku: klasy z przedrostkiem `config-polityka-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-polityka.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-polityka.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
