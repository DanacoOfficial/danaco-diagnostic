import { CZAS, STREFA_CZASOWA, app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, mnoga, ms, pierwszaWielka, tablica } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { adresObszaru, adresPlikow } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { moznaZmieniacSerwery } from "../serwery-dodawanie/serwery-dodawanie.js";
import { odswiezListe, polaczSciezke, zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { faktyWl, poleWl } from "../wlasciwosci/wlasciwosci.js";
import { przyciskUpr, stopkaUpr } from "../uprawnienia/uprawnienia.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";

/* ---------- Punkty przywracania kopii ---------- */
const CZAS_MONTOWANIA_PUNKTU_MS = 400000;

const CZAS_PRZYWRACANIA_MS = 1950000;

const ODSWIEZANIE_STANU_PUNKTU_MS = 15000;

const BEZCZYNNOSC_DOMYSLNA_S = 900;

const RODZAJE_PUNKTOW = { full: "Pełna", increment: "Przyrostowa", incremental: "Przyrostowa", reverseincrement: "Przyrostowa" };

const TYPY_WPISU = { plik: "plik", katalog: "katalog", dowiazanie: "dowiązanie symboliczne" };

const fDataKopii = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

const oknoPrzywracania = id("okno-przywracania");

let prz = null;

export function dataKopii(iso) {
  const t = ms(iso);
  return t === null ? null : fDataKopii.format(t);
}

export function etykietaKopii(p) {
  return dataKopii(p.utworzono) || "nieznanej daty";
}

function rodzajPunktu(rodzaj) {
  return rodzaj ? (RODZAJE_PUNKTOW[rodzaj] || pierwszaWielka(rodzaj)) : "—";
}

function minutyBezczynnosci(s) {
  const m = Math.max(1, Math.round((Number.isFinite(s) ? s : BEZCZYNNOSC_DOMYSLNA_S) / 60));
  return ilosc(m, "minucie", "minutach", "minutach");
}

function opisDostepnychPunktow(punkty, zadania) {
  const n = punkty.length;
  if (!n) return "Nie ma jeszcze żadnego punktu przywracania.";
  const retencja = zadania.map((z) => z.retencja_dni).find((r) => Number.isFinite(r) && r > 0) || null;
  const codziennie = zadania.some((z) => typeof z.harmonogram === "string" && z.harmonogram.startsWith("codziennie"));
  const zakres = n === 1 ? "z " + dataKopii(punkty[0].utworzono) : "z zakresu od " + dataKopii(punkty[n - 1].utworzono) + " do " + dataKopii(punkty[0].utworzono);
  let tekst = "Dziś " + mnoga(n, "dostępny jest", "dostępne są", "dostępnych jest") + " " + ilosc(n, "punkt", "punkty", "punktów") + " " + zakres + ".";
  if (retencja && codziennie && n < retencja) {
    tekst += " Kopia powstaje raz na dobę i jest przechowywana " + ilosc(retencja, "dzień", "dni", "dni") + ", więc po " + (retencja === 1 ? "1 dniu" : retencja + " dniach") + " będzie ich " + retencja + " i będzie można cofnąć się o " + ilosc(retencja, "dzień", "dni", "dni") + ".";
  } else if (retencja) {
    tekst += " Punkty są przechowywane " + ilosc(retencja, "dzień", "dni", "dni") + ".";
  }
  return tekst;
}

async function pobierzStanPunktu(serwer) {
  const kp = app.kopie;
  if (kp.trwa === serwer) return;
  kp.trwa = serwer;
  const w = await zapytaniePlikow("/api/kopie/punkt/stan", { serwer }, CZAS.limitStan * 5);
  if (kp.trwa !== serwer) return;
  kp.trwa = false;
  kp.serwer = serwer;
  kp.pobrano = Date.now();
  kp.stan = w.ok ? w.dane : null;
  kp.blad = w.ok ? null : w.blad;
  if (app.trasa && app.trasa.widok === "obszar" && app.trasa.obszar === "kopie") odswiezWidok();
}

async function montujPunkt(serwer, punkt) {
  const kp = app.kopie;
  if (kp.zajete) return;
  kp.zajete = "montuj|" + punkt.id;
  kp.komunikat = { serwer, ok: true, laduje: true, tekst: "Montuję kopię z " + etykietaKopii(punkt) + ". Łączenie z repozytorium może potrwać kilka minut." };
  odswiezWidok();
  const w = await zapytaniePlikow("/api/kopie/punkt/montuj", { serwer, id: punkt.id }, CZAS_MONTOWANIA_PUNKTU_MS);
  kp.zajete = null;
  if (!w.ok) {
    kp.komunikat = { serwer, ok: false, tekst: w.blad || "Nie udało się zamontować kopii." };
    odswiezWidok();
    return;
  }
  kp.stan = w.dane;
  kp.serwer = serwer;
  kp.pobrano = Date.now();
  kp.komunikat = null;
  const z = w.dane.zamontowany;
  location.hash = adresPlikow(serwer, z.woluminy.length === 1 ? z.katalog + "/" + z.woluminy[0] : z.katalog);
  odswiezWidok();
}

async function odmontujPunkt(serwer, wracaj) {
  const kp = app.kopie;
  if (kp.zajete) return;
  kp.zajete = "odmontuj";
  kp.komunikat = { serwer, ok: true, laduje: true, tekst: "Odmontowuję kopię…" };
  odswiezWidok();
  const w = await zapytaniePlikow("/api/kopie/punkt/odmontuj", { serwer }, CZAS.limitAkcja);
  kp.zajete = null;
  if (!w.ok) {
    kp.komunikat = { serwer, ok: false, tekst: w.blad || "Nie udało się odmontować kopii." };
    odswiezWidok();
    return;
  }
  kp.stan = { zamontowany: null, bezczynnosc_s: kp.stan ? kp.stan.bezczynnosc_s : BEZCZYNNOSC_DOMYSLNA_S };
  kp.serwer = serwer;
  kp.pobrano = Date.now();
  kp.komunikat = { serwer, ok: true, tekst: w.dane.status === "odmontowano" ? "Odmontowano kopię z " + (dataKopii(w.dane.utworzono) || "nieznanej daty") + "." : "Żadna kopia nie była zamontowana." };
  app.pliki.klucz = null;
  if (wracaj) location.hash = adresObszaru(serwer, "kopie");
  odswiezWidok();
}

function panelZamontowanejKopii(serwer, zam, bezczynnosc) {
  const kp = app.kopie;
  const zajete = kp.zajete ? true : null;
  const za = Number.isFinite(zam.odmontowanie_za_s) ? Math.max(1, Math.round(zam.odmontowanie_za_s / 60)) : null;
  return h("div", { klasa: "przywracanie-kopii-panel-zamontowanej-kopii", klucz: "kopie|zamontowana" },
    komunikat("info", "Zamontowana jest kopia z " + etykietaKopii(zam) + " (" + rodzajPunktu(zam.rodzaj).toLowerCase() + "), tylko do odczytu. Odmontuje się sama po " + minutyBezczynnosci(bezczynnosc)
      + " bez czynności" + (za ? " (najwcześniej za " + ilosc(za, "minutę", "minuty", "minut") + ", jeśli nic się nie zmieni)" : "") + ".",
    h("p", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
      h("a", { klasa: "przycisk okno-przycisk przycisk-maly", href: adresPlikow(serwer, zam.woluminy && zam.woluminy.length === 1 ? zam.katalog + "/" + zam.woluminy[0] : zam.katalog) }, "Otwórz w eksploratorze"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: zajete, onclick: () => odmontujPunkt(serwer, false) }, kp.zajete === "odmontuj" ? "Chwileczkę…" : "Odmontuj"))));
}

