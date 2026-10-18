import { dataGodzina, ilosc, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresKontenera, adresObszaru } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import {
  formularzZarzadzania,
  kontekstZarzadzania,
  poleTekstowe,
  poleWyboru,
  wpisZarzadzania,
  wstepZarzadzania,
} from "../../wspolne/zarzadzanie.js";
import { KONTEKSTY_ZARZADZANIA, ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Zapora UFW ---------- */
ODCZYTY_OBSZAROW.zapora = "zapora";

const FORMULARZ_NOWEJ_REGULY = { port: "", protokol: "tcp", zrodlo: "", interfejs: "", komentarz: "" };

const WZOR_PORTU_ZAPORY = /^\d{1,5}(:\d{1,5})?$/;

const WZOR_ZRODLA_ZAPORY = /^[0-9a-fA-F:.]+(\/\d{1,3})?$/;

const WZOR_INTERFEJSU_ZAPORY = /^[A-Za-z0-9_.:][A-Za-z0-9_.:-]{0,14}$/;

const DZIALANIA_ZAPORY = { ALLOW: "Przepuszcza", DENY: "Blokuje", REJECT: "Odrzuca", LIMIT: "Ogranicza" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  zapora: {
    regula: "Do czego reguła się odnosi: port i protokół, a przy regule dla jednego interfejsu także jego nazwa. Reguła IPv4 i jej odpowiednik IPv6 to jedna pozycja.",
    dzialanie: "Co zapora robi z ruchem pasującym do reguły.",
    zrodlo: "Skąd ruch jest przepuszczany. „Anywhere” oznacza każdy adres.",
    komentarz: "Opis reguły zapisany przy jej dodaniu.",
    wersje: "Czy reguła działa dla adresów IPv4, IPv6 albo obu.",
    akcja: "Usunięcie reguły wymaga potwierdzenia w oknie. Reguły obejmujące port SSH albo diagnostyki, reguły bez portu oraz reguły na łączach WireGuard i sieci prywatnej też można usunąć: okno potwierdzenia opisze wtedy, kogo to odetnie od serwera.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  usunRegule: "Usuwa regułę (razem z odpowiednikiem IPv6) z zapory. Ruch dopuszczany przez nią zostanie zablokowany. Wymaga potwierdzenia.",
  dodajRegule: "Dodaje regułę przepuszczającą ruch przychodzący. Wymaga potwierdzenia.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  portReguly: "Numer portu od 1 do 65535 albo zakres w postaci 8000:8010 (zakres wymaga wskazania protokołu).",
  protokolReguly: "Protokół, którego dotyczy reguła. „Dowolny” obejmuje TCP i UDP.",
  zrodloReguly: "Adres IP albo sieć w zapisie 10.0.0.0/24, z której ruch ma być przepuszczany. Puste pole oznacza każdy adres.",
  interfejsReguly: "Nazwa interfejsu sieciowego, którego dotyczy reguła, np. eth0 albo danaco-vrack. Puste pole oznacza każdy interfejs.",
  komentarzReguly: "Krótki opis reguły, do 80 znaków, bez apostrofu. Opis nie wpływa na ocenę skutków usunięcia reguły.",
});

KONTEKSTY_ZARZADZANIA["dodaj-regule-zapory"] = {
  tytul: "Otworzyć port w zaporze?", przycisk: "Dodaj regułę", ryzyko: { poziom: "srednie", powod: "Otwarcie portu zwiększa powierzchnię ataku serwera." },
  cofniecie: "Regułę usuwa się na tej stronie.", coSieStanie: ["Zapora zacznie przepuszczać ruch przychodzący do wskazanego portu."],
};

KONTEKSTY_ZARZADZANIA["usun-regule-zapory"] = {
  tytul: "Usunąć regułę zapory?", przycisk: "Usuń regułę", ryzyko: { poziom: "srednie", powod: "Usługa korzystająca z reguły może przestać odpowiadać." },
  cofniecie: "Regułę można dodać z powrotem z tymi samymi parametrami.", coSieStanie: ["Ruch dopuszczany przez regułę zostanie zablokowany."],
};

KONTEKSTY_ZARZADZANIA["zablokuj-adres-w-zaporze"] = {
  tytul: "Zablokować adres w zaporze?", przycisk: "Zablokuj adres", ryzyko: { poziom: "srednie", powod: "Zablokowany adres straci dostęp do wszystkich usług serwera." },
  cofniecie: "Regułę blokującą usuwa się na tej stronie przyciskiem „Zdejmij blokadę”.", coSieStanie: ["Zapora odrzuci cały ruch przychodzący z tego adresu."],
};

KONTEKSTY_ZARZADZANIA["zdejmij-blokade-fail2ban"] = {
  tytul: "Zdjąć blokadę Fail2ban?", przycisk: "Zdejmij blokadę", ryzyko: { poziom: "srednie", powod: "Adres, który wyglądał na atakującego, odzyska dostęp." },
  cofniecie: "Adres można zablokować w zaporze na tej stronie albo poczekać, aż Fail2ban zablokuje go sam.", coSieStanie: ["Adres będzie mógł znowu próbować logowania."],
};

Object.assign(OPISY.zarzadzanie.kolumny, {
  fail2ban: {
    adres: "Adres, który Fail2ban zablokował po serii nieudanych prób logowania albo innych naruszeń.",
    wiezienie: "Reguła Fail2ban, która zablokowała adres, np. sshd dla logowań przez SSH.",
    akcja: "Zdjęcie blokady pozwala adresowi znowu się łączyć. „Zablokuj w zaporze” dodaje stałą blokadę w UFW. Oba działania wymagają potwierdzenia.",
  },
  dockerPorty: {
    kontener: "Kontener, który publikuje port na serwerze, wraz z projektem Compose.",
    port: "Port serwera, protokół i port wewnątrz kontenera. Zapis 443/tcp → 8443 oznacza: ruch na port 443 serwera trafia na port 8443 kontenera.",
    zasieg: "Kto może się połączyć: z całego internetu, z sieci prywatnej, spod jednego adresu albo tylko z tego serwera.",
    zapora: "Czy zapora UFW kontroluje ten port. Porty opublikowane przez Docker omijają UFW, więc ruch do nich przechodzi mimo reguł zapory.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  zablokujAdres: "Dodaje na początku zapory regułę odrzucającą cały ruch przychodzący z podanego adresu albo sieci. Nie obejmuje portów opublikowanych przez Docker. Wymaga potwierdzenia.",
  zdejmijBlokade: "Usuwa regułę blokującą adres. Adres znów będzie mógł łączyć się z serwerem. Wymaga potwierdzenia.",
  zdejmijBlokadeFail2ban: "Zdejmuje blokadę Fail2ban z tego adresu w tej regule Fail2ban. Wymaga potwierdzenia.",
  zablokujWZaporze: "Dodaje stałą blokadę tego adresu w zaporze UFW. Blokada adresu, z którego łączysz się teraz, albo serwerów Danaco ma w oknie ostrzeżenie o skutku. Wymaga potwierdzenia.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  adresBlokady: "Adres IP albo sieć w zapisie 203.0.113.0/24 (sieć o dowolnej wielkości). Blokada adresu, z którego teraz łączysz się z serwerem, adresów serwerów Danaco, sieci prywatnej albo pętli zwrotnej ma w oknie ostrzeżenie o skutku.",
  komentarzBlokady: "Krótki opis blokady, do 80 znaków, bez apostrofu.",
});

const FORMULARZ_BLOKADY_ADRESU = { adres: "", komentarz: "" };

const WZOR_ADRESU_BLOKADY = /^(?:\d{1,3}(?:\.\d{1,3}){3}|[0-9a-fA-F:]*:[0-9a-fA-F:.]*)(?:\/\d{1,3})?$/;

const NAJWIEKSZE_MASKI = { 4: 32, 6: 128 };

const ZASIEGI_PORTOW_DOCKERA = {
  swiat: ["uwaga", "Cały internet", "Port jest dostępny z internetu."],
  "siec-prywatna": ["info", "Sieć prywatna", "Port jest dostępny z sieci prywatnej serwerów."],
  adres: ["uwaga", "Jeden adres", "Port jest dostępny pod wskazanym adresem serwera."],
  lokalnie: ["ok", "Tylko ten serwer", "Port jest dostępny tylko z tego serwera."],
};

function powodBledowBlokady(adres, komentarz) {
  if (!adres) return "Wpisz adres IP albo sieć.";
  if (!WZOR_ADRESU_BLOKADY.test(adres)) return "Adres musi być adresem IP albo siecią w zapisie 203.0.113.0/24.";
  const [ip, maska] = adres.split("/");
  const wersja = ip.includes(":") ? 6 : 4;
  if (maska !== undefined && Number(maska) > NAJWIEKSZE_MASKI[wersja]) return "Maska sieci jest za duża.";
  if (komentarz.length > 80) return "Komentarz może mieć najwyżej 80 znaków.";
  if (komentarz.includes("'")) return "Komentarz nie może zawierać apostrofu.";
  return null;
}

function daneZapory(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|zapora");
  return { w, d: w.dane, reguly: w.dane ? tablica(w.dane.reguly).filter((r) => r && typeof r.id === "string") : [] };
}

export function ocenaObszaruZapora(ctx) {
  const { d, reguly } = daneZapory(ctx);
  if (!d) return { poziom: "neutralna", fakt: "Reguły zapory UFW" };
  if (!d.aktywna) return { poziom: "uwaga", fakt: "Zapora jest wyłączona" };
  return { poziom: "ok", fakt: "Zapora włączona, " + ilosc(reguly.length, "reguła", "reguły", "reguł") };
}

/* ---------- Zaznaczanie hurtowe reguł zapory: usunięcie wielu reguł (od najwyższego numeru, bo numery niższych się nie przesuwają) ---------- */
function zaznaczanieZapory(serwer) {
  return {
    nazwa: "reguły zapory", etykieta: (r) => tekstLub(r.cel_opis, r.cel) + " · " + tekstLub(r.zrodlo_opis, r.zrodlo) + " · " + (DZIALANIA_ZAPORY[r.dzialanie] || r.dzialanie),
    akcje: [{
      id: "usun", tekst: "Usuń reguły", niszczaca: true, rownolegle: 1, tytul: "Usunąć zaznaczone reguły zapory?", przycisk: "Usuń reguły", ryzyko: "wysokie",
      opis: "Usuwa zaznaczone reguły zapory (także blokady adresów). Reguły idą od najwyższego numeru.",
      coSieStanie: ["Zapora przestanie stosować zaznaczone reguły: zezwolenia znikną, a zablokowane adresy znów będą mogły się łączyć.", "Reguły dostępu przez tunel sieci prywatnej i SSH są chronione po stronie usługi."],
      cofniecie: "Tak: regułę można dodać ponownie formularzem „Nowa reguła” albo blokadą adresu.",
      kolejnosc: (a, b) => Math.max(...b.dane.numery) - Math.max(...a.dane.numery),
      wykonaj: (el) => wykonajNaprawe(serwer, "usun-regule-zapory", { numery: el.dane.numery, regula: el.dane.id }),
    }],
  };
}

function wierszeZapory(ctx, reguly) {
  return reguly.map((r) => {
    const wersje = [r.ipv4 ? "IPv4" : null, r.ipv6 ? "IPv6" : null].filter(Boolean).join(", ");
    const blokujaca = r.dzialanie === "DENY" || r.dzialanie === "REJECT";
    return {
      klucz: r.numery.join("-"), dane: r,
      komorki: {
        regula: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, tekstLub(r.cel_opis, r.cel)), r.kierunek ? drugaLinia("ruch przychodzący", false, "Kierunek ruchu, którego dotyczy reguła.") : null] },
        dzialanie: { tresc: plakietka(r.dzialanie === "ALLOW" ? "ok" : "uwaga", DZIALANIA_ZAPORY[r.dzialanie] || r.dzialanie, "Co zapora robi z ruchem pasującym do reguły.") },
        zrodlo: { tresc: h("span", { klasa: "mono tabela-mono" }, r.zrodlo === "Anywhere" ? "Każdy adres" : ((r.zrodlo === "0.0.0.0/0" || r.zrodlo === "::/0") ? "Cały internet (" + r.zrodlo + ")" : r.zrodlo)), opis: r.zrodlo },
        komentarz: tekstLub(r.komentarz, "—"),
        wersje: wersje || "—",
        akcja: przyciskAkcji({
            klucz: "zapora|" + r.numery.join("-") + "|usun", tekst: blokujaca ? "Zdejmij blokadę" : "Usuń regułę", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
            etykietaDostepna: (blokujaca ? "Zdejmij blokadę zapory " : "Usuń regułę zapory ") + tekstLub(r.cel_opis, r.cel) + " " + tekstLub(r.zrodlo_opis, r.zrodlo) + " na serwerze " + ctx.nazwa,
            opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : (blokujaca ? OPISY.zarzadzanie.przyciski.zdejmijBlokade : OPISY.zarzadzanie.przyciski.usunRegule),
            dziala: () => {
              const kontekst = kontekstZarzadzania("usun-regule-zapory", ctx.nazwa, { numery: r.numery, regula: r.id }, "Zapora", [["Serwer", ctx.nazwa], ["Reguła", tekstLub(r.cel_opis, r.cel)], ["Źródło", tekstLub(r.zrodlo_opis, r.zrodlo)]]);
              if (blokujaca) {
                Object.assign(kontekst, {
                  tytul: "Zdjąć blokadę zapory?", przycisk: "Zdejmij blokadę", ryzyko: { poziom: "srednie", powod: "Adres znów będzie mógł łączyć się z usługami serwera." },
                  cofniecie: "Adres można zablokować ponownie na tej stronie.", coSieStanie: ["Zapora przestanie odrzucać ruch z tego adresu."],
                });
              }
              otworzOknoAkcji(kontekst);
            },
          }),
      },
    };
  });
}

