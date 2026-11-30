// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { liczba, pobierz, tablica } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { adresSerwera, zmienParametryAdresu } from "../../common/routes.js";
import { createResource } from "../../common/resource-model.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../message/message.js";
import { confirmAction } from "../confirm/confirm.js";
import { resourceView } from "../resource-state/resource-state.js";
import { stanSerweraPoNazwie } from "../../common/for-areas.js";
import { dyskiPosortowane } from "../disks/disks.js";
import { problemUslugi, uslugi } from "../services/services.js";
import { problemKontenera } from "../containers/containers.js";
import { wylaczony } from "../../common/servers.js";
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
import { odswiezWidok } from "../../common/view-rendering.js";
import { pobierzZasob, wpisZasobu } from "../../common/config-resources-data.js";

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

/* Samouczek na klockach: każda grupa poleceń to zwijana `section` (pierwsza rozwinięta; stan zwinięcia pamięta klocek), polecenie to przycisk wstawiający tekst do terminala
   bez uruchamiania, a skróty klawiszowe to `fact-list`. Klasy `samouczek-polecenie`, `samouczek-etykieta` i `samouczek-znacznik` zostają dla przycisków poleceń. */
const SAMOUCZEK_ETYKIETY = { title: "Samouczek poleceń", shortcuts: "Skróty klawiszowe", changes: "zmienia", insertHint: "Wstawia polecenie do terminala bez uruchamiania. Uruchomisz je klawiszem Enter, po sprawdzeniu i poprawieniu nazw." };

function terminalSamouczek(ts, st) {
  const gotowy = terminalDziala(ts);
  const grupy = terminalGrupySamouczka(st).map((g) => section({ key: "samouczek-" + g.id, level: "h3", title: g.tytul, collapsible: true, collapsed: !terminalGrupaOtwarta(g.id, g.otwarta) },
    h("div", { klasa: "tutorial-pozycje", klucz: "pozycje|" + g.id }, g.pozycje.map((p, i) => h("button", {
      type: "button", klasa: "tutorial-polecenie", "data-samouczek": "command", klucz: "samouczek|" + g.id + "|" + i, "aria-disabled": gotowy ? null : "true", disabled: gotowy ? null : true,
      opis: SAMOUCZEK_ETYKIETY.insertHint,
      onclick: () => terminalWstaw(ts, p.polecenie),
    }, h("span", { klasa: "tutorial-etykieta", "data-samouczek": "label" }, p.etykieta, p.zmienia ? h("span", { klasa: "tutorial-znacznik", "data-samouczek": "tag" }, SAMOUCZEK_ETYKIETY.changes) : null), h("code", null, p.polecenie))))));
  grupy.push(section({ key: "samouczek-skroty", level: "h3", title: SAMOUCZEK_ETYKIETY.shortcuts, collapsible: true, collapsed: true },
    factList({ key: "samouczek-skroty", label: SAMOUCZEK_ETYKIETY.shortcuts, items: TERMINAL_SKROTY.map(([klawisze, opis], i) => ({ id: "skrot-" + i, label: h("kbd", null, klawisze), value: opis })) })));
  return h("section", { klasa: "tutorial", klucz: "samouczek", "data-widok": "samouczek", "aria-labelledby": "samouczek-naglowek" },
    h("h2", { klasa: "k-h3", id: "samouczek-naglowek" }, SAMOUCZEK_ETYKIETY.title),
    h("div", { klasa: "tutorial-lista", "data-samouczek": "list", klucz: "samouczek|lista" }, grupy));
}

/* Wybór konsoli dla nowego terminala: włączone konsole z modelu dostępów (GET /api/dostepy); wybór trafia do adresu (?konsola=) i do otwarcia terminala. */
function wyborKonsoli(t) {
  pobierzZasob("/api/dostepy", false);
  const d = wpisZasobu("/api/dostepy").dane;
  const konsole = d && Array.isArray(d.konsole) ? d.konsole.filter((k) => k.wlaczona) : [];
  return konsole.length < 2 ? [] : konsole;
}

/* Sesja terminala jako zasób (`Resource`): łączenie i wczytywanie pakietu to „loading”, wznawianie połączenia „refreshing”, działający terminal „ready”,
   błąd otwarcia „error” z „Spróbuj ponownie” (nowy terminal), zamknięty albo przejęty w innym oknie „empty” z następnym krokiem „Otwórz nowy terminal”. */
