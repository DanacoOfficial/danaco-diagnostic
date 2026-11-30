// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { bajty, dataGodzina, liczba, liczbaLub, pierwszaWielka, tablica, wiek, wiekOd } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { ukryjDymek } from "../tooltip/tooltip.js";
import { OPISY } from "../../common/descriptions.js";
import { powodBlokadyNapraw } from "../button/button.js";
import { powiadom } from "../notification/notification.js";
import { ETYKIETY_RYZYKA, ryzykoPlakietka } from "../../common/for-areas.js";
import { odswiezZywotnoscProcesow, ryzykoProcesu } from "../processes/processes.js";
import { DZIALANIA_USLUG, STANY_USLUG, ryzykoUslugi } from "../services/services.js";
import { kontenery } from "../containers/containers.js";
import { maszynyStrefy, ryzykoMaszyny, strefy } from "../vms/vms.js";
import { sesjeClaude } from "../code-cli-sessions/code-cli-sessions.js";
import { pobierzDostepGdyPotrzebny } from "../access/access.js";
import { pobierzObszarZarzadzania } from "../../common/management.js";
import { wylogujLokalnie } from "../login/login.js";
import { cyklTeraz, oznaczProcesZakonczony, zadanieJson } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";

/* ---------- Konteksty napraw: opisy, ryzyko, możliwość cofnięcia ---------- */
export function liczbaDzialajacych(st) {
  const maszyny = strefy(st || {}).reduce((suma, z) => suma + maszynyStrefy(z).filter((m) => m.stan !== "zatrzymana").length, 0);
  const sesje = sesjeClaude(st || {}).length;
  const kont = kontenery(st || {}).filter((k) => k.stan === "dziala").length;
  return { maszyny, sesje, kontenery: kont };
}

export function kontekstZakonczProces(p, serwer, nadrzedny) {
  const ryzyko = ryzykoProcesu(p);
  const g = typeof p.grupa === "string" ? p.grupa : "";
  const wUsludze = g.endsWith(".service") || g.startsWith("kontener ");
  const fakty = [
    ["Serwer", serwer],
    [nadrzedny ? "Program nadrzędny zakończonego procesu" : "Proces", p.nazwa + " (PID " + p.pid + ")"],
    ["Użytkownik", p.uzytkownik],
    ["Należy do", p.grupa],
    ["Pamięć", bajty(p.pamiec_b)],
    ["Działa od", p.od ? dataGodzina(p.od) + " (" + (wiekOd(p.od) || "krótko") + ")" : null],
    ["Polecenie", p.polecenie, "mono"],
  ];
  const coSieStanie = [];
  if (nadrzedny) coSieStanie.push("Zakończony proces zniknie z listy dopiero wtedy, gdy zakończy się jego program nadrzędny: " + p.nazwa + " (PID " + p.pid + ").");
  coSieStanie.push("Najpierw system poprosi proces " + p.nazwa + " (PID " + p.pid + ") o zamknięcie. Jeśli po 10 sekundach nadal działa, zostanie zakończony siłą.");
  if (p.skutek) coSieStanie.push(p.skutek);
  return {
    serwer, akcja: "zakoncz-proces", cel: { pid: p.pid, start: p.start }, tytul: nadrzedny ? "Zakończyć program nadrzędny?" : (p.krytyczny ? "Zakończyć krytyczny proces?" : "Zakończyć proces?"), przycisk: "Zakończ",
    krytyczne: p.krytyczny && p.skutek ? p.skutek : null,
    fakty, coSieStanie, ryzyko,
    cofniecie: "Nie. Zakończonego procesu nie da się przywrócić, a jego niezapisane dane przepadną." + (wUsludze ? " Jeśli proces należy do usługi albo kontenera, system może uruchomić go ponownie sam, ale zależy to od ustawień tej usługi." : ""),
    ostrzezenia: [],
  };
}

