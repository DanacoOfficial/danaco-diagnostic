import { app } from "../../wspolne/stale.js";
import { liczba, pobierz, tablica } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { adresSerwera, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../komunikat/komunikat.js";
import { stanSerweraPoNazwie } from "../../wspolne/dla-obszarow.js";
import { dyskiPosortowane } from "../dyski/dyski.js";
import { problemUslugi, uslugi } from "../uslugi/uslugi.js";
import { problemKontenera } from "../kontenery/kontenery.js";
import { wylaczony } from "../../wspolne/serwery.js";
import {
  TERMINALE,
  TERMINAL_KLAWISZE,
  TERMINAL_SKROTY,
  przygotujTerminal,
  terminalCytuj,
  terminalDostepny,
  terminalDziala,
  terminalInnyKatalog,
  terminalKopiuj,
  terminalNowy,
  terminalPoziomStanu,
  terminalSerwera,
  terminalWklej,
  terminalWstaw,
  terminalZamknijNaZyczenie,
} from "../terminal/terminal.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { pobierzZasob, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";

/* ---------- Samouczek: polecenia ogólne i właściwe dla serwera (widok w pakiecie „terminal”) ---------- */
function terminalPolecenieSerwera(st) {
  const pozycje = [];
  if (!st) return pozycje;
  for (const u of uslugi(st).filter(problemUslugi).slice(0, 4)) {
    const j = terminalCytuj(u.jednostka);
    if (!j) continue;
    pozycje.push({ etykieta: "Stan: " + u.jednostka, polecenie: "systemctl status " + j + " --no-pager" });
    pozycje.push({ etykieta: "Dziennik: " + u.jednostka, polecenie: "journalctl -u " + j + " -n 100 --no-pager" });
    pozycje.push({ etykieta: "Uruchom ponownie: " + u.jednostka, polecenie: "sudo systemctl restart " + j, zmienia: true });
  }
  const kontenery = tablica(pobierz(st, "kontenery", "lista")).filter((c) => c && typeof c.nazwa === "string");
  const wybrane = kontenery.filter(problemKontenera).concat(kontenery.filter((c) => !problemKontenera(c))).slice(0, 4);
  for (const c of wybrane) {
    const nazwa = terminalCytuj(c.nazwa);
    if (!nazwa) continue;
    pozycje.push({ etykieta: "Dziennik kontenera: " + c.nazwa, polecenie: "docker logs --tail 100 " + nazwa });
    if (problemKontenera(c)) pozycje.push({ etykieta: "Uruchom ponownie kontener: " + c.nazwa, polecenie: "docker restart " + nazwa, zmienia: true });
  }
  for (const d of dyskiPosortowane(st).filter((x) => Number.isFinite(x.uzycie_proc) && x.uzycie_proc >= 70).slice(0, 3)) {
    const punkt = terminalCytuj(d.punkt);
    if (punkt) pozycje.push({ etykieta: "Największe katalogi w " + d.punkt + " (" + liczba(d.uzycie_proc, 0) + "%)", polecenie: "sudo du -xh --max-depth=1 " + punkt + " | sort -h | tail -15" });
  }
  return pozycje;
}

function terminalSprawdzenieCaddy(jednostka) {
  // Program i plik ustawień pochodzą z jednostki, a konto bez wpisu `User` to root, tak jak w akcji przeładowania Caddy.
  const konto = "$(systemctl show -p User --value " + jednostka + " | sed 's/^$/root/')";
  const wycinek = (wzor) => "$(systemctl show -p ExecStart --value " + jednostka + " | sed 's/" + wzor + "/\\1/')";
  return "sudo -u \"" + konto + "\" \"" + wycinek(".*path=\\([^ ]*\\) ;.*") + "\" validate --config \"" + wycinek(".*--config \\([^ ]*\\).*") + "\"";
}

function terminalGrupySamouczka(st) {
  const koszOk = !!(st && st.kosz && st.kosz.dostepne !== false);
  const sciezkaKosza = koszOk ? terminalCytuj(st.kosz.sciezka) : null;
  const kontenerySa = !!(st && st.kontenery && st.kontenery.dostepne !== false);
  const tunele = tablica(pobierz(st, "siec", "interfejsy")).filter((i) => i && i.rola === "wireguard").map((i) => ({ etykieta: "Tunel WireGuard " + i.nazwa, polecenie: terminalCytuj(i.nazwa) ? "ip -br address show dev " + terminalCytuj(i.nazwa) : null })).filter((p) => p.polecenie);
  const caddy = st ? uslugi(st).find((u) => /^(danaco-)?caddy\.service$/.test(u.jednostka)) : null;
  const grupy = [];
  const naSerwerze = terminalPolecenieSerwera(st);
  if (naSerwerze.length) grupy.push({ id: "serwer", tytul: "Na tym serwerze", otwarta: true, pozycje: naSerwerze });
  grupy.push({ id: "ruch", tytul: "Poruszanie się", otwarta: !naSerwerze.length, pozycje: [
    { etykieta: "Gdzie jestem", polecenie: "pwd" }, { etykieta: "Zawartość katalogu", polecenie: "ls -lah" }, { etykieta: "Katalog domowy", polecenie: "cd ~" },
    { etykieta: "Katalog wyżej", polecenie: "cd .." }, { etykieta: "Poprzedni katalog", polecenie: "cd -" }, { etykieta: "Szukaj pliku po nazwie", polecenie: "find . -iname '*nazwa*'" },
    { etykieta: "Wyczyść ekran", polecenie: "clear" }] });
  grupy.push({ id: "pliki", tytul: "Pliki", pozycje: [
    { etykieta: "Początek pliku", polecenie: "head -n 30 plik" }, { etykieta: "Koniec pliku", polecenie: "tail -n 50 plik" }, { etykieta: "Śledź plik na bieżąco", polecenie: "tail -f plik" },
    { etykieta: "Przeglądaj plik", polecenie: "less plik" }, { etykieta: "Szukaj tekstu w plikach", polecenie: "grep -rn 'tekst' ." }, { etykieta: "Rozmiary w katalogu", polecenie: "du -sh * | sort -h" },
    { etykieta: "Szczegóły pliku", polecenie: "stat plik" }, { etykieta: "Kopiuj", polecenie: "cp -a źródło cel", zmienia: true }, { etykieta: "Przenieś lub zmień nazwę", polecenie: "mv źródło cel", zmienia: true },
    { etykieta: "Edytuj plik", polecenie: "nano plik", zmienia: true },
    { etykieta: koszOk ? "Usuń do kosza" : "Usuń na stałe", polecenie: "rm plik", zmienia: true },
    { etykieta: koszOk ? "Usuń katalog do kosza" : "Usuń katalog na stałe", polecenie: "rm -r katalog", zmienia: true }] });
  if (koszOk) {
    const pozycjeKosza = [];
    if (sciezkaKosza) {
      pozycjeKosza.push({ etykieta: "Zawartość kosza", polecenie: "ls -lat " + sciezkaKosza + " | head -20" });
      pozycjeKosza.push({ etykieta: "Rozmiar kosza", polecenie: "du -sh " + sciezkaKosza });
    }
    pozycjeKosza.push({ etykieta: "Usuń na stałe, z pominięciem kosza", polecenie: "sudo /usr/bin/rm -r katalog", zmienia: true });
    grupy.push({ id: "kosz", tytul: "Kosz (rm przenosi do kosza)", pozycje: pozycjeKosza });
  }
  grupy.push({ id: "procesy", tytul: "Procesy", pozycje: [
    { etykieta: "Największe procesy (pamięć)", polecenie: "ps aux --sort=-%mem | head -15" }, { etykieta: "Największe procesy (procesor)", polecenie: "ps aux --sort=-%cpu | head -15" },
    { etykieta: "Podgląd bieżący", polecenie: "htop" }, { etykieta: "Obciążenie serwera", polecenie: "uptime" }, { etykieta: "Znajdź proces po nazwie", polecenie: "pgrep -a nazwa" },
    { etykieta: "Zakończ proces", polecenie: "kill PID", zmienia: true }, { etykieta: "Zakończ proces siłą", polecenie: "kill -9 PID", zmienia: true }] });
  grupy.push({ id: "uslugi", tytul: "Usługi systemd", pozycje: [
    { etykieta: "Usługi z błędem", polecenie: "systemctl --failed" }, { etykieta: "Stan usługi", polecenie: "systemctl status nazwa.service --no-pager" }, { etykieta: "Plik jednostki", polecenie: "systemctl cat nazwa.service" },
    { etykieta: "Zadania zaplanowane", polecenie: "systemctl list-timers" }, { etykieta: "Uruchom ponownie usługę", polecenie: "sudo systemctl restart nazwa.service", zmienia: true },
    { etykieta: "Zatrzymaj usługę", polecenie: "sudo systemctl stop nazwa.service", zmienia: true }, { etykieta: "Uruchom usługę", polecenie: "sudo systemctl start nazwa.service", zmienia: true }] });
  grupy.push({ id: "dzienniki", tytul: "Dzienniki (journalctl)", pozycje: [
    { etykieta: "Dziennik usługi", polecenie: "journalctl -u nazwa.service -n 100 --no-pager" }, { etykieta: "Śledź dziennik usługi", polecenie: "journalctl -u nazwa.service -f" },
    { etykieta: "Błędy od uruchomienia", polecenie: "journalctl -p err -b --no-pager | tail -50" }, { etykieta: "Ostatnia godzina", polecenie: "journalctl --since '1 hour ago' --no-pager | tail -100" },
    { etykieta: "Rozmiar dziennika", polecenie: "journalctl --disk-usage" }] });
  grupy.push({ id: "dyski", tytul: "Dyski", pozycje: [
    { etykieta: "Zajęte miejsce", polecenie: "df -h" }, { etykieta: "Zajęte i-węzły", polecenie: "df -ih" }, { etykieta: "Urządzenia blokowe", polecenie: "lsblk" },
    { etykieta: "Największe katalogi", polecenie: "sudo du -xh --max-depth=1 / | sort -h | tail -15" }] });
  grupy.push({ id: "siec", tytul: "Sieć", pozycje: [
    { etykieta: "Adresy interfejsów", polecenie: "ip -br address" }, { etykieta: "Nasłuchujące porty", polecenie: "sudo ss -tulpn" }, { etykieta: "Trasy sieciowe", polecenie: "ip route" },
    { etykieta: "Sprawdź połączenie", polecenie: "ping -c 3 1.1.1.1" }, { etykieta: "Nagłówki strony", polecenie: "curl -sI https://adres" }, { etykieta: "Zapytanie DNS", polecenie: "dig +short domena" },
    { etykieta: "Reguły zapory", polecenie: "sudo ufw status numbered" }].concat(tunele) });
  if (kontenerySa) {
    grupy.push({ id: "docker", tytul: "Docker", pozycje: [
      { etykieta: "Działające kontenery", polecenie: "docker ps" }, { etykieta: "Wszystkie kontenery", polecenie: "docker ps -a" }, { etykieta: "Zużycie zasobów", polecenie: "docker stats --no-stream" },
      { etykieta: "Dziennik kontenera", polecenie: "docker logs --tail 100 nazwa" }, { etykieta: "Wejdź do kontenera", polecenie: "docker exec -it nazwa sh" },
      { etykieta: "Uruchom ponownie kontener", polecenie: "docker restart nazwa", zmienia: true }] });
  }
  if (caddy) {
    const jednostka = terminalCytuj(caddy.jednostka);
    grupy.push({ id: "caddy", tytul: "Caddy", pozycje: [
      { etykieta: "Sprawdź konfigurację (jak przed przeładowaniem w diagnostyce)", polecenie: terminalSprawdzenieCaddy(jednostka) }, { etykieta: "Pliki konfiguracji", polecenie: "ls -la /etc/caddy" },
      { etykieta: "Dziennik Caddy", polecenie: "journalctl -u " + jednostka + " -n 100 --no-pager" }, { etykieta: "Przeładuj konfigurację", polecenie: "sudo systemctl reload " + jednostka, zmienia: true }] });
  }
  return grupy;
}

function terminalGrupaOtwarta(idGrupy, domyslnie) {
  return idGrupy in TERMINALE.otwarte ? TERMINALE.otwarte[idGrupy] : !!domyslnie;
}

/* Samouczek (etap C8) na klockach: każda grupa poleceń to zwijana `section` (pierwsza rozwinięta; stan zwinięcia pamięta klocek), polecenie to przycisk wstawiający tekst do terminala
   bez uruchamiania, a skróty klawiszowe to `fact-list`. Klasy `samouczek-polecenie`, `samouczek-etykieta` i `samouczek-znacznik` zostają dla przycisków poleceń. */
const SAMOUCZEK_ETYKIETY = { title: "Samouczek poleceń", shortcuts: "Skróty klawiszowe", changes: "zmienia", insertHint: "Wstawia polecenie do terminala bez uruchamiania. Uruchomisz je klawiszem Enter, po sprawdzeniu i poprawieniu nazw." };

function terminalSamouczek(ts, st) {
  const gotowy = terminalDziala(ts);
  const grupy = terminalGrupySamouczka(st).map((g) => section({ key: "samouczek-" + g.id, level: "h3", title: g.tytul, collapsible: true, collapsed: !terminalGrupaOtwarta(g.id, g.otwarta) },
    h("div", { klasa: "samouczek-pozycje", klucz: "pozycje|" + g.id }, g.pozycje.map((p, i) => h("button", {
      type: "button", klasa: "samouczek-polecenie", klucz: "samouczek|" + g.id + "|" + i, "aria-disabled": gotowy ? null : "true", disabled: gotowy ? null : true,
      opis: SAMOUCZEK_ETYKIETY.insertHint,
      onclick: () => terminalWstaw(ts, p.polecenie),
    }, h("span", { klasa: "samouczek-etykieta" }, p.etykieta, p.zmienia ? h("span", { klasa: "samouczek-znacznik" }, SAMOUCZEK_ETYKIETY.changes) : null), h("code", null, p.polecenie))))));
  grupy.push(section({ key: "samouczek-skroty", level: "h3", title: SAMOUCZEK_ETYKIETY.shortcuts, collapsible: true, collapsed: true },
    factList({ key: "samouczek-skroty", label: SAMOUCZEK_ETYKIETY.shortcuts, items: TERMINAL_SKROTY.map(([klawisze, opis], i) => ({ id: "skrot-" + i, label: h("kbd", null, klawisze), value: opis })) })));
  return h("div", { klasa: "samouczek", klucz: "samouczek", "data-widok": "samouczek" },
    section({ key: "samouczek", title: SAMOUCZEK_ETYKIETY.title, subtitle: "Kliknięcie wstawia polecenie do terminala; uruchamia je dopiero Enter." }, h("div", { klasa: "samouczek-lista", klucz: "samouczek|lista" }, grupy)));
}

/* Wybór konsoli dla nowego terminala: włączone konsole z modelu dostępów (GET /api/dostepy); wybór trafia do adresu (?konsola=) i do otwarcia terminala. */
function wyborKonsoli(t) {
  pobierzZasob("/api/dostepy", false);
  const d = wpisZasobu("/api/dostepy").dane;
  const konsole = d && Array.isArray(d.konsole) ? d.konsole.filter((k) => k.wlaczona) : [];
  if (konsole.length < 2) return [];
  return konsole.map((k) => h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-obrys przycisk-maly", klucz: "konsola|" + k.id,
    opis: "Otwiera nowy terminal z konsolą " + k.etykieta + " (" + k.polecenie.join(" ") + ").", onclick: () => { zmienParametryAdresu({ konsola: k.id }); terminalNowy(t.serwer); } }, k.etykieta));
}

