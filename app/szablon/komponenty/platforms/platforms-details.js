import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { bajty, dataGodzina, ilosc, liczba, mnoga, procent, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import {
  serverItemAddress, listAddress, platformAddress, companyServicesAddress, platformLinks, PLATFORM_TABS, DATABASE_KINDS, ratingComponents, shortCommit, platformState,
} from "./platforms-model.js";
import { fetchPlatformResource, platformsConnected, platformDetailPath, platformDetailEntry, schedulePlatformRead } from "./platforms-data.js";
import {
  factsList, ratingBadge, UNIT_STATE_LABELS, CONTAINER_STATE_LABELS, certificateText,
} from "./platforms-elements.js";

/* ---------- Platforma (#/platformy/:id): jeden widok łączący dane Diagnostic o platformie, karty w adresie (?karta=) ---------- */
Object.assign(OPISY.kolumny, {
  platformRating: {
    skladnik: "Składnik oceny platformy.", stan: "Ocena składnika; stan platformy to najgorsza z ocen.", szczegoly: "Co składnik zgłasza: nazwy elementów, które nie działają, albo opis braku danych.",
  },
  platformAddresses: {
    adres: "Adres platformy sprawdzany z zewnątrz (moduł Strony); odnośnik otwiera szczegóły sprawdzania.", stan: "Ocena adresu z wyniku sprawdzania.", kod: "Kod odpowiedzi serwera.",
    odpowiedz: "Czas odpowiedzi w ostatnim sprawdzeniu.", certyfikat: "Dni do wygaśnięcia certyfikatu TLS adresu i ocena (ostrzeżenie albo stan krytyczny).",
    dns: "Czy adres w publicznym DNS wskazuje ten serwer.", h24: "Dostępność w ostatnich 24 godzinach.", d7: "Dostępność w ostatnich 7 dniach.", d30: "Dostępność w ostatnich 30 dniach.",
    sprawdza: "Serwer, który sprawdził adres, i droga sprawdzania.",
  },
  platformCertificates: { host: "Nazwa, dla której wystawiono certyfikat.", dni: "Ile dni zostało do wygaśnięcia.", do: "Data wygaśnięcia certyfikatu.", ocena: "Ocena: ostrzeżenie albo stan krytyczny według progów w ustawieniach." },
  platformUnits: {
    jednostka: "Usługa systemd; odnośnik otwiera jej szczegóły na serwerze.", serwer: "Serwer, na którym działa usługa.", stan: "Ocena usługi i jej stan w systemd.", od: "Od kiedy usługa ma obecny stan.",
    restarty: "Liczba automatycznych restartów od uruchomienia.", pamiec: "Pamięć zajmowana przez usługę.", waznosc: "Ważność usługi: system, projekt albo narzędzie.",
  },
  platformContainers: {
    kontener: "Kontener Docker; odnośnik otwiera jego szczegóły na serwerze.", serwer: "Serwer, na którym działa kontener.", stan: "Ocena kontenera, jego stan i zdrowie.", obraz: "Obraz, z którego powstał kontener.",
    od: "Od kiedy kontener ma obecny stan.", pamiec: "Pamięć zajmowana przez kontener.",
  },
  platformDatabases: {
    baza: "Baza danych platformy i usługa albo kontener, z którego pochodzi jej stan.", rodzaj: "Rodzaj bazy.", serwer: "Serwer bazy.", stan: "Ocena z stanu usługi, kontenera albo celu sprawdzania bazy zewnętrznej.",
    rozmiar: "Zajęte miejsce katalogu danych (odczyt metadanych plików, bez logowania do bazy); plus oznacza pomiar niepełny.", zmierzono: "Kiedy zmierzono rozmiar.", zrodlo: "Skąd pochodzi stan bazy.",
  },
  platformReleases: {
    projekt: "Projekt, a w nim program wydania (np. strona albo usługi).", serwer: "Serwer, na którym leży projekt.", wydanie: "Wydanie na produkcji (cel dowiązania current).", commit: "Początek skrótu commita wydania.",
    zbudowano: "Kiedy zbudowano wydanie.", poprzednie: "Liczba wydań zachowanych w katalogu wydań projektu.",
  },
  platformAlarms: { poziom: "Poziom alarmu.", alarm: "Treść alarmu; odnośnik otwiera jego szczegóły na serwerze.", serwer: "Serwer, który zgłosił alarm.", od: "Od kiedy alarm trwa." },
});

const MESSAGE_LEVELS = { critical: "krytyczne", warning: "uwaga", unknown: "info" };
const IMPORTANCE_LABELS = { system: "System", projekt: "Projekt", narzedzie: "Narzędzie" };
const DATABASE_SOURCES = { jednostka: "Usługa", kontener: "Kontener", zewnetrzna: "Zewnętrzna" };
const ALARM_LEVELS = { krytyczny: ["krytyczne", "Krytyczny"], ostrzezenie: ["uwaga", "Ostrzeżenie"], informacja: ["info", "Informacja"] };

function availabilityText(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function ratingRow(s) {
  return { klucz: s.id, komorki: { skladnik: { tresc: [s.etykieta, drugaLinia(s.opis)] }, stan: { tresc: ratingBadge(s.poziom) }, szczegoly: s.tekst || null } };
}

function ratingBlock(p) {
  return blok({ klucz: "platform-rating", tytul: "Ocena stanu", klasaTytulu: "k-tytul-karty", podtytul: "Stan platformy to najgorszy stan jej składników." },
    tabela({
      id: "platform-rating-table", rejestr: "platformRating", etykieta: "Ocena składników platformy", zaznaczanie: false,
      kolumny: [{ id: "skladnik", naglowek: "Składnik", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "szczegoly", naglowek: "Szczegóły", priorytet: 2, szeroka: true }],
      wiersze: ratingComponents(p).map(ratingRow), pusty: "Brak składników.",
    }));
}

function versionBlock(d, p) {
  const wydania = tablica(d.wydania);
  const fakty = p.wersja ? factsList("platform|wersja", [
    ["Wersja produkcji", p.wersja.wydanie, "Wydanie na produkcji według rejestru wydań projektu."], ["Commit", shortCommit(p.wersja.commit)],
    ["Ostatnie wydanie", czasZWiekiem(p.wersja.zbudowano), "Kiedy zbudowano najnowsze z wydań platformy."], ["Programy wydań", p.wersja.liczba_programow > 1 ? String(p.wersja.liczba_programow) : null, "Platforma ma kilka programów wydawanych osobno."],
  ]) : null;
  return blok({ klucz: "platform-version", tytul: "Wersja produkcji", klasaTytulu: "k-tytul-karty", podtytul: wydania.length ? ilosc(wydania.length, "wydanie w rejestrze", "wydania w rejestrze", "wydań w rejestrze") : null },
    fakty || pustyKomunikat("Rejestr wydań tej platformy nie jest dostępny: serwer nie podaje wydań (inny układ projektu albo starsza wersja programu).", "info"));
}

function relatedBlock(p, links) {
  const linki = [
    links.project ? ["Projekt", links.project, "project"] : null, links.browser ? ["Przeglądarka", links.browser, "browser"] : null,
    links.visits ? ["Odwiedziny platformy", links.visits, "visits"] : null, ["Strony i usługi", "#/strony", "sites"], ["Usługi firmy", companyServicesAddress(), "company-services"],
  ].filter(Boolean);
  return blok({ klucz: "platform-related", tytul: "Powiązane widoki", klasaTytulu: "k-tytul-karty" },
    h("ul", { klasa: "platforms-links", klucz: "platform|linki" }, linki.map((l) => h("li", { klucz: "platform|link|" + l[2] }, linkStrzalka(l[0], l[1])))));
}

function overviewContent(d, p, links) {
  const powody = tablica(p.powody);
  return [
    powody.length ? h("div", { klasa: "komunikaty", klucz: "platform|powody" }, powody.map((r, i) => komunikat(MESSAGE_LEVELS[r.poziom] || "info", r.tekst))) : pustyKomunikat("Wszystkie składniki platformy działają.", "ok"),
    ratingBlock(p),
    h("div", { klasa: "platforms-layout", klucz: "platform|uklad" }, versionBlock(d, p), relatedBlock(p, links)),
  ];
}

/* ---------- Dostępność i certyfikaty ---------- */
function addressRow(s) {
  const stan = s.ocena === "ok" ? ["ok", "Działa"] : (s.ocena === "warning" ? ["uwaga", "Wymaga uwagi"] : (s.ocena === "critical" ? ["krytyczne", "Nie działa"] : ["neutralna", "Brak wyniku"]));
  const certyfikat = s.certyfikat_dni === null ? null : (s.certyfikat_ocena === "ok" ? certificateText(s.certyfikat_dni) : plakietka(s.certyfikat_ocena === "critical" ? "krytyczne" : "uwaga", certificateText(s.certyfikat_dni), "Certyfikat wygasa wkrótce."));
  return {
    klucz: s.id, klasa: s.ocena === "critical" ? "tabela-blad" : (s.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      adres: { tresc: [linkWiersza(s.nazwa, "#/strony/" + encodeURIComponent(s.id)), drugaLinia(tekstLub(s.serwer, "—") + (s.testowy ? " · testowy" : ""))] },
      stan: { tresc: [plakietka(stan[0], stan[1]), s.nieaktualny ? drugaLinia("nieaktualne") : null, tablica(s.powody)[0] ? drugaLinia(s.powody[0]) : null] },
      kod: Number.isFinite(s.kod) ? String(s.kod) : null, odpowiedz: Number.isFinite(s.czas_ms) ? liczba(s.czas_ms, 0) + " ms" : null, certyfikat: certyfikat === null ? null : { tresc: certyfikat },
      dns: s.dns_zgodny === null || s.dns_zgodny === undefined ? null : (s.dns_zgodny ? "zgodny" : "niezgodny"),
      h24: availabilityText(s.dostepnosc.h24), d7: availabilityText(s.dostepnosc.d7), d30: availabilityText(s.dostepnosc.d30),
      sprawdza: s.sprawdzajacy ? s.sprawdzajacy + (s.droga === "zewnatrz" ? " (z zewnątrz)" : " (lokalnie)") : null,
    },
  };
}

function availabilityContent(d) {
  const strony = tablica(d.strony);
  const certyfikaty = tablica(d.certyfikaty);
  return [
    blok({ klucz: "platform-addresses", tytul: "Adresy i dostępność", klasaTytulu: "k-tytul-karty", podtytul: ilosc(strony.length, "adres", "adresy", "adresów") + " sprawdzane z zewnątrz; testowe na końcu listy.",
      link: { tekst: "Strony i usługi", adres: "#/strony" } },
    strony.length ? tabela({
      id: "platform-addresses-table", rejestr: "platformAddresses", etykieta: "Adresy platformy",
      kolumny: [
        { id: "adres", naglowek: "Adres", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "kod", naglowek: "Kod", liczba: true, priorytet: 3 }, { id: "odpowiedz", naglowek: "Odpowiedź", liczba: true, priorytet: 2 },
        { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 }, { id: "dns", naglowek: "DNS", priorytet: 4 }, { id: "h24", naglowek: "24 godz.", liczba: true, priorytet: 3 },
        { id: "d7", naglowek: "7 dni", liczba: true, priorytet: 3 }, { id: "d30", naglowek: "30 dni", liczba: true, priorytet: 4 }, { id: "sprawdza", naglowek: "Sprawdza", priorytet: 4 },
      ],
      wiersze: strony.map(addressRow), pusty: "Brak adresów.",
    }) : pustyKomunikat("Ta platforma nie ma adresów sprawdzanych z zewnątrz.", "info")),
    blok({ klucz: "platform-certificates", tytul: "Certyfikaty TLS", klasaTytulu: "k-tytul-karty", podtytul: "Najbliższe wygaśnięcia; ostrzeżenie i stan krytyczny według progów w ustawieniach." },
      certyfikaty.length ? tabela({
        id: "platform-certificates-table", rejestr: "platformCertificates", etykieta: "Certyfikaty platformy", zaznaczanie: false,
        kolumny: [{ id: "host", naglowek: "Nazwa", glowna: true }, { id: "dni", naglowek: "Dni do końca", liczba: true }, { id: "do", naglowek: "Ważny do", priorytet: 2 }, { id: "ocena", naglowek: "Ocena", priorytet: 2 }],
        wiersze: certyfikaty.map((c) => ({
          klucz: c.host + "|" + c.do, klasa: c.ocena === "critical" ? "tabela-blad" : (c.ocena === "warning" ? "tabela-problem" : null),
          komorki: { host: c.host, dni: certificateText(c.dni), do: c.do ? dataGodzina(c.do) : null, ocena: { tresc: ratingBadge(c.ocena === "ok" ? "ok" : c.ocena, c.ocena === "ok" ? "W normie" : null) } },
        })), pusty: "Brak certyfikatów.",
      }) : pustyKomunikat("Brak odczytanych certyfikatów.", "info")),
  ];
}

/* ---------- Usługi i kontenery ---------- */
function unitRow(u) {
  return {
    klucz: u.serwer + "|" + u.jednostka, klasa: u.ocena === "critical" ? "tabela-blad" : (u.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      jednostka: { tresc: [linkWiersza(u.jednostka, serverItemAddress(u.serwer, "uslugi", u.jednostka)), drugaLinia(u.opis)] }, serwer: u.serwer,
      stan: { tresc: [ratingBadge(u.ocena, u.ocena === "neutral" && u.stan === "zatrzymana" ? "Zatrzymana celowo" : (UNIT_STATE_LABELS[u.stan] || tekstLub(u.stan, "Brak danych")),
        u.ocena === "neutral" ? "Usługa jest zatrzymana celowo (nie powinna działać), więc nie wpływa na ocenę platformy." : null), u.uwaga ? drugaLinia(u.uwaga) : null] },
      od: u.od ? dataGodzina(u.od) : null, restarty: Number.isFinite(u.restarty) ? String(u.restarty) : null, pamiec: Number.isFinite(u.pamiec_b) ? bajty(u.pamiec_b) : null,
      waznosc: IMPORTANCE_LABELS[u.waznosc] || null,
    },
  };
}

function containerRow(k) {
  const stan = (CONTAINER_STATE_LABELS[k.stan] || tekstLub(k.stan, "Brak danych")) + (k.zdrowie === "chory" ? ", chory" : "");
  return {
    klucz: k.serwer + "|" + k.nazwa, klasa: k.ocena === "critical" ? "tabela-blad" : (k.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      kontener: { tresc: linkWiersza(k.nazwa, serverItemAddress(k.serwer, "kontenery", k.nazwa)) }, serwer: k.serwer, stan: { tresc: ratingBadge(k.ocena, stan) },
      obraz: k.obraz ? { tresc: drugaLinia(k.obraz, true) } : null, od: k.od ? dataGodzina(k.od) : null, pamiec: Number.isFinite(k.pamiec_b) ? bajty(k.pamiec_b) : null,
    },
  };
}

function componentsContent(d, p) {
  const uslugi = tablica(d.uslugi);
  const kontenery = tablica(d.kontenery);
  return [
    blok({ klucz: "platform-units", tytul: "Usługi systemd", klasaTytulu: "k-tytul-karty", podtytul: ilosc(uslugi.length, "usługa", "usługi", "usług") + " na " + ilosc(tablica(p.serwery).length, "serwerze", "serwerach", "serwerach") + "; zatrzymane celowo są obojętne dla oceny." },
    uslugi.length ? tabela({
      id: "platform-units-table", rejestr: "platformUnits", etykieta: "Usługi platformy",
      kolumny: [
        { id: "jednostka", naglowek: "Usługa", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "stan", naglowek: "Stan" }, { id: "od", naglowek: "Od", priorytet: 3 },
        { id: "restarty", naglowek: "Restarty", liczba: true, priorytet: 4 }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 3 }, { id: "waznosc", naglowek: "Ważność", priorytet: 4 },
      ],
      wiersze: uslugi.map(unitRow), pusty: "Brak usług.",
    }) : pustyKomunikat("Nie wykryto usług systemd tej platformy.", "info")),
    blok({ klucz: "platform-containers", tytul: "Kontenery", klasaTytulu: "k-tytul-karty", podtytul: ilosc(kontenery.length, "kontener", "kontenery", "kontenerów") },
    kontenery.length ? tabela({
      id: "platform-containers-table", rejestr: "platformContainers", etykieta: "Kontenery platformy",
      kolumny: [
        { id: "kontener", naglowek: "Kontener", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "stan", naglowek: "Stan" }, { id: "obraz", naglowek: "Obraz", priorytet: 3 },
        { id: "od", naglowek: "Od", priorytet: 3 }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 3 },
      ],
      wiersze: kontenery.map(containerRow), pusty: "Brak kontenerów.",
    }) : pustyKomunikat("Ta platforma nie ma kontenerów.", "info")),
  ];
}

