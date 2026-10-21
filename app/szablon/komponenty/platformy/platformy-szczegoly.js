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
  adresElementuSerwera, adresListy, adresPlatformy, adresUslugFirmy, adresyPlatformy, KARTY_PLATFORMY, RODZAJE_BAZ, skladnikiOceny, skrotCommitu, stanPlatformy,
} from "./platformy-model.js";
import { pobierzZasobPlatform, polaczonyPlatformy, sciezkaSzczegolowPlatformy, wpisSzczegolowPlatformy, zaplanujOdczytPlatform } from "./platformy-dane.js";
import {
  listaFaktowPlatform, plakietkaOcenyPlatform, STANY_JEDNOSTEK_PLATFORM, STANY_KONTENEROW_PLATFORM, tekstCertyfikatuPlatform,
} from "./platformy-elementy.js";

/* ---------- Platforma (#/platformy/:id): jeden widok łączący dane Diagnostic o platformie, karty w adresie (?karta=) ---------- */
Object.assign(OPISY.kolumny, {
  platformaOcena: {
    skladnik: "Składnik oceny platformy.", stan: "Ocena składnika; stan platformy to najgorsza z ocen.", szczegoly: "Co składnik zgłasza: nazwy elementów, które nie działają, albo opis braku danych.",
  },
  platformaStrony: {
    adres: "Adres platformy sprawdzany z zewnątrz (moduł Strony); odnośnik otwiera szczegóły sprawdzania.", stan: "Ocena adresu z wyniku sprawdzania.", kod: "Kod odpowiedzi serwera.",
    odpowiedz: "Czas odpowiedzi w ostatnim sprawdzeniu.", certyfikat: "Dni do wygaśnięcia certyfikatu TLS adresu i ocena (ostrzeżenie albo stan krytyczny).",
    dns: "Czy adres w publicznym DNS wskazuje ten serwer.", h24: "Dostępność w ostatnich 24 godzinach.", d7: "Dostępność w ostatnich 7 dniach.", d30: "Dostępność w ostatnich 30 dniach.",
    sprawdza: "Serwer, który sprawdził adres, i droga sprawdzania.",
  },
  platformaCertyfikaty: { host: "Nazwa, dla której wystawiono certyfikat.", dni: "Ile dni zostało do wygaśnięcia.", do: "Data wygaśnięcia certyfikatu.", ocena: "Ocena: ostrzeżenie albo stan krytyczny według progów w ustawieniach." },
  platformaUslugi: {
    jednostka: "Usługa systemd; odnośnik otwiera jej szczegóły na serwerze.", serwer: "Serwer, na którym działa usługa.", stan: "Ocena usługi i jej stan w systemd.", od: "Od kiedy usługa ma obecny stan.",
    restarty: "Liczba automatycznych restartów od uruchomienia.", pamiec: "Pamięć zajmowana przez usługę.", waznosc: "Ważność usługi: system, projekt albo narzędzie.",
  },
  platformaKontenery: {
    kontener: "Kontener Docker; odnośnik otwiera jego szczegóły na serwerze.", serwer: "Serwer, na którym działa kontener.", stan: "Ocena kontenera, jego stan i zdrowie.", obraz: "Obraz, z którego powstał kontener.",
    od: "Od kiedy kontener ma obecny stan.", pamiec: "Pamięć zajmowana przez kontener.",
  },
  platformaBazy: {
    baza: "Baza danych platformy i usługa albo kontener, z którego pochodzi jej stan.", rodzaj: "Rodzaj bazy.", serwer: "Serwer bazy.", stan: "Ocena z stanu usługi, kontenera albo celu sprawdzania bazy zewnętrznej.",
    rozmiar: "Zajęte miejsce katalogu danych (odczyt metadanych plików, bez logowania do bazy); plus oznacza pomiar niepełny.", zmierzono: "Kiedy zmierzono rozmiar.", zrodlo: "Skąd pochodzi stan bazy.",
  },
  platformaWydania: {
    projekt: "Projekt, a w nim program wydania (np. strona albo usługi).", serwer: "Serwer, na którym leży projekt.", wydanie: "Wydanie na produkcji (cel dowiązania current).", commit: "Początek skrótu commita wydania.",
    zbudowano: "Kiedy zbudowano wydanie.", poprzednie: "Liczba wydań zachowanych w katalogu wydań projektu.",
  },
  platformaAlarmy: { poziom: "Poziom alarmu.", alarm: "Treść alarmu; odnośnik otwiera jego szczegóły na serwerze.", serwer: "Serwer, który zgłosił alarm.", od: "Od kiedy alarm trwa." },
});