export function kontekstAkcjiUslugi(akcja, u, serwer) {
  const m = STANY_USLUG[u.stan] || ["neutralna", String(u.stan)];
  const d = DZIALANIA_USLUG[akcja];
  const opisy = {
    "restart-uslugi": {
      coSieStanie: ["Usługa " + u.jednostka + " zostanie zatrzymana i uruchomiona od nowa.", "Przez kilka sekund usługa nie będzie odpowiadać, a trwające połączenia zostaną przerwane."],
      cofniecie: "Ponownego uruchomienia nie da się wycofać, ale zwykle nie ma takiej potrzeby: usługa wraca do normalnej pracy. Dane zapisane na dysku zostają, a niezapisane dane w pamięci usługi przepadają.",
    },
    "zatrzymaj-usluge": {
      coSieStanie: ["Usługa " + u.jednostka + " zostanie zatrzymana.", "Do czasu ręcznego uruchomienia nie będzie działać, a trwające połączenia zostaną przerwane."],
      cofniecie: "Tak: usługę można uruchomić z powrotem. Dane zapisane na dysku zostają, a niezapisane dane w pamięci usługi przepadają.",
    },
    "uruchom-usluge": { coSieStanie: ["Usługa " + u.jednostka + " zostanie uruchomiona."], cofniecie: "Tak: usługę można zatrzymać z powrotem tym samym przyciskiem." },
    "wlacz-usluge-przy-starcie": { coSieStanie: ["Usługa " + u.jednostka + " będzie uruchamiać się sama po każdym uruchomieniu serwera.", "To, czy działa teraz, się nie zmienia."], cofniecie: "Tak: uruchamianie przy starcie można wyłączyć z powrotem." },
    "wylacz-usluge-przy-starcie": { coSieStanie: ["Usługa " + u.jednostka + " nie będzie uruchamiać się po uruchomieniu serwera.", "To, czy działa teraz, się nie zmienia."], cofniecie: "Tak: uruchamianie przy starcie można włączyć z powrotem." },
  }[akcja];
  const ostrzezenia = [];
  if (u.jednostka === "danaco-diagnostic.service" && akcja === "restart-uslugi") ostrzezenia.push("To usługa tej strony. Strona straci połączenie na kilka sekund i połączy się sama.");
  return {
    serwer, akcja, cel: { jednostka: u.jednostka }, tytul: d.tytul, przycisk: d.tekst,
    fakty: [["Serwer", serwer], ["Usługa", u.jednostka, "mono"], ["Opis", u.opis], ["Stan teraz", m[1]], ["W tym stanie od", u.od ? dataGodzina(u.od) + " (" + (wiekOd(u.od) || "krótko") + ")" : null], ["Samoczynne ponowne uruchomienia", String(liczbaLub(u.restarty, 0))]],
    coSieStanie: opisy.coSieStanie, ryzyko: ryzykoUslugi(u, akcja), cofniecie: opisy.cofniecie, ostrzezenia,
  };
}

export function kontekstZatrzymajMaszyne(strefa, x, serwer) {
  const ostrzezenia = [];
  if (x.sesja && !x.podejrzenie_zawieszenia) ostrzezenia.push("Na maszynie trwa sesja. Jeśli ktoś w niej pracuje, pobierz wyniki przed zatrzymaniem.");
  return {
    serwer, akcja: "zatrzymaj-maszyne", cel: { strefa: strefa.strefa, gniazdo: x.gniazdo }, tytul: "Zatrzymać maszynę wirtualną?", przycisk: "Zatrzymaj maszynę",
    fakty: [["Serwer", serwer], ["Strefa", strefa.strefa], ["Gniazdo", String(x.gniazdo)], ["Sesja", x.sesja, "mono"], ["Uruchomił", x.wlasciciel], ["Rola", x.rola], ["Działa od", x.od ? dataGodzina(x.od) + " (" + (wiekOd(x.od) || "krótko") + ")" : null]],
    coSieStanie: ["Maszyna w gnieździe " + x.gniazdo + " strefy " + strefa.strefa + " zostanie zatrzymana siłą.", "Sesja maszyny i wszystko, co w niej zostało, zniknie. Każda następna sesja startuje od czystego stanu."],
    ryzyko: ryzykoMaszyny(x),
    cofniecie: "Nie. Zawartości zatrzymanej maszyny nie da się odzyskać. Nową maszynę można uruchomić od początku.",
    ostrzezenia,
  };
}

/* ---------- Okno potwierdzenia naprawy ---------- */
const PREFIKS_KRYTYCZNEGO = "Obiekt krytyczny dla serwera. ";
export const oknoAkcji = id("okno-akcji");

export const OKNO = { kontekst: null, odpowiedz: null, zajete: false, wywolujacy: null, odliczanie: 0, wygasaO: 0, numer: 0 };

