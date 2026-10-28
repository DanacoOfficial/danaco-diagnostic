import { app } from "../../common/stale.js";
import { bajty, dataGodzina, ilosc, liczba, liczbaLub, pobierz, tablica, tekstLub, wiek, wiekOd } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { ukryjDymek } from "../tooltip/tooltip.js";
import { drugaLinia, linkWiersza, tabela } from "../table/table.js";
import { OPISY } from "../../common/descriptions.js";
import { adresMaszyny, sciezkaPoprawna } from "../../common/routes.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { blok } from "../block/block.js";
import { komunikat, niedostepna, pustyKomunikat } from "../message/message.js";
import { przyciskAkcji } from "../button/button.js";
import { ETYKIETY_RYZYKA, notatkaNapraw, stanSerweraPoNazwie } from "../../common/for-areas.js";
import { AKCJE_AKTUALIZACJI, aktualizacjeSerwera, liczbyAktualizacji } from "../updates/updates.js";
import { kontekstZarzadzania } from "../../common/management.js";
import { KONTEKSTY_ZARZADZANIA } from "../../common/management-registries.js";
import { faktySzczegolow } from "../details/details.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { kontekstZatrzymajMaszyne, liczbaDzialajacych, oknoAkcji, otworzOknoAkcji } from "../repair-window/repair-window.js";

/* ---------- Maszyny wirtualne ---------- */
export const STANY_MASZYN = { zatrzymana: ["neutralna", "Zatrzymana"], dziala: ["ok", "Działa"], uruchamia: ["info", "Uruchamia się"] };

export function strefy(st) {
  return tablica(pobierz(st, "maszyny", "strefy")).filter((z) => z && typeof z === "object" && typeof z.strefa === "string");
}

export function maszynyStrefy(z) {
  return tablica(z.maszyny).filter((x) => x && typeof x === "object");
}

export function ryzykoMaszyny(x) {
  if (x.podejrzenie_zawieszenia) return { poziom: "niskie", powod: "Maszyna wygląda na zawieszoną albo porzuconą, więc i tak nikt nie może na niej pracować." };
  return { poziom: "srednie", powod: "Ktoś może w tej maszynie właśnie pracować: jego praca zostanie przerwana, a zawartość maszyny zniknie." };
}

function opisZatrzymaniaMaszyny(strefa, x) {
  return "Wymusi zatrzymanie maszyny w gnieździe " + x.gniazdo + " strefy " + strefa.strefa + ". Sesja maszyny i wszystko, co w niej zostało, zniknie, bo każda następna sesja startuje od czystego stanu. Pobierz wyniki pracy przed zatrzymaniem. Zatrzymania nie da się cofnąć. Ryzyko: " + ETYKIETY_RYZYKA[ryzykoMaszyny(x).poziom] + ". Wymaga potwierdzenia.";
}

export function przyciskMaszyny(strefa, x, ctx, opcje) {
  const o = opcje || {};
  if (!tablica(x.akcje).includes("zatrzymaj-maszyne")) {
    return h("span", {
      klasa: "przyciszone", klucz: "maszyny|" + strefa.strefa + ":" + x.gniazdo + "|brak",
      opis: x.stan === "zatrzymana" ? "Maszyna jest już zatrzymana, więc nie ma czego zatrzymywać." : tekstLub(x.powod_podejrzenia, "Tej maszyny nie da się zatrzymać z tej strony: nie ma sesji, którą można zakończyć."),
    }, "Nic do zatrzymania");
  }
  const przyrostek = o.duzy ? "|duzy" : "";
  const zatrzymaj = przyciskAkcji({
    klucz: "maszyny|" + strefa.strefa + ":" + x.gniazdo + "|akcja" + przyrostek, tekst: "Zatrzymaj maszynę", maly: !o.duzy, wSiatce: !o.duzy,
    wariant: o.duzy ? "button-niebezpieczny" : "button-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Zatrzymaj maszynę " + strefa.strefa + ", gniazdo " + x.gniazdo,
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : opisZatrzymaniaMaszyny(strefa, x),
    dziala: () => zatrzymajMaszyne(strefa, x, ctx.nazwa),
  });
  if (!x.mozna_pobrac_wyniki) return zatrzymaj;
  const wyniki = przyciskAkcji({
    klucz: "maszyny|" + strefa.strefa + ":" + x.gniazdo + "|wyniki" + przyrostek, tekst: "Pobierz wyniki", maly: !o.duzy, wSiatce: !o.duzy, wariant: "button-obrys",
    dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Pobierz wyniki z maszyny " + strefa.strefa + ", gniazdo " + x.gniazdo,
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.pobierzWynikiMaszyny,
    dziala: () => otworzOknoWynikow(strefa, x, ctx.nazwa, false),
  });
  return h("span", { klasa: "button-grupa table-grupa-akcji", klucz: "maszyny|" + strefa.strefa + ":" + x.gniazdo + "|grupa" + przyrostek }, wyniki, zatrzymaj);
}

