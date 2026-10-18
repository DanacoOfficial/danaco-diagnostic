import { dataGodzina, ilosc, tablica, tekstLub } from "../../wspolne/formatowanie.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, sciezkaPoprawna } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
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
import { ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Konta użytkowników serwera ---------- */
ODCZYTY_OBSZAROW.konta = "konta";

const WZOR_NAZWY_KONTA = /^[a-z_][a-z0-9_-]{0,30}$/;

const ZASTRZEZONE_PREFIKSY_KONT = ["danaco-", "nexus-"];

const FORMULARZ_NOWEGO_KONTA = { nazwa: "", powloka: "/bin/bash" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  konta: {
    konto: "Nazwa konta, jego numer (UID) i grupa główna. Konta właściciela i usług Danaco są krytyczne dla serwera: można je zablokować, usunąć albo zmienić w grupach, a okno potwierdzenia opisze skutek.",
    stan: "Czy konto może się zalogować i jaką ma powłokę. Konto bez powłoki logowania służy tylko programom.",
    grupy: "Grupy dodatkowe konta. Grupy o szerokich uprawnieniach (administrowanie systemem, urządzeniami, kontenerami) są wyróżnione.",
    logowanie: "Kiedy i skąd konto zalogowało się ostatnio, według systemowego rejestru logowań.",
    klucze: "Liczba kluczy SSH w pliku authorized_keys konta. Klucze kont root, danaco-official i danaco-agent edytuje się w obszarze Dostęp.",
    akcja: "Blokada odbiera kontu możliwość logowania hasłem i kluczem SSH; odblokowanie ją przywraca. Hasło ustawia się w formularzu poniżej. Usunięcie konta przenosi jego katalog domowy do kosza. Każde działanie wymaga potwierdzenia.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  zablokujKonto: "Ustawia kontu datę wygaśnięcia w przeszłości, więc nie zaloguje się hasłem ani kluczem SSH. Trwające sesje nie są kończone. Wymaga potwierdzenia.",
  odblokujKonto: "Zdejmuje blokadę: konto znów loguje się tymi samymi hasłami i kluczami co wcześniej. Wymaga potwierdzenia.",
  zalozKonto: "Zakłada konto z własną grupą i katalogiem domowym, bez hasła i bez kluczy SSH. Wymaga potwierdzenia.",
  dodajDoGrupy: "Dodaje wybrane konto do wybranej grupy. Zalogowane sesje zobaczą nowe uprawnienia po ponownym zalogowaniu. Wymaga potwierdzenia; przy grupach o szerokich uprawnieniach okno ostrzega o wysokim ryzyku.",
  usunZGrupy: "Usuwa wybrane konto z wybranej grupy dodatkowej. Wymaga potwierdzenia.",
  usunKonto: "Usuwa konto z systemu. Katalog domowy trafia do kosza i można go stamtąd przywrócić. Wymaga potwierdzenia w oknie z wysokim ryzykiem.",
  ustawHaslo: "Ustawia wpisane hasło wybranemu kontu. Hasło nie trafia do dziennika ani do adresu strony. Wymaga potwierdzenia w oknie z wysokim ryzykiem.",
  wybierzKontoHasla: "Przenosi to konto do formularza ustawiania hasła poniżej.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  kontoHasla: "Konto, któremu ma zostać ustawione hasło. Przy koncie krytycznym (właściciela, usługi, systemowym) okno potwierdzenia opisze skutek.",
  noweHaslo: "Co najmniej 12 znaków, bez nazwy konta. Hasło idzie do usługi jednorazowo, w treści żądania, i nigdzie nie jest zapisywane.",
  powtorzHaslo: "To samo hasło jeszcze raz, żeby wykluczyć literówkę.",
  kontoKlucza: "Konto, do którego pliku authorized_keys zostanie dopisany klucz.",
  kluczPubliczny: "Jeden wiersz klucza publicznego, zwykle z pliku z końcówką .pub, np. ssh-ed25519 AAAA… komentarz. Przed kluczem można dopisać opcje, np. from=\"10.0.0.0/24\".",
});

const FORMULARZ_HASLA_KONTA = { konto: "", haslo: "", powtorz: "" };

const MIN_DLUGOSC_HASLA_KONTA = 12;

Object.assign(OPISY.zarzadzanie.pola, {
  nazwaKonta: "Małe litery, cyfry, myślnik i podkreślenie; do 31 znaków. Nazwy zaczynające się od „danaco-” i „nexus-” są zarezerwowane dla kont usług.",
  powlokaKonta: "Program, który uruchamia się po zalogowaniu. „nologin” tworzy konto bez możliwości logowania.",
  kontoGrupy: "Konto, którego członkostwo w grupie ma się zmienić. Przy koncie krytycznym (właściciela, usługi, systemowym) okno potwierdzenia opisze skutek.",
  grupaKonta: "Grupa, do której konto ma zostać dodane albo z której ma zostać usunięte.",
});

function daneKont(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|konta");
  return { w, d: w.dane, konta: w.dane ? tablica(w.dane.konta).filter((k) => k && typeof k.nazwa === "string") : [] };
}

export function ocenaObszaruKonta(ctx) {
  const { d, konta } = daneKont(ctx);
  if (!d) return { poziom: "neutralna", fakt: "Konta, grupy i klucze SSH" };
  const zablokowane = konta.filter((k) => k.zablokowane).length;
  return { poziom: "ok", fakt: ilosc(konta.length, "konto", "konta", "kont") + (zablokowane ? ", w tym " + zablokowane + " zablokowane" : "") };
}

function przyciskKonta(ctx, k, akcja, tekst, opisRef) {
  return przyciskAkcji({
    klucz: "konta|" + k.nazwa + "|" + akcja, tekst, maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: tekst + " " + k.nazwa + " na serwerze " + ctx.nazwa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski[opisRef],
    dziala: () => otworzOknoAkcji(kontekstZarzadzania(akcja, ctx.nazwa, { konto: k.nazwa }, "Konta", [["Serwer", ctx.nazwa], ["Konto", k.nazwa]])),
  });
}

function przyciskUsunieciaKonta(ctx, k) {
  return przyciskAkcji({
    klucz: "konta|" + k.nazwa + "|usun", tekst: "Usuń konto", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Usuń konto " + k.nazwa + " z serwera " + ctx.nazwa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.usunKonto,
    dziala: () => otworzOknoAkcji(kontekstZarzadzania("usun-konto", ctx.nazwa, { konto: k.nazwa }, "Konta", [["Serwer", ctx.nazwa], ["Konto", k.nazwa]])),
  });
}

function przyciskWyboruKontaHasla(ctx, k) {
  return przyciskAkcji({
    klucz: "konta|" + k.nazwa + "|haslo", tekst: "Ustaw hasło", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Ustaw hasło konta " + k.nazwa + " na serwerze " + ctx.nazwa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.wybierzKontoHasla,
    dziala: () => {
      formularzZarzadzania("haslo-konta|" + ctx.nazwa, FORMULARZ_HASLA_KONTA).konto = k.nazwa;
      odswiezWidok();
      const pole = id("zarz-nowe-haslo");
      if (pole) pole.focus();
    },
  });
}

/* ---------- Zaznaczanie hurtowe kont: zablokuj, odblokuj, usuń (konta krytyczne — właściciela, usług i systemowe — tylko pojedynczo) ---------- */
function zaznaczanieKont(serwer) {
  const krytyczne = (el) => (el.dane.krytyczne ? "Konto krytyczne (właściciela, usługi albo systemowe) — tylko pojedynczo, z opisem skutku." : true);
  return {
    nazwa: "konta", etykieta: (k) => k.nazwa,
    akcje: [
      { id: "zablokuj", tekst: "Zablokuj", niszczaca: true, rownolegle: 3, tytul: "Zablokować zaznaczone konta?", przycisk: "Zablokuj konta", ryzyko: "srednie",
        opis: "Blokuje logowanie zaznaczonych kont (data wygaśnięcia w przeszłości). Pliki i procesy kont zostają.", coSieStanie: ["Konta nie będą mogły się zalogować.", "Pliki, procesy i klucze kont zostają."],
        cofniecie: "Tak: „Odblokuj”.", dostepnaDla: (el) => (el.dane.zablokowane ? "Konto jest już zablokowane." : krytyczne(el)),
        wykonaj: (el) => wykonajNaprawe(serwer, "zablokuj-konto", { konto: el.dane.nazwa }) },
      { id: "odblokuj", tekst: "Odblokuj", rownolegle: 3, tytul: "Odblokować zaznaczone konta?", przycisk: "Odblokuj konta", ryzyko: "niskie",
        opis: "Przywraca logowanie zaznaczonych kont.", coSieStanie: ["Konta znów będą mogły się zalogować."], cofniecie: "Tak: „Zablokuj”.",
        dostepnaDla: (el) => (el.dane.zablokowane ? true : "Konto nie jest zablokowane."), wykonaj: (el) => wykonajNaprawe(serwer, "odblokuj-konto", { konto: el.dane.nazwa }) },
      { id: "usun", tekst: "Usuń", niszczaca: true, rownolegle: 1, tytul: "Usunąć zaznaczone konta?", przycisk: "Usuń konta", ryzyko: "wysokie",
        opis: "Usuwa zaznaczone konta z serwera; katalogi domowe trafiają do kosza.", coSieStanie: ["Konta zostaną usunięte, a ich katalogi domowe przeniesione do kosza serwera.", "Działające procesy kont zostaną zakończone."],
        cofniecie: "Częściowo: katalog domowy da się przywrócić z kosza, konto trzeba utworzyć od nowa.", dostepnaDla: krytyczne,
        wykonaj: (el) => wykonajNaprawe(serwer, "usun-konto", { konto: el.dane.nazwa }) },
    ],
  };
}

function wierszeKont(ctx, konta, grupyWrazliwe) {
  return konta.map((k) => {
    const akcja = h("span", { klasa: "formularz-zarzadzania-przyciski", klucz: "konta|" + k.nazwa + "|przyciski" },
      k.zablokowane ? przyciskKonta(ctx, k, "odblokuj-konto", "Odblokuj", "odblokujKonto") : przyciskKonta(ctx, k, "zablokuj-konto", "Zablokuj", "zablokujKonto"),
      przyciskWyboruKontaHasla(ctx, k),
      przyciskUsunieciaKonta(ctx, k));
    return {
      klucz: k.nazwa, dane: k, klasa: k.zablokowane ? "tabela-problem" : null,
      komorki: {
        konto: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, k.nazwa), drugaLinia("UID " + k.uid + " · grupa główna " + tekstLub(k.grupa_glowna, "—"), false, "Numer konta i jego grupa główna."),
          sciezkaPoprawna(k.dom) ? elementSciezki(ctx.nazwa, k.dom, { zwarty: true, etykieta: "katalog domowy konta " + k.nazwa, klucz: "konta" }) : null] },
        stan: { tresc: [
          k.zablokowane ? plakietka("uwaga", "Zablokowane", "Konto ma datę wygaśnięcia w przeszłości, więc nie może się zalogować.") : plakietka("ok", "Aktywne", "Konto może się zalogować."),
          drugaLinia(k.powloka_logowania ? k.powloka : "Bez logowania", true, k.powloka_logowania ? "Powłoka konta." : "Powłoka konta nie pozwala na logowanie."),
        ] },
        grupy: { tresc: tablica(k.grupy).length
          ? h("span", { klasa: "konta-grupy" }, tablica(k.grupy).map((g) => h("span", { klasa: ["konta-grupa", grupyWrazliwe.has(g) && "konta-grupa-wrazliwa"], klucz: "konta|" + k.nazwa + "|g|" + g, opis: grupyWrazliwe.has(g) ? "Grupa o szerokich uprawnieniach." : null }, g)))
          : "—" },
        logowanie: k.ostatnie_logowanie
          ? { tresc: [dataGodzina(k.ostatnie_logowanie), drugaLinia(tekstLub(k.ostatnie_logowanie_zrodlo, null), true)] }
          : "Nigdy",
        klucze: { tresc: [Number.isFinite(k.klucze) ? String(k.klucze) : "—", k.klucze_w_obszarze_dostep ? h("a", { klasa: "link-strzalka", href: adresObszaru(ctx.nazwa, "dostep"), tabindex: "-1", opis: "Klucze tego konta zmienia się w obszarze Dostęp." }, "Obszar Dostęp") : null] },
        akcja,
      },
    };
  });
}