function blokNowejReguly(ctx, d) {
  const f = formularzZarzadzania("nowa-regula|" + ctx.nazwa, FORMULARZ_NOWEJ_REGULY);
  const port = f.port.trim();
  const zrodlo = f.zrodlo.trim();
  const interfejs = f.interfejs.trim();
  const komentarz = f.komentarz.trim();
  let powod = ctx.blokada;
  if (!powod && !d.aktywna) powod = "Zapora jest wyłączona, więc nowa reguła niczego by nie zmieniła.";
  if (!powod && !port) powod = "Wpisz numer portu.";
  if (!powod && !WZOR_PORTU_ZAPORY.test(port)) powod = "Port musi być liczbą od 1 do 65535 albo zakresem w postaci 8000:8010.";
  if (!powod && port.split(":").some((x) => Number(x) < 1 || Number(x) > 65535)) powod = "Port musi być liczbą od 1 do 65535.";
  if (!powod && port.includes(":") && f.protokol === "dowolny") powod = "Zakres portów wymaga wskazania protokołu TCP albo UDP.";
  if (!powod && zrodlo && !WZOR_ZRODLA_ZAPORY.test(zrodlo)) powod = "Źródło musi być adresem IP albo siecią w zapisie 10.0.0.0/24.";
  if (!powod && interfejs && !WZOR_INTERFEJSU_ZAPORY.test(interfejs)) powod = "Nazwa interfejsu jest niepoprawna.";
  if (!powod && komentarz.length > 80) powod = "Komentarz może mieć najwyżej 80 znaków.";
  if (!powod && komentarz.includes("'")) powod = "Komentarz nie może zawierać apostrofu.";
  return blok({ klucz: "zapora-nowa", kicker: "Nowa reguła", tytul: "Otwórz port" },
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "zapora|formularz-nowa", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "port-reguly", etykieta: "Port", wartosc: f.port, maks: 11, tryb: "numeric", opis: OPISY.zarzadzanie.pola.portReguly, zmiana: (v) => { f.port = v; odswiezWidok(); } }),
      poleWyboru({
        klucz: "protokol-reguly", etykieta: "Protokół", wartosc: f.protokol, opis: OPISY.zarzadzanie.pola.protokolReguly,
        opcje: [["tcp", "TCP"], ["udp", "UDP"], ["dowolny", "Dowolny"]], zmiana: (v) => { f.protokol = v; odswiezWidok(); },
      }),
      poleTekstowe({ klucz: "zrodlo-reguly", etykieta: "Źródło (puste: każdy adres)", wartosc: f.zrodlo, maks: 43, opis: OPISY.zarzadzanie.pola.zrodloReguly, zmiana: (v) => { f.zrodlo = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "interfejs-reguly", etykieta: "Interfejs (puste: każdy)", wartosc: f.interfejs, maks: 15, opis: OPISY.zarzadzanie.pola.interfejsReguly, zmiana: (v) => { f.interfejs = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "komentarz-reguly", etykieta: "Komentarz", wartosc: f.komentarz, maks: 80, opis: OPISY.zarzadzanie.pola.komentarzReguly, zmiana: (v) => { f.komentarz = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "zapora|nowa|dodaj", tekst: "Dodaj regułę", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Dodaj regułę zapory na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.dodajRegule,
        dziala: () => otworzOknoAkcji(kontekstZarzadzania("dodaj-regule-zapory", ctx.nazwa, { port: Number.isInteger(Number(port)) && !port.includes(":") ? Number(port) : port, protokol: f.protokol, zrodlo, interfejs, komentarz }, "Zapora",
          [["Serwer", ctx.nazwa], ["Port", port], ["Protokół", f.protokol]])),
      })));
}