export function przyciskUruchomMaszyne(strefa, ctx) {
  if (strefa.akcje === undefined) return null;
  if (!tablica(strefa.akcje).includes("uruchom-maszyne")) {
    const powod = liczbaLub(strefa.wolne_gniazda, 0) > 0 ? "W tej strefie działa już maszyna uruchomiona z tej strony." : "Wszystkie gniazda tej strefy są zajęte.";
    return h("span", { klasa: "przyciszone", klucz: "maszyny|" + strefa.strefa + "|brak-startu", opis: powod }, "Nie można teraz uruchomić maszyny");
  }
  return przyciskAkcji({
    klucz: "maszyny|" + strefa.strefa + "|uruchom", tekst: "Uruchom maszynę", maly: false, wariant: "button-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Uruchom maszynę w strefie " + strefa.strefa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.uruchomMaszyne,
    dziala: () => otworzOknoAkcji(kontekstUruchomMaszyne(strefa, ctx.nazwa)),
  });
}

export function ocenaObszaruMaszyny(ctx) {
  const m = ctx.st.maszyny;
  if (!m || typeof m !== "object" || m.dostepne === false) return { poziom: "neutralna", fakt: "Brak danych o maszynach" };
  const z = strefy(ctx.st);
  if (!z.length) return { poziom: "neutralna", fakt: "Ten serwer nie ma maszyn" };
  const wszystkie = z.flatMap(maszynyStrefy);
  const dziala = wszystkie.filter((x) => x.stan !== "zatrzymana").length;
  const zawieszone = wszystkie.filter((x) => x.podejrzenie_zawieszenia).length;
  return {
    poziom: zawieszone ? "krytyczne" : (dziala ? "info" : "ok"),
    fakt: ilosc(dziala, "działa", "działają", "działa") + (zawieszone ? ", " + zawieszone + " nie odpowiada" : ""),
    znacznik: zawieszone ? { tekst: String(zawieszone), poziom: "krytyczne", etykieta: ilosc(zawieszone, "maszyna nie odpowiada", "maszyny nie odpowiadają", "maszyn nie odpowiada") } : null,
  };
}