export const KOMUNIKATY_BLEDOW = {
  "terminal-limit": "Działa już najwyższa dopuszczalna liczba terminali. Zamknij któryś i spróbuj jeszcze raz.",
  "terminal-nieznany": "Tego terminala już nie ma. Otwórz nowy.",
  "terminal-zamkniety": "Terminal jest już zamknięty.",
  "terminal-zajety": "Terminal nie przyjmuje znaków. Poczekaj chwilę albo zamknij go i otwórz nowy.",
  "terminal-niedostepny": "Nie udało się uruchomić terminala na tym serwerze.",
  "serwer-wylaczony": "Ten serwer jest oznaczony jako wyłączony, więc terminal jest niedostępny.",
  "zle-haslo": "Hasło jest nieprawidłowe. Wpisz je jeszcze raz.",
  "haslo-nieustawione": "Hasło właściciela nie jest jeszcze ustawione na serwerze.",
  "haslo-wymagane": "Ta zmiana dotyka straży krytycznej, więc wymaga ponownego podania hasła Danaco Official. Otwórz zapis jeszcze raz i wpisz hasło.",
  "za-duzo-prob": "Było za dużo błędnych prób wpisania hasła, więc naprawy są chwilowo zablokowane.",
  "haslo-zablokowane": "Logowanie jest zablokowane po 5 błędnych hasłach. Ustaw nowe hasło linkiem z e-maila albo przez „Nie pamiętam hasła”.",
  "bilet-niewazny": "Link do zmiany hasła wygasł albo został już użyty. Wybierz „Nie pamiętam hasła”.",
  "token-niewazny": "Czas na potwierdzenie minął albo to potwierdzenie zostało już użyte. Otwórz naprawę jeszcze raz.",
  "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
  "cel-niedozwolony": "Tej naprawy nie można wykonać dla wybranej pozycji.",
  "cel-zmienil-sie": "Od otwarcia okna stan serwera się zmienił i ta pozycja nie spełnia już warunków. Odśwież stronę i sprawdź listę.",
  "akcja-nieznana": "Usługa nie zna takiej naprawy. Odśwież stronę.",
  "serwer-nieznany": "Usługa nie zna takiego serwera. Odśwież stronę.",
  "serwer-niedostepny": "Serwer, którego dotyczy naprawa, nie odpowiada.",
  "zadanie-nieznane": "Takiego zadania nie ma już na serwerze. Odśwież stronę i sprawdź listę.",
  "akcje-niedostepne": "Usługa nie przyjmuje teraz napraw.",
  "blad-wykonania": "Naprawa nie powiodła się.",
  "zle-zadanie": "Usługa nie zrozumiała żądania strony. Odśwież stronę.",
  "zrodlo-niedozwolone": "Usługa nie przyjmuje napraw z tego miejsca. Otwórz stronę z adresu usługi albo z komputera w sieci prywatnej.",
};

export async function zadanieUslugi(sciezka, cialo, limit) {
  if (!app.adres) return { status: 0, dane: null, siec: false };
  return zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: limit || CZAS.limitStan });
}

function minutySekundy(s0) {
  const c = Math.max(0, Math.floor(s0));
  return Math.floor(c / 60) + ":" + String(c % 60).padStart(2, "0");
}

function zatrzymajOdliczanie() {
  clearInterval(OKNO.odliczanie);
  OKNO.odliczanie = 0;
}

function zamknijOkno() {
  if (OKNO.zajete) return;
  if (oknoAkcji.open) oknoAkcji.close();
}

function przyciskZamknieciaOkna() {
  return h("button", { type: "button", klasa: "button-ikona", "aria-label": "Zamknij okno", opis: OPISY.przyciski.zamknij, onclick: zamknijOkno }, ikona("zamknij"));
}

function wierszOceny(nazwa, tresc, klucz) {
  return h("div", { klasa: "repair-window-ocena-wiersz", klucz }, h("dt", null, nazwa), h("dd", null, tresc));
}

function poziomRyzyka(odp, kontekst) {
  return odp && typeof odp.ryzyko === "string" && ETYKIETY_RYZYKA[odp.ryzyko] ? odp.ryzyko : kontekst.ryzyko.poziom;
}

const ETYKIETY_ODWRACALNOSCI = { nie: "Nie", czesciowo: "Częściowo", tak: "Tak" };