const POZIOMY_KOMUNIKATU = { critical: "krytyczne", warning: "uwaga", unknown: "info" };
const WAZNOSCI_PLATFORM = { system: "System", projekt: "Projekt", narzedzie: "Narzędzie" };
const ZRODLA_BAZ = { jednostka: "Usługa", kontener: "Kontener", zewnetrzna: "Zewnętrzna" };
const POZIOMY_ALARMOW_PLATFORM = { krytyczny: ["krytyczne", "Krytyczny"], ostrzezenie: ["uwaga", "Ostrzeżenie"], informacja: ["info", "Informacja"] };

function dostepnoscPlatformy(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

function wierszOcenyPlatformy(s) {
  return { klucz: s.id, komorki: { skladnik: { tresc: [s.etykieta, drugaLinia(s.opis)] }, stan: { tresc: plakietkaOcenyPlatform(s.poziom) }, szczegoly: s.tekst || null } };
}

function blokOcenyPlatformy(p) {
  return blok({ klucz: "platforma-ocena", tytul: "Ocena stanu", klasaTytulu: "k-tytul-karty", podtytul: "Stan platformy to najgorszy stan jej składników." },
    tabela({
      id: "tabela-platforma-ocena", rejestr: "platformaOcena", etykieta: "Ocena składników platformy", zaznaczanie: false,
      kolumny: [{ id: "skladnik", naglowek: "Składnik", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "szczegoly", naglowek: "Szczegóły", priorytet: 2, szeroka: true }],
      wiersze: skladnikiOceny(p).map(wierszOcenyPlatformy), pusty: "Brak składników.",
    }));
}

function blokWersjiPlatformy(d, p) {
  const wydania = tablica(d.wydania);
  const fakty = p.wersja ? listaFaktowPlatform("platforma|wersja", [
    ["Wersja produkcji", p.wersja.wydanie, "Wydanie na produkcji według rejestru wydań projektu."], ["Commit", skrotCommitu(p.wersja.commit)],
    ["Ostatnie wydanie", czasZWiekiem(p.wersja.zbudowano), "Kiedy zbudowano najnowsze z wydań platformy."], ["Programy wydań", p.wersja.liczba_programow > 1 ? String(p.wersja.liczba_programow) : null, "Platforma ma kilka programów wydawanych osobno."],
  ]) : null;
  return blok({ klucz: "platforma-wersja", tytul: "Wersja produkcji", klasaTytulu: "k-tytul-karty", podtytul: wydania.length ? ilosc(wydania.length, "wydanie w rejestrze", "wydania w rejestrze", "wydań w rejestrze") : null },
    fakty || pustyKomunikat("Rejestr wydań tej platformy nie jest dostępny: serwer nie podaje wydań (inny układ projektu albo starsza wersja programu).", "info"));
}

function blokPowiazanPlatformy(p, adresy) {
  const linki = [
    adresy.projekt ? ["Projekt", adresy.projekt, "projekt"] : null, adresy.przegladarka ? ["Przeglądarka", adresy.przegladarka, "przegladarka"] : null,
    adresy.odwiedziny ? ["Odwiedziny platformy", adresy.odwiedziny, "odwiedziny"] : null, ["Strony i usługi", "#/strony", "strony"], ["Usługi firmy", adresUslugFirmy(), "uslugi-firmy"],
  ].filter(Boolean);
  return blok({ klucz: "platforma-powiazania", tytul: "Powiązane widoki", klasaTytulu: "k-tytul-karty" },
    h("ul", { klasa: "platformy-linki", klucz: "platforma|linki" }, linki.map((l) => h("li", { klucz: "platforma|link|" + l[2] }, linkStrzalka(l[0], l[1])))));
}

function trescPrzegladuPlatformy(d, p, adresy) {
  const powody = tablica(p.powody);
  return [
    powody.length ? h("div", { klasa: "komunikaty", klucz: "platforma|powody" }, powody.map((r, i) => komunikat(POZIOMY_KOMUNIKATU[r.poziom] || "info", r.tekst))) : pustyKomunikat("Wszystkie składniki platformy działają.", "ok"),
    blokOcenyPlatformy(p),
    h("div", { klasa: "platformy-uklad", klucz: "platforma|uklad" }, blokWersjiPlatformy(d, p), blokPowiazanPlatformy(p, adresy)),
  ];
}

/* ---------- Dostępność i certyfikaty ---------- */
function wierszAdresuPlatformy(s) {
  const stan = s.ocena === "ok" ? ["ok", "Działa"] : (s.ocena === "warning" ? ["uwaga", "Wymaga uwagi"] : (s.ocena === "critical" ? ["krytyczne", "Nie działa"] : ["neutralna", "Brak wyniku"]));
  const certyfikat = s.certyfikat_dni === null ? null : (s.certyfikat_ocena === "ok" ? tekstCertyfikatuPlatform(s.certyfikat_dni) : plakietka(s.certyfikat_ocena === "critical" ? "krytyczne" : "uwaga", tekstCertyfikatuPlatform(s.certyfikat_dni), "Certyfikat wygasa wkrótce."));
  return {
    klucz: s.id, klasa: s.ocena === "critical" ? "tabela-blad" : (s.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      adres: { tresc: [linkWiersza(s.nazwa, "#/strony/" + encodeURIComponent(s.id)), drugaLinia(tekstLub(s.serwer, "—") + (s.testowy ? " · testowy" : ""))] },
      stan: { tresc: [plakietka(stan[0], stan[1]), s.nieaktualny ? drugaLinia("nieaktualne") : null, tablica(s.powody)[0] ? drugaLinia(s.powody[0]) : null] },
      kod: Number.isFinite(s.kod) ? String(s.kod) : null, odpowiedz: Number.isFinite(s.czas_ms) ? liczba(s.czas_ms, 0) + " ms" : null, certyfikat: certyfikat === null ? null : { tresc: certyfikat },
      dns: s.dns_zgodny === null || s.dns_zgodny === undefined ? null : (s.dns_zgodny ? "zgodny" : "niezgodny"),
      h24: dostepnoscPlatformy(s.dostepnosc.h24), d7: dostepnoscPlatformy(s.dostepnosc.d7), d30: dostepnoscPlatformy(s.dostepnosc.d30),
      sprawdza: s.sprawdzajacy ? s.sprawdzajacy + (s.droga === "zewnatrz" ? " (z zewnątrz)" : " (lokalnie)") : null,
    },
  };
}

function trescDostepnosciPlatformy(d) {
  const strony = tablica(d.strony);
  const certyfikaty = tablica(d.certyfikaty);
  return [
    blok({ klucz: "platforma-strony", tytul: "Adresy i dostępność", klasaTytulu: "k-tytul-karty", podtytul: ilosc(strony.length, "adres", "adresy", "adresów") + " sprawdzane z zewnątrz; testowe na końcu listy.",
      link: { tekst: "Strony i usługi", adres: "#/strony" } },
    strony.length ? tabela({
      id: "tabela-platforma-strony", rejestr: "platformaStrony", etykieta: "Adresy platformy",
      kolumny: [
        { id: "adres", naglowek: "Adres", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "kod", naglowek: "Kod", liczba: true, priorytet: 3 }, { id: "odpowiedz", naglowek: "Odpowiedź", liczba: true, priorytet: 2 },
        { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 }, { id: "dns", naglowek: "DNS", priorytet: 4 }, { id: "h24", naglowek: "24 godz.", liczba: true, priorytet: 3 },
        { id: "d7", naglowek: "7 dni", liczba: true, priorytet: 3 }, { id: "d30", naglowek: "30 dni", liczba: true, priorytet: 4 }, { id: "sprawdza", naglowek: "Sprawdza", priorytet: 4 },
      ],
      wiersze: strony.map(wierszAdresuPlatformy), pusty: "Brak adresów.",
    }) : pustyKomunikat("Ta platforma nie ma adresów sprawdzanych z zewnątrz.", "info")),
    blok({ klucz: "platforma-certyfikaty", tytul: "Certyfikaty TLS", klasaTytulu: "k-tytul-karty", podtytul: "Najbliższe wygaśnięcia; ostrzeżenie i stan krytyczny według progów w ustawieniach." },
      certyfikaty.length ? tabela({
        id: "tabela-platforma-certyfikaty", rejestr: "platformaCertyfikaty", etykieta: "Certyfikaty platformy", zaznaczanie: false,
        kolumny: [{ id: "host", naglowek: "Nazwa", glowna: true }, { id: "dni", naglowek: "Dni do końca", liczba: true }, { id: "do", naglowek: "Ważny do", priorytet: 2 }, { id: "ocena", naglowek: "Ocena", priorytet: 2 }],
        wiersze: certyfikaty.map((c) => ({
          klucz: c.host + "|" + c.do, klasa: c.ocena === "critical" ? "tabela-blad" : (c.ocena === "warning" ? "tabela-problem" : null),
          komorki: { host: c.host, dni: tekstCertyfikatuPlatform(c.dni), do: c.do ? dataGodzina(c.do) : null, ocena: { tresc: plakietkaOcenyPlatform(c.ocena === "ok" ? "ok" : c.ocena, c.ocena === "ok" ? "W normie" : null) } },
        })), pusty: "Brak certyfikatów.",
      }) : pustyKomunikat("Brak odczytanych certyfikatów.", "info")),
  ];
}

/* ---------- Usługi i kontenery ---------- */
function wierszUslugiPlatformy(u) {
  return {
    klucz: u.serwer + "|" + u.jednostka, klasa: u.ocena === "critical" ? "tabela-blad" : (u.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      jednostka: { tresc: [linkWiersza(u.jednostka, adresElementuSerwera(u.serwer, "uslugi", u.jednostka)), drugaLinia(u.opis)] }, serwer: u.serwer,
      stan: { tresc: [plakietkaOcenyPlatform(u.ocena, STANY_JEDNOSTEK_PLATFORM[u.stan] || tekstLub(u.stan, "Brak danych")), u.uwaga ? drugaLinia(u.uwaga) : null] },
      od: u.od ? dataGodzina(u.od) : null, restarty: Number.isFinite(u.restarty) ? String(u.restarty) : null, pamiec: Number.isFinite(u.pamiec_b) ? bajty(u.pamiec_b) : null,
      waznosc: WAZNOSCI_PLATFORM[u.waznosc] || null,
    },
  };
}

function wierszKonteneraPlatformy(k) {
  const stan = (STANY_KONTENEROW_PLATFORM[k.stan] || tekstLub(k.stan, "Brak danych")) + (k.zdrowie === "chory" ? ", chory" : "");
  return {
    klucz: k.serwer + "|" + k.nazwa, klasa: k.ocena === "critical" ? "tabela-blad" : (k.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      kontener: { tresc: linkWiersza(k.nazwa, adresElementuSerwera(k.serwer, "kontenery", k.nazwa)) }, serwer: k.serwer, stan: { tresc: plakietkaOcenyPlatform(k.ocena, stan) },
      obraz: k.obraz ? { tresc: drugaLinia(k.obraz, true) } : null, od: k.od ? dataGodzina(k.od) : null, pamiec: Number.isFinite(k.pamiec_b) ? bajty(k.pamiec_b) : null,
    },
  };
}

function trescSkladnikowPlatformy(d, p) {
  const uslugi = tablica(d.uslugi);
  const kontenery = tablica(d.kontenery);
  return [
    blok({ klucz: "platforma-uslugi", tytul: "Usługi systemd", klasaTytulu: "k-tytul-karty", podtytul: ilosc(uslugi.length, "usługa", "usługi", "usług") + " na " + ilosc(tablica(p.serwery).length, "serwerze", "serwerach", "serwerach") + "; zatrzymane celowo są obojętne dla oceny." },
    uslugi.length ? tabela({
      id: "tabela-platforma-uslugi", rejestr: "platformaUslugi", etykieta: "Usługi platformy",
      kolumny: [
        { id: "jednostka", naglowek: "Usługa", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "stan", naglowek: "Stan" }, { id: "od", naglowek: "Od", priorytet: 3 },
        { id: "restarty", naglowek: "Restarty", liczba: true, priorytet: 4 }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 3 }, { id: "waznosc", naglowek: "Ważność", priorytet: 4 },
      ],
      wiersze: uslugi.map(wierszUslugiPlatformy), pusty: "Brak usług.",
    }) : pustyKomunikat("Nie wykryto usług systemd tej platformy.", "info")),
    blok({ klucz: "platforma-kontenery", tytul: "Kontenery", klasaTytulu: "k-tytul-karty", podtytul: ilosc(kontenery.length, "kontener", "kontenery", "kontenerów") },
    kontenery.length ? tabela({
      id: "tabela-platforma-kontenery", rejestr: "platformaKontenery", etykieta: "Kontenery platformy",
      kolumny: [
        { id: "kontener", naglowek: "Kontener", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "stan", naglowek: "Stan" }, { id: "obraz", naglowek: "Obraz", priorytet: 3 },
        { id: "od", naglowek: "Od", priorytet: 3 }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 3 },
      ],
      wiersze: kontenery.map(wierszKonteneraPlatformy), pusty: "Brak kontenerów.",
    }) : pustyKomunikat("Ta platforma nie ma kontenerów.", "info")),
  ];
}