function wierszPunktuKopii(serwer, p, zam, mozna) {
  const kp = app.kopie;
  const jestZamontowany = !!(zam && zam.id === p.id);
  let akcja = null;
  if (mozna) {
    if (jestZamontowany) {
      akcja = h("a", { klasa: "link-akcji", href: adresPlikow(serwer, zam.woluminy && zam.woluminy.length === 1 ? zam.katalog + "/" + zam.woluminy[0] : zam.katalog) }, "Otwórz");
    } else {
      const inny = !!zam;
      akcja = h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly" + (inny ? " przycisk-obrys" : ""), disabled: kp.zajete || p.uszkodzony || inny ? true : null,
        opis: p.uszkodzony ? "Ten punkt jest uszkodzony, więc nie można go przeglądać." : (inny ? "Najpierw odmontuj kopię, która jest teraz zamontowana." : "Montuje punkt tylko do odczytu i otwiera go w eksploratorze plików."),
        onclick: () => montujPunkt(serwer, p) }, kp.zajete === "montuj|" + p.id ? "Montuję…" : "Przeglądaj");
    }
  }
  return h("tr", { klucz: "punkt-kopii|" + p.id },
    h("td", { klasa: "przywracanie-kopii-kol-data" }, dataGodzina(p.utworzono) || "—", h("span", { klasa: "przyciszone przywracanie-kopii-rodzaj-w-dacie" }, rodzajPunktu(p.rodzaj))),
    h("td", { klasa: "przywracanie-kopii-kol-rodzaj" }, rodzajPunktu(p.rodzaj)),
    h("td", null, p.uszkodzony ? plakietka("krytyczne", "Uszkodzony") : plakietka("ok", "Sprawny"), jestZamontowany ? [" ", plakietka("info", "Zamontowany")] : null),
    h("td", { klasa: "tabela-plikow-kol-akcje przywracanie-kopii-kol-akcje uprawnienia-kol-akcje" }, akcja));
}

