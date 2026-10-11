import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, ilosc, tablica, wiekOd } from "../../wspolne/formatowanie.js";
import { adresKonfiguracji } from "../../wspolne/trasy.js";
import { opisRyzyka, opisZmianyHistorii } from "../../wspolne/konfiguracja-model.js";
import { odczytKonfiguracji, ponowOdczyt, zmienKonfiguracje } from "../../wspolne/konfiguracja-dane.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { wynikTestow } from "../konfiguracja-wdrozenie/konfiguracja-wdrozenie.js";

const KROK = 30;

const limity = new Map();

const cofanie = new Map();

function limitHistorii(klucz) {
  return limity.get(klucz) || KROK;
}

function stanCofania(rewizja) {
  if (!cofanie.has(rewizja)) cofanie.set(rewizja, { otwarte: false, komunikat: "", testy: false, wdroz: false, trwa: false, wynik: null, blad: null, wynikTestow: null, ryzyka: null, potwierdzam: false });
  return cofanie.get(rewizja);
}

async function cofnij(serwer, wpis, s) {
  s.trwa = true;
  s.blad = null;
  s.wynikTestow = null;
  odswiezWidok();
  const cialo = { rewizja: wpis.rewizja, testy: s.testy, wdroz: s.wdroz };
  if (s.komunikat.trim()) cialo.komunikat = s.komunikat.trim();
  if (s.ryzyka && s.potwierdzam) cialo.potwierdzam = wpis.rewizja;
  const r = await zmienKonfiguracje(serwer, "cofnij", cialo, s.testy || s.wdroz);
  s.trwa = false;
  if (!r.ok) s.blad = r.blad;
  else if (r.dane.status === "wymaga-potwierdzenia") { s.ryzyka = r.dane.ryzyka || []; s.potwierdzam = false; } else if (r.dane.status === "testy-nieudane") { s.blad = "Testy katalogu nie przeszły, więc nic nie zostało zmienione."; s.wynikTestow = r.dane.testy || null; }
  else {
    s.wynik = r.dane;
    s.ryzyka = null;
    powiadom("Cofnięto zmianę " + wpis.rewizja.slice(0, 7) + " (nowe zatwierdzenie " + String(r.dane.rewizja).slice(0, 7) + ").", "ok");
  }
  odswiezWidok();
}