const ETYKIETY_SZCZEGOLOW = {
  dostepne_przed_b: "Pamięć dostępna przed", dostepne_po_b: "Pamięć dostępna po", podreczna_przed_b: "Pamięć podręczna przed", podreczna_po_b: "Pamięć podręczna po",
  sygnal: "Sposób zakończenia", czas_s: "Czas", jednostka: "Usługa", stan: "Stan po zmianie", pod_stan: "Stan szczegółowy", strefa: "Strefa", gniazdo: "Gniazdo", za_s: "Ponowne uruchomienie za",
  commit: "Zatwierdzenie", zlozono: "Złożono konfigurację", opublikowano: "Wypchnięto do repozytorium", powod: "Powód", komunikat_skladania: "Wynik składania", skladanie: "Wynik składania", wersja: "Wersja",
  grupy: "Grupy", zakonczone: "Zakończone procesy", po_prosbie: "Po prośbie o zakończenie", silowo: "Zakończone siłą", nadal_dzialaja: "Nadal działają", pominiete: "Pominięte", naprawione: "Naprawione połączenia", bez_poprawy: "Bez poprawy",
};

const OPISY_SYGNALOW = { SIGTERM: "prośba o zamknięcie", SIGKILL: "wymuszone zakończenie" };

const NAZWY_STANOW_SYSTEMD = {
  active: "działa", reloading: "przeładowuje ustawienia", activating: "uruchamia się", deactivating: "zatrzymuje się", inactive: "zatrzymana", failed: "zatrzymana z błędem",
  running: "pracuje", exited: "wykonała zadanie i pozostaje włączona", listening: "czeka na połączenia", waiting: "czeka", start: "uruchamia się", dead: "zatrzymana",
};

function wartoscSzczegolu(klucz, v) {
  if (typeof v === "boolean") return v ? "tak" : "nie";
  if (klucz === "sygnal") return v ? (OPISY_SYGNALOW[v] || String(v)) : "proces zakończył się sam";
  if (klucz === "stan" || klucz === "pod_stan") return NAZWY_STANOW_SYSTEMD[v] || null;
  if (klucz.endsWith("_b") && Number.isFinite(v)) return bajty(v);
  if (klucz.endsWith("_s") && Number.isFinite(v)) return v < 60 ? liczba(v, 1) + " s" : (wiek(v) || String(v));
  return String(v);
}

function naglowekOkna(tytul) {
  const k = OKNO.kontekst;
  return h("div", { klasa: "window-naglowek" },
    h("div", null, h("p", { klasa: "k-kicker" }, (k && k.kicker || "Naprawa") + " · " + (k ? k.serwer : "")), h("h2", { id: "okno-akcji-tytul" }, tytul)),
    przyciskZamknieciaOkna());
}