export function blokPunktowKopii(ctx) {
  const k = ctx.st.kopie;
  const serwer = ctx.nazwa;
  const kp = app.kopie;
  const mozna = moznaZmieniacSerwery();
  if (mozna && kp.trwa !== serwer && (kp.serwer !== serwer || Date.now() - kp.pobrano > ODSWIEZANIE_STANU_PUNKTU_MS)) pobierzStanPunktu(serwer);
  const punkty = tablica(k.punkty);
  const zam = kp.serwer === serwer && kp.stan ? kp.stan.zamontowany : null;
  const bezczynnosc = kp.stan ? kp.stan.bezczynnosc_s : BEZCZYNNOSC_DOMYSLNA_S;
  const kom = kp.komunikat && kp.komunikat.serwer === serwer ? (kp.komunikat.laduje
    ? h("p", { klasa: "ladowanie", rola: "status", klucz: "kopie|kom" }, h("span", { klasa: "ladowanie-kolko" }), kp.komunikat.tekst)
    : h("p", { klasa: kp.komunikat.ok ? "okno-sukces" : "pole-blad", rola: kp.komunikat.ok ? "status" : "alert", klucz: "kopie|kom|" + kp.komunikat.tekst }, ikona(kp.komunikat.ok ? "ok" : "krytyczne"), h("span", null, kp.komunikat.tekst))) : null;
  let tresc;
  if (k.wczytywanie === true) tresc = h("p", { klasa: "ladowanie", rola: "status", klucz: "punkty-kopii-wczytywanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wczytuję punkty przywracania…");
  else if (k.punkty_odczytane === false) tresc = komunikat("uwaga", "Nie udało się odczytać listy punktów przywracania. Spróbuj za kilka minut, lista odświeża się co 10 minut.");
  else if (!punkty.length) tresc = pustyKomunikat("Nie ma jeszcze żadnego punktu przywracania.", "info");
  else {
    tresc = h("div", { klasa: "tabela-plikow-ramka", klucz: "punkty-kopii-tabela", tabindex: "0", rola: "group", "aria-label": "Punkty przywracania" }, h("table", { klasa: "tabela-plikow przywracanie-kopii-tabela", "aria-label": "Punkty przywracania" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Kopia z"), h("th", { scope: "col", klasa: "przywracanie-kopii-kol-rodzaj" }, "Rodzaj"), h("th", { scope: "col" }, "Stan"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje przywracanie-kopii-kol-akcje uprawnienia-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
      h("tbody", null, punkty.map((p) => wierszPunktuKopii(serwer, p, zam, mozna)))));
  }
  return blok({ klucz: "punkty-kopii", tytul: "Punkty przywracania", klasaTytulu: "k-tytul-karty",
    podtytul: "Z punktu możesz obejrzeć serwer takim, jaki był w dniu kopii, i przywrócić pojedynczy plik albo katalog. Punkt jest otwierany tylko do odczytu." },
  h("p", { klucz: "punkty-opis" }, k.punkty_odczytane === false || k.wczytywanie === true ? "" : opisDostepnychPunktow(punkty, tablica(k.zadania))),
  mozna && zam ? panelZamontowanejKopii(serwer, zam, bezczynnosc) : null,
  kom,
  mozna && kp.blad && kp.serwer === serwer && !kp.stan ? komunikat("uwaga", kp.blad) : null,
  tresc,
  mozna ? null : h("p", { klasa: "przyciszone", klucz: "punkty-bez-polaczenia" }, "Przeglądanie i przywracanie jest dostępne, gdy strona ma połączenie z usługą diagnostyki."));
}

export function infoKopia(serwer, kopia) {
  const kp = app.kopie;
  const zajete = kp.zajete ? true : null;
  return komunikat("info", "To kopia z " + etykietaKopii(kopia) + " (" + rodzajPunktu(kopia.rodzaj).toLowerCase() + "), tylko do odczytu. Widzisz serwer takim, jaki był w dniu kopii; niczego tu nie zmienisz. Żeby cofnąć zmiany, "
    + "użyj przycisku „Przywróć” przy pliku albo katalogu. Kopia odmontuje się sama po " + minutyBezczynnosci(kopia.bezczynnosc_s) + " bez czynności.",
  h("p", { klasa: "przycisk-rzad uprawnienia-rzad-przyciskow" },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "kopia|odmontuj", disabled: zajete, onclick: () => odmontujPunkt(serwer, true) }, kp.zajete === "odmontuj" ? "Chwileczkę…" : "Odmontuj kopię"),
    h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresObszaru(serwer, "kopie"), klucz: "kopia|punkty" }, "Punkty przywracania")));
}