function blokNowegoKonta(ctx, d) {
  const f = formularzZarzadzania("nowe-konto|" + ctx.nazwa, FORMULARZ_NOWEGO_KONTA);
  const nazwa = f.nazwa.trim();
  const powloki = tablica(d.powloki);
  let powod = ctx.blokada;
  if (!powod && !nazwa) powod = "Wpisz nazwę konta.";
  if (!powod && !WZOR_NAZWY_KONTA.test(nazwa)) powod = "Nazwa konta jest niepoprawna: małe litery, cyfry, myślnik i podkreślenie, najwyżej 31 znaków.";
  if (!powod && ZASTRZEZONE_PREFIKSY_KONT.some((p) => nazwa.startsWith(p))) powod = "Nazwy zaczynające się od „danaco-” i „nexus-” są zarezerwowane dla kont usług.";
  if (!powod && tablica(d.konta).some((k) => k.nazwa === nazwa)) powod = "Konto o tej nazwie już istnieje.";
  if (!powod && !powloki.includes(f.powloka)) powod = "Wybierz powłokę konta.";
  return blok({ klucz: "konta-nowe", kicker: "Nowe konto", tytul: "Załóż konto" },
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "konta|formularz-nowe", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({
        klucz: "nazwa-konta", etykieta: "Nazwa konta", wartosc: f.nazwa, maks: 31, opis: OPISY.zarzadzanie.pola.nazwaKonta,
        zmiana: (v) => { f.nazwa = v; odswiezWidok(); },
      }),
      poleWyboru({
        klucz: "powloka-konta", etykieta: "Powłoka", wartosc: f.powloka, opis: OPISY.zarzadzanie.pola.powlokaKonta,
        opcje: powloki.map((p) => [p, p.endsWith("nologin") ? p + " (bez logowania)" : p]), zmiana: (v) => { f.powloka = v; odswiezWidok(); },
      }),
      przyciskAkcji({
        klucz: "konta|nowe|zaloz", tekst: "Załóż konto", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Załóż konto na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zalozKonto,
        dziala: () => otworzOknoAkcji(kontekstZarzadzania("utworz-konto", ctx.nazwa, { konto: nazwa, powloka: f.powloka }, "Konta", [["Serwer", ctx.nazwa], ["Konto", nazwa], ["Powłoka", f.powloka]])),
      })));
}

