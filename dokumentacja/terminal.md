# Terminal w przeglądarce
Przycisk „Terminal” na stronie serwera otwiera `#/serwer/<serwer>/terminal` — konsolę (bash, PowerShell, node i inne włączone w modelu dostępów)
na koncie terminala z ekranu Dostępy (domyślnie konto Danaco Official `danaco-official`, sudo bez hasła) z samouczkiem poleceń obok. Wejście do programu jest już
zabezpieczone, więc terminal nie wymaga dodatkowego potwierdzenia (bez Windows Hello i hasła): wystarczy ważna sesja logowania, a jej koniec
(wylogowanie, wygaśnięcie, wylogowanie przez profil) zamyka terminale tej sesji w ciągu 2 s (decyzja D-114: terminal w przeglądarce jest dostępny po zalogowaniu).
Serwery oznaczone jako wyłączone nie mają terminala. Konto, konsole i to, czy terminal działa na tym serwerze i na innych, pochodzą z modelu dostępów
(`domeny/dostepy/model.py`, [ekran Dostępy](ekran-dostepy.md)); w kodzie terminala nie ma nazwy konta.
Moduł `domeny/terminal/terminal.py`, pakiet strony `szablon/terminal/` (xterm.js 6.0.0, `@xterm/addon-fit` 0.11.0, `@xterm/addon-unicode11` 0.9.0, licencja MIT w `/terminal-licencje.txt`).

**Transport.** Wyjście to strumień `text/event-stream` (`POST /api/terminal/wyjscie`, bajty w base64 z numerem pierwszego bajtu), wejście i zmiana rozmiaru
to osobne żądania POST. Wybrano ten wzorzec zamiast WebSocket, bo serwer HTTP usługi (`http.server`) nie obsługuje WebSocket, a strumień zdarzeń asystenta
przechodzi przez Caddy bez zmian w jego ustawieniach (Caddy sam nie buforuje `text/event-stream`, bez limitu czasu odpowiedzi; wejście mieści się w 64 KB w Caddy,
usługa przyjmuje do 32 KiB bajtów na żądanie). Wejście niesie położenie w strumieniu bajtów, więc powtórzone żądanie nie wpisuje znaków drugi raz (deskryptor PTY jest nieblokujący: zapis częściowy od razu liczy się do `przyjete`, a gdy powłoka nie czyta wejścia, usługa odpowiada w kilka sekund 409 `terminal-zajety` z liczbą przyjętych bajtów; zmiana rozmiaru nie czeka na zapis); Ctrl+C przy zapchanym PTY: strona porzuca niewysłaną resztę wklejenia, a usługa (tylko ten serwer) wysyła SIGINT do grupy pierwszoplanowej terminala powłoki, odczytanej z procesów jednostki (`cgroup.procs`, `/proc/<pid>/stat`); przy `ssh -tt` terminal jest po drugiej stronie połączenia, więc znak przerwania idzie zwykłą kolejką wejścia i dociera, gdy PTY znów przyjmuje dane; zdarzenie `start` niesie koniec bufora (`do`), a strona odfiltrowuje odpowiedzi xterm.js na zapytania z przetwarzanej powtórki (atrybuty urządzenia, położenie kursora, tryby DEC, kolory), nie ruszając wpisanych znaków (odpowiedzi na zapytania terminala z odtwarzanego ekranu nie trafiają do powłoki) ani wejścia przed `start`;
wyjście wznawia się od bajtu, który strona ma (bufor 256 KiB; przy większej luce strona wstawia „[pominięto część wyniku]”). Nowy strumień tego samego
terminala zastępuje poprzedni (drugie okno przeglądarki). Strona trzyma terminal przy przejściu do innych widoków i po odświeżeniu (identyfikator w pamięci karty,
ekran odtwarzany z bufora usługi).

**Uruchamianie PTY i sandbox.** Usługa działa na koncie usługi w jednostce z `ProtectSystem=full`. Ten serwer: `systemd-run --pty` (w PTY usługi, `setsid --ctty`) uruchamia
polecenie wybranej konsoli z modelu dostępów (domyślnie `/bin/bash -l`) z `User=<konto terminala>` w osobnej jednostce przejściowej `danaco-diagnostic-terminal-<port>-<id>`, poza sandboxem usługi, więc `sudo` działa, a powłoka logowania
czyta `/etc/profile` i `profile.d` (PATH, `$TMPDIR` konta, `LANG=pl_PL.UTF-8`). Celowo bez `runuser -l`: jego sesja PAM/logind przenosiła powłokę do `session-N.scope`
poza jednostkę i procesy w tle przeżywały zamknięcie. Zamknięcie: SIGHUP i SIGKILL grupie, SIGKILL reszcie sesji, `systemctl stop` jednostki (cgroup), limity jednostki:
`MemoryMax=4G`, `TasksMax=1024`, `RuntimeMaxSec` 12 h + 10 min. Start usługi zatrzymuje jednostki terminali swojego portu po awarii poprzedniego uruchomienia.
Inne serwery Danaco: w jednostce konta terminala startuje `ssh -tt` z plikiem `ssh_config` panelu (to samo konto na celu, klucz `<konto>@<źródło>-<cel>` czytelny tylko dla tego konta,
adres w sieci prywatnej; wybór klucza robi blok `Match localuser`), bez wspólnego połączenia, z `ServerAliveInterval=15`; po zamknięciu zdalny
sshd wysyła SIGHUP do powłoki i jej zadań (bash przekazuje go dalej; procesy odłączone przez `nohup` lub `disown` przeżywają, jak w każdej sesji SSH).