function rysujOkno(faza, dane) {
  const k = OKNO.kontekst;
  const odp = OKNO.odpowiedz;
  zatrzymajOdliczanie();
  oknoAkcji.setAttribute("aria-busy", faza === "przygotowanie" || faza === "wykonywanie" ? "true" : "false");
  const tytulFazy = { sukces: k.tytulSukcesu || "Naprawa wykonana", blad: k.tytulBledu || "Naprawa się nie udała", wygaslo: "Czas na potwierdzenie minął", zakonczony: "Proces już się zakończył" }[faza] || k.tytul;
  const naglowek = naglowekOkna(tytulFazy);
  let tresc;
  let stopka;
  if (faza === "przygotowanie") {
    tresc = h("div", { klasa: "window-tresc" }, h("p", { klasa: "loading", rola: "status" }, h("span", { klasa: "loading-kolko" }), "Przygotowuję naprawę i opisuję jej skutki…"));
    stopka = h("div", { klasa: "window-stopka" }, h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: zamknijOkno, opis: OPISY.przyciski.anuluj }, "Anuluj"));
  } else if (faza === "gotowe") {
    const poziom = poziomRyzyka(odp, k);
    const opisRyzyka = odp && typeof odp.ryzyko_opis === "string" && odp.ryzyko_opis.includes("—") ? odp.ryzyko_opis.replace(/^[^—]*—\s*/, "") : null;
    const powodRyzyka = opisRyzyka ? pierwszaWielka(opisRyzyka) : (odp && odp.ryzyko === poziom ? "Ocena usługi diagnostyki." : k.ryzyko.powod);
    const cofniecie = odp && typeof odp.cofniecie === "string" && odp.cofniecie ? odp.cofniecie : k.cofniecie;
    const odwracalne = odp ? ETYKIETY_ODWRACALNOSCI[odp.odwracalne] : null;
    const krytyczne = odp && typeof odp.krytyczne === "string" && odp.krytyczne ? odp.krytyczne : (typeof k.krytyczne === "string" && k.krytyczne ? k.krytyczne : null);
    const zSerwera = tablica(odp && odp.ostrzezenia).filter((x) => typeof x === "string" && x && !(krytyczne && x.startsWith(PREFIKS_KRYTYCZNEGO)));
    const coSieStanie = zSerwera.length ? zSerwera : k.coSieStanie;
    const ostrzezenia = (zSerwera.length ? [] : k.ostrzezenia).concat(k.dodatkowe || []);
    const faktySerwera = tablica(odp && odp.szczegoly).filter((x) => x && typeof x.etykieta === "string" && x.etykieta !== "Serwer" && x.wartosc !== null && x.wartosc !== undefined);
    const fakty = faktySerwera.length
      ? [["Serwer", k.serwer]].concat(faktySerwera.map((x) => [x.etykieta, String(x.wartosc), x.etykieta === "Polecenie" ? "mono" : null]))
      : k.fakty;
    const klasaPrzycisku = poziom === "niskie" ? null : "button-niebezpieczny";
    const pytanie = odp && typeof odp.opis === "string" && odp.opis ? odp.opis : null;
    const formularz = h("form", { id: "formularz-akcji", novalidate: true, autocomplete: "off", onsubmit: (e) => { e.preventDefault(); wykonajAkcje(); } },
      h("div", { klasa: "window-tresc" },
        pytanie ? h("p", { klasa: "window-pytanie-w-tresci" }, h("strong", null, pytanie)) : null,
        krytyczne ? h("p", { klasa: "repair-window-krytyczne", klucz: "okno-krytyczne", rola: "alert" }, ikona("krytyczne"), h("span", null, h("strong", null, PREFIKS_KRYTYCZNEGO), krytyczne)) : null,
        h("dl", { klasa: "window-fakty" }, fakty.filter((f) => f[1] !== null && f[1] !== undefined && f[1] !== "").map((f) => [h("dt", { klucz: "fakt|" + f[0] + "|t" }, f[0]), h("dd", { klasa: f[2] === "mono" ? "mono window-mono" : null, klucz: "fakt|" + f[0] + "|d" }, f[1])])),
        h("dl", { klasa: "repair-window-ocena-akcji" },
          wierszOceny("Co się stanie", coSieStanie.map((t) => h("p", null, t)), "co"),
          wierszOceny("Ryzyko", [ryzykoPlakietka(poziom), h("p", null, powodRyzyka)], "ryzyko"),
          wierszOceny("Czy można cofnąć", h("p", null, odwracalne ? [h("strong", null, odwracalne + ". "), cofniecie] : cofniecie), "cofniecie")),
        ostrzezenia.length ? h("ul", { klasa: "repair-window-lista-ostrzezen" }, ostrzezenia.map((t) => h("li", null, ikona("uwaga"), h("span", null, t)))) : null,
        odp && odp.wymaga_hasla === true ? h("div", { klasa: "field repair-window-haslo", klucz: "okno-haslo" },
          h("label", { for: "okno-haslo" }, "Hasło Danaco Official (straż krytyczna)"),
          h("input", { type: "password", id: "okno-haslo", name: "haslo", autocomplete: "current-password", required: "", opis: "Ta zmiana dotyka straży krytycznej, więc wymaga ponownego podania hasła. Hasło nie jest nigdzie zapisywane." })) : null),
      h("div", { klasa: "window-stopka" },
        h("span", { klasa: "window-odliczanie", id: "okno-odliczanie" }),
        h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: zamknijOkno, opis: OPISY.przyciski.anuluj }, "Anuluj"),
        h("button", { type: "submit", klasa: ["button window-przycisk", klasaPrzycisku], id: "okno-wykonaj", opis: "Wykonuje naprawę na serwerze. Tego kroku nie da się cofnąć w razie pomyłki." }, k.przycisk)));
    oknoAkcji.replaceChildren(h("div", { klasa: "window-wnetrze" }, naglowek, formularz));
    OKNO.wygasaO = Date.now() + liczbaLub(odp && odp.wygasa_s, 120) * 1000;
    uruchomOdliczanie();
    return;
  } else if (faza === "wykonywanie") {
    tresc = h("div", { klasa: "window-tresc" }, h("p", { klasa: "loading", rola: "status" }, h("span", { klasa: "loading-kolko" }), "Wykonuję naprawę. To może potrwać do kilkunastu sekund…"));
    stopka = h("div", { klasa: "window-stopka" }, h("span", { klasa: "window-odliczanie" }, "Nie zamykaj tego okna, dopóki naprawa się nie skończy."));
  } else if (faza === "sukces") {
    const szczegoly = dane && dane.szczegoly && typeof dane.szczegoly === "object" && !Array.isArray(dane.szczegoly) ? dane.szczegoly : null;
    tresc = h("div", { klasa: "window-tresc" },
      h("p", { klasa: "window-sukces", rola: "status" }, ikona("ok"), h("span", null, dane && dane.komunikat ? dane.komunikat : "Naprawa została wykonana.")),
      szczegoly ? opisSzczegolow(szczegoly) : null,
      tablica(dane && dane.wiersze).length ? h("ul", { klasa: "help-proste" }, tablica(dane.wiersze).map((t) => h("li", null, String(t)))) : null,
      h("p", { klasa: "przyciszone" }, "Wpis o tej naprawie trafił do dziennika. Stan serwerów odświeży się za chwilę."),
      nastepneKroki(dane));
    stopka = h("div", { klasa: "window-stopka" }, h("button", { type: "button", klasa: "button window-przycisk", id: "okno-zamknij-koncowe", onclick: zamknijOkno, opis: OPISY.przyciski.zamknij }, "Zamknij"));
  } else if (faza === "zakonczony") {
    tresc = h("div", { klasa: "window-tresc" },
      h("p", { klasa: "window-sukces", rola: "status" }, ikona("ok"), h("span", null, dane && dane.komunikat ? dane.komunikat : "Ten proces już się zakończył.")),
      h("p", { klasa: "przyciszone" }, "Proces zniknął z list, a stan serwera odświeża się teraz."));
    stopka = h("div", { klasa: "window-stopka" }, h("button", { type: "button", klasa: "button window-przycisk", id: "okno-zamknij-koncowe", onclick: zamknijOkno, opis: OPISY.przyciski.zamknij }, "Zamknij"));
  } else if (faza === "wygaslo") {
    tresc = h("div", { klasa: "window-tresc" }, h("p", { klasa: "field-blad", rola: "alert" }, ikona("uwaga"), h("span", null, KOMUNIKATY_BLEDOW["token-niewazny"])));
    stopka = h("div", { klasa: "window-stopka" },
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: zamknijOkno, opis: OPISY.przyciski.zamknij }, "Zamknij"),
      h("button", { type: "button", klasa: "button window-przycisk", id: "okno-ponow", onclick: () => przygotujAkcje(), opis: OPISY.przyciski.przygotujPonownie }, "Spróbuj ponownie"));
  } else {
    const wiersze = tablica(dane && dane.dziennik);
    tresc = h("div", { klasa: "window-tresc" },
      h("p", { klasa: "field-blad", rola: "alert" }, ikona("krytyczne"), h("span", null, (dane && dane.komunikat) || "Nie udało się wykonać tej czynności."), dane && dane.pomoc ? h("span", { klasa: "przyciszone" }, " " + dane.pomoc) : null),
      wiersze.length ? h("div", { klasa: "dziennik-bledu" }, h("p", { klasa: "k-maly" }, h("strong", null, "Ostatnie wpisy dziennika usługi:")), h("pre", { klasa: "block-polecenia", tabindex: "0", "aria-label": "Ostatnie wpisy dziennika usługi" }, wiersze.join("\n"))) : null);
    stopka = h("div", { klasa: "window-stopka" }, h("button", { type: "button", klasa: "button window-przycisk", id: "okno-zamknij-koncowe", onclick: zamknijOkno, opis: OPISY.przyciski.zamknij }, "Zamknij"));
  }
  oknoAkcji.replaceChildren(h("div", { klasa: "window-wnetrze" }, naglowek, tresc, stopka));
}

