# Ekran „Dostępy” — projekt i model danych

Ekran jest zaimplementowany w programie (komponent `config-dostepy`, domena `domeny/dostepy/`); dokument opisuje jego układ, model danych i przepływ oraz sprawy, które zależą od danaco-config i serwerów (część 6). Opis dla użytkownika: [Obsługa strony](obsluga-strony.md#dostępy).
Źródła decyzji: `audyt-admin.md` 9.1–9.6, 10.5 i `klucze-ssh.md` 3, 4.2, 4.6, 7, 10–14 (16.10.2026; w dalszej części „ustalenie N” oznacza numerowane ustalenie `klucze-ssh.md`):
- automaty łączą się wyłącznie kontami i kluczami technicznymi (grupa `danaco-runtime`);
- sesje agentów jako `danaco-agent` po `/haslo`;
- terminal panelu jako Danaco Official — konto `danaco-official` (UID 1001, sudo bez hasła; audyt-admin 10.5, zamiast root z 9.5);
- asystent panelu na własnym koncie `danaco-diagnostic-agent` (pełne sudo bez hasła, bez `/haslo`, stały dostęp do komputera; ustalenie 13, decyzja D-127);
  konto zakłada audyt-admin (danaco-config debbbc0a na gałęzi `admin-konta-techniczne-2`, UID 1018, niewdrożone); terminal panelu zostaje na `danaco-official`;
- do komputera właściciela prowadzi tylko wspólny klucz `danaco-agent@danaco-official-pc` (ustalenie 10); stały dostęp mają asystent oraz `danaco-pilot-agent` (ustalenia 12–14),
  `danaco-official` i `danaco-agent` tylko doraźnie, po `/haslo` (ustalenie 11);
- wszystko ustawiane w interfejsie polami wyboru, skutki wykonuje backend, nic z tego nie jest wpisane w kod.

## 1. Ekran

Trasa `#/dostepy` (menu Narzędzia › Dostępy, wyszukiwarka „Dostępy”). Komponent `szablon/komponenty/config-dostepy/` w pakiecie na żądanie `narzedzia`.

| Blok | Pola | Co zmienia |
|---|---|---|
| Terminal panelu | ☐ terminal na tym serwerze, ☐ terminal na innym serwerze Danaco, konto terminala, konsole (☐ włączona, znacznik „Tutaj: jest/brak”), konsola domyślna | `terminal.*` w modelu; terminal czyta model przy każdym otwarciu |
| Asystent panelu | konto asystenta, ☐ pełne uprawnienia bez `/haslo`, ☐ dostęp do innego serwera Danaco, ☐ stały dostęp do komputera właściciela | `asystent.*`; wpisy (ustawienia panelu, profil konta `danaco-users-config/<konto asystenta>-config/profile.json`, RunAs w sudoers usługi); klucz konta asystenta na inny serwer Danaco; wiersze konta asystenta ze wspólnym kluczem w `pc-access.tsv` |
| Automaty | lista kont technicznych dla każdego automatu (albo „bez konta” — ustawienia programu bez zmian) | `automaty[].konto`; klucze konta technicznego; wpisy w ustawieniach programu |
| Polecenia kont technicznych | tabela `remote-commands.tsv`: serwer (oba/serwer), konto, wzorzec, opis; dodawanie i usuwanie wierszy | plik poleceń ForceCommand i sudoers kont technicznych (z wierszy `sudo -n …`) |
| Klucze SSH z modelu | tylko odczyt: id, kierunek, konto celu, stan (w rejestrze / do wygenerowania) | — |
| Komputer właściciela | przełącznik stałego dostępu kont do wspólnego klucza komputera (konta z `accounts.tsv` według rodzaju; konto asystenta „z pola asystenta”; ACL na dysku do porównania); dostęp doraźny po `/haslo` tylko do odczytu (znacznik „doraźnie”, sesja, wygaśnięcie); wiersz wspólnego klucza do dopisania w `administrators_authorized_keys` (serwer tam nie pisze) | `pc-access.tsv` (ACL ustawia generator kluczy przy wdrożeniu) |
| Pasek zmian (przypięty na dole) | liczba zmian, ryzyko, „Co się zmieni” (różnice, uwagi, pliki); podgląd liczy się sam 0,6 s po ostatniej zmianie pola | „Zastosuj…”: jedno okno z hasłem Danaco Official → akcja `zastosuj-dostepy`; „Odrzuć” |
| Postęp i wynik | etapy: zapis w danaco-config → ten serwer → inny serwer Danaco, z bieżącym krokiem i listą kroków; strona odpytuje odczyt co 2 s, póki trwa | — |
| Bez zmian | „Wdróż ponownie na <serwery>…” | `zastosuj-dostepy` bez propozycji |

W terminalu po zamknięciu powłoki są przyciski włączonych konsol. Wybór trafia do adresu (`?konsola=`) i do `POST /api/terminal/otworz`. Bez wyboru otwiera się konsola domyślna z modelu.

## 2. Model danych

Plik `danaco-server-config/diagnostic/dostepy.json` w danaco-config (wspólny dla wszystkich serwerów). Panel czyta go z klonu `/<serwer>/danaco-config` przy każdym użyciu.
- Bez pliku ekran pokazuje wartości startowe programu (`diagnostic-config/dostepy.json`); pierwszy zapis tworzy plik w repozytorium.
- Terminal bez pliku też używa wartości startowych programu (konto `danaco-official`); bez pliku i bez wartości startowych odmawia (`dostepy-niedostepne`). W kodzie nie ma konta zastępczego.

Schemat (`domeny/dostepy/model.py`):

| Pole | Znaczenie |
|---|---|
| `serwery.<nazwa>` | `katalog` (`server`, `nexus`), `alias_ssh`, `siec` (nazwa w `networks.tsv` z adresem vRack serwera — `from=` kluczy z tego serwera jako `{siec:…}`, ustalenie 5); zapasowo `adres_vrack` |
| `klucze` | `katalog` kluczy prywatnych (`/etc/danaco/secrets/servers`, ustalenie 4), `typ` (`ed25519`) |
| `pliki` | ścieżki w danaco-config: `konta`, `klucze`, `autoryzacje`, `katalog_publicznych`, `sudoers` + `sudoers_wdrozony`, `dostep_ssh` (plik `AllowUsers` i `Match User` kont technicznych, 26-danaco-remote.conf), `dostep_ssh_wlasciciela` (`AllowUsers` kont panelu — terminala i asystenta, 20-danaco-access.conf), `manifest`, `ssh_config_wlasciciela` + `_wdrozony`, `polecenia_zdalne` (remote-commands.tsv), `dostep_komputera` (pc-access.tsv), `sieci` (networks.tsv), `hosty` (hosts.tsv) |
| `wlasciciel` | `nazwa`, `przedrostek_klucza` (`danaco-official`), `konto` (`danaco-official`: właściciel kluczy Danaco Official na źródle i konto na celu), `opcje_klucza` |
| `terminal` | `lokalny`, `zdalny`, `konto`, `konsole[]` (`id`, `etykieta`, `polecenie[]`, `wlaczona`), `konsola_domyslna` |
| `asystent` | `konto`, `bez_hasla`, `drugi_serwer`, `komputer`, `polaczenie_komputera`, `wpisy[]` |
| `asystent.polaczenie_komputera` | `alias` (wiersz `hosts.tsv`, np. `danaco-official-pc` z inną nazwą `komputer`), `konto`, `cel_klucza`, `siec_zrodel` (`danaco-vrack-serwery`), `trasa` (`danaco-pc-route`), `pomocnik`; zapasowo `adres`, `adresy_zrodel` |
| `konta_komputera` | `klucz` (wspólny klucz `danaco-agent-danaco-official-pc`, ustalenie 10), `rodzaje` kont z `accounts.tsv` w przełączniku (`tozsamosc`, `projekt`, `czlonkostwo`), `dodatkowe` (konta spoza rodzajów), `domyslnie` (stały dostęp na start: `danaco-pilot-agent`, ustalenia 12–14), `dorazne` (katalog stanu dostępu doraźnego, `/run/danaco/pc-access`, ustalenie 11) |
| `konta_techniczne[]` | `nazwa` (≤ 32 znaki), `uid` (1050–1099, gid = uid), `opis`, `dom` (`{serwer}`), `opcje` (`mechaniczny`, `ssh-wymuszone`…), `serwery` |
| `automaty[]` | `id`, `etykieta`, `opis`, `konto_zrodla` (program), `konto` (wybór ekranu); opcjonalnie `przedrostek_klucza` i `wlasciciel_klucza` (domyślnie = konto techniczne), `kierunki`, `opcje_klucza`, `polecenie_wymuszone`, `wpisy[]` |
| `kontrole[]` | polecenia uruchamiane na zapisanych plikach przed zatwierdzeniem (start: `tests/ssh-keys`) |
| `wdrozenie[]` | kroki `wdroz-dostepy`: `pobierz`, `klucze` (klucze tego serwera i ich właściciel) albo `polecenie[]` z `{korzen}`, `{serwer}`, `{konto}` (`dla_kont`) |

`wpisy[]` mówią, gdzie trafia wartość z modelu:
- `plik` — ścieżka w danaco-config; `{katalog}` oznacza osobny plik na każdy serwer;
- `format`:
  - `json` ze `sciezka`, także `lista[*].pole` (tylko elementy z `serwer` będącym celem automatu),
  - `dwukropek`, `przypisanie`, `env`,
  - `sudoers-runas` (RunAs reguły z aliasem),
  - `ssh-user`, `ssh-identity`;
- `wartosc` — co jest zapisywane.

Wpis, którego nie da się zastosować, to odmowa podglądu z nazwą pliku.

### Klucze wynikające z modelu (`klucze_modelu`, klucze-ssh ustalenie 1)
Id = komentarz z „-” zamiast „@”.
- **Automat z kontem:** klucz należy do konta technicznego na serwerze źródłowym, np. `danaco-diagnostic-remote@danaco-server-danaco-nexus`.
  - Autoryzacja na koncie technicznym celu: `restrict,from="<vRack źródła>"`.
  - Polecenie wymusza sshd: blok `Match User … ForceCommand /usr/local/sbin/danaco-remote-command` i lista `remote-commands.tsv`.
  - Jedno konto obsługuje jeden automat; dwa automaty na jednym koncie to odmowa.
  - Monitor e-kancelarii zachowuje istniejący klucz (`przedrostek_klucza` `e-kancelaria-monitor`, właściciel root) z `restrict,port-forwarding,permitopen=…`.
- **Terminal zdalny:** `<konto terminala>@danaco-<źródło>-danaco-<cel>` (start: `danaco-official@…`), właściciel konto terminala, 0600.
- **Asystent z dostępem do innego serwera Danaco:** `danaco-diagnostic-agent@danaco-<źródło>-danaco-<cel>`, właściciel konto asystenta, 0600.
  - Oba na to samo konto celu: `from="{siec:vrack-<źródło>}",no-agent-forwarding,no-X11-forwarding,no-port-forwarding`.
  - `AllowUsers` obu kont trafia do 20-danaco-access.conf.
- **Komputer:** ekran nie tworzy kluczy do komputera. Wspólny klucz `danaco-agent-danaco-official-pc` (ustalenie 10) prowadzi rejestr klucze-grupy; ekran pokazuje jego wiersz do dopisania na komputerze.
- **Komentarz `<konto>@<serwer>`** jest zarezerwowany dla kluczy z komputera właściciela (ustalenie 7); model z takim komentarzem klucza serwera to odmowa.
- **Klucz z rejestru spoza ekranu** o tym samym id i odcisku zostaje bez zmian. Inny odcisk to odmowa.

### Polecenia kont technicznych i sudoers
- `remote-commands.tsv` (serwer, konto, wzorzec, opis): ekran zastępuje wiersze danych, a komentarze i nagłówek pliku zostają.
- Sudoers konta (`accounts/<serwer>/sudoers.d/<konto>`) powstaje z jego wierszy `sudo -n <program> …` w postaci `<konto> ALL=(root) NOPASSWD: a, b`.
  - `*` przechodzi bez zmian.
  - `re:[…]` przechodzi tylko jako klasa znaków sudoers; inne `re:` w poleceniu sudo to odmowa.
  - Plik z tą samą listą poleceń nie jest przepisywany.

### Rejestry sieci i hostów (klucze-ssh 4.6)
`networks.tsv` (nazwa, adresy, opis) i `hosts.tsv` (alias, adres, hostkeyalias, inne_nazwy, opis) w `accounts/ssh/`. Opcje kluczy w `authorized-keys.tsv` mają
`from="{siec:<nazwa>}"` — rozwija je generator `danaco-ssh-keys-deploy`; ekran sprawdza przy podglądzie, że każda sieć jest w `networks.tsv`, i pokazuje opcje oraz wiersze
dla komputera rozwinięte. Plik ssh_config Danaco Official (kopiowany manifestem, bez rozwijania) dostaje adresy już rozwinięte z `hosts.tsv`/`networks.tsv`.

### Dostęp do komputera (klucze-ssh 4.1–4.2 i 4.6)
`pc-access.tsv`: `serwer` (server|nexus), `konto`, `klucz` (id z keys.tsv), `dostep` (tak|nie), `zmienil`, `kiedy`.
- **Konta (wspólny klucz B):** przełącznik na ekranie zmienia wiersze z kluczem B; ACL `user:<konto>:r` na pliku klucza ustawia generator kluczy przy `--deploy`.
  Ekran odczytuje ACL na serwerze panelu (gdy usługa może) i pokazuje rozbieżność z `pc-access.tsv`.

- **Asystent:** pole „Stały dostęp do komputera” zapisuje wiersze `<katalog> danaco-diagnostic-agent danaco-agent-danaco-official-pc tak|nie` na każdym serwerze; w przełączniku kont to konto ma znacznik „z pola asystenta”.
- **Na start (ustalenia 12–14):** konta z `domyslnie` bez wiersza w `pc-access.tsv` są zaznaczone; wiersz `tak` powstaje przy pierwszym zapisie.
- **Doraźnie (ustalenie 11):** `/run/danaco/pc-access/<konto>/<sesja>.json` (`konto`, `serwer`, `sesja`, `od`, `wygasa`, `zrodlo`) zakłada `/haslo`; ekran tylko pokazuje.

### Kontrola przed każdym połączeniem z komputerem
ssh_config panelu (`ssh_config-danaco-official`) ma bloki `Match localuser <konto> host <alias>` dla kluczy kont panelu na inny serwer Danaco oraz
`Match host danaco-official-pc,komputer` ze wspólnym kluczem i `ProxyCommand /usr/local/sbin/danaco-diagnostic dostep-komputera %h %p`.
- Polecenie sprawdza konto procesu: wiersz (`serwer`, konto, wspólny klucz) z `dostep=tak` albo ważny dostęp doraźny.
- Bez tego odmawia; inaczej uruchamia trasę z modelu (`danaco-pc-route`).
- Straż `pc_admin_connect` (danaco-config) ma sprawdzać to samo.

## 3. Przepływ

1. **Odczyt** `GET /api/dostepy` — zwraca:
   - pola wyboru, konsole, automaty, konta techniczne (z poleceniami sudo);
   - polecenia, klucze ze stanem, stan `pc-access.tsv` i wiersze do dopisania na komputerze;
   - bez kluczy prywatnych.
2. **Podgląd** `POST /api/danaco-config/podglad-zasobu` `{rodzaj: "dostepy", baza, zmiany, polecenia?}`:
   - pełna walidacja i skutki w plikach;
   - tylko dozwolone ścieżki (`DOZWOLONE["dostepy"]` w `domeny/konfiguracja_code_cli/zasoby/zakres.py`, bez `secrets/`);
   - próba miejsca asystenta;
   - propozycja ważna 30 min; kluczy nie zakłada.
3. **Zastosowanie** akcja `zastosuj-dostepy` (serwer zapisu konfiguracji, jedno hasło): działa w wątku usługi i od razu wraca; stan (`zadanie`: etap, wynik
   każdego serwera, kroki) zwraca odczyt. Kolejno: zapis (jak niżej, gdy jest propozycja), wdrożenie na tym serwerze, a po jego powodzeniu na pozostałych
   serwerach modelu (`wdroz-dostepy` kanałem podpisanym). Błąd zatrzymuje kolejne serwery (stan „bez zmian”). Jedno zastosowanie naraz; stan ostatniego
   zostaje do następnego, a po restarcie usługi znika (wynik zostaje w dzienniku akcji).
   Akcje `zapisz-dostepy` i `wdroz-dostepy` zostają jako kroki składowe (inny serwer Danaco dostaje `wdroz-dostepy`).

   **Zapis** (`zapisz-dostepy`, serwer zapisu konfiguracji, zawsze po haśle):
   - brakujące klucze powstają na swoich serwerach źródłowych;
   - jeśli konta technicznego jeszcze nie ma, klucz należy do roota do kroku kluczy wdrożenia;
   - skutki są budowane ponownie, a pliki zapisane;
   - `kontrole` z modelu (`tests/ssh-keys`); niepowodzenie przywraca pliki;
   - jedno zatwierdzenie (`Zakres: dostepy/dostepy`), złożenie miejsca asystenta, publikacja.
4. **Wdrożenie** (`wdroz-dostepy`) na jednym serwerze. Kroki z modelu (start):
   1. pobranie konfiguracji;
   2. `danaco-account create` kont technicznych tego serwera;
   3. krok kluczy (brakujące klucze, właściciel = konto techniczne);
   4. `danaco-config-deploy --deploy` (sudoers, sshd, polecenia, ustawienia, straże);
   5. `danaco-ssh-keys-deploy --deploy`;
   6. kontrola `danaco-ssh-keys-deploy --check` (różnice = błąd, inny serwer Danaco zostaje bez zmian).

   Program kroku musi być plikiem roota bez prawa zapisu dla innych. Tę samą kontrolę (właściciel i prawa) przechodzi **każdy argument kroku albo kontroli będący ścieżką bezwzględną**, a nie tylko pierwszy: skrypt podany interpreterowi (`python3 -I <skrypt>`) czy plik wejściowy leżący w klonie danaco-config mógłby inaczej
   zostać podmieniony zatwierdzeniem w repozytorium zdalnym i wykonany jako root przy „Zapisz dostępy” (decyzja D-54).

## 4. Zmiany w programie poza ekranem
- **`domeny/terminal/terminal.py`:** konto, konsole i to, czy terminal działa lokalnie albo zdalnie, pochodzą z modelu.
  - Inny serwer Danaco: `ssh -F <ssh_config panelu> -tt <alias> <konsola>` w jednostce `systemd-run` konta terminala, na ten sam login innego serwera Danaco.
  - Kod terminala nie zna nazwy konta: pochodzi z modelu.
- **Ustawienia (`ustawienia/`):**
  - `Sasiad.ssh_konto` nie ma wartości domyślnej i jest wymagane, gdy jest `ssh`. Panel łączy się `sudo -u <konto technicznego> ssh`; `~/.ssh/config` konta generuje `danaco-ssh-keys-deploy`.
  - Opcjonalne `ssh_konfiguracja` (`ssh -F` bez zmiany konta) zostaje jako możliwość; model startowy go nie używa.
  - `asystent.uzytkownik` nie ma wartości domyślnej (wybiera je ekran; start: `danaco-diagnostic-agent`).
  - `konto_dodawania_serwerow`: bez niego dodawanie serwerów ze strony jest wyłączone.
- **`danaco-diagnostic dostep-komputera`:** ProxyCommand z kontrolą `pc-access.tsv`.
- **`zatwierdz_i_zloz`** (`domeny/konfiguracja_code_cli/zasoby/potok.py`): przyjmuje kontrolę uruchamianą po zapisie plików, a przed zatwierdzeniem.

## 5. Wdrożenie (jeden serwer naraz: danaco-server → danaco-nexus)
Warunki w danaco-config (inne sesje):
- gałąź `admin-konta-techniczne` (konta 1062–1066, `remote-commands.tsv`, `26-danaco-remote.conf`, sudoers, `danaco-remote-command`);
- naprawiony `danaco-ssh-keys-deploy` (z `~/.ssh/config` kont technicznych);
- C przez vRack, wyrównane klony.

Kroki:
1. Wydanie programu.
2. Ekran Dostępy na danaco-server: przegląd wartości startowych, „Podgląd zmian”, „Zapisz dostępy…”.
3. „Wdróż dostępy na danaco-server”, kontrola połączeń. Po 24 h „Wdróż dostępy na danaco-nexus”.
4. Dopisanie wspólnego klucza `danaco-agent@danaco-official-pc` na komputerze, jeśli go tam jeszcze nie ma (właściciel, PowerShell jako administrator).

## 6. Do decyzji i do uzgodnienia
- **Nazwa konta monitora:** `danaco-ekancelaria-mon-remote` (29 znaków; tak nazywa się konto w danaco-users-config/accounts.tsv i na danaco-server).
- **`networks.tsv` i `hosts.tsv`** jeszcze nie ma w danaco-config (dopisuje je klucze-grupy w etapie 2); bez nich podgląd odmawia, bo opcje kluczy odwołują się do sieci.
- **ACL wspólnego klucza B** ustawia generator `danaco-ssh-keys-deploy` (etap 2 klucze-grupy); straż `pc_admin_connect` czyta `pc-access.tsv` po kolumnach serwer, konto, klucz (też etap 2).
- **Asystent jako `danaco-diagnostic-agent` (ustalenie 13):**
  - konto zakłada audyt-admin (`accounts.tsv`, debbbc0a, UID 1018); do wdrożenia konta zapis kluczy asystenta zostawia pliki roota do kroku kluczy;
  - RunAs reguły `DANACO_DIAGNOSTIC_ASYSTENT` zmienia się na `(danaco-diagnostic-agent)`;
  - `danaco-session-namespace` musi dopuszczać miejsce asystenta dla tego konta;
  - ACL `user:danaco-diagnostic-agent:r` na wspólnym kluczu ustawia generator kluczy;
  - konto potrzebuje `Include` pliku ssh_config panelu w swoim `~/.ssh/config`.
- **Konto terminala:** `danaco-official` (10.5, potwierdzone 16.10); pole „konto terminala” na ekranie zostaje.
- **PowerShell** nie jest zainstalowany na żadnym serwerze. node jest w różnych miejscach, więc konsole idą przez `/usr/bin/env`.
- **danaco-official-accounts:** `KONTO_POLACZEN` to stała w programie; ekran zmienia ją wpisem `przypisanie`. Lepiej, by program czytał konto z `guards/accounts.conf`.
- **Dodawanie serwerów ze strony** jest wyłączone bez `konto_dodawania_serwerow`.
- **Wartości startowe ustawień** (`diagnostic-config/ustawienia-*.json`): serwery bez sieci prywatnej mają `ssh_konto: danaco-official`, a serwery połączone tunelem konto techniczne `danaco-diagnostic-remote`.