function blokBlokadyAdresu(ctx, d) {
  const f = formularzZarzadzania("blokada-adresu|" + ctx.nazwa, FORMULARZ_BLOKADY_ADRESU);
  const adres = f.adres.trim();
  const komentarz = f.komentarz.trim();
  let powod = ctx.blokada;
  if (!powod && !d.aktywna) powod = "Zapora jest wyłączona, więc blokada adresu niczego by nie zmieniła.";
  if (!powod) powod = powodBledowBlokady(adres, komentarz);
  return blok({ klucz: "zapora-blokada", kicker: "Blokada", tytul: "Zablokuj adres", podtytul: "Zapora odrzuci cały ruch przychodzący z podanego adresu albo sieci, także do SSH i witryn. Blokada adresu, z którego łączysz się teraz, serwerów Danaco albo sieci prywatnej ma w oknie ostrzeżenie o skutku." },
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "zapora|formularz-blokady", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "adres-blokady", etykieta: "Adres IP albo sieć", wartosc: f.adres, maks: 43, opis: OPISY.zarzadzanie.pola.adresBlokady, zmiana: (v) => { f.adres = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "komentarz-blokady", etykieta: "Opis blokady", wartosc: f.komentarz, maks: 80, opis: OPISY.zarzadzanie.pola.komentarzBlokady, zmiana: (v) => { f.komentarz = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "zapora|blokada|zablokuj", tekst: "Zablokuj adres", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Zablokuj adres w zaporze serwera " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zablokujAdres,
        dziala: () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", ctx.nazwa, { adres, komentarz }, "Zapora", [["Serwer", ctx.nazwa], ["Adres", adres]])),
      })));
}