/* Przywracanie jednego wpisu z zamontowanej kopii */
export function otworzPrzywracanie(serwer, sciezka, kopia, opcje) {
  const o = opcje || {};
  prz = { serwer, sciezka, nazwa: sciezka.slice(sciezka.lastIndexOf("/") + 1), kopia, krok: "plan", laduje: true, blad: null, plan: null, katalog: "", konflikt: null, krytyczne: false, praca: false, wynik: null,
    porownanie: null, bezPorownania: !!o.bezPorownania };
  rysujPrzywracanie();
  if (!oknoPrzywracania.open) oknoPrzywracania.showModal();
  wczytajPlanPrzywracania(null).then(() => { if (o.porownanie && prz && prz.plan) porownajZKopia(); });
}

function zamknijPrzywracanie() {
  if (prz && prz.praca) return;
  if (oknoPrzywracania.open) oknoPrzywracania.close();
}

oknoPrzywracania.addEventListener("cancel", (e) => {
  if (prz && prz.praca) e.preventDefault();
});

oknoPrzywracania.addEventListener("close", () => {
  prz = null;
  oknoPrzywracania.replaceChildren();
});

function celPrzywracania(moje) {
  const plan = moje.plan;
  const katalog = (moje.katalog || "").trim() || (plan && plan.katalog) || "";
  return katalog ? polaczSciezke(katalog, moje.nazwa) : null;
}