/* Kontekst może podać `nastepne(dane)`: kroki, które wynikają z wykonanej naprawy (np. wdrożenie zmiany na drugim serwerze). Każdy idzie tą samą drogą przygotowania i potwierdzenia. */
function nastepneKroki(dane) {
  const k = OKNO.kontekst;
  const kroki = k && typeof k.nastepne === "function" ? tablica(k.nastepne(dane)) : [];
  if (!kroki.length) return null;
  return h("div", { klasa: "repair-window-nastepne", klucz: "okno-nastepne" },
    h("p", { klasa: "k-etykieta" }, "Następny krok"),
    kroki.map((krok, i) => h("button", {
      type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "okno-nastepne|" + i, opis: krok.opis || null,
      onclick: () => {
        oknoAkcji.addEventListener("close", () => krok.dziala(), { once: true });
        zamknijOkno();
      },
    }, krok.tekst)));
}

function opisSzczegolow(szczegoly) {
  const wiersze = [];
  for (const klucz of Object.keys(szczegoly)) {
    const v = szczegoly[klucz];
    if (v === null || v === undefined || typeof v === "object") continue;
    const wartosc = wartoscSzczegolu(klucz, v);
    if (wartosc === null) continue;
    const etykieta = ETYKIETY_SZCZEGOLOW[klucz] || pierwszaWielka(klucz.replace(/_(b|s|proc|ms)$/, "").replace(/_/g, " "));
    wiersze.push([h("dt", { klucz: "szczegol|" + klucz + "|t" }, etykieta), h("dd", { klucz: "szczegol|" + klucz + "|d" }, wartosc)]);
  }
  return wiersze.length ? h("dl", { klasa: "window-fakty" }, wiersze) : null;
}