function zaznaczanieFail2ban(serwer) {
  return {
    nazwa: "blokady Fail2ban", etykieta: (b) => b.adres + " · " + b.wiezienie,
    akcje: [
      { id: "zdejmij", tekst: "Zdejmij blokady", rownolegle: 3, tytul: "Zdjąć zaznaczone blokady Fail2ban?", przycisk: "Zdejmij blokady", ryzyko: "srednie",
        opis: "Zdejmuje blokady Fail2ban zaznaczonych adresów.", coSieStanie: ["Adresy znów będą mogły łączyć się z usługami serwera; przy kolejnych błędach logowania Fail2ban zablokuje je ponownie."],
        cofniecie: "Tak: „Zablokuj w zaporze” albo kolejna blokada Fail2ban.", wykonaj: (el) => wykonajNaprawe(serwer, "zdejmij-blokade-fail2ban", { wiezienie: el.dane.wiezienie, adres: el.dane.adres }) },
      { id: "zablokuj", tekst: "Zablokuj w zaporze", niszczaca: true, rownolegle: 1, tytul: "Zablokować zaznaczone adresy w zaporze na stałe?", przycisk: "Zablokuj adresy", ryzyko: "srednie",
        opis: "Dodaje stałą blokadę zaznaczonych adresów w zaporze UFW.", coSieStanie: ["Zapora odrzuci cały ruch przychodzący z tych adresów, także po wygaśnięciu blokady Fail2ban."],
        cofniecie: "Tak: usuń regułę w tabeli zapory.", wykonaj: (el) => wykonajNaprawe(serwer, "zablokuj-adres-w-zaporze", { adres: el.dane.adres, komentarz: "Fail2ban: " + el.dane.wiezienie }) },
    ],
  };
}