export function trescMaszyny(ctx) {
  const m = ctx.st.maszyny;
  const brak = niedostepna(m);
  if (brak) return { statystyki: [], tresc: [brak] };
  const z = strefy(ctx.st);
  if (!z.length) return { statystyki: [], tresc: [pustyKomunikat("Ten serwer nie ma maszyn wirtualnych.", "info")] };
  const wszystkie = z.flatMap(maszynyStrefy);
  const bloki = z.map((strefa) => {
    const wiersze = maszynyStrefy(strefa).map((x) => {
      const ms0 = STANY_MASZYN[x.stan] || ["info", String(x.stan)];
      const dzialajaca = x.stan !== "zatrzymana";
      return {
        klucz: strefa.strefa + ":" + x.gniazdo, klasa: x.podejrzenie_zawieszenia ? "table-blad" : null,
        komorki: {
          gniazdo: { tresc: linkWiersza("Gniazdo " + x.gniazdo, adresMaszyny(ctx.nazwa, strefa.strefa, x.gniazdo)) },
          stan: { tresc: plakietka(ms0[0], ms0[1], OPISY.stany.maszyna[x.stan] || OPISY.stany.maszyna.inny) },
          zawieszenie: x.podejrzenie_zawieszenia
            ? { tresc: [plakietka("krytyczne", "Nie odpowiada"), drugaLinia(tekstLub(x.powod_podejrzenia, null))] }
            : { tresc: dzialajaca ? ["Tak", Number.isFinite(x.bezczynna_s) ? h("span", { klasa: "table-pod-wartoscia" }, "bezczynna " + wiek(x.bezczynna_s)) : null] : h("span", { klasa: "brak" }, "—") },
          wlasciciel: x.wlasciciel,
          sesja: x.sesja ? { tresc: h("span", { klasa: "mono table-mono window-mono" }, x.sesja) } : null,
          rola: x.rola,
          od: { tresc: wiekOd(x.od), opis: x.od ? "Maszyna działa od " + dataGodzina(x.od) + "." : null },
          akcja: przyciskMaszyny(strefa, x, ctx),
        },
      };
    });
    return blok({ klucz: "strefa-" + strefa.strefa, tytul: "Strefa " + strefa.strefa, klasaTytulu: "k-tytul-karty", opis: OPISY.maszynyStrefa.strefa, akcja: przyciskUruchomMaszyne(strefa, ctx),
      podtytul: ilosc(liczbaLub(strefa.gniazda, 0), "gniazdo", "gniazda", "gniazd") + " · " + (Number.isFinite(strefa.wolne_gb) ? liczba(strefa.wolne_gb, 1) + " GB wolnego miejsca" : "wolne miejsce nieznane") + " · w kolejce: " + liczbaLub(strefa.kolejka, 0) },
      sciezkaPoprawna(strefa.katalog) ? faktySzczegolow([["Katalog strefy", elementSciezki(ctx.nazwa, strefa.katalog, { etykieta: "katalog strefy " + strefa.strefa, klucz: "strefa-" + strefa.strefa }), OPISY.maszynyStrefa.katalog]]) : null,
      tabela({
        id: "tabela-maszyny-" + strefa.strefa, rejestr: "maszyny", etykieta: "Maszyny strefy " + strefa.strefa,
        kolumny: [
          { id: "gniazdo", naglowek: "Gniazdo", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "zawieszenie", naglowek: "Czy odpowiada" },
          { id: "wlasciciel", naglowek: "Uruchomił", priorytet: 2 }, { id: "od", naglowek: "Od kiedy", priorytet: 3 }, { id: "sesja", naglowek: "Sesja", priorytet: 4 },
          { id: "rola", naglowek: "Rola", priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true },
        ],
        wiersze, pusty: "Ta strefa nie ma gniazd.",
      }));
  });
  const gniazda = z.reduce((a, x) => a + liczbaLub(x.gniazda, 0), 0);
  const dziala = wszystkie.filter((x) => x.stan !== "zatrzymana").length;
  return {
    statystyki: [
      { etykieta: "Działają", wartosc: String(dziala) },
      { etykieta: "Nie odpowiadają", wartosc: String(wszystkie.filter((x) => x.podejrzenie_zawieszenia).length) },
      { etykieta: "Wolne gniazda", wartosc: String(Math.max(0, gniazda - dziala)), kontekst: "z " + gniazda, opis: OPISY.maszynyStrefa.gniazda },
      { etykieta: "W kolejce", wartosc: String(z.reduce((a, x) => a + liczbaLub(x.kolejka, 0), 0)), opis: OPISY.maszynyStrefa.kolejka },
    ],
    tresc: [notatkaNapraw(ctx), ...bloki],
  };
}

/* ---------- Maszyny wirtualne: start w strefie i pobranie wyników przed zatrzymaniem ---------- */
const MAKS_SCIEZEK_WYNIKOW = 20;

const LIMIT_POBIERANIA_WYNIKOW_MS = 3700000;

const oknoWynikowMaszyny = id("okno-wynikow-maszyny");

let wynikiMaszyny = null;

