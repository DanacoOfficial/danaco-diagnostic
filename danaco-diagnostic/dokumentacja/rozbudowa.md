# Rozbudowa danaco-diagnostic — plan i stan prac

Plik prowadzi sesja wykonująca rozbudowę. Po urwaniu sesji następna czyta ten plik i `git log`, a pracę
podejmuje od sekcji „Następny krok”. Każdy krok kończy się commitem.

## Decyzje właściciela (06.10.2026)
- Strona dostępna z internetu pod `https://diagnostyka.danaco-group.pl`, z każdego urządzenia właściciela.
  Tunel danaco-vrack służy agentowi do komputera właściciela, nie diagnostyce.
- Logowanie: hasło i Windows Hello (na komputerze rozpoznanie twarzy, na telefonie odcisk palca). Drugi
  krok obowiązkowy zawsze.
- Bez terminala w przeglądarce. Ratunek: przywracanie serwerów i plików z kopii (agent kopii OVH/Veeam).
- Eksplorator plików: przeglądanie, pobieranie, wysyłanie, zmiana nazw, tworzenie katalogów, edycja plików
  tekstowych, usuwanie do kosza.
- Wszystkie serwery: dołączyć danaco-system, danaco-web, danaco-data; przycisk „Dodaj serwer”.
- Profil właściciela: zmiana hasła (obowiązuje też w sesjach Claude, moduł `haslo.py`), adres e-mail do
  resetu (dziś dnaharnowicz@danaco-group.pl, zmienialny w profilu), reset zapomnianego hasła przez e-mail,
  urządzenia Windows Hello, zalogowane urządzenia.
- Wykonuje jedna sesja, etap po etapie, z zapisem stanu na bieżąco.
- Kod w repozytorium `DanacoGroup/danaco-serwer-config` (prywatne, GitHub tylko jako repozytorium).
- Poczta: wysyłka z `noreply@danaco-group.pl` przez pocztę firmową (`mail.danaco-group.pl`, dziś Stalwart
  „Danaco Hotmail” na danaco-system, docelowo danaco-server). Poczty Nexusa na danaco-nexus nie używać.
  Danaco Console też wysyła z tego konta; przy powrocie do tamtego projektu przepnie się na własną domenę.

## Etapy
| Nr | Etap | Stan |
|---|---|---|
| 0 | Logowanie hasłem przed wejściem, sesja 1 h bez aktywności (`2fdf79f`) | gotowe |
| 1 | Adres `diagnostyka.danaco-group.pl` (HTTPS), logowanie hasło + Windows Hello, e-mail o nowym urządzeniu | w toku |
| 2 | Profil właściciela: hasło, e-mail, reset przez e-mail, urządzenia | do zrobienia |
| 3 | Serwery danaco-system, danaco-web, danaco-data i „Dodaj serwer” | do zrobienia |
| 4 | Eksplorator plików | do zrobienia |
| 5 | Kopie zapasowe i przywracanie (zależy od działającego agenta Veeam na serwerach) | do zrobienia |

## Dziennik
- 06.10.2026 ok. 19:20 UTC: repozytorium wysłane na GitHub (`main`, tag `danaco-diagnostic-v1.0.0`);
  plan zaakceptowany; start etapu 1.

- 06.10.2026 ok. 19:30 UTC: rekord DNS `diagnostyka.danaco-group.pl A 5.39.69.152` (strefa OVH, skrypt
  `ustaw-dns.py` z repozytorium Nexusa uruchomiony z kopii w `$TMPDIR` z plikiem strefy danaco-group.pl);
  hasło `noreply@danaco-group.pl` skopiowane z danaco-system (`/etc/danaco/danaco-hotmail/noreply.haslo`) do
  `/etc/danaco/danaco-diagnostic/poczta.haslo` (root 0600); logowanie SMTP z danaco-nexus na
  `mail.danaco-group.pl:587` sprawdzone.

## Projekt etapu 1
- Usługa: dodatkowy nasłuch `127.0.0.1:9182` tylko dla bramy Caddy; adres klienta z `X-Forwarded-For`, bez
  wyjątku dla narzędzi lokalnych, wymagany nagłówek `Origin`.
- Logowanie: hasło → logowanie wstępne (5 min) → Windows Hello (WebAuthn, tylko pod adresem publicznym) albo
  kod z e-maila (6 cyfr, 10 min, 5 prób) → sesja. Po logowaniu kodem strona proponuje dodanie urządzenia.
  E-mail do właściciela przy logowaniu kodem i przy dodaniu urządzenia.
- Profil właściciela: `/etc/danaco/danaco-diagnostic/wlasciciel.json` (e-mail, urządzenia WebAuthn), root 0600.
- Brama: `/etc/caddy/witryny/diagnostyka.caddy` → `127.0.0.1:9182`; wystawienie dopiero po działającym drugim
  kroku.

## Następny krok
Etap 1: kod usługi — moduły `cbor.py`, `klucze_dostepu.py`, `profil.py`, `poczta.py`, logowanie dwuetapowe
w `uwierzytelnianie.py`/`akcje.py`/`serwer.py`, nasłuch bramy; potem strona, testy, Caddy.