Wszystkie polecenia samouczka sprawdzono na danaco-nexus i danaco-server (tylko odczyt).

**Limity** (stałe w `domeny/terminal/terminal.py`): 3 terminale na sesję i 6 ogółem (jeden właściciel, dwa urządzenia); zamknięcie po 60 min bez wpisywania i bez wyjścia programu (długie zadania, np. aktualizacja systemu, nie są zabijane), po 120 s bez
połączenia strony (uśpiony komputer, restart Caddy), po 12 h od otwarcia oraz po wylogowaniu; zakończony terminal zostaje w pamięci 30 s, żeby strona zdążyła pokazać powód.
Wpisywanie i zmiana rozmiaru przedłużają sesję logowania jak inne czynności strony, samo czytanie wyjścia nie.

**Katalog startowy.** `#/serwer/<serwer>/terminal?katalog=<ścieżka>` (działanie „Otwórz w terminalu” elementu ścieżki) otwiera powłokę w tym katalogu.
Usługa sprawdza go przed startem operacją eksploratora `katalog-terminala` (moduł `domeny/pliki/katalog_terminala.py`, tylko odczyt, na serwerze terminala: lokalnie
`systemd-run`, na innych przez SSH i `sudo -n`): katalog musi istnieć i być katalogiem (dowiązania są rozwijane, terminal startuje w ścieżce rzeczywistej),
nie może leżeć w koszu — także po obiekcie, przez alias albo dowiązanie, tak jak ochrona kosza w eksploratorze — a konto terminala z modelu dostępów musi móc do niego wejść (próba `chdir` w procesie potomnym z tożsamością konta). Ścieżka ze znakiem sterującym jest odrzucana
przed sprawdzeniem i po nim. Ten serwer: `WorkingDirectory=<ścieżka>` jednostki (`systemd-run -p` przekazuje wartość dosłownie, bez specyfikatorów
`%`; sprawdzone z `%`, spacją, cudzysłowem i `$(...)`); inne serwery: `cd -- <ścieżka zacytowana dla powłoki> && exec <polecenie konsoli>` jako
polecenie `ssh -tt`. Gdy terminal serwera już działa, odnośnik z innym katalogiem niczego nie wpisuje sam: strona proponuje „Wstaw polecenie cd” (bez
Entera), „Zamknij obecny i otwórz w tym katalogu” albo „Zostań w obecnym”; odmowa katalogu daje „Otwórz w katalogu domowym”. Po otwarciu
parametr `?katalog=` znika z adresu (bez nowego wpisu historii), bo pasek pokazuje ścieżkę rzeczywistą, a odświeżona strona nie może wziąć
przywróconej powłoki za terminal w innym katalogu.

**Dziennik.** Dziennik akcji (obszar „Naprawy”, historia napraw) dostaje wpisy `terminal-otwarcie` i `terminal-zamkniecie`: serwer, źródło (adres), urządzenie sesji (nazwa klucza dostępu
albo „Kod z e-maila”), katalog startowy (także przy odmowie), czas trwania, powód i kod wyjścia. Treści sesji nie zapisuje nic.

**Samouczek.** Grupy: poruszanie się, pliki, kosz, procesy, usługi systemd, dzienniki, dyski, sieć, Docker, Caddy i skróty klawiszowe. Kliknięcie polecenia wstawia je do terminala bez
Entera (znacznik „zmienia” oznacza polecenia zmieniające stan). Grupa „Na tym serwerze” bierze ze stanu serwera usługi z błędem, kontenery (z problemami najpierw), dyski zajęte w co najmniej
70 %, ścieżkę kosza (`kosz.sciezka`), tunele WireGuard (interfejsy ze stanu sieci, bez `wg`, którego serwery nie mają) i usługę Caddy; sprawdzenie konfiguracji Caddy czyta konto, program i plik ustawień z jednostki danego serwera (`systemctl show`), tak jak akcja przeładowania Caddy; nazwy ze stanu są cytowane, a z znakami sterującymi pomijane.
**Klawiatura i schowek:** Ctrl+Shift+C / Ctrl+Insert kopiuje, Ctrl+Shift+V / Shift+Insert wkleja, przyciski „Kopiuj” i „Wklej”, klawisze pomocnicze (Esc, Tab, Ctrl+C, Ctrl+D, Ctrl+L, strzałki) dla telefonu.
**Polityka treści strony:** pakiet terminala ma własny skrót w `script-src`, a style xterm.js trafiają do arkuszy konstruowanych w cieniu DOM (`szablon/terminal/zrodlo/zbuduj.mjs` zamienia trzy
elementy `style` i jedno `setAttribute("style")` biblioteki; budowa przerywa się, gdy nowa wersja ma inne liczby tych miejsc).
**Caddy:** bez zmian. Gdyby zerwania połączeń zdarzały się przy bezczynności, dopisać `flush_interval -1` w `reverse_proxy` (dziś niepotrzebne, strumień ma znak życia co 15 s).
