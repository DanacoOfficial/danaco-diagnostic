import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, godzina, ilosc, liczbaLub, tablica, tekstLub, wiek, wiekOd } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresUslugi, zParametrami, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pasujeDoTekstu, pustyPoFiltrze, wartoscWymiaru } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { ETYKIETY_RYZYKA, notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { adresZadania, nazwaZadania, zadaniaZStanu } from "../zadania/zadania.js";
import { formularzZarzadzania, pobierzOdczytZarzadzania, poleWyboru, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { POZIOMY_DZIENNIKA, pobierzDziennikSystemowy } from "../dzienniki/dzienniki.js";
import { sekcjaSzczegolow } from "../szczegoly/szczegoly.js";
import { kontekstAkcjiUslugi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe, zaznaczanie } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Usługi ---------- */

/* ---------- Opis usług i porządek procesów: projekty, ważność, stany sesji ---------- */
const NAZWY_PROJEKTOW = {
  system: "System", infrastruktura: "Infrastruktura Danaco", "nexus-1.0": "Nexus 1.0", "nexus-2.0": "Nexus 2.0", "danaco-lex": "danaco-lex",
  "e-kancelaria": "e-kancelaria", "danaco-group": "danaco-group", poczta: "Poczta", diagnostyka: "Diagnostyka", claude: "Claude Code",
};

export const WAZNOSCI = {
  system: { tekst: "System", haslo: "System — nie ruszać", poziom: "neutralna", opis: "System — nie ruszać. Część systemu albo infrastruktury, od której zależy działanie serwera." },
  projekt: { tekst: "Projekt", haslo: "Projekt — działa dla klientów", poziom: "info", opis: "Projekt — działa dla klientów. Zatrzymanie będzie zauważalne." },
  narzedzie: { tekst: "Narzędzie", haslo: "Narzędzie — można zatrzymać", poziom: "neutralna", opis: "Narzędzie — można zatrzymać. Usługa pomocnicza albo środowisko testowe; klienci tego nie odczują." },
  pozostalosc: { tekst: "Pozostałość", haslo: "Pozostałość — można zakończyć", poziom: "uwaga", opis: "Pozostałość — można zakończyć. Procesy zostały po zakończonej sesji i nikt na nie nie czeka." },
};

const WAZNOSCI_NA_LISCIE = ["system", "projekt", "narzedzie", "pozostalosc"];

export function nazwaProjektu(idProjektu) {
  return idProjektu ? (NAZWY_PROJEKTOW[idProjektu] || String(idProjektu)) : null;
}

export function plakietkaWaznosci(w) {
  const m = WAZNOSCI[w];
  return m ? plakietka(m.poziom, m.tekst, m.opis) : h("span", { klasa: "brak", opis: "Ta pozycja nie ma jeszcze oceny ważności." }, "Bez oceny");
}

export function komorkaProjektu(idProjektu) {
  const nazwa = nazwaProjektu(idProjektu);
  return nazwa ? h("span", { klasa: "plakietka-rola", opis: "Projekt: " + nazwa + "." }, nazwa) : h("span", { klasa: "brak" }, "—");
}

/* Przyciski filtra „projekt” i „ważność” z liczbą pozycji; pozycja bez projektu albo oceny ma wartość „brak”. */
export function wymiaryProjektuIWaznosci(lista) {
  const projekty = new Map();
  const waznosci = new Map();
  for (const x of lista) {
    const p = x.projekt || "brak";
    projekty.set(p, (projekty.get(p) || 0) + 1);
    const w = WAZNOSCI[x.waznosc] ? x.waznosc : "brak";
    waznosci.set(w, (waznosci.get(w) || 0) + 1);
  }
  const nazwaDoSortu = (p) => String(nazwaProjektu(p === "brak" ? null : p) || "￿");
  const opcjeProjektow = [{ wartosc: "wszystkie", tekst: "Wszystkie projekty", liczba: lista.length }]
    .concat([...projekty.entries()].sort((a, b) => nazwaDoSortu(a[0]).localeCompare(nazwaDoSortu(b[0]))).map(([p, n]) => ({
      wartosc: p, tekst: nazwaProjektu(p === "brak" ? null : p) || "Bez projektu", liczba: n,
      opis: "Pokazuje tylko pozycje: " + (nazwaProjektu(p === "brak" ? null : p) || "bez przypisanego projektu") + ".",
    })));
  const opcjeWaznosci = [{ wartosc: "wszystkie", tekst: "Każda ważność", liczba: lista.length }]
    .concat(WAZNOSCI_NA_LISCIE.concat(["brak"]).filter((w) => waznosci.has(w)).map((w) => ({
      wartosc: w, tekst: w === "brak" ? "Bez oceny" : WAZNOSCI[w].tekst, liczba: waznosci.get(w), opis: w === "brak" ? "Pozycje bez oceny ważności." : WAZNOSCI[w].opis,
    })));
  return [{ pole: "projekt", etykieta: "Filtr według projektu", opcje: opcjeProjektow }, { pole: "waznosc", etykieta: "Filtr według ważności", opcje: opcjeWaznosci }];
}

export function zgodneZWymiarami(x, f) {
  const projekt = wartoscWymiaru(f, "projekt");
  const waznosc = wartoscWymiaru(f, "waznosc");
  return (projekt === "wszystkie" || (x.projekt || "brak") === projekt) && (waznosc === "wszystkie" || (WAZNOSCI[x.waznosc] ? x.waznosc : "brak") === waznosc);
}

export const STANY_SESJI_CLAUDE = {
  aktywna: ["ok", "Aktywna"], bezczynna: ["neutralna", "Bezczynna"], zakonczona: ["uwaga", "Zakończona"], ssh: ["info", "Z innego serwera"],
  reczna: ["neutralna", "Uruchomiona ręcznie"], nieznana: ["neutralna", "Sesja nieznana"],
};

export function plakietkaStanuSesji(stan, bezczynnaOd) {
  const m = STANY_SESJI_CLAUDE[stan];
  if (!m) return h("span", { klasa: "brak" }, "—");
  const dodatek = stan === "bezczynna" && Number.isFinite(bezczynnaOd) ? " od " + wiek(bezczynnaOd) : "";
  return plakietka(m[0], m[1] + dodatek, OPISY.stanySesjiClaude[stan] || null);
}

export const STANY_USLUG = {
  dziala: ["ok", "Działa"], zatrzymana: ["neutralna", "Zatrzymana"], awaria: ["krytyczne", "Błąd"], uruchamia: ["info", "Uruchamia się"], zatrzymuje: ["info", "Zatrzymuje się"],
};

export function uslugi(st) {
  return tablica(st.uslugi).filter((u) => u && typeof u === "object" && typeof u.jednostka === "string");
}

export function problemUslugi(u) {
  return u.stan !== "dziala" || liczbaLub(u.restarty, 0) >= 3;
}

export const DZIALANIA_USLUG = {
  "uruchom-usluge": { tekst: "Uruchom", tytul: "Uruchomić usługę?", etykieta: "Uruchom usługę ", opis: (u) => "Uruchomi usługę " + u.jednostka + ". Ryzyko: niskie. Wymaga potwierdzenia." },
  "restart-uslugi": {
    tekst: "Uruchom ponownie", tytul: "Uruchomić ponownie usługę?", etykieta: "Uruchom ponownie usługę ",
    opis: (u) => "Zatrzyma usługę " + u.jednostka + " i uruchomi ją od nowa. Przez kilka sekund usługa nie odpowiada, a trwające połączenia zostaną przerwane. Po ponownym uruchomieniu usługa powinna wrócić do pracy; jeśli nie wystartuje, zobaczysz przy niej stan „Błąd”. Ryzyko: " + ETYKIETY_RYZYKA[ryzykoUslugi(u, "restart-uslugi").poziom] + ". Wymaga potwierdzenia.",
  },
  "zatrzymaj-usluge": {
    tekst: "Zatrzymaj", tytul: "Zatrzymać usługę?", etykieta: "Zatrzymaj usługę ",
    opis: (u) => "Zatrzyma usługę " + u.jednostka + ". Do czasu ręcznego uruchomienia nie będzie działać. Przed potwierdzeniem zobaczysz, co od niej zależy. Ryzyko: " + ETYKIETY_RYZYKA[ryzykoUslugi(u, "zatrzymaj-usluge").poziom] + ". Wymaga potwierdzenia.",
  },
  "wlacz-usluge-przy-starcie": { tekst: "Włącz przy starcie", tytul: "Włączyć uruchamianie przy starcie serwera?", etykieta: "Włącz przy starcie usługę ", opis: (u) => "Usługa " + u.jednostka + " będzie uruchamiać się sama po każdym uruchomieniu serwera. Teraz nic nie zmienia. Ryzyko: niskie. Wymaga potwierdzenia." },
  "wylacz-usluge-przy-starcie": { tekst: "Wyłącz przy starcie", tytul: "Wyłączyć uruchamianie przy starcie serwera?", etykieta: "Wyłącz przy starcie usługę ", opis: (u) => "Usługa " + u.jednostka + " nie będzie uruchamiać się po uruchomieniu serwera. Teraz nic nie zatrzymuje. Ryzyko: " + ETYKIETY_RYZYKA[ryzykoUslugi(u, "wylacz-usluge-przy-starcie").poziom] + ". Wymaga potwierdzenia." },
};

// Ikony zwartych przycisków w wierszu listy (tekst zostaje dla czytnika ekranu i w dymku).
const IKONY_DZIALAN_USLUG = { "uruchom-usluge": "start", "restart-uslugi": "odswiez", "zatrzymaj-usluge": "stop", "wlacz-usluge-przy-starcie": "plus", "wylacz-usluge-przy-starcie": "zamknij" };

export const KOLEJNOSC_DZIALAN_USLUG = ["uruchom-usluge", "restart-uslugi", "zatrzymaj-usluge", "wlacz-usluge-przy-starcie", "wylacz-usluge-przy-starcie"];

const DZIALANIA_USLUG_NA_LISCIE = ["uruchom-usluge", "restart-uslugi", "zatrzymaj-usluge"];

export const ETYKIETY_PLIKU_USLUGI = { enabled: "tak", "enabled-runtime": "tak (do ponownego uruchomienia serwera)", disabled: "nie", static: "nie (usługa wbudowana)", masked: "nie (usługa zamaskowana)", indirect: "nie (uruchamia ją inny element systemu)", generated: "nie (usługa utworzona przez system)" };

function uslugiGlowne(st) {
  return uslugi(st).filter((u) => !u.dodatkowa);
}

export function akcjeUslugi(u) {
  return Array.isArray(u.akcje) ? u.akcje.filter((a) => DZIALANIA_USLUG[a]) : (u.restart_dozwolony ? ["restart-uslugi"] : []);
}

export function blokadyUslugi(u) {
  if (u.blokady && typeof u.blokady === "object" && !Array.isArray(u.blokady)) return u.blokady;
  return {};
}

export function ryzykoUslugi(u, akcja) {
  if (akcja === "uruchom-usluge" || akcja === "wlacz-usluge-przy-starcie") return { poziom: "niskie", powod: "Zmiana nie przerywa niczego, co teraz działa." };
  if (u.krytyczna === true && u.skutki_krytyczne && akcja !== "uruchom-usluge" && akcja !== "wlacz-usluge-przy-starcie" && (akcja !== "restart-uslugi" || u.stan === "dziala")) {
    const skutek = akcja === "zatrzymaj-usluge" ? u.skutki_krytyczne.zatrzymanie : (akcja === "wylacz-usluge-przy-starcie" ? u.skutki_krytyczne.wylaczenie : u.skutki_krytyczne.restart);
    if (skutek && !(akcja === "restart-uslugi" && u.jednostka === "danaco-diagnostic.service")) return { poziom: "wysokie", powod: "To usługa krytyczna dla serwera: " + skutek };
  }
  if (akcja === "wylacz-usluge-przy-starcie") return u.stan === "dziala" ? { poziom: "srednie", powod: "Po ponownym uruchomieniu serwera usługa nie wstanie, a łatwo to przeoczyć." } : { poziom: "niskie", powod: "Usługa już teraz nie działa, a zmiana dotyczy tylko następnego uruchomienia serwera." };
  if (akcja === "zatrzymaj-usluge") return { poziom: "srednie", powod: "Usługa przestanie odpowiadać, a jej użytkownicy zobaczą przerwę w działaniu." };
  if (u.stan !== "dziala") return { poziom: "niskie", powod: "Usługa i tak nie działa poprawnie, więc ponowne uruchomienie niczego nie zepsuje." };
  if (u.jednostka === "danaco-diagnostic.service") return { poziom: "niskie", powod: "To usługa tej strony. Strona straci połączenie na kilka sekund i połączy się sama." };
  if (u.krytyczna === true) return { poziom: "wysokie", powod: "Od tej usługi zależy działanie stron albo całego serwera, a błąd przy starcie byłby od razu widoczny." };
  return { poziom: "srednie", powod: "Usługa działa i może być w użyciu: na kilka sekund przestanie odpowiadać, a trwające połączenia zostaną przerwane." };
}

export function przyciskDzialaniaUslugi(u, akcja, ctx, opcje) {
  const o = opcje || {};
  const d = DZIALANIA_USLUG[akcja];
  return przyciskAkcji({
    klucz: "uslugi|" + u.jednostka + "|" + akcja + (o.duzy ? "|duzy" : ""), tekst: d.tekst, maly: !o.duzy, wSiatce: !o.duzy && !o.dodatkowy, wariant: o.duzy && !o.glowny ? "przycisk-obrys" : null,
    zwarty: o.zwarty, ikona: o.zwarty ? IKONY_DZIALAN_USLUG[akcja] : null,
    dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: d.etykieta + u.jednostka, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : d.opis(u),
    dziala: () => otworzOknoAkcji(kontekstAkcjiUslugi(akcja, u, ctx.nazwa)),
  });
}

function przyciskiUslugiNaLiscie(u, ctx) {
  const akcje = DZIALANIA_USLUG_NA_LISCIE.filter((a) => akcjeUslugi(u).includes(a));
  if (akcje.length) return h("span", { klasa: "przycisk-grupa", klucz: "uslugi|" + u.jednostka + "|grupa" }, akcje.map((a, i) => przyciskDzialaniaUslugi(u, a, ctx, { dodatkowy: i > 0, zwarty: true })));
  const blokady = blokadyUslugi(u);
  const powod = blokady["restart-uslugi"] || blokady["zatrzymaj-usluge"] || blokady["uruchom-usluge"];
  if (!powod) return h("span", { klasa: "przyciszone", klucz: "uslugi|" + u.jednostka + "|brak" }, "—");
  return h("span", { klasa: "przycisk-blokada", klucz: "uslugi|" + u.jednostka + "|blokada", opis: powod }, ikona("blokada"), h("span", null, u.zamaskowana ? "Zamaskowana" : "Bez zmiany"), h("span", { klasa: "tylko-czytnik" }, ": " + powod));
}

/* ---------- Zaznaczanie hurtowe usług: uruchom, uruchom ponownie, zatrzymaj, włącz i wyłącz przy starcie dla wielu naraz ----------
   Usługi krytyczne i usługa tej strony nie wchodzą w zatrzymanie, restart ani wyłączenie przy starcie hurtem (tylko pojedynczo, z pełnym opisem skutku). */
/* Gotowe zdania okna hurtowego na akcję (zamiast składania z tytułu pojedynczej akcji, A08-22); o pomijaniu usług krytycznych mówią tylko akcje, które je pomijają. */
const ZDANIA_HURTOWE_USLUG = {
  "uruchom-usluge": { tytul: "Uruchomić zaznaczone usługi?", opis: "Uruchamia zaznaczone usługi." },
  "restart-uslugi": { tytul: "Uruchomić ponownie zaznaczone usługi?", opis: "Uruchamia ponownie zaznaczone usługi. Usługi krytyczne dla serwera są pomijane (można je uruchomić ponownie tylko pojedynczo, z opisem skutku)." },
  "zatrzymaj-usluge": { tytul: "Zatrzymać zaznaczone usługi?", opis: "Zatrzymuje zaznaczone usługi. Usługi krytyczne dla serwera są pomijane (można je zatrzymać tylko pojedynczo, z opisem skutku)." },
  "wlacz-usluge-przy-starcie": { tytul: "Włączyć uruchamianie zaznaczonych usług przy starcie serwera?", opis: "Zaznaczone usługi będą uruchamiać się same po każdym uruchomieniu serwera." },
  "wylacz-usluge-przy-starcie": { tytul: "Wyłączyć uruchamianie zaznaczonych usług przy starcie serwera?", opis: "Zaznaczone usługi nie będą uruchamiać się po uruchomieniu serwera. Usługi krytyczne dla serwera są pomijane (można je wyłączyć tylko pojedynczo, z opisem skutku)." },
};

const SKUTKI_HURTOWE_USLUG = {
  "uruchom-usluge": { coSieStanie: ["Każda usługa zostanie uruchomiona; przy błędzie startu jej wynik pokaże przyczynę."], cofniecie: "Tak: usługi można zatrzymać z powrotem." },
  "restart-uslugi": { coSieStanie: ["Każda usługa zostanie zatrzymana i uruchomiona od nowa; przez kilka sekund nie odpowiada, a trwające połączenia zostaną przerwane."], cofniecie: "Restartu nie da się wycofać; usługi wracają do pracy same." },
  "zatrzymaj-usluge": { coSieStanie: ["Każda usługa zostanie zatrzymana do ręcznego uruchomienia; trwające połączenia zostaną przerwane."], cofniecie: "Tak: przycisk „Uruchom” (także hurtowo)." },
  "wlacz-usluge-przy-starcie": { coSieStanie: ["Usługi będą uruchamiać się same po każdym uruchomieniu serwera. To, czy działają teraz, się nie zmienia."], cofniecie: "Tak: „Wyłącz przy starcie”." },
  "wylacz-usluge-przy-starcie": { coSieStanie: ["Usługi nie wstaną po uruchomieniu serwera. To, czy działają teraz, się nie zmienia."], cofniecie: "Tak: „Włącz przy starcie”." },
};

const RYZYKA_KOLEJNOSC = ["niskie", "srednie", "wysokie"];

function powodHurtowyUslugi(u, akcja) {
  if (!akcjeUslugi(u).includes(akcja)) return blokadyUslugi(u)[akcja] || "Ta czynność nie dotyczy usługi w jej obecnym stanie.";
  const niszczy = akcja === "restart-uslugi" || akcja === "zatrzymaj-usluge" || akcja === "wylacz-usluge-przy-starcie";
  if (niszczy && u.jednostka === "danaco-diagnostic.service") return "To usługa tej strony — tylko pojedynczo.";
  if (niszczy && u.krytyczna === true) return "Usługa krytyczna dla serwera — tylko pojedynczo, z pełnym opisem skutku.";
  return true;
}

function zaznaczanieUslug(klucz, serwer, lista, akcjeDozwolone) {
  return zaznaczanie(klucz, {
    etykieta: "usługi",
    elementy: lista.map((u) => ({ id: u.jednostka, etykieta: u.jednostka, dostepny: akcjeUslugi(u).length > 0, powod: blokadyUslugi(u)["restart-uslugi"] || "Usługi nie można zmieniać z tej strony.", dane: { u, serwer } })),
    akcje: akcjeDozwolone.map((a) => ({
      id: a, tekst: DZIALANIA_USLUG[a].tekst, niszczaca: a === "zatrzymaj-usluge" || a === "wylacz-usluge-przy-starcie", rownolegle: 3,
      tytul: ZDANIA_HURTOWE_USLUG[a].tytul, przycisk: DZIALANIA_USLUG[a].tekst,
      pytanie: DZIALANIA_USLUG[a].tekst + " — serwer " + serwer, opis: ZDANIA_HURTOWE_USLUG[a].opis,
      ryzyko: (poz) => RYZYKA_KOLEJNOSC[Math.max(0, ...poz.map((e) => RYZYKA_KOLEJNOSC.indexOf(ryzykoUslugi(e.dane.u, a).poziom)))],
      coSieStanie: SKUTKI_HURTOWE_USLUG[a].coSieStanie, cofniecie: SKUTKI_HURTOWE_USLUG[a].cofniecie,
      dostepnaDla: (el) => powodHurtowyUslugi(el.dane.u, a),
      wykonaj: (el) => wykonajNaprawe(el.dane.serwer, a, { jednostka: el.dane.u.jednostka }),
    })),
  });
}

export function ocenaObszaruUslugi(ctx) {
  const st = ctx.st;
  if (st.uslugi && !Array.isArray(st.uslugi) && st.uslugi.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o usługach" };
  const w = uslugiGlowne(st);
  const bledy = w.filter((u) => u.stan === "awaria").length;
  const dziala = w.filter((u) => u.stan === "dziala").length;
  const inne = w.length - bledy - dziala;
  return {
    poziom: bledy ? "krytyczne" : (inne ? "uwaga" : "ok"),
    fakt: ilosc(dziala, "usługa działa", "usługi działają", "usług działa") + (bledy ? ", " + bledy + " z błędem" : "") + (inne ? ", " + inne + " w innym stanie" : ""),
    znacznik: bledy ? { tekst: String(bledy), poziom: "krytyczne", etykieta: ilosc(bledy, "usługa z błędem", "usługi z błędem", "usług z błędem") } : (inne ? { tekst: String(inne), poziom: "uwaga", etykieta: ilosc(inne, "usługa w innym stanie", "usługi w innym stanie", "usług w innym stanie") } : null),
  };
}

const FILTRY_USLUG = {
  wszystkie: () => true,
  danaco: (u) => u.wlasna === true || String(u.jednostka).startsWith("danaco-"),
  dzialajace: (u) => u.stan === "dziala",
  zatrzymane: (u) => u.stan === "zatrzymana",
  "z-bledem": (u) => u.stan === "awaria",
};

export function trescUslugi(ctx) {
  const st = ctx.st;
  const brak = st.uslugi && !Array.isArray(st.uslugi) ? niedostepna(st.uslugi) : null;
  const wszystkie = uslugi(st);
  const glowne = uslugiGlowne(st);
  const klucz = ctx.nazwa + "|uslugi";
  const f = filtrListy(klucz);
  const bledy = glowne.filter((u) => u.stan === "awaria").length;
  const dziala = glowne.filter((u) => u.stan === "dziala").length;
  const filtrGrupy = FILTRY_USLUG[f.grupa] || FILTRY_USLUG.wszystkie;
  const widoczne = wszystkie
    .filter(filtrGrupy)
    .filter((u) => zgodneZWymiarami(u, f))
    .filter((u) => pasujeDoTekstu(u.jednostka + " " + (u.opis || "") + " " + (u.opis_prosty || "") + " " + (nazwaProjektu(u.projekt) || ""), f.tekst))
    .sort((a, b) => (a.dodatkowa ? 1 : 0) - (b.dodatkowa ? 1 : 0) || (a.stan === "awaria" ? 0 : 1) - (b.stan === "awaria" ? 0 : 1) || (problemUslugi(b) ? 1 : 0) - (problemUslugi(a) ? 1 : 0) || String(a.jednostka).localeCompare(String(b.jednostka)));
  const zu = zaznaczanieUslug(klucz + "|zh", ctx.nazwa, widoczne.filter((u) => !u.niewczytana), KOLEJNOSC_DZIALAN_USLUG);
  const wiersze = widoczne.filter((u) => !u.niewczytana).map((u) => {
    const m = STANY_USLUG[u.stan] || ["neutralna", String(u.stan)];
    const problem = !u.dodatkowa && problemUslugi(u);
    return {
      klucz: u.jednostka, klasa: u.stan === "awaria" && !u.dodatkowa ? "tabela-blad" : (problem ? "tabela-problem" : null),
      komorki: {
        jednostka: { tresc: [linkWiersza(u.jednostka, adresUslugi(ctx.nazwa, u.jednostka)), drugaLinia(tekstLub(u.opis_prosty || u.opis, null))] },
        projekt: { tresc: komorkaProjektu(u.projekt) },
        waznosc: { tresc: plakietkaWaznosci(u.waznosc) },
        stan: { tresc: [plakietka(m[0], m[1], OPISY.stany.usluga[u.stan] || null), u.uwaga ? h("span", { klasa: "tylko-czytnik" }, " " + u.uwaga) : null], opis: u.uwaga || null },
        od: { tresc: wiekOd(u.od), opis: u.od ? "Usługa jest w tym stanie od " + dataGodzina(u.od) + "." : null },
        pamiec: bajty(u.pamiec_b),
        restarty: liczbaLub(u.restarty, 0) > 0 ? h("span", { klasa: "tekst-uwaga" }, String(u.restarty)) : "0",
        akcja: przyciskiUslugiNaLiscie(u, ctx),
        wybor: zu.komorka({ id: u.jednostka, etykieta: u.jednostka, dostepny: akcjeUslugi(u).length > 0, powod: blokadyUslugi(u)["restart-uslugi"] || "Usługi nie można zmieniać z tej strony." }),
      },
    };
  });
  const listy = ["tabela-uslugi", "tabela-uslugi-niewczytane"];
  return {
    statystyki: [
      { etykieta: "Działa", wartosc: String(dziala), opis: OPISY.stany.usluga.dziala },
      { etykieta: "Zakończone błędem", wartosc: String(bledy), plakietka: bledy ? plakietka("krytyczne", "Błąd") : null, opis: OPISY.stany.usluga.awaria },
      { etykieta: "W innym stanie", wartosc: String(glowne.length - bledy - dziala) },
      { etykieta: "Częste restarty", wartosc: String(glowne.filter((u) => liczbaLub(u.restarty, 0) >= 3).length), kontekst: "co najmniej 3 samoczynne", opis: OPISY.kolumny.uslugi.restarty },
      { etykieta: "Można zatrzymać", wartosc: String(wszystkie.filter((u) => akcjeUslugi(u).includes("zatrzymaj-usluge")).length), kontekst: "z " + wszystkie.length, opis: OPISY.kolumny.uslugi.akcja },
      { etykieta: "Działają dla klientów", wartosc: String(wszystkie.filter((u) => u.waznosc === "projekt" && u.stan === "dziala").length), kontekst: "usługi projektów", opis: WAZNOSCI.projekt.opis },
    ],
    tresc: [brak, notatkaNapraw(ctx), blok({ klucz: "uslugi" },
      filtry({
        klucz, listy, etykieta: "Filtr usług", szukaj: "Szukaj usługi", wymiary: wymiaryProjektuIWaznosci(wszystkie),
        grupy: [
          { wartosc: "wszystkie", tekst: "Wszystkie", liczba: wszystkie.length },
          { wartosc: "danaco", tekst: "Danaco", liczba: wszystkie.filter(FILTRY_USLUG.danaco).length, opis: "Pokazuje usługi Danaco: te, których nazwa zaczyna się od „danaco-”, i inne usługi firmy." },
          { wartosc: "dzialajace", tekst: "Działające", liczba: wszystkie.filter(FILTRY_USLUG.dzialajace).length },
          { wartosc: "zatrzymane", tekst: "Zatrzymane", liczba: wszystkie.filter(FILTRY_USLUG.zatrzymane).length, opis: "Pokazuje usługi, które są zatrzymane, także te, które celowo nie działają." },
          { wartosc: "z-bledem", tekst: "Z błędem", liczba: wszystkie.filter(FILTRY_USLUG["z-bledem"]).length, opis: "Pokazuje usługi, które zatrzymały się z powodu błędu." },
        ],
      }),
      zu.pasek(),
      h("div", { klucz: "lista|tabela-uslugi", "data-lista": "tabela-uslugi" }, tabelaStopniowa({
        id: "tabela-uslugi", rejestr: "uslugi", etykieta: "Usługi systemowe serwera", start: 15, krok: 25,
        kolumny: [
          zu.kolumna, { id: "jednostka", naglowek: "Usługa", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "waznosc", naglowek: "Ważność", priorytet: 2 },
          { id: "projekt", naglowek: "Projekt", priorytet: 2 }, { id: "od", naglowek: "Od kiedy", priorytet: 3 },
          { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 3 }, { id: "restarty", naglowek: "Ponowne uruchomienia", liczba: true, priorytet: 3 }, { id: "akcja", naglowek: "Działanie", akcja: true },
        ],
        wiersze, pusty: f.grupa === "wszystkie" && !f.tekst ? "Brak danych o usługach." : pustyPoFiltrze(klucz, listy, "Żadna usługa nie pasuje do filtra."),
      }))), blokUslugNiewczytanych(ctx, widoczne, klucz, listy)],
  };
}

/* ---------- Usługi niewczytane, dziennik usługi w karcie, przejścia usługa ↔ zadanie, filtr Dzienników z adresu ---------- */
const DZIENNIK_USLUGI = { karta: null, zAdresu: new Map() };

const PRZEDZIALY_DZIENNIKA_USLUGI = [["1h", "Ostatnia godzina"], ["24h", "Ostatnia doba"], ["7d", "Ostatnie 7 dni"]];

const FORMULARZ_DZIENNIKA_USLUGI = { przedzial: "7d", poziom: "7" };

const WZOR_JEDNOSTKI_DZIENNIKA = /^[A-Za-z0-9_\\][A-Za-z0-9@._:\\-]{0,119}\.(service|timer|socket|mount|path|target|slice|scope)$/;

const OPISY_DZIENNIKA_USLUGI = {
  odswiez: "Pobiera najnowsze wpisy dziennika tej usługi jeszcze raz. Niczego nie zmienia na serwerze.",
  przedzial: "Jak daleko wstecz szukać wpisów tej usługi. Pokazywanych jest najwyżej 100 najnowszych.",
};

function adresDziennikow(n, jednostka) {
  return zParametrami(adresObszaru(n, "dzienniki"), { jednostka });
}

/* Lista: usługi z plikiem włączonym albo wyłączonym, których systemd nie trzyma w pamięci (nie było ich w `list-units`). */
function blokUslugNiewczytanych(ctx, widoczne, klucz, listy) {
  const lista = widoczne.filter((u) => u.niewczytana);
  const wszystkich = uslugi(ctx.st).filter((u) => u.niewczytana).length;
  if (!wszystkich) return null;
  const zn = zaznaczanieUslug(klucz + "|zh-niewczytane", ctx.nazwa, lista, ["uruchom-usluge", "wlacz-usluge-przy-starcie", "wylacz-usluge-przy-starcie"]);
  const wiersze = lista.map((u) => {
    const akcje = KOLEJNOSC_DZIALAN_USLUG.filter((a) => a !== "restart-uslugi" && a !== "zatrzymaj-usluge" && akcjeUslugi(u).includes(a));
    const wlaczona = u.plik_jednostki === "enabled" || u.plik_jednostki === "enabled-runtime";
    return {
      klucz: "niewczytana|" + u.jednostka,
      komorki: {
        jednostka: { tresc: [linkWiersza(u.jednostka, adresUslugi(ctx.nazwa, u.jednostka)), drugaLinia(tekstLub(u.opis_prosty || u.opis, null))] },
        start: { tresc: plakietka(wlaczona ? "info" : "neutralna", wlaczona ? "Włączona" : "Wyłączona", wlaczona ? "Usługa jest włączona przy starcie, ale nic jej dotąd nie uruchomiło." : "Usługa nie uruchamia się razem z serwerem.") },
        projekt: { tresc: komorkaProjektu(u.projekt) },
        wybor: zn.komorka({ id: u.jednostka, etykieta: u.jednostka, dostepny: akcjeUslugi(u).length > 0, powod: "Usługi nie można zmieniać z tej strony." }),
        akcja: akcje.length ? h("span", { klasa: "przycisk-grupa", klucz: "niewczytana|" + u.jednostka + "|grupa" }, akcje.map((a, i) => przyciskDzialaniaUslugi(u, a, ctx, { dodatkowy: i > 0 })))
          : h("span", { klasa: "przyciszone", klucz: "niewczytana|" + u.jednostka + "|brak" }, "—"),
      },
    };
  });
  return blok({
    klucz: "uslugi-niewczytane", kicker: "Poza pamięcią systemu", tytul: "Usługi niewczytane", klasaTytulu: "k-tytul-karty",
    podtytul: "Zainstalowane usługi, których system nie trzyma teraz w pamięci, bo nic ich nie uruchomiło (" + wszystkich + "). Można je uruchomić albo ustawić ich uruchamianie przy starcie serwera, poza usługami zablokowanymi dla bezpieczeństwa (np. powłoką bez logowania).",
  }, zn.pasek(), h("div", { klucz: "lista|tabela-uslugi-niewczytane", "data-lista": "tabela-uslugi-niewczytane" }, tabelaStopniowa({
    id: "tabela-uslugi-niewczytane", rejestr: "uslugi", etykieta: "Usługi niewczytane do pamięci systemu", start: 10, krok: 25,
    kolumny: [
      zn.kolumna, { id: "jednostka", naglowek: "Usługa", glowna: true }, { id: "start", naglowek: "Przy starcie" },
      { id: "projekt", naglowek: "Projekt", priorytet: 2 }, { id: "akcja", naglowek: "Działanie", akcja: true },
    ],
    wiersze, pusty: pustyPoFiltrze(klucz, listy, "Żadna usługa niewczytana nie pasuje do filtra."),
  })));
}

/* Karta usługi: wyjaśnienie dla niewczytanej, wyzwalacze z przejściem do zadania, dziennik z odczytu „dziennik” z filtrem jednostki. */
export function sekcjaNiewczytanejUslugi(u) {
  if (!u.niewczytana) return null;
  return sekcjaSzczegolow("niewczytana", "Usługa poza pamięcią systemu",
    h("p", null, "System nie trzyma tej usługi w pamięci, bo od uruchomienia serwera nic jej nie uruchomiło. Nie ma więc stanu ani procesów. " +
      "Możesz ją uruchomić albo ustawić jej uruchamianie przy starcie serwera; po uruchomieniu trafi na główną listę usług."));
}

export function zadanieTimera(st, timer) {
  return zadaniaZStanu(st).find((z) => z.zadanie === timer) || null;
}

export function wyzwalaczeUslugi(serwer, st, u) {
  const lista = tablica(u.wyzwalacze).filter((x) => typeof x === "string");
  if (!lista.length) return "brak — działa stale albo uruchamia się przy starcie";
  return h("span", { klasa: "mono" }, lista.map((x, i) => [i ? ", " : null, zadanieTimera(st, x)
    ? h("a", { href: adresZadania(serwer, x), klucz: "wyzwalacz|" + x, opis: "Otwiera zadanie zaplanowane " + x.replace(/\.timer$/, "") + ": harmonogram, przebiegi i dziennik." }, x)
    : h("span", { klucz: "wyzwalacz|" + x }, x)]));
}

export function powiazaniaUslugi(serwer, st, u) {
  const zadania = tablica(u.wyzwalacze).map((x) => zadanieTimera(st, x)).filter(Boolean)
    .concat(zadaniaZStanu(st).filter((z) => z.usluga === u.jednostka && !tablica(u.wyzwalacze).includes(z.zadanie)));
  return zadania.map((z) => ({ tekst: "Zadanie " + nazwaZadania(z), adres: adresZadania(serwer, z.zadanie) }))
    .concat([{ tekst: "Dziennik usługi w zakładce Dzienniki", adres: adresDziennikow(serwer, u.jednostka) }]);
}

function dziennikUslugi(serwer, jednostka) {
  const klucz = serwer + "|usluga-dziennik|" + jednostka;
  return { w: wpisZarzadzania(klucz), f: formularzZarzadzania("dziennik-uslugi|" + klucz, FORMULARZ_DZIENNIKA_USLUGI), klucz };
}

function pobierzDziennikUslugi(serwer, jednostka) {
  const { w, f, klucz } = dziennikUslugi(serwer, jednostka);
  if (w.trwa) return;
  pobierzOdczytZarzadzania(serwer, "dziennik", { jednostka, przedzial: f.przedzial, poziom: Number(f.poziom), strona: 1 }, klucz);
}

function wierszDziennikaUslugi(x, i) {
  const znacznik = x.poziom === "blad" ? "[błąd] " : (x.poziom === "uwaga" ? "[uwaga] " : "");
  return h("span", {
    klasa: ["dziennik-zadania-wiersz", x.poziom === "blad" && "tekst-krytyczne", x.poziom === "uwaga" && "tekst-uwaga"], klucz: "usluga|wiersz|" + i,
  }, (dataGodzina(x.czas) || "—") + "  " + znacznik + tekstLub(x.tekst, ""));
}

export function sekcjaDziennikaUslugi(ctx, u) {
  const { w, f } = dziennikUslugi(ctx.nazwa, u.jednostka);
  const wpisy = w.dane ? tablica(w.dane.wpisy) : [];
  const nazwaPrzedzialu = (PRZEDZIALY_DZIENNIKA_USLUGI.find((p) => p[0] === f.przedzial) || PRZEDZIALY_DZIENNIKA_USLUGI[2])[1].toLowerCase();
  let tresc;
  if (app.tryb !== "na-zywo") {
    tresc = [pustyKomunikat("Dziennik usługi jest dostępny, gdy strona ma połączenie z usługą diagnostyki. W terminalu serwera pokaże go polecenie:", "info"),
      h("pre", { klasa: "blok-polecenia", klucz: "usluga|dziennik|polecenie" }, "journalctl -u " + u.jednostka + " -n 100")];
  } else if (!w.dane) {
    tresc = w.blad
      ? komunikat("uwaga", w.blad, h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "usluga|dziennik|ponow", opis: OPISY.zarzadzanie.przyciski.ponow, onclick: () => pobierzDziennikUslugi(ctx.nazwa, u.jednostka) }, "Spróbuj ponownie"))
      : h("p", { klasa: "ladowanie", rola: "status", klucz: "usluga|dziennik|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram dziennik usługi…");
  } else if (!wpisy.length) {
    tresc = [w.blad ? komunikat("uwaga", w.blad + " Pokazuję dane sprzed chwili.") : null,
      pustyKomunikat("Usługa nie zapisała żadnego wpisu w dzienniku (" + nazwaPrzedzialu + ").", "info")];
  } else {
    tresc = [
      w.blad ? komunikat("uwaga", w.blad + " Pokazuję dane sprzed chwili.") : null,
      h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "usluga|dziennik|opis", rola: "status" }, (w.dane.jest_wiecej ? "Najnowsze " + wpisy.length + " wpisów" : ilosc(wpisy.length, "wpis", "wpisy", "wpisów")) +
        " (" + nazwaPrzedzialu + "), od najnowszego. Pobrano " + (godzina(w.dane.pobrano, true) || "przed chwilą") + "."),
      h("pre", { klasa: "blok-polecenia dziennik-zadania", tabindex: "0", rola: "region", "aria-label": "Wpisy dziennika usługi " + u.jednostka, klucz: "usluga|dziennik|wiersze" }, wpisy.map(wierszDziennikaUslugi)),
      h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "usluga|dziennik|maskowanie" }, "Hasła i klucze w wierszach dziennika są zasłonięte znakami •••."),
    ];
  }
  return sekcjaSzczegolow("dziennik-uslugi", "Dziennik usługi",
    app.tryb === "na-zywo" ? h("form", {
      klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", klucz: "usluga|dziennik|formularz",
      onsubmit: (e) => { e.preventDefault(); pobierzDziennikUslugi(ctx.nazwa, u.jednostka); },
    },
    poleWyboru({ klucz: "przedzial-dziennika-uslugi", etykieta: "Przedział czasu", wartosc: f.przedzial, opis: OPISY_DZIENNIKA_USLUGI.przedzial, opcje: PRZEDZIALY_DZIENNIKA_USLUGI, zmiana: (v) => { f.przedzial = v; } }),
    poleWyboru({ klucz: "poziom-dziennika-uslugi", etykieta: "Poziom", wartosc: f.poziom, opis: OPISY.zarzadzanie.pola.poziomDziennika, opcje: POZIOMY_DZIENNIKA.map(([v, t]) => [String(v), t]), zmiana: (v) => { f.poziom = v; } }),
    h("button", { type: "submit", klasa: "przycisk przycisk-obrys", klucz: "usluga|dziennik|odswiez", "aria-disabled": w.trwa ? "true" : null, opis: OPISY_DZIENNIKA_USLUGI.odswiez }, w.trwa ? "Pobieram…" : "Odśwież dziennik")) : null,
    tresc,
    h("p", { klucz: "usluga|dziennik|pelny" }, linkStrzalka("Pełny dziennik z filtrami i starszymi wpisami w zakładce Dzienniki", adresDziennikow(ctx.nazwa, u.jednostka))));
}