function wierszeFail2ban(ctx, f2b) {
  return tablica(f2b.wiezienia).flatMap((j) => tablica(j.zablokowane).map((adres) => ({
    klucz: j.nazwa + "|" + adres, dane: { wiezienie: j.nazwa, adres },
    komorki: {
      adres: { tresc: h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, adres) },
      wiezienie: j.nazwa,
      akcja: { tresc: h("span", { klasa: "formularz-zarzadzania-przyciski", klucz: "fail2ban|" + j.nazwa + "|" + adres },
        przyciskAkcji({
          klucz: "fail2ban|" + j.nazwa + "|" + adres + "|zdejmij", tekst: "Zdejmij blokadę", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
          etykietaDostepna: "Zdejmij blokadę Fail2ban z adresu " + adres + " (reguła Fail2ban " + j.nazwa + ") na serwerze " + ctx.nazwa,
          opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.zdejmijBlokadeFail2ban,
          dziala: () => otworzOknoAkcji(kontekstZarzadzania("zdejmij-blokade-fail2ban", ctx.nazwa, { wiezienie: j.nazwa, adres }, "Zapora", [["Serwer", ctx.nazwa], ["Adres", adres], ["Reguła Fail2ban", j.nazwa]])),
        }),
        przyciskAkcji({
          klucz: "fail2ban|" + j.nazwa + "|" + adres + "|zablokuj", tekst: "Zablokuj w zaporze", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
          etykietaDostepna: "Zablokuj adres " + adres + " w zaporze serwera " + ctx.nazwa,
          opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.zablokujWZaporze,
          dziala: () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", ctx.nazwa, { adres, komentarz: "Fail2ban: " + j.nazwa }, "Zapora", [["Serwer", ctx.nazwa], ["Adres", adres]])),
        })) },
    },
  })));
}

