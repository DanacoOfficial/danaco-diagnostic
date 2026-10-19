# danaco-diagnostic — diagnostyka serwerów Danaco

## Cel
Bieżący stan serwerów danaco-nexus i danaco-server na stronie `https://diagnostyka.danaco-group.pl`: procesor, pamięć z podziałem na
procesy, pamięć zapasowa (swap), dyski, usługi systemd, kontenery Docker, procesy wymagające uwagi (zakończone, ale
nieodebrane, pozostawione po sesjach, czekające na dysk, bezczynne po próbach, wstrzymane), maszyny wirtualne, sieć
prywatna (vRack OVH, tunel danaco-vrack), sesje Claude Code i agentów, kosz, kopie zapasowe Veeam, zadania zaplanowane (timery
systemd: ostatni i następny przebieg, wynik, historia, dziennik), aktualizacje systemu (apt) oraz alarmy, z wykresami
ostatniej godziny. Po zalogowaniu (hasło właściciela i drugi krok) strona daje też naprawy z zamkniętej listy (zakończenie
procesu, zarządzanie usługami systemd: zatrzymanie, uruchomienie, ponowne uruchomienie, start przy starcie serwera, zwolnienie pamięci podręcznej,
zatrzymanie maszyny wirtualnej, sprawdzenie i instalacja aktualizacji, restart serwera, uruchomienie i włączanie albo wyłączanie zadań zaplanowanych),
eksplorator plików, zarządzanie serwerem (konta i grupy z usuwaniem kont i ustawianiem haseł, zapora UFW z blokowaniem adresów, blokady Fail2ban i porty
opublikowane przez Docker, dodawanie kluczy SSH, przeglądarka dzienników systemowych, kontenery, witryny i certyfikaty Caddy, montowania i największe katalogi), profil właściciela oraz dodawanie i usuwanie serwerów. Alarmy krytyczne przychodzą e-mailem i powiadomieniem push.
Monitory aplikacji (np. e-kancelaria.app) przekazują wyniki swoich kontroli przez katalog `data/kontrole/` (rozdział „Kontrole aplikacji”).
Zaplecze zakładki Danaco Config (rozdział „Danaco Config”) niezależnie wychwytuje każde uruchomienie Claude na obu serwerach, porównuje je z rejestrem
miejsc Code CLI, pokazuje wersje Code CLI i pozwala zmieniać konfigurację miejsc z zapisem w repozytorium `danaco-config`.

## Kto korzysta
- Właściciel: strona `https://diagnostyka.danaco-group.pl` z każdego urządzenia.
- Usługa `danaco-diagnostic.service` na każdym serwerze: zbiera stan co 10 s, odpowiada stronie i drugiemu serwerowi.
- Agenci i programy na danaco-nexus: odczyt stanu i dziennika napraw bez logowania (`GET /api/stan`, `GET /api/akcje/dziennik`
  na `127.0.0.1:9180`, decyzja właściciela z 07.10.2026); zmiany wymagają logowania.
- Konto `admin`: instalacja i aktualizacja (`app/danaco-diagnostic-zainstaluj`), testy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis: cel, obsługa, instalacja, rozdział „Stan i API” | admin | tak |
| `index.html` | strona diagnostyki bez danych serwerów, tylko z adresami usługi (tylko w katalogu usługi, nie w repozytorium) | `danaco-diagnostic.service` | nie (odtwarzany co minutę) |
| `app/` | program: pakiet Pythona, szablon strony, skrypt pomiaru witryn, szablony plików systemowych, instalator, testy (opis: `app/README.md`) | admin | tak |
| `logs/` | w repozytorium opis dziennika akcji naprawczych `akcje-RRRR-MM.jsonl` (`logs/README.md`); na serwerze dziennik leży w `/<serwer>/danaco-services/logs/danaco-diagnostic/production/` (ustawienie `katalog_logow`), poza katalogiem wyjścia | usługa | tak |
| `data/` | dane usługi poza `app/`: historia dostępności stron i usług z 30 dni, lista celów drugiego serwera, baza statystyk odwiedzin i bazy lokalizacji IP w `data/odwiedziny/` (0700 root; opis: `data/README.md`) | instalator (katalogi), usługa (zawartość) | tak |

Repozytorium ma też katalog `diagnostic-config/` (wartości startowe ustawień serwerów; instalator kopiuje je do
`app/diagnostic-config/`), katalog `dokumentacja/` (stan i dziennik rozbudowy, opis `dokumentacja/README.md`) i plik
`ruff.toml` (reguły lintera) oraz `.gitignore` (pamięć podręczna Pythona); tych trzech instalator nie kopiuje. Żywe ustawienia, klucze i profil właściciela leżą poza
katalogiem wyjścia, w katalogu sekretów serwera `<sekrety>` = `/etc/danaco/secrets/danaco-diagnostic` (root 0711,
pliki 0600; na serwerze bez katalogu głównego Danaco `/etc/danaco/danaco-diagnostic`); kopia ustawień obu serwerów jest w
repozytorium `danaco-server-config` (`diagnostic/<serwer>/`).

## Sprzątanie
W repozytorium nic nie jest czyszczone automatycznie. W katalogu wyjścia usługa nadpisuje tylko `index.html`, a dopisuje
do dziennika akcji (pliki starsze niż 400 dni usuwa przy starcie). Katalog wyjścia `/<serwer>/danaco-services/danaco-diagnostic`
(danaco-nexus: `/danaco-nexus/…`, danaco-server: `/danaco-server/…`) to działająca usługa serwera: program w `app/`, stan i dane w `data/`,
strona `index.html` i ten opis; leży w katalogu usług serwera, nie w katalogu projektu (projekt, repozytorium i wydania są na danaco-server
w `/danaco-server/danaco-projects/danaco-diagnostic`). Dziennik akcji leży osobno, w katalogu dzienników aplikacji:
`/<serwer>/danaco-services/logs/danaco-diagnostic/production/`. Nikt tych katalogów nie czyści. Instalator usuwa dawną regułę tmpfiles z czasów wyjścia w `/danaco/wymiana`. Odinstalowanie:
`app/danaco-diagnostic-zainstaluj --odinstaluj` (pliki systemowe trafiają do kosza, katalog wyjścia zostaje).
