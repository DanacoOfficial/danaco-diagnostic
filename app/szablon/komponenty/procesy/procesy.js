import { CZAS, app } from "../../wspolne/stale.js";
import {
  bajty,
  dataGodzina,
  ilosc,
  liczba,
  liczbaLub,
  pobierz,
  procent,
  tablica,
  tekstLub,
  wiek,
  wiekOd,
} from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresProcesu, adresSesji, adresUslugi } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pasujeDoTekstu, pustyPoFiltrze, zmienFiltr } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, niedostepna, pustyKomunikat } from "../komunikat/komunikat.js";
import { niemozliwoscWKomorce, przyciskAkcji } from "../przycisk/przycisk.js";
import { ETYKIETY_RYZYKA, KATEGORIE_PROCESOW, ROLE_PROCESOW, komorkaGrupy, notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import {
  STANY_SESJI_CLAUDE,
  komorkaProjektu,
  nazwaProjektu,
  plakietkaWaznosci,
  wymiaryProjektuIWaznosci,
  zgodneZWymiarami,
} from "../uslugi/uslugi.js";
import { formularzZarzadzania, pobierzOdczytZarzadzania, poleTekstowe, poleWyboru, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { kontekstSerwera } from "../../wspolne/serwery.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zachowajTylkoZywe } from "../../wspolne/komunikacja.js";
import { wykonajNaprawe, zaznaczanie } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { kontekstZakonczProces, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";

/* ---------- Procesy: ryzyko, opis zakończenia, przyciski, komórki ---------- */
const SKUTKI_WEDLUG_RYZYKA = {
  niskie: "Proces wygląda na zbędny, więc jego zakończenie nie powinno niczego zepsuć. Niezapisane dane tego procesu przepadną.",
  srednie: "To zwykły, działający proces. Może być w użyciu, a jego niezapisane dane przepadną.",
  wysokie: "Zakończenie może zatrzymać usługę, kontener albo maszynę, do której należy ten proces.",
};

export function ryzykoProcesu(p) {
  if (typeof p.ryzyko === "string" && ETYKIETY_RYZYKA[p.ryzyko]) {
    return { poziom: p.ryzyko, powod: tekstLub(p.skutek, SKUTKI_WEDLUG_RYZYKA[p.ryzyko]) };
  }
  if (p.skutek) return { poziom: "wysokie", powod: p.skutek };
  const g = typeof p.grupa === "string" ? p.grupa : "";
  if (g.startsWith("kontener ")) return { poziom: "wysokie", powod: "Proces działa w kontenerze " + g.slice(9) + ". Jego zakończenie może zatrzymać kontener albo zakłócić jego pracę." };
  if (g.endsWith(".service")) return { poziom: "wysokie", powod: "Proces należy do usługi " + g + ". Po jego zakończeniu usługa może przestać działać poprawnie." };
  if (p.powod) return { poziom: "niskie", powod: "Diagnostyka uznała ten proces za zbędny: " + p.powod };
  return { poziom: "srednie", powod: "To zwykły, działający proces. Może być w użyciu, a jego niezapisane dane przepadną." };
}

function opisZakonczenia(p, nadrzedny) {
  const ryzyko = ryzykoProcesu(p);
  const cel = nadrzedny ? "program nadrzędny zakończonego procesu: " + p.nazwa + " (PID " + p.pid + ")" : "proces " + p.nazwa + " (PID " + p.pid + ")";
  let t = "Zakończy " + cel + ". Najpierw system poprosi go o zamknięcie, a jeśli po 10 sekundach nadal działa, wymusi zakończenie. ";
  if (p.krytyczny) t += "To proces krytyczny dla serwera. ";
  if (p.skutek) t += p.skutek + " ";
  t += "Niezapisane dane tego procesu przepadną, a zakończenia nie da się cofnąć. Ryzyko: " + ETYKIETY_RYZYKA[ryzyko.poziom] + ". Wymaga potwierdzenia (przyciski „Zakończ” i „Anuluj”).";
  return t;
}

export function mozeZakonczyc(p) {
  return Array.isArray(p.akcje) && p.akcje.includes("zakoncz-proces");
}

export function przyciskProcesu(p, ctx, nadrzedny, klucz, opcje) {
  const o = opcje || {};
  if (!Array.isArray(p.akcje)) return h("span", { klasa: "brak" }, "—");
  if (!mozeZakonczyc(p)) return niemozliwoscWKomorce(p, klucz);
  return przyciskAkcji({
    klucz, tekst: o.tekst || (nadrzedny ? "Zakończ nadrzędny" : "Zakończ"), maly: o.maly !== false, wSiatce: o.wSiatce !== false,
    wariant: o.wariant, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: (nadrzedny ? "Zakończ program nadrzędny: " : "Zakończ proces ") + p.nazwa + ", PID " + p.pid,
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : opisZakonczenia(p, nadrzedny),
    dziala: () => otworzOknoAkcji(kontekstZakonczProces(p, ctx.nazwa, nadrzedny)),
  });
}

/* Znacznik procesu, który należy do grupy ocenionej przez porządek procesów (pozostałość po sesji albo bezczynna grupa). */
function znacznikPorzadku(p) {
  const z = p && p.porzadek;
  if (!z || typeof z !== "object") return null;
  const sesja = z.sesja ? " Sesja: " + z.sesja + "." : "";
  if (z.stan === "pozostalosc") return plakietka("uwaga", "Pozostałość po sesji", OPISY.stanyGrup.pozostalosc + " Grupa: " + tekstLub(z.nazwa, "procesy") + "." + sesja);
  if (z.stan === "bezczynna") return plakietka("neutralna", "Bezczynny", OPISY.stanyGrup.bezczynna + " Grupa: " + tekstLub(z.nazwa, "procesy") + "." + sesja);
  return null;
}

function komorkaProcesu(p, nazwa, bezStanu) {
  const polecenie = typeof p.polecenie === "string" && p.polecenie && p.polecenie !== p.nazwa && p.polecenie !== "[" + p.nazwa + "]" ? p.polecenie : null;
  const druga = "PID " + p.pid + (polecenie ? " · " + polecenie : "");
  const znacznikStanu = !bezStanu && ["D", "T"].includes(p.stan)
    ? plakietka(p.stan === "D" ? "uwaga" : "neutralna", p.stan === "D" ? "Czeka na dysk" : "Wstrzymany", OPISY.stany.proces[p.stan])
    : null;
  return {
    tresc: [
      p.start !== undefined && p.start !== null ? linkWiersza(tekstLub(p.nazwa, "proces"), adresProcesu(nazwa, p), null) : h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(p.nazwa, "proces")),
      znacznikStanu ? " " : null, znacznikStanu,
      znacznikPorzadku(p) ? " " : null, znacznikPorzadku(p),
      drugaLinia(druga, true, polecenie ? "Polecenie: " + (p.polecenie_pelne || polecenie) : null),
    ],
  };
}

function komorkaPamieciProcesu(p, bezSwapu) {
  const ram = bajty(p.pamiec_b) || "—";
  if (bezSwapu || !(Number(p.swap_b) > 0)) return ram;
  return [ram, h("span", { klasa: "tabela-pod-wartoscia", opis: "Tyle danych tego procesu system przeniósł do pamięci zapasowej na dysku (swap)." }, "w pamięci zapasowej " + bajty(p.swap_b))];
}

function pigulkaRoli(p) {
  const r = ROLE_PROCESOW[p.rola];
  return r ? h("span", { klasa: "plakietka-rola tabela-pigulka-roli" }, r) : h("span", { klasa: "brak" }, "—");
}

// Procesy budowania, renderowania czy wyszukiwania żyją kilkadziesiąt sekund i co chwilę pojawiają się nowe o tej samej nazwie:
// kliknięty numer zwykle już nie istnieje, choć na liście stoi kolejny proces tego samego programu.
const PROG_KROTKIEGO_PROCESU_S = 120;
const OPIS_KROTKIEGO_PROCESU = " To krótki proces: takie procesy często kończą się same, zanim lista się odświeży, a na ich miejscu pojawiają się nowe tego samego programu (z innym numerem PID). Żeby przestały się pojawiać, trzeba zatrzymać to, co je uruchamia (kolumna „Należy do”).";

function procesKrotki(p) {
  const od = Date.parse(p.od);
  return Number.isFinite(od) && (Date.now() - od) / 1000 < PROG_KROTKIEGO_PROCESU_S;
}

export function wierszProcesu(p, ctx, prefiks, opcje) {
  const o = opcje || {};
  return {
    klucz: p.pid + ":" + p.start, klasa: p.stan === "D" ? "tabela-problem" : null,
    komorki: {
      proces: komorkaProcesu(p, ctx.nazwa),
      pamiec: komorkaPamieciProcesu(p, o.swap),
      swap: Number(p.swap_b) > 0 ? bajty(p.swap_b) : "0",
      cpu: procent(p.cpu_proc, 1, true),
      grupa: komorkaGrupy(p.grupa),
      rola: pigulkaRoli(p),
      od: { tresc: wiekOd(p.od), opis: p.od ? "Proces działa od " + dataGodzina(p.od) + "." + (procesKrotki(p) ? OPIS_KROTKIEGO_PROCESU : "") : null },
      uzytkownik: p.uzytkownik,
      pid: { tresc: h("span", { klasa: "mono tabela-mono" }, String(p.pid)) },
      akcja: przyciskProcesu(p, ctx, false, prefiks + "|" + p.pid + ":" + p.start + "|akcja"),
    },
  };
}

/* Wszystkie procesy znane ze stanu serwera, scalone po kluczu pid-start (strona szczegółów procesu). */
export function wszystkieProcesy(st) {
  const mapa = new Map();
  const dodajProces = (p, kategoria, z) => {
    if (!p || typeof p !== "object" || p.pid === undefined || p.start === undefined || p.start === null) return;
    const k = p.pid + "-" + p.start;
    const stary = mapa.get(k) || { kategorie: [] };
    const nowy = Object.assign({}, p, stary);
    for (const pole of Object.keys(p)) if (nowy[pole] === null || nowy[pole] === undefined) nowy[pole] = p[pole];
    nowy.kategorie = stary.kategorie.slice();
    if (kategoria && !nowy.kategorie.includes(kategoria)) nowy.kategorie.push(kategoria);
    if (z) nowy.zSesji = true;
    mapa.set(k, nowy);
  };
  const pr = pobierz(st, "procesy") || {};
  for (const kat of ["sieroty", "zapomniane", "wiszace", "zatrzymane"]) tablica(pr[kat]).forEach((p) => dodajProces(p, kat));
  tablica(pr.zombie).forEach((z) => { if (z && z.rodzic) dodajProces(z.rodzic, "nadrzedny-zombie"); });
  tablica(pobierz(st, "pamiec", "najwieksze")).forEach((p) => dodajProces(p, null));
  tablica(pobierz(st, "pamiec", "najwieksze_swap")).forEach((p) => dodajProces(p, null));
  tablica(pobierz(st, "procesor", "najwiecej")).forEach((p) => dodajProces(p, null));
  tablica(pobierz(st, "sesje", "claude")).forEach((x) => dodajProces(Object.assign({ nazwa: x.nazwa ? "sesja Claude " + x.nazwa : "sesja Claude", grupa: "sesja Claude", uzytkownik: x.konto, rola: "sesja-claude" }, x), null, true));
  return mapa;
}

export function znajdzProcesPoPid(st, pid) {
  for (const p of wszystkieProcesy(st).values()) if (p.pid === pid) return p;
  return null;
}

/* ---------- Procesy wymagające uwagi ---------- */
function procesyDoPrzejrzenia(st) {
  const p = pobierz(st, "procesy") || {};
  const wynik = [];
  for (const kat of KATEGORIE_PROCESOW) {
    for (const x of tablica(p[kat.id])) if (x && typeof x === "object") wynik.push({ kategoria: kat, p: x });
  }
  return wynik;
}

export function ocenaObszaruProcesy(ctx) {
  const p = ctx.st.procesy;
  if (!p || typeof p !== "object" || p.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o procesach" };
  const lista = procesyDoPrzejrzenia(ctx.st);
  return {
    poziom: lista.length ? "uwaga" : "ok",
    fakt: ilosc(liczbaLub(p.liczba, 0), "proces", "procesy", "procesów") + (lista.length ? ", " + lista.length + " do przejrzenia" : ""),
    znacznik: lista.length ? { tekst: String(lista.length), poziom: "uwaga", etykieta: ilosc(lista.length, "proces do przejrzenia", "procesy do przejrzenia", "procesów do przejrzenia") } : null,
  };
}

/* ---------- Porządek procesów i sesji: grupy, sesje, pozostałości ---------- */
const ODSWIEZANIE_PORZADKU_MS = 15000;

const FILTRY_PORZADKU = {
  wszystkie: () => true,
  pozostalosci: (g) => g.pozostalosc === true,
  bezczynne: (g) => g.stan === "bezczynna" && g.pozostalosc !== true,
  przegladarki: (g) => g.rodzaj === "przegladarka",
  sesje: (g) => g.rodzaj === "sesja" || g.rodzaj === "procesy-sesji",
  uslugi: (g) => g.rodzaj === "usluga" || g.rodzaj === "kontener",
};

export const STANY_GRUP = { pozostalosc: ["uwaga", "Pozostałość"], pracuje: ["ok", "Pracuje"], bezczynna: ["neutralna", "Bezczynna"], obserwowana: ["info", "Za krótko obserwowana"] };

export function podsumowaniePorzadku(st) {
  const p = pobierz(st, "procesy", "porzadek", "pozostalosci");
  return p && typeof p === "object" ? { grupy: liczbaLub(p.grupy, 0), procesy: liczbaLub(p.procesy, 0), pamiec_b: liczbaLub(p.pamiec_b, 0) } : null;
}

/* Listy procesów w stanie serwera (najbardziej zajęte, do przejrzenia) to migawka, a procesy pracy w tle żyją krócej niż jej wiek. Gdy widok procesów,
   procesora albo pamięci jest otwarty, strona co kilkanaście sekund porównuje migawkę ze świeżym odczytem `procesy-zywe` tego serwera i usuwa z niej procesy,
   których już nie ma; porównanie dotyczy tylko migawki z chwili odczytu, więc nowsza migawka nie traci procesów uruchomionych później. */
const ODSWIEZANIE_ZYWOTNOSCI_MS = 15000;
const OBSZARY_Z_PROCESAMI = ["procesy", "procesor", "pamiec"];
const zywotnosc = { serwer: null, pobrano: 0, trwa: false };

export function odswiezZywotnoscProcesow(t, wymus) {
  if (!t || t.widok !== "obszar" || !OBSZARY_Z_PROCESAMI.includes(t.obszar) || app.tryb !== "na-zywo" || !app.adres || !app.sesja) return;
  // Serwer wyłączony albo nieosiągalny nie ma czego odpowiedzieć: zapytanie kończyłoby się odmową i czerwonym błędem co 15 s.
  const serwerZywotnosci = kontekstSerwera(t.serwer);
  if (serwerZywotnosci.niedostepny || serwerZywotnosci.wylaczony) return;
  if (zywotnosc.trwa || (!wymus && zywotnosc.serwer === t.serwer && Date.now() - zywotnosc.pobrano < ODSWIEZANIE_ZYWOTNOSCI_MS)) return;
  const serwer = t.serwer;
  zywotnosc.trwa = true;
  zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt: "procesy-zywe", parametry: {} }, CZAS.limitStan * 5).then((w) => {
    zywotnosc.trwa = false;
    zywotnosc.serwer = serwer;
    zywotnosc.pobrano = Date.now();
    if (w.ok && zachowajTylkoZywe(serwer, w.dane.zywe)) odswiezWidok();
  });
}

export function pobierzPorzadekGdyPotrzebny(t) {
  if (t.widok !== "obszar" || t.obszar !== "procesy" || app.tryb !== "na-zywo" || !app.adres || !app.sesja) return;
  const serwerPorzadku = kontekstSerwera(t.serwer);
  if (serwerPorzadku.niedostepny || serwerPorzadku.wylaczony) return;
  const po = app.porzadek;
  if (po.klucz !== t.serwer) Object.assign(po, { klucz: t.serwer, dane: null, blad: null, pobrano: 0, trwa: false });
  if (po.trwa || Date.now() - po.pobrano < ODSWIEZANIE_PORZADKU_MS) return;
  const serwer = t.serwer;
  po.trwa = true;
  zapytaniePlikow("/api/procesy/porzadek", { serwer }, CZAS.limitStan * 5).then((w) => {
    po.trwa = false;
    if (po.klucz !== serwer) return;
    po.pobrano = Date.now();
    if (w.ok) { po.dane = w.dane; po.blad = null; } else po.blad = w.blad || "Nie udało się pobrać porządku procesów.";
    const biezaca = app.trasa;
    if (biezaca && biezaca.widok === "obszar" && biezaca.obszar === "procesy" && biezaca.serwer === serwer) odswiezWidok();
  });
}

/* ---------- Zaznaczanie hurtowe procesów: zakończenie wielu naraz (prośba o zamknięcie, po 10 s zakończenie siłą), ochrona procesów krytycznych, podgląd drzewa ---------- */
const POZIOMY_RYZYKA = ["niskie", "srednie", "wysokie"];

function elementProcesu(p, serwer, etykieta) {
  const nazwa = (etykieta || tekstLub(p.nazwa, "proces")) + " (PID " + p.pid + ")";
  let powod = null;
  if (!mozeZakonczyc(p)) powod = tekstLub(p.niemozliwe, "Tego procesu nie da się zakończyć sygnałem.");
  else if (p.krytyczny) powod = "Proces krytyczny dla serwera — kończy się go tylko pojedynczo, przyciskiem przy procesie, z pełnym opisem skutku.";
  return { id: p.pid + ":" + p.start, etykieta: nazwa, dostepny: !powod, powod, dane: { p, serwer } };
}

function drzewoProcesow(pozycje, wszystkie) {
  const zaznaczone = new Set(pozycje.map((e) => e.dane.p.pid));
  const potomkowie = (pid) => wszystkie.filter((x) => x && x.ppid === pid && x.pid !== pid);
  const wezel = (p, glebokosc, klucz) => {
    const dzieci = glebokosc < 3 ? potomkowie(p.pid) : [];
    const brakujace = Math.max(0, liczbaLub(p.potomne, 0) - dzieci.length);
    return h("li", { klucz },
      h("span", null, tekstLub(p.nazwa, "proces") + " (PID " + p.pid + ")"),
      glebokosc === 0 && p.ppid ? h("span", { klasa: "zaznaczanie-hurtowe-przyciszone" }, " ← rodzic: " + tekstLub(p.rodzic_nazwa, "?") + " (PID " + p.ppid + ")") : null,
      glebokosc > 0 && zaznaczone.has(p.pid) ? h("span", { klasa: "zaznaczanie-hurtowe-przyciszone" }, " — też zaznaczony") : null,
      dzieci.length || brakujace ? h("ul", { klasa: "zaznaczanie-hurtowe-drzewo" },
        dzieci.slice(0, 8).map((d, i) => wezel(d, glebokosc + 1, klucz + "|" + i)),
        dzieci.length > 8 || brakujace ? h("li", { klasa: "zaznaczanie-hurtowe-przyciszone" }, "+ " + (Math.max(0, dzieci.length - 8) + brakujace) + " potomnych spoza listy") : null) : null);
  };
  const korzenie = pozycje.map((e) => e.dane.p).filter((p) => !zaznaczone.has(p.ppid));
  return [
    h("h3", { klasa: "zaznaczanie-hurtowe-podtytul" }, "Drzewo procesów"),
    h("ul", { klasa: "zaznaczanie-hurtowe-drzewo" }, korzenie.slice(0, 15).map((p, i) => wezel(p, 0, "d|" + i))),
    h("p", { klasa: "zaznaczanie-hurtowe-przyciszone" }, "Procesy potomne nie są kończone razem z rodzicem przez stronę: zwykle kończą się same, gdy zniknie rodzic. Zaznacz je, jeśli mają zniknąć na pewno."),
  ];
}

function akcjaZakonczProcesy(serwer, wszystkie) {
  return {
    id: "zakoncz", tekst: "Zakończ", niszczaca: true, rownolegle: 4, tytul: "Zakończyć zaznaczone procesy?", przycisk: "Zakończ procesy", pytanie: "Zakończenie procesów na serwerze " + serwer,
    opis: "Kończy zaznaczone procesy: najpierw prośba o zamknięcie, a jeśli po 10 sekundach proces nadal działa — zakończenie siłą. Procesy krytyczne są pomijane.",
    ryzyko: (poz) => POZIOMY_RYZYKA[Math.max(0, ...poz.map((e) => POZIOMY_RYZYKA.indexOf(ryzykoProcesu(e.dane.p).poziom)))],
    coSieStanie: ["Najpierw system poprosi każdy proces o zamknięcie. Jeśli po 10 sekundach nadal działa, zostanie zakończony siłą.",
      "Zakończenie trafia dokładnie w ten proces, nie w inny program o tym samym numerze.", "Procesy krytyczne dla serwera nie są objęte działaniem hurtowym."],
    cofniecie: "Nie. Zakończonych procesów nie da się wznowić; usługa albo kontener wstanie sam tylko wtedy, gdy ma to ustawione.",
    podglad: (poz) => drzewoProcesow(poz, wszystkie || poz.map((e) => e.dane.p)),
    wykonaj: (el) => wykonajNaprawe(el.dane.serwer, "zakoncz-proces", { pid: el.dane.p.pid, start: el.dane.p.start }),
  };
}

function zaznaczanieProcesow(klucz, serwer, procesy, wszystkie, etykiety) {
  return zaznaczanie(klucz, {
    etykieta: "procesy", elementy: procesy.map((p, i) => elementProcesu(p, serwer, etykiety ? etykiety[i] : null)), akcje: [akcjaZakonczProcesy(serwer, wszystkie)],
  });
}

function elementGrupy(g, serwer) {
  return {
    id: g.id, etykieta: tekstLub(g.nazwa, "grupa") + " (" + ilosc(liczbaLub(g.procesy, 0), "proces", "procesy", "procesów") + ", " + (bajty(g.pamiec_b) || "—") + ")",
    dostepny: !!(g.pozostalosc && g.mozna_zakonczyc), dane: { g, serwer },
    powod: g.pozostalosc ? tekstLub(g.powod_pominiecia, "Tę grupę kończy się pojedynczo, przy procesach.") : "To nie jest pozostałość po sesji — jej procesy kończy się w tabeli procesów.",
  };
}

function zaznaczanieGrup(klucz, elementy) {
  return zaznaczanie(klucz, {
    etykieta: "grupy procesów", elementy,
    akcje: [{
      id: "zakoncz-pozostalosci", tekst: "Zakończ pozostałości", niszczaca: true, tytul: "Zakończyć zaznaczone pozostałości?", przycisk: "Zakończ pozostałości",
      opis: "Kończy wszystkie procesy zaznaczonych grup pozostałych po zakończonych sesjach (prośba o zamknięcie, po 10 sekundach zakończenie siłą).", ryzyko: "niskie",
      coSieStanie: ["Dla każdej grupy usługa jeszcze raz sprawdzi, że to nadal pozostałość, i zakończy jej procesy: najpierw prośba o zamknięcie, a po 10 sekundach zakończenie siłą.", "Procesów żywej sesji nie ruszy."],
      cofniecie: "Nie. Zakończonych procesów nie da się przywrócić.", rownolegle: 2,
      wykonaj: async (el) => {
        // Przygotowanie zapisuje plan grupy, więc każda grupa idzie osobnym przygotowaniem i wykonaniem.
        return wykonajNaprawe(el.dane.serwer, "zakoncz-pozostalosci", { grupa: el.dane.g.id });
      },
    }],
  });
}

function kontekstZakonczPozostalosci(g, serwer) {
  const wszystkie = !g;
  return {
    serwer, akcja: "zakoncz-pozostalosci", cel: wszystkie ? { wszystkie: true } : { grupa: g.id },
    tytul: wszystkie ? "Zakończyć wszystkie pozostałości?" : "Zakończyć pozostałość?", przycisk: "Zakończ pozostałości",
    fakty: [["Serwer", serwer], ["Co", wszystkie ? "wszystkie pozostałości po sesjach" : g.nazwa], ["Procesów", g ? String(g.procesy) : null], ["Pamięć", g ? bajty(g.pamiec_b) : null]],
    coSieStanie: ["Każdy proces pozostałości dostanie prośbę o zakończenie, a po 10 sekundach — jeśli nadal działa — zostanie zakończony siłą.", "Strona jeszcze raz sprawdzi, że to te same procesy i że nadal są pozostałością. Procesów żywej sesji nie ruszy."],
    ryzyko: { poziom: "niskie", powod: "To procesy po zakończonej sesji i nikt na nie nie czeka." },
    cofniecie: "Nie. Zakończonych procesów nie da się przywrócić.",
    ostrzezenia: [],
  };
}

function przyciskPozostalosci(g, ctx, duzy) {
  if (!g.pozostalosc) return h("span", { klasa: "brak" }, "—");
  if (!g.mozna_zakonczyc) {
    return h("span", { klasa: "przycisk-blokada tabela-blokada", klucz: "porzadek|" + g.id + "|blokada", opis: tekstLub(g.powod_pominiecia, "Zbiorczo nie ma tu czego kończyć. Poszczególne procesy grupy kończysz osobno, przyciskiem przy procesie.") }, ikona("blokada"), "Tylko pojedynczo");
  }
  return przyciskAkcji({
    klucz: "porzadek|" + g.id + "|akcja", tekst: "Zakończ pozostałość", maly: !duzy, wSiatce: !duzy, wariant: duzy ? "przycisk-niebezpieczny" : null,
    dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Zakończ pozostałość: " + g.nazwa + ", " + ilosc(g.procesy, "proces", "procesy", "procesów"),
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Pokaże, co dokładnie zostanie zakończone (numery procesów i pamięć), a potem poprosi o potwierdzenie w oknie.",
    dziala: () => otworzOknoAkcji(kontekstZakonczPozostalosci(g, ctx.nazwa)),
  });
}

/* Druga linia komórki grupy: sesja, do której grupa należy, i jej stan; dla grup bez sesji (usługi, kontenery) opis grupy. */
function opisSesjiGrupy(g) {
  const sesja = g.sesja;
  const stan = g.stan_sesji;
  if (!stan) return { tekst: tekstLub(g.opis, null), opis: tekstLub(g.opis, null) };
  const bezSesji = {
    ssh: g.serwer_sesji ? "Sesja z serwera " + g.serwer_sesji + " (połączenie SSH)" : "Sesja z innego serwera lub komputera (połączenie SSH)",
    reczna: "Uruchomiona ręcznie", nieznana: "Sesja nieznana",
  }[stan];
  let tekst = bezSesji;
  if (!tekst) {
    const ostatni = sesja && sesja.ostatnia_aktywnosc ? wiekOd(sesja.ostatnia_aktywnosc) : null;
    const stanTekst = stan === "bezczynna" && Number.isFinite(sesja && sesja.bezczynna_od_s) ? "bezczynna od " + wiek(sesja.bezczynna_od_s)
      : (stan === "zakonczona" ? "zakończona" + (ostatni ? " " + ostatni + " temu" : "") : (STANY_SESJI_CLAUDE[stan] || [null, ""])[1].toLowerCase());
    tekst = "Sesja " + stanTekst + (sesja && sesja.nazwa ? " · „" + sesja.nazwa + "”" : "");
  }
  const pelny = [tekstLub(g.opis, null), (OPISY.stanySesjiClaude[stan] || null), sesja && sesja.cel ? "Cel sesji: " + sesja.cel : null].filter(Boolean).join(" ");
  return { tekst, opis: pelny };
}

function nazwaGrupyZLinkiem(g, ctx) {
  if (g.rodzaj === "usluga") return linkWiersza(g.nazwa, adresUslugi(ctx.nazwa, g.nazwa));
  if (g.rodzaj === "sesja" && g.sesja && Number.isFinite(g.sesja.pid) && g.sesja.start !== undefined && g.sesja.start !== null) return linkWiersza(g.nazwa, adresSesji(ctx.nazwa, { pid: g.sesja.pid, start: g.sesja.start }));
  return h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(g.nazwa, "Grupa"));
}