function blokFail2ban(ctx, d) {
  const f2b = d.fail2ban || {};
  const opisBloku = { klucz: "zapora-fail2ban", kicker: "Fail2ban", tytul: "Blokady Fail2ban", podtytul: "Adresy zablokowane na pewien czas po nieudanych próbach logowania." };
  if (!f2b.dostepny) return blok(opisBloku, komunikat("info", tekstLub(f2b.powod, "Nie udało się odczytać blokad Fail2ban.")));
  return blok(opisBloku, tabela({
    id: "tabela-fail2ban", rejestr: "zarzadzanie", etykieta: "Adresy zablokowane przez Fail2ban", zaznaczanie: zaznaczanieFail2ban(ctx.nazwa),
    kolumny: [
      { id: "adres", naglowek: "Adres", glowna: true, opisRef: "zarzadzanie.kolumny.fail2ban.adres" }, { id: "wiezienie", naglowek: "Reguła Fail2ban", opisRef: "zarzadzanie.kolumny.fail2ban.wiezienie" },
      { id: "akcja", naglowek: "Działanie", akcja: true, opisRef: "zarzadzanie.kolumny.fail2ban.akcja" },
    ],
    wiersze: wierszeFail2ban(ctx, f2b), pusty: "Fail2ban nie blokuje teraz żadnego adresu.",
  }));
}