async function wczytajPlanPrzywracania(katalog) {
  const moje = prz;
  moje.laduje = true;
  moje.blad = null;
  rysujPrzywracanie();
  const cialo = { serwer: moje.serwer, sciezka: moje.sciezka };
  if (katalog) cialo.katalog = katalog;
  const w = await zapytaniePlikow("/api/kopie/punkt/przywroc/podglad", cialo, CZAS.limitStan * 5);
  if (prz !== moje) return;
  moje.laduje = false;
  if (!w.ok) {
    moje.blad = w.blad || "Nie udało się sprawdzić miejsca przywrócenia.";
  } else {
    moje.plan = w.dane;
    moje.katalogPlanu = katalog || w.dane.katalog || "";
    if (!katalog) moje.katalog = w.dane.katalog || "";
    const istnieje = !!(w.dane.cel && w.dane.cel.typ);
    const moznaZastapic = !!w.dane.do_kosza;
    if (!istnieje) moje.konflikt = null;
    else if (moje.konflikt !== "zamien" && moje.konflikt !== "nowa-nazwa") moje.konflikt = moznaZastapic ? "zamien" : "nowa-nazwa";
    else if (moje.konflikt === "zamien" && !moznaZastapic) moje.konflikt = "nowa-nazwa";
    if (!w.dane.krytyczny) moje.krytyczne = false;
  }
  rysujPrzywracanie();
}

async function przywrocZKopii() {
  const moje = prz;
  const plan = moje.plan;
  if (moje.praca || !plan || !plan.katalog_istnieje) return;
  const wpisany = (moje.katalog || "").trim();
  // Pole katalogu zmienione bez Enter: plan, wybór wobec obecnej wersji i potwierdzenie dotyczą jeszcze poprzedniego miejsca, więc najpierw sprawdzamy nowe.
  if (wpisany && wpisany !== moje.katalogPlanu) { wczytajPlanPrzywracania(wpisany); return; }
  const katalog = wpisany || plan.katalog;
  const cialo = { serwer: moje.serwer, sciezka: moje.sciezka, katalog, konflikt: moje.konflikt || "zapytaj" };
  if (plan.krytyczny && moje.krytyczne) cialo.potwierdzam_plik_krytyczny = plan.krytyczny;
  moje.praca = true;
  moje.blad = null;
  rysujPrzywracanie();
  const w = await zapytaniePlikow("/api/kopie/punkt/przywroc", cialo, CZAS_PRZYWRACANIA_MS);
  moje.praca = false;
  if (w.ok) odswiezListe();
  if (prz !== moje) return;
  if (w.ok && w.dane.status === "konflikt") {
    moje.konflikt = null;
    moje.blad = "W miejscu docelowym pojawił się w międzyczasie inny wpis. Sprawdź miejsce jeszcze raz.";
    wczytajPlanPrzywracania(katalog);
    return;
  }
  if (w.ok) {
    moje.krok = "wynik";
    moje.wynik = w.dane;
  } else {
    moje.blad = w.blad || "Nie udało się przywrócić.";
  }
  rysujPrzywracanie();
}

async function porownajZKopia() {
  const moje = prz;
  moje.krok = "porownanie";
  moje.porownanie = { laduje: true, blad: null, dane: null };
  rysujPrzywracanie();
  const cialo = { serwer: moje.serwer, sciezka: moje.sciezka };
  const cel = celPrzywracania(moje);
  if (cel) cialo.cel = cel;
  const w = await zapytaniePlikow("/api/kopie/punkt/porownaj", cialo, CZAS.limitStan * 5);
  if (prz !== moje) return;
  moje.porownanie = { laduje: false, blad: w.ok ? null : (w.blad || "Nie udało się porównać wersji."), dane: w.ok ? w.dane : null };
  rysujPrzywracanie();
}

function wierszeRoznicy(tekst) {
  return tekst.split("\n").map((wiersz, i) => {
    const klasa = wiersz.startsWith("+++") || wiersz.startsWith("---") ? "przywracanie-kopii-roznica-naglowek" : wiersz.startsWith("@@") ? "przywracanie-kopii-roznica-blok" : wiersz.startsWith("+") ? "przywracanie-kopii-roznica-dodano" : wiersz.startsWith("-") ? "przywracanie-kopii-roznica-usunieto" : null;
    return h("div", { klasa: ["przywracanie-kopii-roznica-wiersz", klasa], klucz: "roznica|" + i }, wiersz || " ");
  });
}