export function widokTerminal(t) {
  const baza = { tytul: "Terminal · " + t.serwer, kicker: t.serwer, h1: "Terminal", lead: null };
  if (!terminalDostepny()) return Object.assign(baza, { tresc: [komunikat("info", "Terminal jest dostępny po zalogowaniu, gdy strona ma połączenie z usługą diagnostyki.")] });
  const wpis = pobierz(app.stan, "serwery", t.serwer);
  if (t.serwer !== app.stan.serwer_akcji && wylaczony(wpis)) {
    return Object.assign(baza, { tresc: [komunikat("info", "Serwer " + t.serwer + " jest oznaczony jako wyłączony, więc terminal jest niedostępny.", h("p", null, h("a", { href: adresSerwera(t.serwer) }, "Wróć do serwera")))] });
  }
  przygotujTerminal(t);
  const ts = terminalSerwera(t.serwer);
  const st = stanSerweraPoNazwie(t.serwer);
  baza.lead = "Konsola na serwerze " + t.serwer + ", na koncie z ekranu Dostępy. Polecenia działają od razu. Terminal zamyka się po 60 minutach bez wpisywania i bez wyjścia programu (długie zadania mogą działać), po 12 godzinach i po wylogowaniu.";
  if (!ts) return Object.assign(baza, { tresc: [] });
  if (ts.pakiet === "blad") {
    return Object.assign(baza, { tresc: [komunikat("uwaga", "Terminal się nie wczytał.", h("p", { klasa: "przycisk-rzad terminal-rzad-przyciskow" },
      h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-maly", onclick: () => { ts.pakiet = null; odswiezWidok(); } }, "Spróbuj jeszcze raz")))] });
  }
  const [poziom, tekstStanu] = terminalPoziomStanu(ts);
  const zakonczony = ts.stan === "zamkniety" || ts.stan === "blad" || ts.stan === "przejety";
  const pasek = h("div", { klasa: "terminal-pasek", klucz: "terminal-pasek" },
    h("div", { klasa: "terminal-stan", klucz: "terminal-stan", rola: "status" }, plakietka(poziom, tekstStanu, null), ts.komunikat ? h("span", { klasa: "terminal-komunikat" }, ts.komunikat) : null,
      ts.katalog && ts.id ? h("span", { klasa: "terminal-komunikat", klucz: "terminal-katalog" }, "Katalog startowy: " + ts.katalog) : null,
      ts.konsola && ts.id ? h("span", { klasa: "terminal-komunikat", klucz: "terminal-konsola" }, "Konsola: " + ts.konsola) : null),
    h("div", { klasa: "przycisk-rzad terminal-rzad-przyciskow", klucz: "terminal-przyciski" },
      h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-obrys przycisk-maly", disabled: ts.instancja ? null : true, opis: "Kopiuje do schowka tekst zaznaczony w terminalu (Ctrl+Shift+C).", onclick: () => terminalKopiuj(ts) }, "Kopiuj"),
      h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-obrys przycisk-maly", disabled: terminalDziala(ts) ? null : true, opis: "Wkleja do terminala tekst ze schowka (Ctrl+Shift+V).", onclick: () => terminalWklej(ts) }, "Wklej"),
      zakonczony
        ? h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-maly", opis: "Otwiera nową powłokę na tym serwerze.", onclick: () => terminalNowy(t.serwer) }, "Otwórz nowy terminal")
        : null,
      ...(zakonczony ? wyborKonsoli(t) : []),
      zakonczony && t.parametry && t.parametry.katalog
        ? h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-obrys przycisk-maly", opis: "Otwiera nową powłokę w katalogu domowym konta zamiast w katalogu z odnośnika.", onclick: () => { zmienParametryAdresu({ katalog: null }); terminalNowy(t.serwer); } }, "Otwórz w katalogu domowym")
        : null,
      zakonczony ? null
        : h("button", { type: "button", klasa: "przycisk terminal-przycisk przycisk-obrys przycisk-maly", disabled: ts.id ? null : true, opis: "Kończy powłokę i wszystkie procesy uruchomione w tym terminalu.", onclick: () => terminalZamknijNaZyczenie(ts) }, "Zamknij terminal")));
  const klawisze = h("div", { klasa: "terminal-klawisze", klucz: "terminal-klawisze", rola: "group", "aria-label": "Klawisze pomocnicze" }, TERMINAL_KLAWISZE.map(([nazwa, kod, opis]) => h("button", {
    type: "button", klasa: "przycisk terminal-przycisk przycisk-obrys przycisk-maly", klucz: "klawisz|" + nazwa, disabled: terminalDziala(ts) ? null : true, opis,
    onclick: () => { ts.instancja.wyslij(kod); ts.instancja.fokus(); },
  }, nazwa)));
  const gospodarz = ts.pakiet === "gotowy"
    ? h("div", { id: "terminal-gospodarz", klasa: "terminal-gospodarz", klucz: "terminal-gospodarz|" + t.serwer, rola: "group", "aria-label": "Terminal serwera " + t.serwer, "data-bez-dzieci": "" })
    : h("p", { klasa: "ladowanie", rola: "status", klucz: "terminal-laduje" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję terminal…");
  return Object.assign(baza, {
    tresc: [h("div", { klasa: "terminal-uklad", klucz: "terminal-uklad" },
      h("div", { klasa: "terminal-glowne", klucz: "terminal-glowne" }, terminalInnyKatalog(t, ts), pasek, gospodarz, klawisze),
      terminalSamouczek(ts, st))],
  });
}