const ODCIECIE_PORTU_DOCKERA = {
  "siec-prywatna": "Port jest odcięty od internetu regułą zapory Dockera, dostępny z sieci prywatnej.",
  lokalnie: "Port jest odcięty od internetu regułą zapory Dockera, dostępny tylko z tego serwera.",
};

function plakietkaZaporyPortu(p) {
  if (p.omija_zapore) return plakietka("uwaga", "Omija zaporę", "Docker wpisuje własne reguły przed regułami zapory UFW, więc zapora nie kontroluje tego portu.");
  const odciecie = p.odciety_przez_zapore_docker ? ODCIECIE_PORTU_DOCKERA[p.zasieg] : null;
  return plakietka("ok", "Poza internetem", odciecie || "Port nasłuchuje tylko na tym serwerze, więc zapora nie ma czego pilnować.");
}

function wierszePortowDockera(ctx, porty) {
  return porty.map((p) => {
    const [poziom, tekst, opis] = ZASIEGI_PORTOW_DOCKERA[p.zasieg] || ["neutralna", String(p.zasieg), null];
    return {
      klucz: p.kontener + "|" + p.port_hosta + "|" + p.protokol,
      komorki: {
        kontener: { tresc: [linkWiersza(p.kontener, adresKontenera(ctx.nazwa, p.kontener), "Otwiera stronę tego kontenera."), p.projekt ? drugaLinia("projekt " + p.projekt, false, "Projekt Compose, do którego należy kontener.") : null] },
        port: { tresc: h("span", { klasa: "mono tabela-mono" }, p.port_hosta + "/" + p.protokol + " → " + p.port_kontenera) },
        zasieg: { tresc: plakietka(poziom, tekst, opis) },
        zapora: { tresc: plakietkaZaporyPortu(p) },
      },
    };
  });
}

function blokPortowDockera(ctx, d) {
  const dk = d.docker || {};
  const opisBloku = {
    klucz: "zapora-docker", kicker: "Docker", tytul: "Porty opublikowane przez Docker",
    podtytul: "Docker wpisuje własne reguły przed regułami UFW, więc te porty są dostępne mimo listy reguł zapory. Zasięg portu zmienia się w pliku Compose projektu, a nie w zaporze.",
    link: { tekst: "Kontenery", adres: adresObszaru(ctx.nazwa, "kontenery") },
  };
  if (!dk.dostepny) return blok(opisBloku, komunikat("info", tekstLub(dk.powod, "Nie udało się odczytać portów kontenerów.")));
  return blok(opisBloku, tabela({
    id: "tabela-porty-dockera", rejestr: "zarzadzanie", etykieta: "Porty opublikowane przez Docker",
    kolumny: [
      { id: "kontener", naglowek: "Kontener", glowna: true, opisRef: "zarzadzanie.kolumny.dockerPorty.kontener" }, { id: "port", naglowek: "Port", opisRef: "zarzadzanie.kolumny.dockerPorty.port" },
      { id: "zasieg", naglowek: "Kto się połączy", opisRef: "zarzadzanie.kolumny.dockerPorty.zasieg" }, { id: "zapora", naglowek: "Zapora", priorytet: 2, opisRef: "zarzadzanie.kolumny.dockerPorty.zapora" },
    ],
    wiersze: wierszePortowDockera(ctx, tablica(dk.porty)), pusty: "Żaden działający kontener nie publikuje portów na tym serwerze.",
  }));
}