function plakietkaStanuGrupy(g) {
  const m = STANY_GRUP[g.stan] || ["neutralna", String(g.stan)];
  let tekst = m[1];
  if (g.stan === "bezczynna" && Number.isFinite(g.bezczynna_od_s)) tekst += " od " + (g.bezczynna_co_najmniej ? "co najmniej " : "") + wiek(g.bezczynna_od_s);
  const dodatek = g.stan === "pozostalosc" && g.powod ? " " + g.powod : "";
  const zuzycie = Number.isFinite(g.cpu_od_startu_proc) ? " Średnio " + procent(g.cpu_od_startu_proc, 2) + " procesora od uruchomienia." : "";
  return plakietka(m[0], tekst, (OPISY.stanyGrup[g.stan] || "") + dodatek + zuzycie);
}

function wierszGrupyProcesow(g, ctx) {
  const sesja = opisSesjiGrupy(g);
  return {
    klucz: g.id, klasa: g.pozostalosc ? "tabela-problem" : null,
    komorki: {
      grupa: { tresc: [nazwaGrupyZLinkiem(g, ctx), drugaLinia(sesja.tekst, false, sesja.opis), g.powod && g.rodzaj !== "usluga" && g.rodzaj !== "kontener" ? drugaLinia(g.powod, false, g.powod) : null] },
      stan: { tresc: plakietkaStanuGrupy(g) },
      pamiec: { tresc: [bajty(g.pamiec_b) || "—", h("span", { klasa: "tabela-pod-wartoscia" }, ilosc(liczbaLub(g.procesy, 0), "proces", "procesy", "procesów"))] },
      projekt: { tresc: komorkaProjektu(g.projekt) },
      waznosc: { tresc: plakietkaWaznosci(g.waznosc) },
      akcja: przyciskPozostalosci(g, ctx, false),
    },
  };
}