/* ---------- Bazy danych ---------- */
function rozmiarBazyPlatformy(b) {
  if (!Number.isFinite(b.rozmiar_b)) return { tresc: drugaLinia(tekstLub(b.rozmiar_powod, "Rozmiar nieznany."), false, tekstLub(b.rozmiar_powod, "Rozmiar nieznany.")) };
  return { tresc: [bajty(b.rozmiar_b) + (b.niepelny ? "+" : ""), b.niepelny ? drugaLinia("pomiar niepełny", false, "Pomiar przerwano z powodu limitu czasu albo liczby plików.") : null] };
}

function wierszBazyPlatformy(b) {
  const stan = b.stan ? (STANY_JEDNOSTEK_PLATFORM[b.stan] || STANY_KONTENEROW_PLATFORM[b.stan] || b.stan) : null;
  return {
    klucz: b.id + "|" + tekstLub(b.serwer, "-"), klasa: b.ocena === "critical" ? "tabela-blad" : (b.ocena === "warning" ? "tabela-problem" : null),
    komorki: {
      baza: { tresc: [b.nazwa, drugaLinia(b.nazwa_zrodla, true)] }, rodzaj: RODZAJE_BAZ[b.rodzaj] || RODZAJE_BAZ.other, serwer: b.serwer,
      stan: { tresc: [plakietkaOcenyPlatform(b.ocena, stan), b.powod ? drugaLinia(b.powod) : null] }, rozmiar: rozmiarBazyPlatformy(b), zmierzono: b.zmierzono ? czasZWiekiem(b.zmierzono) : null, zrodlo: ZRODLA_BAZ[b.zrodlo] || null,
    },
  };
}