/* Wywoływane po każdym narysowaniu widoku: dziennik pobierany przy wejściu na kartę usługi (i przy powrocie do niej), nie przy odświeżaniu stanu. */
export function pobierzDziennikiUslugGdyPotrzebne(t) {
  pobierzDziennikUslugiGdyPotrzebny(t);
  pobierzDziennikZAdresuGdyPotrzebny(t);
}

function pobierzDziennikUslugiGdyPotrzebny(t) {
  if (!t || t.widok !== "usluga") {
    DZIENNIK_USLUGI.karta = null;
    return;
  }
  if (!app.sesja || app.tryb !== "na-zywo" || !app.adres) return;
  const karta = t.serwer + "|" + t.id;
  if (DZIENNIK_USLUGI.karta === karta || dziennikUslugi(t.serwer, t.id).w.trwa) return;
  DZIENNIK_USLUGI.karta = karta;
  pobierzDziennikUslugi(t.serwer, t.id);
}

/* Karta zadania: usługa uruchamiana przez timer jako przejście do jej strony (gdy jest na liście usług) i do jej dziennika. */
export function uslugaZadania(serwer, st, z) {
  if (typeof z.usluga !== "string" || !z.usluga) return null;
  return uslugi(st).some((u) => u.jednostka === z.usluga)
    ? h("a", { href: adresUslugi(serwer, z.usluga), klasa: "mono", opis: "Otwiera stronę usługi " + z.usluga + "." }, z.usluga)
    : h("span", { klasa: "mono" }, z.usluga);
}

