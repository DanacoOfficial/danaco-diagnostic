# Diagnostyka serwerów Danaco

## Cel
Bieżący stan serwerów danaco-nexus i danaco-server w jednym pliku `index.html`: procesor, pamięć z podziałem na
procesy, swap, dyski, usługi systemd, kontenery Docker, procesy martwe, osierocone, wiszące i zapomniane, maszyny
wirtualne, sieć prywatna (vRack, WireGuard), sesje Claude Code i agentów, kosz oraz alarmy, z trendem z ostatniej
godziny. Z tej samej strony — po podaniu hasła właściciela — można wykonać naprawy z zamkniętej listy: zakończyć
proces osierocony albo rodzica procesu zombie, zrestartować usługę, zwolnić pamięć podręczną, zatrzymać maszynę
wirtualną, zrestartować serwer.

## Kto korzysta
- Właściciel: otwiera `index.html` (z dysku K: albo z adresu usługi w sieci prywatnej).
- Usługa `danaco-diagnostyka.service` na każdym serwerze: zbiera stan, co minutę zapisuje `index.html`,
  odpowiada stronie i drugiemu serwerowi.
- Konto `admin`: instalacja i aktualizacja (`program/danaco-diagnostyka-zainstaluj`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis: cel, obsługa strony, instalacja | admin | tak |
| `index.html` | strona ze stanem obu serwerów (tylko w katalogu wyjścia, nie w repozytorium); zapisywana co 60 s | `danaco-diagnostyka.service` | nie (odtwarzany co minutę) |
| `program/` | program: pakiet Pythona, szablon strony, szablony jednostek, instalator, testy (opis: `program/OPIS.md`) | admin | tak |

## Sprzątanie
W repozytorium nic nie jest czyszczone automatycznie. W katalogu wyjścia usługa nadpisuje tylko `index.html`;
reguła `/etc/tmpfiles.d/danaco-diagnostyka.conf` wyłącza katalog wyjścia z czyszczenia `/danaco/wymiana`.
Odinstalowanie: `program/danaco-diagnostyka-zainstaluj --odinstaluj` (pliki trafiają do kosza).
