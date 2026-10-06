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

## Następny krok
Etap 1: rozpoznanie DNS domeny danaco-group.pl, konfiguracji Caddy na danaco-nexus i bibliotek do
weryfikacji WebAuthn (Windows Hello) w Pythonie usługi.