Object.assign(OPISY.zarzadzanie.przyciski, {
  uruchomMaszyne: "Uruchamia w tej strefie nową, czystą maszynę w pierwszym wolnym gnieździe. Start trwa od kilkunastu sekund do kilku minut, a stan maszyny widać na liście. Wymaga potwierdzenia.",
  pobierzWynikiMaszyny: "Zbiera wskazane pliki z maszyny do archiwum tar.gz i pobiera je w przeglądarce. Maszyny nie zatrzymuje. Możliwe tylko dla maszyn uruchomionych z tej strony.",
  pobierzWynikiOkno: "Zbiera wskazane ścieżki z maszyny do archiwum tar.gz i pobiera je w przeglądarce. Niczego w maszynie nie zmienia.",
  calyKatalogPracy: "Wpisuje kropkę, czyli cały katalog pracy maszyny.",
});

KONTEKSTY_ZARZADZANIA["uruchom-maszyne"] = {
  tytul: "Uruchomić maszynę wirtualną?", przycisk: "Uruchom maszynę", ryzyko: { poziom: "srednie", powod: "Maszyna zajmuje zasoby serwera i gniazdo, z którego mogłyby korzystać inne zadania." },
  cofniecie: "Tak: przycisk „Zatrzymaj maszynę” kończy sesję i zwalnia gniazdo. Pliki utworzone w maszynie przepadają.",
  coSieStanie: ["Maszyna ruszy z czystego wzorca strefy i zajmie jedno gniazdo.", "Start trwa od kilkunastu sekund do kilku minut. Stan zobaczysz na liście maszyn."],
};

function kontekstUruchomMaszyne(strefa, serwer) {
  return kontekstZarzadzania("uruchom-maszyne", serwer, { strefa: strefa.strefa }, "Maszyny", [
    ["Serwer", serwer], ["Strefa", strefa.strefa], ["Wolne gniazda", liczbaLub(strefa.wolne_gniazda, 0) + " z " + liczbaLub(strefa.gniazda, 0)],
  ]);
}

function zatrzymajMaszyne(strefa, x, serwer) {
  if (x.mozna_pobrac_wyniki) otworzOknoWynikow(strefa, x, serwer, true);
  else otworzOknoAkcji(kontekstZatrzymajMaszyne(strefa, x, serwer));
}

function otworzOknoWynikow(strefa, x, serwer, przedZatrzymaniem) {
  wynikiMaszyny = { serwer, strefa, x, przedZatrzymaniem, sciezki: "", praca: false, blad: null, wynik: null, wywolujacy: document.activeElement };
  ukryjDymek();
  rysujOknoWynikow();
  if (!oknoWynikowMaszyny.open) oknoWynikowMaszyny.showModal();
  const pole = id("wyniki-maszyny-sciezki");
  if (pole) pole.focus();
}

function zamknijOknoWynikow() {
  if (wynikiMaszyny && wynikiMaszyny.praca) return;
  if (oknoWynikowMaszyny.open) oknoWynikowMaszyny.close();
}

oknoWynikowMaszyny.addEventListener("cancel", (e) => {
  if (wynikiMaszyny && wynikiMaszyny.praca) e.preventDefault();
});

oknoWynikowMaszyny.addEventListener("close", () => {
  const wywolujacy = wynikiMaszyny && wynikiMaszyny.wywolujacy;
  wynikiMaszyny = null;
  oknoWynikowMaszyny.replaceChildren();
  if (wywolujacy && wywolujacy.isConnected && wywolujacy !== document.body && !oknoAkcji.open) wywolujacy.focus();
});