export function trescZapora(ctx) {
  const { w, d, reguly } = daneZapory(ctx);
  const { wstep } = wstepZarzadzania(ctx, "zapora", { bezPolaczenia: "Reguły zapory są dostępne, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram reguły zapory…" });
  if (!d) return { statystyki: [], tresc: [wstep] };
  const domyslne = d.domyslne || {};
  const nazwyPolityk = { deny: "Blokuje", allow: "Przepuszcza", reject: "Odrzuca" };
  return {
    statystyki: [
      { etykieta: "Zapora", wartosc: d.aktywna ? "Włączona" : "Wyłączona", slowna: true, plakietka: d.aktywna ? null : plakietka("uwaga", "Wyłączona"), opis: "Zaporą serwera jest UFW (Uncomplicated Firewall) — program zarządzający regułami ruchu przychodzącego; tabela niżej pokazuje jego reguły." },
      { etykieta: "Reguły", wartosc: String(reguly.length) },
      { etykieta: "Ruch przychodzący", wartosc: nazwyPolityk[domyslne.incoming] || "—", slowna: true, kontekst: "bez pasującej reguły" },
      { etykieta: "Krytyczne", wartosc: String(reguly.filter((r) => r.krytyczna).length), kontekst: "SSH, diagnostyka, sieć prywatna" },
      { etykieta: "Porty Dockera", wartosc: d.docker && d.docker.dostepny ? String(tablica(d.docker.porty).filter((p) => p.zasieg === "swiat").length) : "—", kontekst: "dostępne z internetu mimo UFW" },
    ],
    tresc: [
      wstep, notatkaNapraw(ctx),
      blok({ klucz: "zapora-lista" },
        tabela({
          id: "tabela-zapora", rejestr: "zarzadzanie", etykieta: "Reguły zapory UFW", zaznaczanie: zaznaczanieZapory(ctx.nazwa),
          kolumny: [
            { id: "regula", naglowek: "Reguła", glowna: true, opisRef: "zarzadzanie.kolumny.zapora.regula" }, { id: "dzialanie", naglowek: "Działanie", opisRef: "zarzadzanie.kolumny.zapora.dzialanie" },
            { id: "zrodlo", naglowek: "Źródło", opisRef: "zarzadzanie.kolumny.zapora.zrodlo" }, { id: "komentarz", naglowek: "Komentarz", priorytet: 3, opisRef: "zarzadzanie.kolumny.zapora.komentarz" },
            { id: "wersje", naglowek: "Wersje IP", priorytet: 4, opisRef: "zarzadzanie.kolumny.zapora.wersje" }, { id: "akcja", naglowek: "Usuwanie", akcja: true, opisRef: "zarzadzanie.kolumny.zapora.akcja" },
          ],
          wiersze: wierszeZapory(ctx, reguly), pusty: d.aktywna ? "Zapora nie ma żadnych reguł." : "Zapora jest wyłączona.",
        })),
      blokBlokadyAdresu(ctx, d),
      blokFail2ban(ctx, d),
      blokPortowDockera(ctx, d),
      blokNowejReguly(ctx, d),
      w.pobrano ? h("p", { klasa: "przyciszone", klucz: "zapora|pobrano" }, "Pobrano " + dataGodzina(d.pobrano)) : null,
    ],
  };
}