function naglowekPrzywracania(tytul) {
  const p = prz;
  return h("div", { klasa: "okno-naglowek" },
    h("div", null,
      h("p", { klasa: "k-kicker" }, (p.krok === "porownanie" ? "Porównanie wersji" : "Przywracanie z kopii") + " · ", h("span", { klasa: "uprawnienia-bez-lamania" }, p.serwer)),
      h("h2", { id: "okno-przywracania-tytul", klasa: "uprawnienia-tytul" }, tytul)),
    h("button", { type: "button", klasa: "przycisk-ikona", "aria-label": "Zamknij okno", klucz: "prz|zamknij", disabled: p.praca ? true : null, onclick: zamknijPrzywracanie }, ikona("zamknij")));
}

function opisWpisuPrzywracania(w) {
  if (!w || !w.typ) return "—";
  return TYPY_WPISU[w.typ] + (Number.isFinite(w.rozmiar) ? ", " + bajty(w.rozmiar) : "") + (w.zmieniono ? ", zmieniony " + (dataKopii(w.zmieniono) || "") : "");
}

function wyborKonfliktuPrzywracania(plan) {
  const moje = prz;
  const moznaZastapic = !!plan.do_kosza;
  const powodBrakuZastapienia = "Na tym serwerze obecna wersja nie trafiłaby do kosza, więc nie zostanie zastąpiona.";
  const opcja = (wartosc, tytul, opis, wylaczone) => h("label", { klasa: "przywracanie-kopii-opcja", klucz: "prz|konflikt|" + wartosc },
    h("input", { type: "radio", name: "prz-konflikt", value: wartosc, checked: moje.konflikt === wartosc ? true : null, disabled: wylaczone || moje.praca ? true : null, onchange: () => { moje.konflikt = wartosc; rysujPrzywracanie(); } }),
    h("span", null, h("strong", null, tytul), h("span", { klasa: "przyciszone" }, opis)));
  return h("fieldset", { klasa: "uprawnienia-sekcja", klucz: "prz|wybor" },
    h("legend", null, "Co zrobić z obecną wersją"),
    opcja("zamien", "Zastąp ją wersją z kopii", moznaZastapic ? "Obecna wersja trafi do kosza serwera i będzie można ją stamtąd przywrócić." + (plan.wpis_krytyczny ? " Uwaga: to wpis krytyczny dla serwera (katalog systemowy albo usług Danaco), więc zastąpienie może uszkodzić system albo zatrzymać usługi." : "") : powodBrakuZastapienia, !moznaZastapic),
    opcja("nowa-nazwa", "Zachowaj obie", "Wersja z kopii dostanie nową nazwę z datą; obecna zostaje bez zmian."));
}