async function pobierzWynikiMaszyny() {
  const w = wynikiMaszyny;
  if (!w || w.praca) return;
  const sciezki = w.sciezki.split("\n").map((s) => s.trim()).filter(Boolean);
  if (!sciezki.length || sciezki.length > MAKS_SCIEZEK_WYNIKOW) {
    w.blad = sciezki.length ? "Podaj najwyżej " + MAKS_SCIEZEK_WYNIKOW + " ścieżek." : "Wpisz co najmniej jedną ścieżkę albo użyj przycisku „Cały katalog pracy”.";
    w.wynik = null;
    rysujOknoWynikow("wyniki-maszyny-sciezki");
    return;
  }
  Object.assign(w, { praca: true, blad: null, wynik: null });
  rysujOknoWynikow();
  const odp = await zapytaniePlikow("/api/maszyny/wyniki", { serwer: w.serwer, strefa: w.strefa.strefa, gniazdo: w.x.gniazdo, sciezki }, LIMIT_POBIERANIA_WYNIKOW_MS);
  if (wynikiMaszyny !== w) return;
  w.praca = false;
  if (!odp.ok) {
    w.blad = odp.blad || "Nie udało się pobrać wyników z maszyny.";
    rysujOknoWynikow("wyniki-maszyny-pobierz");
    return;
  }
  w.wynik = odp.dane;
  rysujOknoWynikow("wyniki-maszyny-pobierz");
  const a = document.createElement("a");
  a.href = app.adres + "/api/maszyny/wyniki/plik?t=" + encodeURIComponent(odp.dane.token);
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function podpowiedzSciezekWynikow(nazwaStrefy) {
  return nazwaStrefy === "android"
    ? "Ścieżki w urządzeniu, po jednej w wierszu, np. /sdcard/Download/raport.txt albo /data/local/tmp/wyniki."
    : "Ścieżki względem katalogu pracy maszyny, po jednej w wierszu: nazwa pliku albo katalogu, np. wyniki albo raport.txt.";
}

function rysujOknoWynikow(fokus) {
  const w = wynikiMaszyny;
  if (!w) { oknoWynikowMaszyny.replaceChildren(); return; }
  const nazwaStrefy = w.strefa.strefa;
  const android = nazwaStrefy === "android";
  oknoWynikowMaszyny.setAttribute("aria-busy", w.praca ? "true" : "false");
  const pobrano = !!w.wynik;
  const zatrzymanie = () => {
    const { strefa, x, serwer } = w;
    zamknijOknoWynikow();
    otworzOknoAkcji(kontekstZatrzymajMaszyne(strefa, x, serwer));
  };
  let stan = null;
  if (w.praca) stan = h("p", { klasa: "loading", rola: "status", klucz: "wyniki-maszyny|praca" }, h("span", { klasa: "loading-kolko" }), "Zbieram wyniki z maszyny. Przy większych katalogach to trwa kilka minut.");
  else if (w.blad) stan = h("p", { klasa: "field-blad", rola: "alert", klucz: "wyniki-maszyny|blad" }, ikona("krytyczne"), h("span", null, w.blad));
  else if (pobrano) {
    stan = h("p", { klasa: "window-sukces", rola: "status", klucz: "wyniki-maszyny|wynik" }, ikona("ok"), h("span", null,
      "Archiwum " + w.wynik.nazwa + " (" + (bajty(w.wynik.rozmiar) || "—") + ", " + ilosc(liczbaLub(w.wynik.plikow, 0), "plik", "pliki", "plików") + ") jest pobierane w przeglądarce."));
  }
  const pole = h("div", { klasa: "vms-wyniki-pole", klucz: "wyniki-maszyny|pole" },
    h("label", { for: "wyniki-maszyny-sciezki" }, "Co pobrać"),
    h("textarea", {
      id: "wyniki-maszyny-sciezki", klucz: "wyniki-maszyny-sciezki", rows: "4", spellcheck: "false", autocomplete: "off", autocapitalize: "off", wartosc: w.sciezki,
      placeholder: android ? "/sdcard/Download/raport.txt" : "wyniki\nraport.txt", "aria-describedby": "wyniki-maszyny-podpowiedz", disabled: w.praca ? true : null,
      oninput: (e) => { w.sciezki = e.target.value; },
    }),
    h("p", { klasa: "vms-wyniki-podpowiedz", id: "wyniki-maszyny-podpowiedz" }, podpowiedzSciezekWynikow(nazwaStrefy)),
    android ? null : h("div", { klasa: "vms-wyniki-pole-przyciski" }, h("button", {
      type: "button", klasa: "button table-przycisk window-przycisk vms-przycisk button-obrys button-maly", klucz: "wyniki-maszyny-caly", disabled: w.praca ? true : null, opis: OPISY.zarzadzanie.przyciski.calyKatalogPracy,
      onclick: () => { w.sciezki = "."; rysujOknoWynikow("wyniki-maszyny-sciezki"); },
    }, "Cały katalog pracy")));
  oknoWynikowMaszyny.replaceChildren(h("div", { klasa: "window-wnetrze" },
    h("div", { klasa: "window-naglowek" },
      h("div", null,
        h("p", { klasa: "k-kicker" }, "Maszyna wirtualna · strefa " + nazwaStrefy + ", gniazdo " + w.x.gniazdo),
        h("h2", { id: "okno-wynikow-maszyny-tytul" }, w.przedZatrzymaniem ? "Zanim zatrzymasz maszynę" : "Pobierz wyniki z maszyny")),
      h("button", { type: "button", klasa: "button-ikona", "aria-label": "Zamknij okno", klucz: "wyniki-maszyny-zamknij", disabled: w.praca ? true : null, opis: "Zamyka okno bez pobierania.", onclick: zamknijOknoWynikow }, ikona("zamknij"))),
    h("div", { klasa: "window-tresc" },
      komunikat("uwaga", "Maszyny są jednorazowe: po zatrzymaniu, także samoczynnym po bezczynności, znika wszystko, co w nich zostało. Pobierz teraz to, co ma przetrwać."),
      pole, stan),
    h("div", { klasa: "window-stopka" },
      h("button", { type: "button", klasa: "button table-przycisk window-przycisk vms-przycisk button-obrys", klucz: "wyniki-maszyny-anuluj", disabled: w.praca ? true : null, opis: "Zamyka okno. Maszyna działa dalej.", onclick: zamknijOknoWynikow }, w.przedZatrzymaniem ? "Anuluj" : "Zamknij"),
      h("button", { type: "button", klasa: ["button table-przycisk window-przycisk vms-przycisk", w.przedZatrzymaniem && pobrano ? "button-obrys" : null], klucz: "wyniki-maszyny-pobierz", disabled: w.praca ? true : null, opis: OPISY.zarzadzanie.przyciski.pobierzWynikiOkno, onclick: pobierzWynikiMaszyny }, w.praca ? "Pobieram…" : (pobrano ? "Pobierz jeszcze raz" : "Pobierz wyniki")),
      w.przedZatrzymaniem ? h("button", { type: "button", klasa: "button table-przycisk window-przycisk vms-przycisk button-niebezpieczny", klucz: "wyniki-maszyny-zatrzymaj", disabled: w.praca ? true : null, opis: "Przechodzi do potwierdzenia zatrzymania maszyny.", onclick: zatrzymanie }, pobrano ? "Zatrzymaj maszynę" : "Zatrzymaj bez pobierania") : null)));
  if (fokus) {
    const cel = id(fokus) || Array.from(oknoWynikowMaszyny.querySelectorAll("[data-klucz]")).find((e) => e.getAttribute("data-klucz") === fokus);
    if (cel) cel.focus();
  }
}

function kontekstAkcjiAktualizacji(akcja, serwer) {
  const a = aktualizacjeSerwera(stanSerweraPoNazwie(serwer));
  const l = liczbyAktualizacji(a);
  const sprawdz = akcja === "sprawdz-aktualizacje";
  const bezpieczenstwa = akcja === "aktualizuj-bezpieczenstwa";
  return {
    serwer, akcja, cel: {},
    tytul: sprawdz ? "Sprawdzić aktualizacje?" : (bezpieczenstwa ? "Zainstalować poprawki bezpieczeństwa?" : "Zainstalować wszystkie aktualizacje?"),
    przycisk: sprawdz ? "Sprawdź teraz" : (bezpieczenstwa ? "Zainstaluj poprawki" : "Zainstaluj wszystkie"),
    fakty: [["Serwer", serwer], ["Poprawki bezpieczeństwa", String(l.bezpieczenstwa)], ["Wszystkie aktualizacje", String(l.wszystkie)]],
    coSieStanie: sprawdz
      ? ["Serwer pobierze aktualną listę pakietów. Niczego nie instaluje."]
      : ["Instalacja działa w tle i trwa zwykle kilka minut. Postęp zobaczysz w obszarze Aktualizacje."],
    ryzyko: sprawdz || bezpieczenstwa
      ? { poziom: "niskie", powod: sprawdz ? "Odświeżana jest tylko lista pakietów." : "To te same poprawki, które system instaluje co noc sam." }
      : { poziom: "srednie", powod: "Aktualizacje spoza bezpieczeństwa mogą zmienić działanie programów." },
    cofniecie: sprawdz ? "Nie ma czego cofać." : "Zainstalowanych pakietów nie da się wycofać z tej strony.",
    ostrzezenia: [],
  };
}

export function kontekstAkcjiSerwera(akcja, serwer) {
  if (AKCJE_AKTUALIZACJI.includes(akcja)) return kontekstAkcjiAktualizacji(akcja, serwer);
  const st = stanSerweraPoNazwie(serwer);
  if (akcja === "zwolnij-pamiec-podreczna") {
    return {
      serwer, akcja, cel: {}, tytul: "Zwolnić pamięć podręczną?", przycisk: "Zwolnij pamięć",
      fakty: [["Serwer", serwer], ["Pamięć dostępna teraz", bajty(pobierz(st, "pamiec", "dostepne_b"))], ["Pamięć podręczna teraz", bajty(pobierz(st, "pamiec", "podreczna_b"))]],
      coSieStanie: ["System zapisze na dysk dane czekające w pamięci, a potem opróżni pamięć podręczną plików.", "Żaden program nie zostanie przerwany i żadne dane nie zginą.", "Przez kilka minut serwer może pracować odrobinę wolniej, bo często używane pliki trzeba wczytać z dysku od nowa."],
      ryzyko: { poziom: "niskie", powod: "Skutek jest tymczasowy i nie dotyczy żadnego programu." },
      cofniecie: "Nie ma czego cofać: pamięć podręczna sama odbuduje się podczas pracy.",
      ostrzezenia: ["Pamięć podręczna i tak jest oddawana programom automatycznie, więc ta czynność zwykle nie jest potrzebna i nie przyspiesza serwera."],
    };
  }
  const dzialajace = liczbaDzialajacych(st);
  const ostrzezenia = [];
  const dodatkowe = [];
  if (dzialajace.maszyny) ostrzezenia.push(ilosc(dzialajace.maszyny, "maszyna wirtualna jest uruchomiona", "maszyny wirtualne są uruchomione", "maszyn wirtualnych jest uruchomionych") + ". Ich sesje przepadną.");
  if (dzialajace.sesje) ostrzezenia.push(ilosc(dzialajace.sesje, "sesja Claude jest otwarta", "sesje Claude są otwarte", "sesji Claude jest otwartych") + ". Zostaną przerwane.");
  if (app.serwerUslugi === serwer) dodatkowe.push("Ta strona działa na tym serwerze: zniknie na kilka minut i sama wróci, ale po starcie trzeba będzie zalogować się ponownie.");
  return {
    serwer, akcja, cel: {}, tytul: "Uruchomić serwer ponownie?", przycisk: "Uruchom serwer ponownie",
    fakty: [["Serwer", serwer], ["Działa od", st && st.rozruch ? dataGodzina(st.rozruch) + " (" + (wiekOd(st.rozruch) || "krótko") + ")" : null], ["Kontenery uruchomione", String(dzialajace.kontenery)], ["Maszyny wirtualne uruchomione", String(dzialajace.maszyny)], ["Sesje Claude", String(dzialajace.sesje)]],
    coSieStanie: ["Serwer uruchomi się ponownie 15 sekund po potwierdzeniu.", "Wszystkie usługi, kontenery, maszyny wirtualne i sesje Claude zostaną przerwane.", "Serwer będzie niedostępny przez kilka minut. Po starcie usługi uruchomią się same."],
    ryzyko: { poziom: "wysokie", powod: "Skutek obejmuje cały serwer i wszystko, co na nim działa." },
    cofniecie: "Nie. Po potwierdzeniu nie da się tego zatrzymać z tej strony.",
    ostrzezenia, dodatkowe,
  };
}