function panelCofania(serwer, wpis) {
  const s = stanCofania(wpis.rewizja);
  const id = "konfiguracja-cofanie-" + wpis.rewizja.slice(0, 12);
  if (s.wynik) return h("div", { klasa: "konfiguracja-historia-cofanie", klucz: "hist|cofanie|" + wpis.rewizja }, komunikat("info", "Zmiana została cofnięta nowym zatwierdzeniem " + String(s.wynik.rewizja).slice(0, 7) + ".", null));
  return h("form", {
    klasa: "konfiguracja-historia-cofanie", klucz: "hist|cofanie|" + wpis.rewizja, novalidate: true, "aria-label": "Cofnięcie zmiany " + wpis.rewizja.slice(0, 7),
    onsubmit: (e) => { e.preventDefault(); cofnij(serwer, wpis, s); },
  },
  h("p", { klasa: "k-maly" }, "Cofnięcie jest nowym zatwierdzeniem, które odwraca skutki tej zmiany. Historia zostaje."),
  h("div", { klasa: "pole" }, h("label", { for: id + "-komunikat" }, "Opis zatwierdzenia (opcjonalny)"),
    h("input", { id: id + "-komunikat", type: "text", klucz: "hist|komunikat|" + wpis.rewizja, wartosc: s.komunikat, maxlength: "200", autocomplete: "off", oninput: (e) => { s.komunikat = e.target.value; } })),
  h("label", { klasa: "konfiguracja-historia-opcja" }, h("input", { type: "checkbox", checked: s.testy ? true : null, onchange: (e) => { s.testy = e.target.checked; odswiezWidok(); } }), h("span", null, "Uruchom testy katalogu przed zatwierdzeniem")),
  h("label", { klasa: "konfiguracja-historia-opcja" }, h("input", { type: "checkbox", checked: s.wdroz ? true : null, onchange: (e) => { s.wdroz = e.target.checked; odswiezWidok(); } }), h("span", null, "Wdróż po cofnięciu (zmienia działający system)")),
  s.ryzyka ? h("div", { klasa: "konfiguracja-historia-ryzyka", klucz: "hist|ryzyka|" + wpis.rewizja, rola: "alert" },
    h("p", null, h("strong", null, "To cofnięcie wiąże się z ryzykiem:")),
    h("ul", null, s.ryzyka.map((r, i) => h("li", { klucz: "hist|ryzyko|" + i }, plakietka(opisRyzyka(r.rodzaj).poziom, opisRyzyka(r.rodzaj).tekst, null), " ", r.opis || ""))),
    h("label", { klasa: "konfiguracja-historia-opcja" }, h("input", { type: "checkbox", checked: s.potwierdzam ? true : null, onchange: (e) => { s.potwierdzam = e.target.checked; odswiezWidok(); } }), h("span", null, "Rozumiem ryzyko i potwierdzam cofnięcie"))) : null,
  s.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "hist|blad|" + wpis.rewizja }, s.blad) : null,
  s.wynikTestow ? wynikTestow(s.wynikTestow, "hist|testy|" + wpis.rewizja) : null,
  h("div", { klasa: "konfiguracja-historia-przyciski" },
    h("button", { type: "submit", klasa: "przycisk okno-przycisk przycisk-maly", disabled: s.trwa || (s.ryzyka && !s.potwierdzam) ? true : null, opis: "Cofa wybraną zmianę nowym zatwierdzeniem w repozytorium konfiguracji." }, s.trwa ? "Cofam…" : "Cofnij zmianę"),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Zamyka formularz bez cofania.", onclick: () => { s.otwarte = false; s.ryzyka = null; odswiezWidok(); } }, "Anuluj")));
}

function pozycja(serwer, wpis, opcje) {
  const z = opisZmianyHistorii(wpis.zmiana);
  const skrot = wpis.rewizja.slice(0, 7);
  const s = stanCofania(wpis.rewizja);
  const sciezka = opcje.sciezka ? (wpis.sciezka || opcje.sciezka) : null;
  return h("li", { klasa: "konfiguracja-historia-pozycja", klucz: "hist|" + wpis.rewizja + "|" + (sciezka || "") },
    h("div", { klasa: "konfiguracja-historia-glowa" },
      h("span", { klasa: "mono konfiguracja-historia-skrot" }, skrot),
      wpis.zmiana ? plakietka(z.poziom, z.tekst, null) : null,
      wpis.przed_polaczeniem ? plakietka("neutralna", "Sprzed połączenia", "Wpis ze starszej historii katalogu, który dołączono do repozytorium scaleniem.") : null,
      h("span", { klasa: "przyciszone", opis: dataGodzina(wpis.czas) }, (wiekOd(wpis.czas) || "chwilę") + " temu · " + wpis.autor)),
    h("p", { klasa: "konfiguracja-historia-temat" }, wpis.temat),
    sciezka && wpis.poprzednia_sciezka && wpis.poprzednia_sciezka !== sciezka ? h("p", { klasa: "k-maly" }, "Wcześniej: ", h("span", { klasa: "mono" }, wpis.poprzednia_sciezka)) : null,
    h("div", { klasa: "konfiguracja-historia-akcje" },
      sciezka ? [
        h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresKonfiguracji(serwer, sciezka, { karta: "tresc", rewizja: wpis.rewizja }), klucz: "hist|tresc|" + wpis.rewizja, opis: "Pokazuje plik tak, jak wyglądał po tej zmianie." }, "Treść w tej wersji"),
        h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresKonfiguracji(serwer, sciezka, { karta: "roznice", rewizja: wpis.rewizja }), klucz: "hist|roznice|" + wpis.rewizja, opis: "Pokazuje, co ta zmiana zmieniła w pliku." }, "Różnice"),
      ] : opcje.pliki ? opcje.pliki(wpis) : null,
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", "aria-expanded": s.otwarte ? "true" : "false", klucz: "hist|cofnij|" + wpis.rewizja, opis: "Otwiera formularz cofnięcia tej zmiany nowym zatwierdzeniem.", onclick: () => { s.otwarte = !s.otwarte; odswiezWidok(); } }, "Cofnij…")),
    s.otwarte || s.wynik ? panelCofania(serwer, wpis) : null);
}