/* ---------- Bazy danych ---------- */
function databaseSize(b) {
  if (!Number.isFinite(b.rozmiar_b)) return { tresc: drugaLinia(tekstLub(b.rozmiar_powod, "Rozmiar nieznany."), false, tekstLub(b.rozmiar_powod, "Rozmiar nieznany.")) };
  return { tresc: [bajty(b.rozmiar_b) + (b.niepelny ? "+" : ""), b.niepelny ? drugaLinia("pomiar niepełny", false, "Pomiar przerwano z powodu limitu czasu albo liczby plików.") : null] };
}

function databaseRow(b) {
  const stan = b.stan ? (UNIT_STATE_LABELS[b.stan] || CONTAINER_STATE_LABELS[b.stan] || b.stan) : null;
  return {
    klucz: b.id + "|" + tekstLub(b.serwer, "-"), klasa: b.ocena === "critical" ? "tabela-blad" : (b.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      baza: { tresc: [b.nazwa, drugaLinia(b.nazwa_zrodla, true)] }, rodzaj: DATABASE_KINDS[b.rodzaj] || DATABASE_KINDS.other, serwer: b.serwer,
      stan: { tresc: [ratingBadge(b.ocena, stan), b.powod ? drugaLinia(b.powod) : null] }, rozmiar: databaseSize(b), zmierzono: b.zmierzono ? czasZWiekiem(b.zmierzono) : null, zrodlo: DATABASE_SOURCES[b.zrodlo] || null,
    },
  };
}