function blokGrupKont(ctx, d, konta) {
  const zmienne = konta;
  const grupy = tablica(d.grupy).filter((g) => g && typeof g.nazwa === "string").sort((a, b) => a.nazwa.localeCompare(b.nazwa));
  const f = formularzZarzadzania("grupy-konta|" + ctx.nazwa, { konto: "", grupa: "" });
  if (!zmienne.some((k) => k.nazwa === f.konto)) f.konto = zmienne.length ? zmienne[0].nazwa : "";
  if (!grupy.some((g) => g.nazwa === f.grupa)) f.grupa = grupy.length ? grupy[0].nazwa : "";
  const konto = zmienne.find((k) => k.nazwa === f.konto) || null;
  const grupa = grupy.find((g) => g.nazwa === f.grupa) || null;
  const nalezy = !!(konto && grupa && tablica(konto.grupy).includes(grupa.nazwa));
  const glowna = !!(konto && grupa && konto.grupa_glowna === grupa.nazwa);
  let powodDodania = ctx.blokada;
  if (!powodDodania && !zmienne.length) powodDodania = "Nie ma kont, których grupy można zmieniać z tej strony.";
  if (!powodDodania && !grupa) powodDodania = "Brak grup do wyboru.";
  if (!powodDodania && nalezy) powodDodania = "Konto już należy do tej grupy.";
  if (!powodDodania && glowna) powodDodania = "To grupa główna konta.";
  const powodUsuniecia = ctx.blokada || (!zmienne.length ? "Nie ma kont, których grupy można zmieniać z tej strony." : (!nalezy ? "Konto nie należy do tej grupy jako członek dodatkowy." : null));
  const akcja = (nazwaAkcji, tekst, powod, opisRef, wariant) => przyciskAkcji({
    klucz: "konta|grupy|" + nazwaAkcji, tekst, maly: false, wariant, dostepna: !powod, powodBlokady: powod, etykietaDostepna: tekst + ": konto " + f.konto + ", grupa " + f.grupa,
    opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski[opisRef],
    dziala: () => otworzOknoAkcji(kontekstZarzadzania(nazwaAkcji, ctx.nazwa, { konto: konto.nazwa, grupa: grupa.nazwa }, "Konta", [["Serwer", ctx.nazwa], ["Konto", konto.nazwa], ["Grupa", grupa.nazwa]])),
  });
  return blok({ klucz: "konta-grupy", kicker: "Grupy", tytul: "Członkostwo w grupach" },
    h("div", { klasa: "formularz-zarzadzania", klucz: "konta|formularz-grupy" },
      poleWyboru({
        klucz: "konto-grupy", etykieta: "Konto", wartosc: f.konto, opis: OPISY.zarzadzanie.pola.kontoGrupy,
        opcje: zmienne.length ? zmienne.map((k) => [k.nazwa, k.nazwa]) : [["", "brak kont"]], zmiana: (v) => { f.konto = v; odswiezWidok(); },
      }),
      poleWyboru({
        klucz: "grupa-konta", etykieta: "Grupa", wartosc: f.grupa, opis: OPISY.zarzadzanie.pola.grupaKonta,
        opcje: grupy.length ? grupy.map((g) => [g.nazwa, g.nazwa + (g.wrazliwa ? " (szerokie uprawnienia)" : "")]) : [["", "brak grup"]], zmiana: (v) => { f.grupa = v; odswiezWidok(); },
      }),
      akcja("dodaj-konto-do-grupy", "Dodaj do grupy", powodDodania, "dodajDoGrupy", "przycisk-obrys"),
      akcja("usun-konto-z-grupy", "Usuń z grupy", powodUsuniecia, "usunZGrupy", "przycisk-obrys")));
}