function uruchomOdliczanie() {
  const el = id("okno-odliczanie");
  const aktualizuj = () => {
    const pozostalo = (OKNO.wygasaO - Date.now()) / 1000;
    if (pozostalo <= 0) {
      zatrzymajOdliczanie();
      if (!OKNO.zajete) rysujOkno("wygaslo");
      return;
    }
    const cel = id("okno-odliczanie");
    if (cel) cel.textContent = "Potwierdź w ciągu " + minutySekundy(pozostalo) + ". Potem okno wygaśnie ze względów bezpieczeństwa.";
  };
  if (!el) return;
  aktualizuj();
  OKNO.odliczanie = setInterval(aktualizuj, 1000);
}

export function bladZOdpowiedzi(odp) {
  if (!odp.siec) {
    return { komunikat: odp.przerwane ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki.", pomoc: "Sprawdź połączenie z siecią prywatną i spróbuj ponownie." };
  }
  const d = odp.dane;
  if (d && typeof d === "object" && d.kod) {
    return {
      kod: d.kod, komunikat: (typeof d.komunikat === "string" && d.komunikat) || KOMUNIKATY_BLEDOW[d.kod] || "Naprawa nie powiodła się.",
      dziennik: tablica(d.dziennik).filter((w) => typeof w === "string" && w),
    };
  }
  return { komunikat: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie.", pomoc: "Odśwież stronę. Jeśli problem wraca, zgłoś go administratorowi." };
}

function trescPrzygotowania(k) {
  const tresc = { serwer: k.serwer, akcja: k.akcja, cel: k.cel };
  if (typeof k.sekret === "string") tresc.sekret = k.sekret;
  if (typeof k.kolejka === "string") tresc.queue_id = k.kolejka;
  return tresc;
}

async function przygotujAkcje() {
  const numer = OKNO.numer + 1;
  OKNO.numer = numer;
  OKNO.odpowiedz = null;
  rysujOkno("przygotowanie");
  const k = OKNO.kontekst;
  const odp = await zadanieUslugi("/api/akcje/przygotuj", trescPrzygotowania(k));
  if (numer !== OKNO.numer || !oknoAkcji.open) return;
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.token === "string") {
    OKNO.odpowiedz = odp.dane;
    rysujOkno("gotowe");
    const pole = id("okno-wykonaj");
    if (pole) pole.focus();
    return;
  }
  const b = bladZOdpowiedzi(odp);
  if (b.kod === "sesja-wygasla") { zamknijOkno(); wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
  if (b.kod === "proces-zakonczony" || b.kod === "numer-przejety") { procesJuzZakonczony(b); return; }
  rysujOkno("blad", b);
  const przycisk = id("okno-zamknij-koncowe");
  if (przycisk) przycisk.focus();
}

// Proces z listy zdążył zakończyć się sam (stan drugiego serwera to migawka starsza o ponad minutę): nie ma czego naprawiać, więc okno
// mówi to wprost, proces znika od razu z list, a stan i lista procesów odświeżają się natychmiast.
function procesJuzZakonczony(b) {
  const k = OKNO.kontekst;
  if (k && k.cel && k.serwer) oznaczProcesZakonczony(k.serwer, k.cel.pid, k.cel.start);
  app.porzadek.pobrano = 0;
  for (const wpis of Object.values(app.zarzadzanie)) wpis.pobrano = 0;
  rysujOkno("zakonczony", b);
  const przycisk = id("okno-zamknij-koncowe");
  if (przycisk) przycisk.focus();
  if (k && k.serwer) odswiezZywotnoscProcesow({ widok: "obszar", obszar: "procesy", serwer: k.serwer }, true);
  odswiezWidok();
  cyklTeraz();
}

async function wykonajAkcje() {
  if (OKNO.zajete) return;
  const token = OKNO.odpowiedz && OKNO.odpowiedz.token;
  const polaHasla = id("okno-haslo");
  const haslo = polaHasla ? polaHasla.value : null;
  if (polaHasla && !haslo) { polaHasla.focus(); return; }
  OKNO.zajete = true;
  rysujOkno("wykonywanie");
  const odp = await zadanieUslugi("/api/akcje/wykonaj", haslo ? { token, haslo } : { token }, CZAS.limitAkcja);
  OKNO.zajete = false;
  app.dziennik.pobrano = 0;
  for (const wpis of Object.values(app.dostep)) wpis.pobrano = 0;
  for (const wpis of Object.values(app.zarzadzanie)) wpis.pobrano = 0;
  app.zadania.pobrano = 0;
  app.porzadek.pobrano = 0;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    pobierzObszarZarzadzania(app.trasa, true);
    pobierzDostepGdyPotrzebny(app.trasa, true);
  }
  if (!oknoAkcji.open) return;
  if (odp.siec && odp.dane && odp.dane.ok === true) {
    rysujOkno("sukces", odp.dane);
    if (OKNO.kontekst && typeof OKNO.kontekst.poSukcesie === "function") OKNO.kontekst.poSukcesie(odp.dane);
    const przycisk = id("okno-zamknij-koncowe");
    if (przycisk) przycisk.focus();
    powiadom(odp.dane.komunikat || "Naprawa została wykonana.", "ok");
    // „Zapisz i wdróż na oba” (`laczDalej`): po udanym zapisie od razu otwiera okno pierwszego następnego kroku (wdrożenie na drugim serwerze), bez klikania w wynik.
    const dalej = OKNO.kontekst && OKNO.kontekst.laczDalej && typeof OKNO.kontekst.nastepne === "function" ? tablica(OKNO.kontekst.nastepne(odp.dane)) : [];
    if (dalej.length) {
      oknoAkcji.addEventListener("close", () => dalej[0].dziala(), { once: true });
      zamknijOkno();
    }
    // Serwer zebrał nowy stan przed odpowiedzią, więc widok pobiera go od razu; dwa późniejsze odczyty łapią zmiany, które ustalają się z opóźnieniem.
    cyklTeraz();
    setTimeout(() => cyklTeraz(), 1500);
    setTimeout(() => cyklTeraz(), 6000);
    return;
  }
  if (!odp.siec) {
    rysujOkno("blad", { komunikat: odp.przerwane ? "Usługa diagnostyki nie odpowiedziała na czas." : "Utracono połączenie z usługą diagnostyki w trakcie naprawy.", pomoc: "Nie wiadomo, czy naprawa została wykonana. Odśwież stan i sprawdź serwer, zanim spróbujesz jeszcze raz." });
    const przycisk = id("okno-zamknij-koncowe");
    if (przycisk) przycisk.focus();
    return;
  }
  const b = bladZOdpowiedzi(odp);
  if (b.kod === "sesja-wygasla") { zamknijOkno(); wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
  if (b.kod === "token-niewazny") { rysujOkno("wygaslo"); const p = id("okno-ponow"); if (p) p.focus(); return; }
  if (b.kod === "proces-zakonczony" || b.kod === "numer-przejety") { procesJuzZakonczony(b); return; }
  rysujOkno("blad", b);
  const przycisk = id("okno-zamknij-koncowe");
  if (przycisk) przycisk.focus();
}

export function otworzOknoAkcji(kontekst) {
  const blokada = powodBlokadyNapraw(kontekst.serwer);
  if (blokada) { powiadom(blokada, "info"); return; }
  ukryjDymek();
  OKNO.kontekst = kontekst;
  OKNO.wywolujacy = document.activeElement;
  OKNO.zajete = false;
  if (!oknoAkcji.open) oknoAkcji.showModal();
  przygotujAkcje();
}

oknoAkcji.addEventListener("cancel", (e) => {
  if (OKNO.zajete) e.preventDefault();
});

oknoAkcji.addEventListener("close", () => {
  if (OKNO.kontekst) OKNO.kontekst.sekret = null;
  zatrzymajOdliczanie();
  OKNO.numer += 1;
  OKNO.odpowiedz = null;
  oknoAkcji.replaceChildren();
  const wywolujacy = OKNO.wywolujacy;
  OKNO.wywolujacy = null;
  if (wywolujacy && wywolujacy.isConnected && wywolujacy !== document.body) {
    wywolujacy.focus();
  } else {
    const tytul = id("tytul-widoku");
    if (tytul) tytul.focus();
  }
});