function databasesContent(d) {
  const bazy = tablica(d.bazy);
  return [blok({ klucz: "platform-databases", tytul: "Bazy danych", klasaTytulu: "k-tytul-karty", podtytul: "Stan usługi albo kontenera i rozmiar katalogu danych (tylko odczyt metadanych plików; program nie loguje się do baz)." },
    bazy.length ? tabela({
      id: "platform-databases-table", rejestr: "platformDatabases", etykieta: "Bazy danych platformy",
      kolumny: [
        { id: "baza", naglowek: "Baza", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "serwer", naglowek: "Serwer", priorytet: 3 }, { id: "stan", naglowek: "Stan" },
        { id: "rozmiar", naglowek: "Rozmiar", liczba: true, priorytet: 2 }, { id: "zmierzono", naglowek: "Zmierzono", priorytet: 4 }, { id: "zrodlo", naglowek: "Źródło", priorytet: 4 },
      ],
      wiersze: bazy.map(databaseRow), pusty: "Brak baz.",
    }) : pustyKomunikat("Nie wykryto baz danych tej platformy.", "info"))];
}

/* ---------- Wydania i alarmy ---------- */
function releaseRow(w) {
  return {
    klucz: [w.serwer, w.projekt || w.platforma, w.program].join("|"),
    komorki: {
      projekt: { tresc: [tekstLub(w.projekt, "program") , w.program ? drugaLinia(w.program) : null] }, serwer: w.serwer, wydanie: { tresc: [h("span", { klasa: "mono" }, w.wydanie), w.zrodlo === "plik-wersji" ? drugaLinia("z pliku wersji") : null] },
      commit: shortCommit(w.commit), zbudowano: w.zbudowano ? czasZWiekiem(w.zbudowano) : null, poprzednie: Number.isFinite(w.liczba_wydan) ? String(w.liczba_wydan) : null,
    },
  };
}