function blokPorzadku(ctx) {
  const naglowek = {
    klucz: "porzadek", tytul: "Porządek procesów i sesji", klasaTytulu: "k-tytul-karty",
    podtytul: "Procesy pogrupowane tak, żeby było widać, do której sesji należą, czy pracują, czy są bezczynne i które zostały po zakończonej sesji.",
  };
  const po = app.porzadek;
  if (app.tryb !== "na-zywo") return blok(naglowek, pustyKomunikat("Ta lista jest dostępna, gdy strona ma połączenie z usługą diagnostyki.", "info"));
  if (!app.sesja) return blok(naglowek, pustyKomunikat("Zaloguj się, żeby zobaczyć grupy procesów i ich sesje.", "info"));
  const serwerPorzadku = kontekstSerwera(ctx.nazwa);
  if (serwerPorzadku.niedostepny || serwerPorzadku.wylaczony) return blok(naglowek, pustyKomunikat("Porządek procesów jest dostępny tylko dla serwera, który odpowiada.", "info"));
  const dane = po.klucz === ctx.nazwa ? po.dane : null;
  if (!dane) {
    return blok(naglowek, po.blad
      ? komunikat("uwaga", po.blad, h("button", { type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", onclick: () => { po.pobrano = 0; odswiezWidok(); } }, "Spróbuj ponownie"))
      : h("p", { klasa: "ladowanie", rola: "status", klucz: "porzadek-ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram grupy procesów…"));
  }
  const grupy = tablica(dane.grupy).filter((g) => g && typeof g === "object" && typeof g.id === "string");
  const klucz = ctx.nazwa + "|porzadek";
  const listy = ["tabela-porzadek"];
  const f = filtrListy(klucz);
  const filtr = FILTRY_PORZADKU[f.grupa] || FILTRY_PORZADKU.wszystkie;
  const widoczne = grupy.filter(filtr).filter((g) => zgodneZWymiarami(g, f))
    .filter((g) => pasujeDoTekstu([g.nazwa, g.opis, nazwaProjektu(g.projekt), g.sesja && g.sesja.nazwa, g.sesja && g.sesja.cel].filter(Boolean).join(" "), f.tekst));
  const pozostalosci = grupy.filter(FILTRY_PORZADKU.pozostalosci);
  const doZakonczenia = pozostalosci.filter((g) => g.mozna_zakonczyc);
  const procesyPozostalosci = pozostalosci.reduce((a, g) => a + liczbaLub(g.procesy, 0), 0);
  const pamiecPozostalosci = pozostalosci.reduce((a, g) => a + liczbaLub(g.pamiec_b, 0), 0);
  const elementyGrup = widoczne.map((g) => elementGrupy(g, ctx.nazwa));
  const zg = zaznaczanieGrup(ctx.nazwa + "|zh-porzadek", elementyGrup);
  const zbiorczo = doZakonczenia.length
    ? przyciskAkcji({
      klucz: "porzadek|wszystkie|akcja", tekst: "Zakończ wszystkie pozostałości (" + doZakonczenia.length + ")", maly: false, wSiatce: false, wariant: "przycisk-niebezpieczny",
      dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Zakończ wszystkie pozostałości po sesjach: " + ilosc(doZakonczenia.length, "grupa", "grupy", "grup"),
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Pokaże listę wszystkich procesów pozostałości, a potem poprosi o potwierdzenie w oknie.",
      dziala: () => otworzOknoAkcji(kontekstZakonczPozostalosci(null, ctx.nazwa)),
    }) : null;
  return blok(naglowek,
    po.blad ? komunikat("uwaga", po.blad + " Pokazuję dane sprzed chwili.") : null,
    pozostalosci.length
      ? h("p", { klasa: "komunikat-uwaga-naprawy", klucz: "porzadek-podsumowanie" }, ikona("uwaga"), "Pozostałości po sesjach: " + ilosc(pozostalosci.length, "grupa", "grupy", "grup") + ", " + ilosc(procesyPozostalosci, "proces", "procesy", "procesów") + ", " + (bajty(pamiecPozostalosci) || "—") + " pamięci.")
      : pustyKomunikat("Żaden proces nie został po zakończonej sesji.", "ok"),
    zbiorczo ? h("p", { klasa: "naglowek-strony-akcje-pasma", klucz: "porzadek-zbiorczo" }, zbiorczo) : null,
    filtry({
      klucz, listy, etykieta: "Rodzaj grup", szukaj: "Szukaj grupy, sesji albo projektu", wymiary: wymiaryProjektuIWaznosci(grupy),
      grupy: [
        { wartosc: "wszystkie", tekst: "Wszystkie", liczba: grupy.length },
        { wartosc: "pozostalosci", tekst: "Pozostałości", liczba: pozostalosci.length, opis: OPISY.stanyGrup.pozostalosc },
        { wartosc: "bezczynne", tekst: "Bezczynne", liczba: grupy.filter(FILTRY_PORZADKU.bezczynne).length, opis: OPISY.stanyGrup.bezczynna },
        { wartosc: "przegladarki", tekst: "Przeglądarki", liczba: grupy.filter(FILTRY_PORZADKU.przegladarki).length, opis: "Przeglądarki bez okna uruchamiane przez Playwright dla sesji Claude." },
        { wartosc: "sesje", tekst: "Sesje i ich procesy", liczba: grupy.filter(FILTRY_PORZADKU.sesje).length },
        { wartosc: "uslugi", tekst: "Usługi i kontenery", liczba: grupy.filter(FILTRY_PORZADKU.uslugi).length },
      ],
    }),
    zg.pasek(),
    h("div", { klucz: "lista|tabela-porzadek", "data-lista": "tabela-porzadek" }, tabelaStopniowa({
      id: "tabela-porzadek", rejestr: "porzadek", etykieta: "Grupy procesów i ich sesje", start: 10, krok: 20,
      kolumny: [
        zg.kolumna, { id: "grupa", naglowek: "Grupa i sesja", glowna: true, opisRef: "kolumny.porzadek.grupa" }, { id: "stan", naglowek: "Stan" },
        { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 2 }, { id: "waznosc", naglowek: "Ważność", priorytet: 3 }, { id: "projekt", naglowek: "Projekt", priorytet: 3 },
        { id: "akcja", naglowek: "Działanie", akcja: true },
      ],
      wiersze: widoczne.map((g, i) => { const w = wierszGrupyProcesow(g, ctx); w.komorki.wybor = zg.komorka(elementyGrup[i]); return w; }), pusty: grupy.length ? pustyPoFiltrze(klucz, listy, "Żadna grupa nie pasuje do filtra.") : "Brak grup procesów.",
    })));
}

export function trescProcesy(ctx) {
  const st = ctx.st;
  const p = st.procesy;
  const brak = niedostepna(p);
  if (brak || !p || typeof p !== "object") return { statystyki: [], tresc: [brak || komunikat("uwaga", "Brak danych o procesach.")] };
  const wszystkie = procesyDoPrzejrzenia(st);
  const klucz = ctx.nazwa + "|procesy";
  const f = filtrListy(klucz);
  const listy = ["tabela-procesy"];
  const widoczne = wszystkie.filter((x) => f.grupa === "wszystkie" || f.grupa === x.kategoria.id);
  const wiersze = widoczne.map(({ kategoria, p: x }) => {
    const kat = plakietka(kategoria.poziom, kategoria.pojedyncza, OPISY.procesy[kategoria.id]);
    if (kategoria.id === "zombie") {
      const r = x.rodzic && typeof x.rodzic === "object" ? x.rodzic : null;
      return {
        klucz: "zombie:" + x.pid, klasa: "tabela-problem",
        komorki: {
          proces: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(x.nazwa, "proces")), drugaLinia("PID " + x.pid, true, OPISY.stany.proces.Z)] },
          rodzaj: { tresc: kat },
          pamiec: { tresc: r ? [bajty(r.pamiec_b) || "—", h("span", { klasa: "tabela-pod-wartoscia" }, "program nadrzędny")] : null, opis: OPISY.procesy.nadrzedny },
          grupa: r ? { tresc: [r.start !== undefined ? linkWiersza(tekstLub(r.nazwa, "proces"), adresProcesu(ctx.nazwa, r)) : r.nazwa, h("span", { klasa: "tabela-pod-wartoscia" }, "nadrzędny, PID " + r.pid)], opis: OPISY.procesy.nadrzedny } : h("span", { klasa: "brak" }, "nieznany"),
          od: { tresc: wiekOd(x.od), opis: x.od ? "Proces czeka na odebranie od " + dataGodzina(x.od) + "." : null },
          uzytkownik: r ? r.uzytkownik : null,
          akcja: r ? przyciskProcesu(r, ctx, true, "tabela-procesy|zombie:" + x.pid + "|akcja") : h("span", { klasa: "brak" }, "—"),
        },
      };
    }
    const w = wierszProcesu(x, ctx, "tabela-procesy");
    w.klucz = kategoria.id + ":" + x.pid + ":" + x.start;
    w.klasa = kategoria.poziom === "uwaga" ? "tabela-problem" : null;
    w.komorki.proces = komorkaProcesu(x, ctx.nazwa, true);
    w.komorki.rodzaj = { tresc: kat, opis: tekstLub(x.powod, OPISY.procesy[kategoria.id]) };
    return w;
  });
  // Zakończony, nieodebrany (zombie) proces kończy się przez jego program nadrzędny, więc w zaznaczeniu stoi rodzic.
  const celeUwagi = widoczne.map(({ kategoria, p: x }) => (kategoria.id === "zombie" ? (x.rodzic && typeof x.rodzic === "object" && x.rodzic.start !== undefined ? x.rodzic : null) : x));
  const zu = zaznaczanieProcesow(klucz + "|zh", ctx.nazwa, celeUwagi.filter(Boolean), celeUwagi.filter(Boolean),
    widoczne.filter((_, i) => celeUwagi[i]).map(({ kategoria, p: x }) => (kategoria.id === "zombie" ? "nadrzędny zakończonego " + tekstLub(x.nazwa, "procesu") + ": " + tekstLub(x.rodzic.nazwa, "proces") : null)));
  wiersze.forEach((w, i) => { const c = celeUwagi[i]; w.komorki.wybor = c ? zu.komorka(elementProcesu(c, ctx.nazwa)) : h("span", { klasa: "brak" }, "—"); });
  const liczby = Object.fromEntries(KATEGORIE_PROCESOW.map((k) => [k.id, wszystkie.filter((x) => x.kategoria.id === k.id).length]));
  return {
    statystyki: [
      { etykieta: "Procesów", wartosc: liczba(p.liczba, 0) },
      { etykieta: "Wątków", wartosc: liczba(p.watki, 0), opis: OPISY.zasoby.watkiProcesow },
      ...(podsumowaniePorzadku(st) ? [{
        etykieta: "Pozostałości po sesjach", wartosc: String(podsumowaniePorzadku(st).grupy), kontekst: podsumowaniePorzadku(st).grupy ? ilosc(podsumowaniePorzadku(st).procesy, "proces", "procesy", "procesów") + ", " + (bajty(podsumowaniePorzadku(st).pamiec_b) || "—") : "nic nie zostało",
        plakietka: podsumowaniePorzadku(st).grupy ? plakietka("uwaga", "Do zakończenia") : null, opis: OPISY.stanyGrup.pozostalosc,
      }] : []),
    ].concat(KATEGORIE_PROCESOW.map((k) => ({
      etykieta: k.mnoga, wartosc: String(liczby[k.id]), opis: OPISY.procesy[k.id],
      adres: liczby[k.id] ? adresObszaru(ctx.nazwa, "procesy") : null, dziala: liczby[k.id] ? () => zmienFiltr(klucz, listy, { grupa: k.id }) : null,
    }))),
    tresc: [notatkaNapraw(ctx), blokPorzadku(ctx), blok({ klucz: "procesy", tytul: "Procesy wymagające uwagi", klasaTytulu: "k-tytul-karty" },
      filtry({
        klucz, listy, etykieta: "Rodzaj procesów",
        grupy: [{ wartosc: "wszystkie", tekst: "Wszystkie do przejrzenia", liczba: wszystkie.length }].concat(KATEGORIE_PROCESOW.map((k) => ({ wartosc: k.id, tekst: k.mnoga, liczba: liczby[k.id], opis: OPISY.procesy[k.id] }))),
      }),
      zu.pasek(),
      h("div", { klucz: "lista|tabela-procesy", "data-lista": "tabela-procesy" }, tabelaStopniowa({
        id: "tabela-procesy", rejestr: "procesy", etykieta: "Procesy wymagające uwagi", start: 10, krok: 20,
        kolumny: [
          zu.kolumna, { id: "proces", naglowek: "Proces", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", opisRef: "kolumny.procesy.rodzaj" }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 2 },
          { id: "grupa", naglowek: "Należy do", priorytet: 3, klasa: "tabela-kol-grupa" }, { id: "od", naglowek: "Od kiedy", priorytet: 3 }, { id: "uzytkownik", naglowek: "Użytkownik", priorytet: 4 },
          { id: "akcja", naglowek: "Działanie", akcja: true },
        ],
        wiersze, pusty: wszystkie.length ? pustyPoFiltrze(klucz, listy, "Brak takich procesów.") : [ikona("ok"), " Wszystkie procesy działają, jak powinny (" + ilosc(liczbaLub(p.liczba, 0), "proces", "procesy", "procesów") + " na serwerze)."],
      })),
      h("p", { klasa: "naglowek-strony-akcje-pasma", klucz: "linki-procesow" },
        linkStrzalka("Największe procesy według pamięci", adresObszaru(ctx.nazwa, "pamiec", "procesy")),
        linkStrzalka("Najbardziej zajęte procesy", adresObszaru(ctx.nazwa, "procesor")))), blokListyProcesow(ctx)],
  };
}

/* ---------- Procesy: pełna lista na żądanie z wyszukiwaniem, przedrostek „procesy-lista” ---------- */
/* Stan serwera niesie tylko procesy wymagające uwagi i największe, więc pełną listę strona pobiera osobnym odczytem po kliknięciu „Pokaż procesy”. Wyszukiwanie robi usługa, a polecenia mają zasłonięte sekrety. */
const ODCZYT_LISTY_PROCESOW = "procesy-lista";

const ID_TABELI_LISTY_PROCESOW = "tabela-procesy-lista";

const FORMULARZ_LISTY_PROCESOW = { szukaj: "", jadro: "nie" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  procesyLista: {
    proces: "Nazwa programu, jego numer (PID) i początek polecenia. Hasła i klucze w poleceniu są zasłonięte znakami •••.",
    uzytkownik: "Konto systemowe, z którego działa proces.",
    pamiec: "Pamięć RAM zajęta przez proces (po uwzględnieniu pamięci współdzielonej z innymi procesami) i dane przeniesione na dysk (swap).",
    grupa: "Usługa, kontener, sesja albo inna grupa, do której system zalicza proces.",
    od: "Jak dawno proces został uruchomiony.",
    katalog: "Katalog, w którym proces aktualnie pracuje. Z menu można otworzyć go w eksploratorze plików albo w terminalu.",
    akcja: "Zakończenie procesu: najpierw prośba o zamknięcie, po 10 sekundach zakończenie siłą. Procesy ważne dla systemu też można zakończyć: okno potwierdzenia opisze skutek. Każde zakończenie wymaga potwierdzenia.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  szukajProcesow: "Pobiera z serwera aktualną listę procesów pasujących do wpisanego tekstu. Niczego nie zmienia na serwerze.",
  wyczyscListeProcesow: "Czyści wyszukiwanie i pokazuje wszystkie procesy.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  szukajProcesow: "Nazwa programu, konto, fragment polecenia albo numer procesu. Kilka słów zawęża wyniki: proces musi zawierać każde z nich.",
  rodzajProcesow: "Wątki jądra to wewnętrzne zadania systemu. Nie są programami i nie da się ich zakończyć, więc domyślnie lista ich nie pokazuje.",
});

function wpisListyProcesow(serwer) {
  return wpisZarzadzania(serwer + "|" + ODCZYT_LISTY_PROCESOW);
}

function pobierzListeProcesow(serwer) {
  const f = formularzZarzadzania("procesy-lista|" + serwer, FORMULARZ_LISTY_PROCESOW);
  const w = wpisListyProcesow(serwer);
  if (w.trwa) return;
  delete app.ui.listy[ID_TABELI_LISTY_PROCESOW];
  w.parametry = { szukaj: f.szukaj.trim(), jadro: f.jadro === "tak" };
  pobierzOdczytZarzadzania(serwer, ODCZYT_LISTY_PROCESOW, w.parametry, serwer + "|" + ODCZYT_LISTY_PROCESOW);
  odswiezWidok();
}

function wyczyscListeProcesow(serwer) {
  Object.assign(formularzZarzadzania("procesy-lista|" + serwer, FORMULARZ_LISTY_PROCESOW), FORMULARZ_LISTY_PROCESOW);
  const szukaj0 = id("zarz-procesy-lista-szukaj");
  const rodzaj = id("zarz-procesy-lista-rodzaj");
  if (szukaj0) szukaj0.value = FORMULARZ_LISTY_PROCESOW.szukaj;
  if (rodzaj) rodzaj.value = FORMULARZ_LISTY_PROCESOW.jadro;
  pobierzListeProcesow(serwer);
}

/* Po każdej naprawie strona zeruje czas pobrania wpisów zarządzania: lista pobrana wcześniej mogła się zmienić (zakończony proces), więc
   odświeża się sama z tymi samymi parametrami. */
function odswiezListeProcesowPoNaprawie(serwer, w) {
  if (w.dane && w.pobrano === 0 && !w.trwa && w.parametry) {
    setTimeout(() => pobierzOdczytZarzadzania(serwer, ODCZYT_LISTY_PROCESOW, w.parametry, serwer + "|" + ODCZYT_LISTY_PROCESOW), 0);
  }
}

export function procesZListy(serwer, idProcesu) {
  const d = wpisListyProcesow(serwer).dane;
  return d ? tablica(d.procesy).find((p) => p && typeof p === "object" && p.pid + "-" + p.start === idProcesu) || null : null;
}

function wierszeListyProcesow(ctx, procesy, z) {
  return procesy.filter((p) => p && typeof p === "object" && Number.isFinite(p.pid) && p.start !== undefined && p.start !== null).map((p) => {
    const wiersz = wierszProcesu(p, ctx, ID_TABELI_LISTY_PROCESOW);
    wiersz.komorki.wybor = z.komorka(elementProcesu(p, ctx.nazwa));
    wiersz.komorki.katalog = p.katalog_roboczy ? { tresc: elementSciezki(ctx.nazwa, p.katalog_roboczy, { zwarty: true, etykieta: "katalog roboczy procesu " + tekstLub(p.nazwa, "bez nazwy"), klucz: "procesy-lista" }) } : null;
    return wiersz;
  });
}

function tabelaListyProcesow(ctx, d) {
  const szukano = tekstLub(d.szukaj, "");
  const puste = d.razem
    ? ["Żaden proces nie pasuje do wyszukiwania. ", h("button", { type: "button", klasa: "link-strzalka", opis: OPISY.zarzadzanie.przyciski.wyczyscListeProcesow, onclick: () => wyczyscListeProcesow(ctx.nazwa) }, "Wyczyść wyszukiwanie")]
    : "Nie znaleziono żadnych procesów.";
  const poprawne = tablica(d.procesy).filter((p) => p && typeof p === "object" && Number.isFinite(p.pid) && p.start !== undefined && p.start !== null);
  const z = zaznaczanieProcesow(ctx.nazwa + "|zh-lista", ctx.nazwa, poprawne, poprawne);
  return [z.pasek(), tabelaStopniowa({
    id: ID_TABELI_LISTY_PROCESOW, rejestr: "zarzadzanie", etykieta: "Procesy serwera " + ctx.nazwa + (szukano ? " pasujące do „" + szukano + "”" : ""), start: 25, krok: 50,
    kolumny: [
      z.kolumna, { id: "proces", naglowek: "Proces", glowna: true, opisRef: "zarzadzanie.kolumny.procesyLista.proces" },
      { id: "uzytkownik", naglowek: "Konto", priorytet: 2, opisRef: "zarzadzanie.kolumny.procesyLista.uzytkownik" },
      { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 2, opisRef: "zarzadzanie.kolumny.procesyLista.pamiec" },
      { id: "grupa", naglowek: "Należy do", priorytet: 3, klasa: "tabela-kol-grupa", opisRef: "zarzadzanie.kolumny.procesyLista.grupa" },
      { id: "od", naglowek: "Od kiedy", priorytet: 3, opisRef: "zarzadzanie.kolumny.procesyLista.od" },
      { id: "katalog", naglowek: "Katalog roboczy", priorytet: 4, opisRef: "zarzadzanie.kolumny.procesyLista.katalog" },
      { id: "akcja", naglowek: "Działanie", akcja: true, opisRef: "zarzadzanie.kolumny.procesyLista.akcja" },
    ],
    wiersze: wierszeListyProcesow(ctx, poprawne, z), pusty: puste,
  })];
}

function wynikListyProcesow(ctx, w) {
  const d = w.dane;
  const ponow = h("button", { type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", opis: OPISY.zarzadzanie.przyciski.ponow, onclick: () => pobierzListeProcesow(ctx.nazwa) }, "Spróbuj ponownie");
  if (!d) {
    if (w.trwa) return h("p", { klasa: "ladowanie", rola: "status", klucz: "procesy-lista|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram listę procesów…");
    if (w.blad) return komunikat("uwaga", w.blad, ponow);
    return h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "procesy-lista|wstep" }, "Lista nie jest jeszcze pobrana. Wpisz, czego szukasz, albo od razu kliknij „Pokaż procesy”.");
  }
  const podsumowanie = "Pokazano " + d.pokazano + " z " + ilosc(d.pasuje, "pasującego procesu", "pasujących procesów", "pasujących procesów") + " (na serwerze jest ich " + d.razem + "). Pobrano " + (dataGodzina(d.pobrano) || "przed chwilą") + ".";
  return [
    w.blad ? komunikat("uwaga", w.blad + " Pokazuję dane sprzed chwili.", ponow) : null,
    d.ucieto ? komunikat("info", "Lista jest ucięta do " + d.pokazano + " procesów zajmujących najwięcej pamięci. Zawęż wyszukiwanie, żeby zobaczyć pozostałe.") : null,
    w.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "procesy-lista|odswiezanie" }, h("span", { klasa: "ladowanie-kolko" }), "Odświeżam listę…") : h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "procesy-lista|podsumowanie", "aria-live": "polite" }, podsumowanie),
    h("div", { klucz: "lista|" + ID_TABELI_LISTY_PROCESOW, "data-lista": ID_TABELI_LISTY_PROCESOW }, tabelaListyProcesow(ctx, d)),
    h("p", { klasa: "k-maly formularz-zarzadzania-k-maly", klucz: "procesy-lista|maska" }, "Hasła, tokeny i klucze w poleceniach są zasłonięte znakami •••."),
  ];
}