export function powiazaniaZadania(serwer, st, z) {
  if (typeof z.usluga !== "string" || !z.usluga) return [];
  return [
    uslugi(st).some((u) => u.jednostka === z.usluga) ? { tekst: "Usługa " + z.usluga, adres: adresUslugi(serwer, z.usluga) } : null,
    WZOR_JEDNOSTKI_DZIENNIKA.test(z.usluga) ? { tekst: "Dziennik zadania w zakładce Dzienniki", adres: adresDziennikow(serwer, z.usluga) } : null,
  ];
}

/* Dzienniki: `?jednostka=` ustawia pole jednostki i pobiera wpisy; wysłany formularz zapisuje jednostkę w adresie, więc link prowadzi do tego samego widoku. */
export function jednostkaDziennikaZAdresu(ctx, f) {
  const t = app.trasa;
  const j = t && t.widok === "obszar" && t.obszar === "dzienniki" && t.parametry ? t.parametry.jednostka || "" : "";
  if (!j || !WZOR_JEDNOSTKI_DZIENNIKA.test(j) || DZIENNIK_USLUGI.zAdresu.get(ctx.nazwa) === j) return;
  DZIENNIK_USLUGI.zAdresu.set(ctx.nazwa, j);
  f.jednostka = j;
  const w = wpisZarzadzania(ctx.nazwa + "|dzienniki");
  if (w.pobrano || w.trwa) w.doPobrania = true;
}

export function zapamietajJednostkeDziennika(serwer, f) {
  const j = f.jednostka.trim();
  DZIENNIK_USLUGI.zAdresu.set(serwer, j);
  zmienParametryAdresu({ jednostka: j || null });
}

function pobierzDziennikZAdresuGdyPotrzebny(t) {
  if (!t || t.widok !== "obszar" || t.obszar !== "dzienniki" || !app.sesja || app.tryb !== "na-zywo" || !app.adres) return;
  const w = wpisZarzadzania(t.serwer + "|dzienniki");
  if (!w.doPobrania || w.trwa) return;
  w.doPobrania = false;
  pobierzDziennikSystemowy(t.serwer, 1, null);
}

export function zrodloWpisuDziennika(serwer, st, x) {
  const zrodlo = tekstLub(x.zrodlo, "system");
  return uslugi(st).some((u) => u.jednostka === zrodlo)
    ? h("a", { href: adresUslugi(serwer, zrodlo), klasa: "mono", opis: "Otwiera stronę usługi " + zrodlo + "." }, zrodlo)
    : h("span", { klasa: "mono" }, zrodlo);
}