function terminalZasobSesji(ts, t) {
  const resource = createResource({ source: "manual" });
  resource.reload = () => { if (ts.pakiet === "blad") { ts.pakiet = null; odswiezWidok(); } else terminalNowy(t.serwer); };
  const [poziom, tekstStanu] = terminalPoziomStanu(ts);
  const dane = { poziom, tekstStanu, katalog: ts.katalog, konsola: ts.konsola, id: ts.id, komunikat: ts.komunikat };
  if (ts.pakiet === "blad") { resource.state = "error"; resource.error = { message: "Terminal się nie wczytał", code: null }; return resource; }
  if (ts.pakiet !== "gotowy") { resource.state = "loading"; return resource; }
  switch (ts.stan) {
    case "dziala": resource.data = dane; resource.state = "ready"; break;
    case "wznawianie": resource.data = dane; resource.state = "refreshing"; break;
    case "blad": resource.data = Object.assign({}, dane, { komunikat: null }); resource.state = "error"; resource.error = { message: (ts.komunikat || "terminal się nie otworzył").replace(/\.+$/, ""), code: null }; break;
    case "zamkniety": case "przejety": resource.data = dane; resource.state = "empty"; break;
    default: resource.state = ts.id && ts.stan === "laczenie" ? "refreshing" : "loading"; if (resource.state === "refreshing") resource.data = dane;
  }
  return resource;
}

function terminalStanSesji(dane) {
  return h("div", { klasa: "terminal-stan", klucz: "terminal-stan", rola: "status", "data-terminal": "state" }, plakietka(dane.poziom, dane.tekstStanu, null), dane.komunikat ? h("span", { klasa: "terminal-komunikat" }, dane.komunikat) : null,
    dane.katalog && dane.id ? h("span", { klasa: "terminal-komunikat", klucz: "terminal-katalog" }, "Katalog startowy: " + dane.katalog) : null,
    dane.konsola && dane.id ? h("span", { klasa: "terminal-komunikat", klucz: "terminal-konsola" }, "Konsola: " + dane.konsola) : null);
}

/* Akcje szkieletu: główna to „Kopiuj” (działający terminal) albo „Otwórz nowy terminal” (zamknięty); w „Więcej ▾” wklejanie, wybór konsoli, katalog domowy i zamknięcie przez okno potwierdzenia. */
function terminalAkcje(t, ts, zakonczony) {
  const konsole = zakonczony ? wyborKonsoli(t) : [];
  const wiecej = [];
  if (ts.pakiet === "gotowy") wiecej.push({ id: "terminal-paste", label: "Wklej", disabled: !terminalDziala(ts), reason: "Terminal jeszcze nie działa.", onclick: () => terminalWklej(ts), opis: "Wkleja do terminala tekst ze schowka (Ctrl+Shift+V)." });
  for (const k of konsole) wiecej.push({ id: "terminal-console-" + k.id, label: "Konsola: " + k.etykieta, onclick: () => { zmienParametryAdresu({ konsola: k.id }); terminalNowy(t.serwer); }, opis: "Otwiera nowy terminal z konsolą " + k.etykieta + " (" + k.polecenie.join(" ") + ")." });
  if (zakonczony && t.parametry && t.parametry.katalog) wiecej.push({ id: "terminal-home", label: "Otwórz w katalogu domowym", onclick: () => { zmienParametryAdresu({ katalog: null }); terminalNowy(t.serwer); }, opis: "Otwiera nową powłokę w katalogu domowym konta zamiast w katalogu z odnośnika." });
  if (!zakonczony && ts.id) wiecej.push({ id: "terminal-close", label: "Zamknij terminal", danger: true, onclick: () => terminalZamknijZPotwierdzeniem(ts, t), opis: "Kończy powłokę i wszystkie procesy uruchomione w tym terminalu." });
  const main = zakonczony
    ? { id: "terminal-new", label: "Nowy terminal", ikona: "plus", onclick: () => terminalNowy(t.serwer), opis: "Otwiera nową powłokę na tym serwerze." }
    : { id: "terminal-copy", label: "Kopiuj", disabled: !ts.instancja, reason: "Terminal jeszcze się nie wczytał.", onclick: () => terminalKopiuj(ts), opis: "Kopiuje do schowka tekst zaznaczony w terminalu (Ctrl+Shift+C)." };
  return { main, more: wiecej };
}