function blokHaslaKontaSystemu(ctx, konta) {
  const zmienne = konta;
  const f = formularzZarzadzania("haslo-konta|" + ctx.nazwa, FORMULARZ_HASLA_KONTA);
  if (!zmienne.some((k) => k.nazwa === f.konto)) f.konto = zmienne.length ? zmienne[0].nazwa : "";
  let powod = ctx.blokada;
  if (!powod && !zmienne.length) powod = "Nie ma kont, którym można ustawić hasło z tej strony.";
  if (!powod && f.haslo.length < MIN_DLUGOSC_HASLA_KONTA) powod = "Hasło musi mieć co najmniej " + MIN_DLUGOSC_HASLA_KONTA + " znaków.";
  if (!powod && f.haslo.length > 128) powod = "Hasło może mieć najwyżej 128 znaków.";
  if (!powod && f.haslo !== f.haslo.trim()) powod = "Hasło nie może zaczynać się ani kończyć spacją.";
  if (!powod && f.haslo.toLowerCase().includes(f.konto.toLowerCase())) powod = "Hasło nie może zawierać nazwy konta.";
  if (!powod && f.haslo !== f.powtorz) powod = "Oba wpisy hasła muszą być takie same.";
  return blok({ klucz: "konta-haslo", kicker: "Hasło", tytul: "Ustaw hasło konta", podtytul: "Hasło trafia do usługi tylko w treści żądania i nie jest zapisywane w dzienniku ani w adresie strony." },
    h("form", { klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "konta|formularz-hasla", onsubmit: (e) => { e.preventDefault(); } },
      poleWyboru({
        klucz: "konto-hasla", etykieta: "Konto z nowym hasłem", wartosc: f.konto, opis: OPISY.zarzadzanie.pola.kontoHasla,
        opcje: zmienne.length ? zmienne.map((k) => [k.nazwa, k.nazwa]) : [["", "brak kont"]], zmiana: (v) => { f.konto = v; odswiezWidok(); },
      }),
      poleTekstowe({ klucz: "nowe-haslo", etykieta: "Nowe hasło", typ: "password", wartosc: f.haslo, maks: 128, opis: OPISY.zarzadzanie.pola.noweHaslo, zmiana: (v) => { f.haslo = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "powtorz-haslo", etykieta: "Powtórz hasło", typ: "password", wartosc: f.powtorz, maks: 128, opis: OPISY.zarzadzanie.pola.powtorzHaslo, zmiana: (v) => { f.powtorz = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "konta|haslo|ustaw", tekst: "Ustaw hasło", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Ustaw hasło konta " + f.konto + " na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.ustawHaslo,
        dziala: () => {
          const kontekst = kontekstZarzadzania("ustaw-haslo-konta", ctx.nazwa, { konto: f.konto }, "Konta", [["Serwer", ctx.nazwa], ["Konto", f.konto]]);
          kontekst.sekret = f.haslo;
          f.haslo = "";
          f.powtorz = "";
          for (const idPola of ["zarz-nowe-haslo", "zarz-powtorz-haslo"]) {
            const wejscie = id(idPola);
            if (wejscie) wejscie.value = "";
          }
          odswiezWidok();
          otworzOknoAkcji(kontekst);
        },
      })));
}

export function trescKonta(ctx) {
  const { w, d, konta } = daneKont(ctx);
  const { wstep } = wstepZarzadzania(ctx, "konta", { bezPolaczenia: "Konta są dostępne, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram konta serwera…" });
  if (!d) return { statystyki: [], tresc: [wstep] };
  const grupyWrazliwe = new Set(tablica(d.grupy).filter((g) => g && g.wrazliwa).map((g) => g.nazwa));
  const zablokowane = konta.filter((k) => k.zablokowane).length;
  const wiersze = wierszeKont(ctx, konta, grupyWrazliwe);
  return {
    statystyki: [
      { etykieta: "Konta", wartosc: String(konta.length) },
      { etykieta: "Zablokowane", wartosc: String(zablokowane), plakietka: zablokowane ? plakietka("uwaga", "Zablokowane") : null },
      { etykieta: "Z logowaniem", wartosc: String(konta.filter((k) => k.powloka_logowania).length), kontekst: "mają powłokę" },
      { etykieta: "Krytyczne", wartosc: String(konta.filter((k) => k.krytyczne).length), kontekst: "właściciela, usług i systemowe" },
    ],
    tresc: [
      wstep, notatkaNapraw(ctx),
      blok({ klucz: "konta-lista" },
        tabela({
          id: "tabela-konta", rejestr: "zarzadzanie", etykieta: "Konta użytkowników serwera", zaznaczanie: zaznaczanieKont(ctx.nazwa),
          kolumny: [
            { id: "konto", naglowek: "Konto", glowna: true, opisRef: "zarzadzanie.kolumny.konta.konto" }, { id: "stan", naglowek: "Stan", opisRef: "zarzadzanie.kolumny.konta.stan" },
            { id: "grupy", naglowek: "Grupy", priorytet: 2, opisRef: "zarzadzanie.kolumny.konta.grupy" }, { id: "logowanie", naglowek: "Ostatnie logowanie", priorytet: 3, opisRef: "zarzadzanie.kolumny.konta.logowanie" },
            { id: "klucze", naglowek: "Klucze SSH", liczba: true, priorytet: 3, opisRef: "zarzadzanie.kolumny.konta.klucze" }, { id: "akcja", naglowek: "Działanie", akcja: true, opisRef: "zarzadzanie.kolumny.konta.akcja" },
          ],
          wiersze, pusty: "Na tym serwerze nie ma kont użytkowników.",
        })),
      blokGrupKont(ctx, d, konta),
      blokHaslaKontaSystemu(ctx, konta),
      blokNowegoKonta(ctx, d),
      w.pobrano ? h("p", { klasa: "przyciszone", klucz: "konta|pobrano" }, "Pobrano " + dataGodzina(d.pobrano)) : null,
    ],
  };
}