function trescBazPlatformy(d) {
  const bazy = tablica(d.bazy);
  return [blok({ klucz: "platforma-bazy", tytul: "Bazy danych", klasaTytulu: "k-tytul-karty", podtytul: "Stan usługi albo kontenera i rozmiar katalogu danych (tylko odczyt metadanych plików; program nie loguje się do baz)." },
    bazy.length ? tabela({
      id: "tabela-platforma-bazy", rejestr: "platformaBazy", etykieta: "Bazy danych platformy",
      kolumny: [
        { id: "baza", naglowek: "Baza", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "serwer", naglowek: "Serwer", priorytet: 3 }, { id: "stan", naglowek: "Stan" },
        { id: "rozmiar", naglowek: "Rozmiar", liczba: true, priorytet: 2 }, { id: "zmierzono", naglowek: "Zmierzono", priorytet: 4 }, { id: "zrodlo", naglowek: "Źródło", priorytet: 4 },
      ],
      wiersze: bazy.map(wierszBazyPlatformy), pusty: "Brak baz.",
    }) : pustyKomunikat("Nie wykryto baz danych tej platformy.", "info"))];
}

/* ---------- Wydania i alarmy ---------- */
function wierszWydaniaPlatformy(w) {
  return {
    klucz: [w.serwer, w.projekt || w.platforma, w.program].join("|"),
    komorki: {
      projekt: { tresc: [tekstLub(w.projekt, "program") , w.program ? drugaLinia(w.program) : null] }, serwer: w.serwer, wydanie: { tresc: [h("span", { klasa: "mono" }, w.wydanie), w.zrodlo === "plik-wersji" ? drugaLinia("z pliku wersji") : null] },
      commit: skrotCommitu(w.commit), zbudowano: w.zbudowano ? czasZWiekiem(w.zbudowano) : null, poprzednie: Number.isFinite(w.liczba_wydan) ? String(w.liczba_wydan) : null,
    },
  };
}