function releasesContent(d) {
  const wydania = tablica(d.wydania);
  return [blok({ klucz: "platform-releases", tytul: "Rejestr wydań", klasaTytulu: "k-tytul-karty", podtytul: "Wydanie na produkcji (dowiązanie current) i liczba wydań w katalogu projektu." },
    wydania.length ? tabela({
      id: "platform-releases-table", rejestr: "platformReleases", etykieta: "Wydania platformy",
      kolumny: [
        { id: "projekt", naglowek: "Projekt", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "wydanie", naglowek: "Wydanie" }, { id: "commit", naglowek: "Commit", priorytet: 3 },
        { id: "zbudowano", naglowek: "Zbudowano", priorytet: 2 }, { id: "poprzednie", naglowek: "Wydań", liczba: true, priorytet: 4 },
      ],
      wiersze: wydania.map(releaseRow), pusty: "Brak wydań.",
    }) : pustyKomunikat("Rejestr wydań tej platformy nie jest dostępny: serwer nie podaje wydań (inny układ projektu albo starsza wersja programu).", "info"))];
}

function alarmRow(a) {
  const poziom = ALARM_LEVELS[a.poziom] || ["neutralna", "Brak"];
  return {
    klucz: a.serwer + "|" + a.id, klasa: a.poziom === "krytyczny" ? "tabela-blad" : (a.poziom === "ostrzezenie" ? "tabela-problem" : null),
    komorki: { poziom: { tresc: plakietka(poziom[0], poziom[1]) }, alarm: { tresc: linkWiersza(a.tekst, serverItemAddress(a.serwer, "alarmy", a.id)) }, serwer: a.serwer, od: a.od ? czasZWiekiem(a.od) : null },
  };
}