function widokPlanuPrzywracania() {
  const p = prz;
  const plan = p.plan;
  if (!plan) {
    if (p.blad) return [h("div", { klasa: "okno-tresc" }, komunikat("krytyczne", p.blad)), stopkaUpr(przyciskUpr("Zamknij", zamknijPrzywracanie))];
    return [h("div", { klasa: "okno-tresc" }, h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Sprawdzam miejsce przywrócenia…")), stopkaUpr(przyciskUpr("Zamknij", zamknijPrzywracanie))];
  }
  const istnieje = !!(plan.cel && plan.cel.typ);
  const katalogOk = plan.katalog_istnieje === true;
  const cel = celPrzywracania(p);
  const pole = poleWl("prz|katalog", "Katalog docelowy", p.katalog, (v) => { p.katalog = v; }, () => wczytajPlanPrzywracania((p.katalog || "").trim() || null), p.praca);
  const zastepuje = istnieje && p.konflikt === "zamien";
  const wymagaPotwierdzenia = !!plan.krytyczny;
  const zablokowane = p.praca || p.laduje || !katalogOk || (istnieje && !p.konflikt) || (wymagaPotwierdzenia && !p.krytyczne);
  const tresc = [
    p.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "prz|blad" }, ikona("krytyczne"), h("span", null, p.blad)) : null,
    faktyWl([
      ["Co", plan.nazwa + " (" + (TYPY_WPISU[plan.zrodlo.typ] || "wpis") + (Number.isFinite(plan.zrodlo.rozmiar) ? ", " + bajty(plan.zrodlo.rozmiar) : "") + ")"],
      ["Skąd", "kopia z " + etykietaKopii(plan.punkt) + " (" + rodzajPunktu(plan.punkt.rodzaj).toLowerCase() + ")"],
      ["Dokąd", cel ? h("span", { klasa: "mono okno-mono" }, cel) : "wskaż katalog niżej"],
    ]),
    pole,
    plan.proponowany_katalog ? null : komunikat("info", "Nie da się ustalić dawnego miejsca tego wpisu na serwerze. Wpisz katalog, do którego go przywrócić."),
    plan.katalog && !katalogOk ? komunikat("uwaga", "Nie ma katalogu „" + plan.katalog + "” na tym serwerze. Wpisz istniejący katalog i naciśnij Enter.") : null,
    katalogOk && !istnieje ? komunikat("info", "W tym miejscu nic teraz nie ma. Wpis zostanie utworzony z wersji z kopii.") : null,
    istnieje ? komunikat("uwaga", "W tym miejscu jest teraz " + opisWpisuPrzywracania(plan.cel) + ".") : null,
    istnieje ? wyborKonfliktuPrzywracania(plan) : null,
    plan.krytyczny ? komunikat("uwaga", (plan.zrodlo.typ === "katalog" ? "W tym katalogu jest plik krytyczny dla serwera" : "To plik krytyczny dla serwera") + " (konfiguracja systemu albo usługi). Błędna wersja może uniemożliwić zalogowanie albo uruchomienie usługi.",
      h("label", { klasa: "przywracanie-kopii-opcja", klucz: "prz|krytyczny" }, h("input", { type: "checkbox", checked: p.krytyczne ? true : null, disabled: p.praca ? true : null, onchange: (e) => { p.krytyczne = e.target.checked; rysujPrzywracanie(); } }),
        h("span", null, plan.zrodlo.typ === "katalog" ? "Rozumiem i chcę przywrócić ten katalog" : "Rozumiem i chcę przywrócić ten plik"))) : null,
    tablica(plan.uwagi).map((u, i) => h("div", { klucz: "prz|uwaga|" + i }, komunikat("info", u))),
    katalogOk ? h("p", { klasa: "przyciszone", klucz: "prz|podsumowanie" }, zastepuje
      ? "Po potwierdzeniu: „" + plan.nazwa + "” w katalogu " + plan.katalog + " zostanie zastąpiony wersją z kopii z " + etykietaKopii(plan.punkt) + ", a obecna wersja trafi do kosza."
      : "Po potwierdzeniu: wersja z kopii z " + etykietaKopii(plan.punkt) + " zostanie skopiowana do katalogu " + plan.katalog + (istnieje ? " pod nową nazwą" : "") + ". Kopia pozostaje nietknięta.") : null,
  ];
  const mozePorownac = plan.zrodlo.typ === "plik" && !p.bezPorownania;
  return [h("div", { klasa: "okno-tresc" }, tresc),
    stopkaUpr(
      przyciskUpr("Anuluj", zamknijPrzywracanie, { obrys: true, wylaczony: p.praca }),
      mozePorownac ? przyciskUpr("Porównaj z obecną wersją", porownajZKopia, { obrys: true, wylaczony: p.praca || !katalogOk }) : null,
      przyciskUpr(p.praca ? "Przywracam…" : (zastepuje ? "Przywróć i zastąp" : "Przywróć"), przywrocZKopii, { niebezpieczny: zastepuje, wylaczony: zablokowane }))];
}

function widokWynikuPrzywracania() {
  const p = prz;
  const w = p.wynik;
  const cel = w.cel;
  const katalogCelu = cel.slice(0, Math.max(cel.lastIndexOf("/"), 1));
  return [h("div", { klasa: "okno-tresc", rola: "status" },
    h("p", { klasa: "okno-sukces" }, ikona("ok"), h("span", null, "Przywrócono „" + p.nazwa + "” z kopii z " + etykietaKopii(p.kopia) + " do " + cel + ".")),
    w.zastapiono ? komunikat("info", "Poprzednia wersja jest w koszu serwera i można ją stamtąd przywrócić.") : null),
  stopkaUpr(
    h("a", { klasa: "przycisk okno-przycisk przycisk-obrys", href: adresPlikow(p.serwer, katalogCelu), onclick: zamknijPrzywracanie }, "Pokaż w katalogu"),
    w.zastapiono ? h("a", { klasa: "przycisk okno-przycisk przycisk-obrys", href: adresObszaru(p.serwer, "kosz"), onclick: zamknijPrzywracanie }, "Otwórz kosz") : null,
    przyciskUpr("Zamknij", zamknijPrzywracanie))];
}