function trescWydanPlatformy(d) {
  const wydania = tablica(d.wydania);
  return [blok({ klucz: "platforma-wydania", tytul: "Rejestr wydań", klasaTytulu: "k-tytul-karty", podtytul: "Wydanie na produkcji (dowiązanie current) i liczba wydań w katalogu projektu." },
    wydania.length ? tabela({
      id: "tabela-platforma-wydania", rejestr: "platformaWydania", etykieta: "Wydania platformy",
      kolumny: [
        { id: "projekt", naglowek: "Projekt", glowna: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "wydanie", naglowek: "Wydanie" }, { id: "commit", naglowek: "Commit", priorytet: 3 },
        { id: "zbudowano", naglowek: "Zbudowano", priorytet: 2 }, { id: "poprzednie", naglowek: "Wydań", liczba: true, priorytet: 4 },
      ],
      wiersze: wydania.map(wierszWydaniaPlatformy), pusty: "Brak wydań.",
    }) : pustyKomunikat("Rejestr wydań tej platformy nie jest dostępny: serwer nie podaje wydań (inny układ projektu albo starsza wersja programu).", "info"))];
}

function wierszAlarmuPlatformy(a) {
  const poziom = POZIOMY_ALARMOW_PLATFORM[a.poziom] || ["neutralna", "Brak"];
  return {
    klucz: a.serwer + "|" + a.id, klasa: a.poziom === "krytyczny" ? "tabela-blad" : (a.poziom === "ostrzezenie" ? "tabela-problem" : null),
    komorki: { poziom: { tresc: plakietka(poziom[0], poziom[1]) }, alarm: { tresc: linkWiersza(a.tekst, adresElementuSerwera(a.serwer, "alarmy", a.id)) }, serwer: a.serwer, od: a.od ? czasZWiekiem(a.od) : null },
  };
}