function alarmsContent(d) {
  const alarmy = tablica(d.alarmy);
  return [blok({ klucz: "platform-alarms", tytul: "Alarmy platformy", klasaTytulu: "k-tytul-karty", podtytul: "Alarmy usług, kontenerów, adresów i zadań należących do platformy." },
    alarmy.length ? tabela({
      id: "platform-alarms-table", rejestr: "platformAlarms", etykieta: "Alarmy platformy",
      kolumny: [{ id: "poziom", naglowek: "Poziom" }, { id: "alarm", naglowek: "Alarm", glowna: true, szeroka: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "od", naglowek: "Od", priorytet: 3 }],
      wiersze: alarmy.map(alarmRow), pusty: "Brak alarmów.",
    }) : pustyKomunikat("Żaden alarm nie dotyczy tej platformy.", "ok"))];
}

function tabsFor(p, d, aktywna) {
  const licznik = { dostepnosc: tablica(d.strony).length, skladniki: tablica(d.uslugi).length + tablica(d.kontenery).length, bazy: tablica(d.bazy).length, wydania: tablica(d.wydania).length, alarmy: tablica(d.alarmy).length };
  return { label: "Karty platformy " + p.nazwa, active: aktywna, items: PLATFORM_TABS.map((k) => ({ id: k.id, label: k.etykieta, address: platformAddress(p.id, k.id), count: licznik[k.id] === undefined ? null : licznik[k.id] })) };
}