function terminalZamknijZPotwierdzeniem(ts, t) {
  return confirmAction({
    verb: "Zamknij terminal", title: "Zamknąć terminal?", target: t.serwer, danger: true,
    risk: { level: "wysokie", reason: "Kończy powłokę i wszystkie programy uruchomione w tym terminalu (także długie zadania)." },
    reversible: { value: "no", note: "Zamkniętego terminala nie da się wznowić; otworzysz nowy, bez poprzedniego ekranu." },
    facts: [["Serwer", t.serwer], ["Katalog startowy", ts.katalog]],
  }).then((ok) => { if (ok) terminalZamknijNaZyczenie(ts); return ok; });
}

export function widokTerminal(t) {
  const baza = { tytul: "Terminal · " + t.serwer, kicker: topicLabelOfState(t), h1: "Terminal", lead: null };
  if (!terminalDostepny()) return Object.assign(baza, { tresc: [komunikat("info", "Terminal jest dostępny po zalogowaniu, gdy strona ma połączenie z usługą diagnostyki.")], refresh: false, freshness: false });
  const wpis = pobierz(app.stan, "serwery", t.serwer);
  if (t.serwer !== app.stan.serwer_akcji && wylaczony(wpis)) {
    return Object.assign(baza, { tresc: [komunikat("info", "Serwer " + t.serwer + " jest oznaczony jako wyłączony, więc terminal jest niedostępny.", h("p", null, h("a", { href: adresSerwera(t.serwer) }, "Wróć do serwera")))], refresh: false, freshness: false });
  }
  przygotujTerminal(t);
  const ts = terminalSerwera(t.serwer);
  const st = stanSerweraPoNazwie(t.serwer);
  baza.lead = "Konsola na serwerze " + t.serwer + ", na koncie z ekranu Dostępy. Polecenia działają od razu. Terminal zamyka się po 60 minutach bez wpisywania i bez wyjścia programu (długie zadania mogą działać), po 12 godzinach i po wylogowaniu.";
  if (!ts) return Object.assign(baza, { tresc: [], refresh: false, freshness: false });
  const zakonczony = ts.stan === "zamkniety" || ts.stan === "blad" || ts.stan === "przejety";
  const zasob = terminalZasobSesji(ts, t);
  // ⟳ szkieletu ponawia połączenie tylko wtedy, gdy terminal się nie otworzył albo nie wczytał; działający terminal nie ma czego odczytywać od nowa.
  Object.assign(baza, { actions: terminalAkcje(t, ts, zakonczony), refresh: zasob.state === "error" ? () => zasob.reload() : false, freshness: false });
  const pasek = h("div", { klasa: "terminal-pasek", klucz: "terminal-pasek", "data-terminal": "bar" },
    resourceView(zasob, { key: "terminal", what: "stanu terminala", emptyWhat: "działającego terminala", height: 80, onRetry: () => zasob.reload(), nextStep: { label: "Otwórz nowy terminal", onclick: () => terminalNowy(t.serwer) }, render: terminalStanSesji }),
    zasob.state === "empty" ? terminalStanSesji(zasob.data) : null);
  const klawisze = h("div", { klasa: "terminal-klawisze", "data-terminal": "keys", klucz: "terminal-klawisze", rola: "group", "aria-label": "Klawisze pomocnicze" }, TERMINAL_KLAWISZE.map(([nazwa, kod, opis]) => h("button", {
    type: "button", klasa: "button terminal-przycisk button-obrys button-maly", klucz: "klawisz|" + nazwa, disabled: terminalDziala(ts) ? null : true, opis, "data-akcja": "terminal-key",
    onclick: () => { ts.instancja.wyslij(kod); ts.instancja.fokus(); },
  }, nazwa)));
  const gospodarz = ts.pakiet === "gotowy"
    ? h("div", { id: "terminal-gospodarz", klasa: "terminal-gospodarz", klucz: "terminal-gospodarz|" + t.serwer, rola: "group", "aria-label": "Terminal serwera " + t.serwer, "data-bez-dzieci": "" })
    : null;
  return Object.assign(baza, {
    tresc: [h("div", { klasa: "terminal-uklad", klucz: "terminal-uklad", "data-terminal": "page" },
      h("div", { klasa: "terminal-glowne", klucz: "terminal-glowne" }, terminalInnyKatalog(t, ts), pasek, gospodarz, klawisze),
      terminalSamouczek(ts, st))],
  });
}