function trescAlarmowPlatformy(d) {
  const alarmy = tablica(d.alarmy);
  return [blok({ klucz: "platforma-alarmy", tytul: "Alarmy platformy", klasaTytulu: "k-tytul-karty", podtytul: "Alarmy usług, kontenerów, adresów i zadań należących do platformy." },
    alarmy.length ? tabela({
      id: "tabela-platforma-alarmy", rejestr: "platformaAlarmy", etykieta: "Alarmy platformy",
      kolumny: [{ id: "poziom", naglowek: "Poziom" }, { id: "alarm", naglowek: "Alarm", glowna: true, szeroka: true }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "od", naglowek: "Od", priorytet: 3 }],
      wiersze: alarmy.map(wierszAlarmuPlatformy), pusty: "Brak alarmów.",
    }) : pustyKomunikat("Żaden alarm nie dotyczy tej platformy.", "ok"))];
}

function kartyPlatformy(p, d, aktywna) {
  const licznik = { dostepnosc: tablica(d.strony).length, skladniki: tablica(d.uslugi).length + tablica(d.kontenery).length, bazy: tablica(d.bazy).length, wydania: tablica(d.wydania).length, alarmy: tablica(d.alarmy).length };
  return { label: "Karty platformy " + p.nazwa, active: aktywna, items: KARTY_PLATFORMY.map((k) => ({ id: k.id, label: k.etykieta, address: adresPlatformy(p.id, k.id), count: licznik[k.id] === undefined ? null : licznik[k.id] })) };
}