function widokPorownania() {
  const p = prz;
  const por = p.porownanie;
  const wroc = p.plan ? przyciskUpr("Wróć do przywracania", () => { p.krok = "plan"; rysujPrzywracanie(); }, { obrys: true }) : null;
  if (por.laduje) return [h("div", { klasa: "okno-tresc" }, h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Porównuję wersje…")), stopkaUpr(przyciskUpr("Zamknij", zamknijPrzywracanie))];
  if (por.blad) return [h("div", { klasa: "okno-tresc" }, komunikat("krytyczne", por.blad)), stopkaUpr(wroc, przyciskUpr("Zamknij", zamknijPrzywracanie, { obrys: true }))];
  const d = por.dane;
  let tresc;
  if (!d.cel_istnieje) tresc = komunikat("info", "Obecnie nie ma pliku " + d.cel + ". Przywrócenie utworzy go z wersji z kopii.");
  else if (!d.rozni_sie) tresc = komunikat("info", "Obecna wersja jest taka sama jak w kopii z " + etykietaKopii(p.kopia) + ".");
  else tresc = [
    h("p", { klucz: "prz|roznica-opis" }, "Obecny plik różni się od wersji z kopii z " + etykietaKopii(p.kopia) + ": " + ilosc(d.usunieto, "wiersz", "wiersze", "wierszy") + " z kopii, których nie ma teraz (−), i "
      + ilosc(d.dodano, "wiersz", "wiersze", "wierszy") + " dopisanych od tamtej pory (+). Przywrócenie cofnie te zmiany."),
    h("pre", { klasa: "przywracanie-kopii-roznica", klucz: "prz|roznica", tabindex: "0", "aria-label": "Różnica między wersją z kopii a obecną" }, wierszeRoznicy(d.roznica)),
    d.obcieto ? h("p", { klasa: "przyciszone" }, "Pokazano początek różnicy; reszta została pominięta.") : null,
  ];
  return [h("div", { klasa: "okno-tresc" }, tresc), stopkaUpr(wroc, przyciskUpr("Zamknij", zamknijPrzywracanie, { obrys: true }))];
}

function rysujPrzywracanie() {
  if (!prz) { oknoPrzywracania.replaceChildren(); return; }
  const przewiniecie = oknoPrzywracania.querySelector(".okno-tresc");
  const przesuniecie = przewiniecie ? przewiniecie.scrollTop : 0;
  const aktywny = oknoPrzywracania.querySelector(":focus");
  const klucz = aktywny ? aktywny.getAttribute("data-klucz") : null;
  oknoPrzywracania.setAttribute("aria-busy", prz.praca || prz.laduje ? "true" : "false");
  const tytuly = { plan: prz.nazwa, wynik: "Przywrócono: " + prz.nazwa, porownanie: prz.nazwa };
  const zawartosc = prz.krok === "wynik" ? widokWynikuPrzywracania() : (prz.krok === "porownanie" ? widokPorownania() : widokPlanuPrzywracania());
  oknoPrzywracania.replaceChildren(h("div", { klasa: "okno-wnetrze" }, naglowekPrzywracania(tytuly[prz.krok]), zawartosc));
  const nowa = oknoPrzywracania.querySelector(".okno-tresc");
  if (nowa) nowa.scrollTop = przesuniecie;
  if (klucz) {
    const el = Array.from(oknoPrzywracania.querySelectorAll("[data-klucz]")).find((x) => x.getAttribute("data-klucz") === klucz);
    if (el) el.focus();
  }
}