function blokListyProcesow(ctx) {
  const serwer = ctx.nazwa;
  const w = wpisListyProcesow(serwer);
  const f = formularzZarzadzania("procesy-lista|" + serwer, FORMULARZ_LISTY_PROCESOW);
  let powod = null;
  if (app.tryb !== "na-zywo") powod = "Lista procesów jest dostępna, gdy strona ma połączenie z usługą diagnostyki.";
  else if (w.trwa) powod = "Lista jest właśnie pobierana.";
  odswiezListeProcesowPoNaprawie(serwer, w);
  return blok({ klucz: "procesy-lista", kicker: "Wszystkie procesy", tytul: "Wyszukiwanie procesów", podtytul: "Pełna lista procesów serwera pobierana na żądanie, z możliwością zakończenia wybranego procesu." },
    h("form", {
      klasa: "formularz-zarzadzania", novalidate: true, autocomplete: "off", rola: "search", etykieta: "Wyszukiwanie procesów serwera " + serwer, klucz: "procesy-lista|formularz",
      onsubmit: (e) => { e.preventDefault(); if (!powod) pobierzListeProcesow(serwer); },
    },
    poleTekstowe({ klucz: "procesy-lista-szukaj", etykieta: "Szukaj procesu", wartosc: f.szukaj, maks: 100, opis: OPISY.zarzadzanie.pola.szukajProcesow, podpowiedz: "Nazwa, konto, polecenie albo PID", zmiana: (v) => { f.szukaj = v; } }),
    poleWyboru({ klucz: "procesy-lista-rodzaj", etykieta: "Pokaż", wartosc: f.jadro, opcje: [["nie", "Programy"], ["tak", "Programy i wątki jądra"]], opis: OPISY.zarzadzanie.pola.rodzajProcesow, zmiana: (v) => { f.jadro = v; } }),
    przyciskAkcji({
      klucz: "procesy-lista|szukaj", tekst: w.trwa ? "Pobieram…" : (w.dane ? "Szukaj" : "Pokaż procesy"), maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
      etykietaDostepna: "Pobierz listę procesów serwera " + serwer, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.szukajProcesow, dziala: () => pobierzListeProcesow(serwer),
    })),
    h("div", { klucz: "procesy-lista|wynik", klasa: "procesy-lista-wynik" }, wynikListyProcesow(ctx, w)));
}