function statystykiPlatformy(p) {
  const dwa = (a, b) => (b ? a + " z " + b : "—");
  return [
    { etykieta: "Adresy", wartosc: dwa(p.strony.ok, p.strony.razem), opis: "Adresy platformy odpowiadające z zewnątrz z liczby sprawdzanych (bez testowych)." },
    { etykieta: "Usługi", wartosc: dwa(p.uslugi.dziala, p.uslugi.razem), opis: "Usługi systemd, które działają, z liczby usług, które powinny działać." },
    { etykieta: "Kontenery", wartosc: dwa(p.kontenery.dziala, p.kontenery.razem), opis: "Kontenery, które działają, z liczby kontenerów, które powinny działać." },
    { etykieta: "Bazy", wartosc: dwa(p.bazy.ok, p.bazy.razem), kontekst: p.bazy.rozmiar_b !== null ? bajty(p.bazy.rozmiar_b) + (p.bazy.rozmiar_niepelny ? "+" : "") : null, opis: "Bazy w dobrym stanie z liczby baz i ich łączny rozmiar." },
    { etykieta: "Certyfikat", wartosc: p.certyfikat ? tekstCertyfikatuPlatform(p.certyfikat.min_dni) : "—", kontekst: p.certyfikat ? p.certyfikat.host : null, opis: "Najbliższe wygaśnięcie certyfikatu TLS adresów platformy." },
    { etykieta: "Alarmy", wartosc: String(p.alarmy.krytyczny + p.alarmy.ostrzezenie), kontekst: p.alarmy.krytyczny ? p.alarmy.krytyczny + " " + mnoga(p.alarmy.krytyczny, "krytyczny", "krytyczne", "krytycznych") : null,
      opis: "Trwające alarmy krytyczne i ostrzegawcze dotyczące platformy." },
  ];
}