function platformStatistics(p) {
  const dwa = (a, b) => (b ? a + " z " + b : "—");
  return [
    { etykieta: "Adresy", wartosc: dwa(p.strony.ok, p.strony.razem), opis: "Adresy platformy odpowiadające z zewnątrz z liczby sprawdzanych (bez testowych)." },
    { etykieta: "Usługi", wartosc: dwa(p.uslugi.dziala, p.uslugi.razem), opis: "Usługi systemd, które działają, z liczby usług, które powinny działać." },
    { etykieta: "Kontenery", wartosc: dwa(p.kontenery.dziala, p.kontenery.razem), opis: "Kontenery, które działają, z liczby kontenerów, które powinny działać." },
    { etykieta: "Bazy", wartosc: dwa(p.bazy.ok, p.bazy.razem), kontekst: p.bazy.rozmiar_b !== null ? bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "") : null, opis: "Bazy w dobrym stanie z liczby baz i ich łączny rozmiar." },
    { etykieta: "Certyfikat", wartosc: p.certyfikat ? certificateText(p.certyfikat.min_dni) : "—", kontekst: p.certyfikat ? p.certyfikat.host : null, opis: "Najbliższe wygaśnięcie certyfikatu TLS adresów platformy." },
    { etykieta: "Alarmy", wartosc: String(p.alarmy.krytyczny + p.alarmy.ostrzezenie), kontekst: p.alarmy.krytyczny ? p.alarmy.krytyczny + " " + mnoga(p.alarmy.krytyczny, "krytyczny", "krytyczne", "krytycznych") : null,
      opis: "Trwające alarmy krytyczne i ostrzegawcze dotyczące platformy." },
  ];
}