function plikiZmiany(serwer) {
  return (wpis) => {
    const w = odczytKonfiguracji(serwer, "zmiana", { rewizja: wpis.rewizja });
    const otwarte = zmianyOtwarte.has(wpis.rewizja);
    return [
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "hist|pliki|" + wpis.rewizja, "aria-expanded": otwarte ? "true" : "false", opis: "Pokazuje pliki zmienione tym zatwierdzeniem.", onclick: () => { if (otwarte) zmianyOtwarte.delete(wpis.rewizja); else zmianyOtwarte.add(wpis.rewizja); odswiezWidok(); } }, otwarte ? "Ukryj pliki" : "Pokaż pliki"),
      otwarte ? (w.dane ? h("ul", { klasa: "konfiguracja-historia-pliki", klucz: "hist|lista-plikow|" + wpis.rewizja }, tablica(w.dane.pliki).map((p) => h("li", { klucz: "hist|plik|" + wpis.rewizja + "|" + p.sciezka },
        h("a", { href: adresKonfiguracji(serwer, p.sciezka, { karta: "roznice", rewizja: wpis.rewizja }) }, p.sciezka), h("span", { klasa: "k-maly" }, " +" + (p.dodane ?? 0) + " −" + (p.usuniete ?? 0))))) : (w.blad ? bladPobierania(w.blad, null, "hist|blad-plikow|" + wpis.rewizja) : ladowanie("Wczytuję pliki…", "hist|ladowanie-plikow|" + wpis.rewizja))) : null,
    ];
  };
}

const zmianyOtwarte = new Set();

function widokListyHistorii(serwer, sciezka, klucz) {
  const limit = limitHistorii(klucz);
  const cialo = Object.assign({ limit, pomin: 0 }, sciezka ? { sciezka } : {});
  const w = odczytKonfiguracji(serwer, "historia", cialo, { maxWiekMs: 60000 });
  if (!w.dane) return w.blad ? bladPobierania(w.blad, () => ponowOdczyt(serwer, "historia", cialo), "hist|blad|" + klucz) : ladowanie("Wczytuję historię zmian…", "hist|ladowanie|" + klucz);
  const wpisy = tablica(w.dane.wpisy);
  if (!wpisy.length) return pustyKomunikat(sciezka ? "Ten plik nie ma jeszcze historii w repozytorium." : "Repozytorium nie ma jeszcze zatwierdzeń.", "info");
  const opcje = { sciezka, pliki: sciezka ? null : plikiZmiany(serwer) };
  return [
    h("ul", { klasa: "konfiguracja-historia-lista", klucz: "hist|lista|" + klucz, "aria-label": sciezka ? "Historia pliku " + sciezka : "Historia repozytorium" }, wpisy.map((x) => pozycja(serwer, x, opcje))),
    w.dane.wiecej ? h("div", { klasa: "konfiguracja-historia-wiecej", klucz: "hist|wiecej|" + klucz },
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", opis: "Wczytuje starsze zatwierdzenia.", onclick: () => { limity.set(klucz, limit + KROK); odswiezWidok(); } }, "Pokaż starsze (" + ilosc(wpisy.length, "pokazane", "pokazane", "pokazanych") + ")")) : null,
  ];
}

export function historiaPliku(serwer, sciezka) {
  return widokListyHistorii(serwer, sciezka, serwer + "|" + sciezka);
}

export function historiaRepozytorium(serwer) {
  return widokListyHistorii(serwer, null, serwer + "|repozytorium");
}