export function widokSzczegolowPlatformy(t) {
  const id = t.id;
  const wpis = wpisSzczegolowPlatformy(id);
  const sciezka = sciezkaSzczegolowPlatformy(id);
  const naglowek = {
    tytul: id, okruszek: id, kicker: "Platforma", h1: id, lead: "Jeden widok platformy: dostępność, usługi na obu serwerach, kontenery, bazy, certyfikaty, wersja produkcji i alarmy.",
    refresh: () => pobierzZasobPlatform(wpis, sciezka, true), freshness: { at: wpis.pobrano || null, source: "manual", connected: polaczonyPlatformy() }, tabs: false,
    akcjePasma: [linkStrzalka("Platformy", adresListy())],
  };
  if (!polaczonyPlatformy()) return Object.assign(naglowek, { tresc: [komunikat("info", "Platformy są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  zaplanujOdczytPlatform(wpis, sciezka);
  if (!wpis.dane) {
    if (wpis.kod === "nie-ma") {
      return Object.assign(naglowek, { tytul: "Nie ma takiej platformy", okruszek: "Nie ma takiej platformy", kicker: "Błąd adresu", h1: "Nie ma takiej platformy",
        lead: "Platforma „" + id + "” nie istnieje albo jest ukryta w ustawieniach (platforms.disabled).", tresc: [] });
    }
    return Object.assign(naglowek, { tresc: [wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasobPlatform(wpis, sciezka, true), "platforma|blad") : ladowanie("Wczytuję platformę…", "platforma|ladowanie")] });
  }
  const d = wpis.dane;
  const p = d.platforma;
  const stan = stanPlatformy(p.stan);
  const adresy = adresyPlatformy(p);
  const parametry = t.parametry || {};
  const karta = KARTY_PLATFORMY.some((k) => k.id === parametry.karta) ? parametry.karta : "przeglad";
  const wiecej = [
    adresy.przegladarka ? { id: "przegladarka", label: "Przeglądarka", href: adresy.przegladarka, opis: "Otwiera szybki podgląd produkcji projektu platformy w przeglądarce programu." } : null,
    adresy.odwiedziny ? { id: "odwiedziny", label: "Odwiedziny platformy", href: adresy.odwiedziny, opis: "Otwiera statystyki odwiedzin witryny platformy." } : null,
    { id: "strony", label: "Strony i usługi", href: "#/strony", opis: "Otwiera listę wszystkich stron i usług firmy." },
  ].filter(Boolean);
  const tresc = { przeglad: () => trescPrzegladuPlatformy(d, p, adresy), dostepnosc: () => trescDostepnosciPlatformy(d), skladniki: () => trescSkladnikowPlatformy(d, p), bazy: () => trescBazPlatformy(d), wydania: () => trescWydanPlatformy(d), alarmy: () => trescAlarmowPlatformy(d) }[karta]();
  const nieosiagalne = tablica(d.serwery).filter((s) => !s.osiagalny && !s.wylaczony && tablica(p.serwery).includes(s.serwer));
  return Object.assign(naglowek, {
    tytul: p.nazwa, okruszek: p.nazwa, h1: p.nazwa, h1Dlugi: p.nazwa.length > 28, plakietka: plakietka(stan.poziom, stan.tekst, stan.opis), lead: p.opis,
    actions: { main: adresy.projekt ? { id: "projekt", label: "Projekt", href: adresy.projekt, opis: "Otwiera widok projektu tej platformy." } : null, more: wiecej },
    skrot: kartaSkrotu([["Serwery", tablica(p.serwery).join(", ") || null], ["Wersja produkcji", p.wersja ? p.wersja.wydanie : null, "Wydanie na produkcji według rejestru wydań projektu."],
      ["Ostatnie wydanie", p.wersja && p.wersja.zbudowano ? czasZWiekiem(p.wersja.zbudowano) : null], ["Odczyt", d.wygenerowano ? czasZWiekiem(d.wygenerowano) : null]]),
    statystyki: statystykiPlatformy(p), tabs: kartyPlatformy(p, d, karta),
    tresc: [
      wpis.blad ? komunikat("uwaga", wpis.blad + " Pokazuję dane sprzed chwili.") : null,
      nieosiagalne.length ? komunikat("info", "Serwer " + nieosiagalne.map((s) => s.serwer).join(", ") + " nie odpowiada, więc dane tej platformy są niepełne.") : null,
      h("div", { klasa: "platformy-karta", klucz: "platforma|karta|" + karta }, tresc),
    ],
  });
}