export function platformDetailsView(t) {
  const id = t.id;
  const wpis = platformDetailEntry(id);
  const sciezka = platformDetailPath(id);
  const naglowek = {
    tytul: id, okruszek: id, kicker: "Platforma", h1: id, lead: "Jeden widok platformy: dostępność, usługi na obu serwerach, kontenery, bazy, certyfikaty, wersja produkcji i alarmy.",
    refresh: () => fetchPlatformResource(wpis, sciezka, true), freshness: { at: wpis.pobrano || null, source: "manual", connected: platformsConnected() }, tabs: false,
    akcjePasma: [linkStrzalka("Platformy", listAddress())],
  };
  if (!platformsConnected()) return Object.assign(naglowek, { tresc: [komunikat("info", "Platformy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  schedulePlatformRead(wpis, sciezka);
  if (!wpis.dane) {
    if (wpis.kod === "nie-ma") {
      return Object.assign(naglowek, { tytul: "Nie ma takiej platformy", okruszek: "Nie ma takiej platformy", kicker: "Błąd adresu", h1: "Nie ma takiej platformy",
        lead: "Platforma „" + id + "” nie istnieje albo jest ukryta w ustawieniach (platforms.disabled).", tresc: [] });
    }
    return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, () => fetchPlatformResource(wpis, sciezka, true), "platform|blad") : ladowanie("Wczytuję platformę…", "platform|ladowanie")] });
  }
  const d = wpis.dane;
  const p = d.platforma;
  const stan = platformState(p.stan);
  const links = platformLinks(p);
  const parametry = t.parametry || {};
  const karta = PLATFORM_TABS.some((k) => k.id === parametry.karta) ? parametry.karta : "przeglad";
  const wiecej = [
    links.browser ? { id: "browser", label: "Przeglądarka", href: links.browser, opis: "Otwiera szybki podgląd produkcji projektu platformy w przeglądarce programu." } : null,
    links.visits ? { id: "visits", label: "Odwiedziny platformy", href: links.visits, opis: "Otwiera statystyki odwiedzin witryny platformy." } : null,
    { id: "sites", label: "Strony i usługi", href: "#/strony", opis: "Otwiera listę wszystkich stron i usług firmy." },
  ].filter(Boolean);
  const tresc = { przeglad: () => overviewContent(d, p, links), dostepnosc: () => availabilityContent(d), skladniki: () => componentsContent(d, p), bazy: () => databasesContent(d), wydania: () => releasesContent(d), alarmy: () => alarmsContent(d) }[karta]();
  const nieosiagalne = tablica(d.serwery).filter((s) => !s.osiagalny && !s.wylaczony && tablica(p.serwery).includes(s.serwer));
  return Object.assign(naglowek, {
    tytul: p.nazwa, okruszek: p.nazwa, h1: p.nazwa, h1Dlugi: p.nazwa.length > 28, plakietka: plakietka(stan.poziom, stan.tekst, stan.opis), lead: p.opis,
    actions: { main: links.project ? { id: "project", label: "Projekt", href: links.project, opis: "Otwiera widok projektu tej platformy." } : null, more: wiecej },
    skrot: kartaSkrotu([["Serwery", tablica(p.serwery).join(", ") || null], ["Wersja produkcji", p.wersja ? p.wersja.wydanie : null, "Wydanie na produkcji według rejestru wydań projektu."],
      ["Ostatnie wydanie", p.wersja && p.wersja.zbudowano ? czasZWiekiem(p.wersja.zbudowano) : null], ["Odczyt", d.wygenerowano ? czasZWiekiem(d.wygenerowano) : null]]),
    statystyki: platformStatistics(p), tabs: tabsFor(p, d, karta),
    tresc: [
      wpis.blad ? komunikat("uwaga", wpis.blad + " Pokazuję dane sprzed chwili.") : null,
      nieosiagalne.length ? komunikat("info", "Serwer " + nieosiagalne.map((s) => s.serwer).join(", ") + " nie odpowiada, więc dane tej platformy są niepełne.") : null,
      h("div", { klasa: "platforms-tab-content", klucz: "platform|karta|" + karta }, tresc),
    ],
  });
}
