import { h } from "../../common/dom-tree.js";
import { bajty, liczba, tablica } from "../../common/formatting.js";
import { adresKonfiguracji } from "../../common/routes.js";
import { KARTY_PLIKU, OPISY_KART_PLIKU, nazwaPliku, opisRyzyka } from "../../common/configuration-model.js";
import { odczytKonfiguracji, ponowOdczyt } from "../../common/configuration-data.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { widokRoznic } from "../differences/differences.js";
import { faktySzczegolow } from "../details/details.js";
import { historiaPliku } from "../configuration-history/configuration-history.js";
import { edytorPliku } from "../configuration-editing/configuration-editing.js";

const KONTEKST_ROZNIC = 3;

const ustawienia = { pelneRoznice: false };

function wpisPliku(serwer, sciezka, rewizja) {
  return odczytKonfiguracji(serwer, "plik", Object.assign({ sciezka }, rewizja ? { rewizja } : {}), { maxWiekMs: 30000 });
}

function nawigacjaKartPliku(serwer, sciezka, karta, rewizja) {
  const karty = KARTY_PLIKU.filter((k) => !(k === "edycja" && rewizja));
  return h("nav", { klasa: "configuration-file-karty", "aria-label": "Widoki pliku", klucz: "plik|karty" },
    h("ul", null, karty.map((k) => h("li", { klucz: "plik|karta|" + k },
      h("a", { klasa: "configuration-file-karta", href: adresKonfiguracji(serwer, sciezka, { karta: k, rewizja: k === "edycja" ? null : rewizja }), "aria-current": k === karta ? "page" : null, opis: OPISY_KART_PLIKU[k].opis }, OPISY_KART_PLIKU[k].tekst)))));
}

function bladPliku(w, ponow, klucz) {
  const bledy = {
    "sciezka-chroniona": "Tego pliku nie pokazuję: sekrety, katalog .git i pliki ignorowane przez git są poza zakresem tej strony.",
    "plik-binarny": "To plik binarny, więc nie ma widoku tekstowego.", "za-duzy": "Plik jest za duży, żeby pokazać go na stronie.",
    dowiazanie: "To dowiązanie symboliczne. Strona nie odczytuje ani nie zmienia dowiązań.", "nie-ma": "Takiego pliku nie ma w tej wersji repozytorium.",
  };
  if (w.kod && bledy[w.kod]) return komunikat("info", bledy[w.kod], null);
  return bladPobierania(w.blad, ponow, klucz);
}

function zawartoscTresci(serwer, sciezka, rewizja) {
  const w = wpisPliku(serwer, sciezka, rewizja);
  if (!w.dane) return w.blad ? bladPliku(w, () => ponowOdczyt(serwer, "plik", Object.assign({ sciezka }, rewizja ? { rewizja } : {})), "plik|blad") : ladowanie("Wczytuję plik…", "plik|ladowanie");
  const p = w.dane;
  const ryzyka = tablica(p.ryzyka);
  return [
    rewizja ? komunikat("info", "Widzisz plik w rewizji " + rewizja.slice(0, 7) + ", nie jego bieżący stan.", h("a", { href: adresKonfiguracji(serwer, sciezka) }, "Pokaż bieżącą wersję")) : null,
    p.niezatwierdzony ? komunikat("uwaga", "Plik ma niezatwierdzone zmiany w katalogu roboczym.", h("a", { href: adresKonfiguracji(serwer, sciezka, { karta: "roznice" }) }, "Zobacz różnice")) : null,
    faktySzczegolow([
      ["Rozmiar", bajty(p.rozmiar)], ["Wiersze", p.tresc === "" ? "0" : liczba(p.tresc.split("\n").length, 0)], ["Katalog z narzędziami", p.katalog || null], ["Kontrola składni", p.rodzaj_kontroli || null],
      ["Na serwerze", tablica(p.miejsca).length ? tablica(p.miejsca).map((m) => m.plik_na_serwerze + " (" + (m.tryb === "dowiazanie" ? "dowiązanie: zmiana działa od razu" : "kopia przy wdrożeniu") + ")").join("; ") : null, null, "mono"],
    ]),
    ryzyka.length ? h("ul", { klasa: "configuration-file-ryzyka", klucz: "plik|ryzyka" }, ryzyka.map((r, i) => h("li", { klucz: "plik|ryzyko|" + i }, plakietka(opisRyzyka(r.rodzaj).poziom, opisRyzyka(r.rodzaj).tekst, null), " ", r.opis || ""))) : null,
    p.tresc === "" ? pustyKomunikat("Plik jest pusty.", "info") : h("pre", { klasa: "configuration-file-tresc", tabindex: "0", "aria-label": "Treść pliku " + nazwaPliku(sciezka), klucz: "plik|tresc|" + (rewizja || "robocza") }, p.tresc),
  ];
}

function zawartoscRoznic(serwer, sciezka, rewizja) {
  let cialo = { sciezka, od: "HEAD", do: "robocza" };
  let opis = "Niezatwierdzone zmiany pliku względem ostatniego zatwierdzenia.";
  if (rewizja) {
    const z = odczytKonfiguracji(serwer, "zmiana", { rewizja }, { maxWiekMs: 300000 });
    if (!z.dane) return z.blad ? bladPobierania(z.blad, null, "roznice|blad-zmiany") : ladowanie("Wczytuję zatwierdzenie…", "roznice|ladowanie-zmiany");
    const rodzic = tablica(z.dane.rodzice)[0];
    if (!rodzic) return komunikat("info", "To pierwsze zatwierdzenie w repozytorium, więc nie ma poprzedniej wersji do porównania.", null);
    const wpisPliku0 = tablica(z.dane.pliki).find((x) => x.sciezka === sciezka);
    cialo = { sciezka, od: rodzic, do: rewizja };
    if (wpisPliku0 && wpisPliku0.poprzednia_sciezka) cialo.od_sciezka = wpisPliku0.poprzednia_sciezka;
    opis = "Zmiana wprowadzona zatwierdzeniem " + rewizja.slice(0, 7) + (z.dane.temat ? ": " + z.dane.temat : "") + ".";
  }
  if (!ustawienia.pelneRoznice) cialo.kontekst = KONTEKST_ROZNIC;
  const w = odczytKonfiguracji(serwer, "roznica", cialo, { maxWiekMs: 30000 });
  const przelacznik = h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "roznice|pelne", opis: "Przełącza między samymi zmianami z kontekstem a całym plikiem.", "aria-pressed": ustawienia.pelneRoznice ? "true" : "false", onclick: () => { ustawienia.pelneRoznice = !ustawienia.pelneRoznice; odswiezWidok(); } }, ustawienia.pelneRoznice ? "Pokaż tylko zmiany" : "Pokaż cały plik");
  if (!w.dane) return w.blad ? bladPliku(w, () => ponowOdczyt(serwer, "roznica", cialo), "roznice|blad") : ladowanie("Liczę różnice…", "roznice|ladowanie");
  const r = w.dane;
  if (r.rodzaj === "binarny") return komunikat("info", "To plik binarny, więc nie ma różnic tekstowych.", null);
  return [
    h("p", { klasa: "k-maly", klucz: "roznice|opis" }, opis),
    r.rodzaj === "bez-zmian" ? pustyKomunikat(rewizja ? "To zatwierdzenie nie zmieniło tego pliku." : "Plik nie ma niezatwierdzonych zmian.", "ok") : [
      przelacznik,
      r.rodzaj === "dodany" ? komunikat("info", "Plik został dodany tą zmianą.", null) : null, r.rodzaj === "usuniety" ? komunikat("uwaga", "Plik został usunięty tą zmianą.", null) : null,
      widokRoznic({ klucz: "konfiguracja-roznice-" + sciezka + "-" + (rewizja || "robocza"), etykieta: "Różnice w pliku " + nazwaPliku(sciezka), wiersze: tablica(r.wiersze) }),
    ],
  ];
}

function zawartoscEdycji(serwer, sciezka) {
  const w = wpisPliku(serwer, sciezka, null);
  if (!w.dane) return w.blad ? bladPliku(w, () => ponowOdczyt(serwer, "plik", { sciezka }), "edycja|blad") : ladowanie("Wczytuję plik do edycji…", "edycja|ladowanie");
  if (w.dane.zmieniono_ns === undefined) return komunikat("uwaga", "Usługa nie podała znacznika wersji pliku, więc edycja jest zablokowana.", null);
  return edytorPliku(serwer, sciezka, w.dane);
}

/* Edycja ścieżki, której nie ma na liście plików repozytorium, to nowy plik; edytor zaczyna od pustej treści, a zapis bez znacznika wersji go tworzy. */
function zawartoscNowegoPliku(serwer, sciezka) {
  return [komunikat("info", "Takiego pliku jeszcze nie ma. Powstanie dopiero po zapisie, razem z zatwierdzeniem w historii.", null),
    edytorPliku(serwer, sciezka, { tresc: "", zmieniono_ns: null, nowy: true, ryzyka: [], testy: [], wdrozenie: false, katalog: null, niezatwierdzony: false })];
}

export function panelPliku(t) {
  const serwer = t.serwer;
  const sciezka = t.sciezka;
  const karta = KARTY_PLIKU.includes((t.parametry || {}).karta) ? t.parametry.karta : "tresc";
  const rewizja = (t.parametry || {}).rewizja || null;
  const lista = karta === "edycja" && !rewizja ? odczytKonfiguracji(serwer, "pliki", { rewizja: "robocza" }, { maxWiekMs: 60000 }) : null;
  const nowy = !!lista && !!lista.dane && !lista.dane.obcieto && !tablica(lista.dane.pliki).includes(sciezka);
  let tresc;
  if (karta === "roznice") tresc = zawartoscRoznic(serwer, sciezka, rewizja);
  else if (karta === "historia") tresc = historiaPliku(serwer, sciezka);
  else if (karta === "edycja") tresc = rewizja ? komunikat("info", "Edytować można tylko bieżącą wersję pliku.", h("a", { href: adresKonfiguracji(serwer, sciezka, { karta: "edycja" }) }, "Przejdź do edycji")) : (nowy ? zawartoscNowegoPliku(serwer, sciezka) : zawartoscEdycji(serwer, sciezka));
  else tresc = zawartoscTresci(serwer, sciezka, rewizja);
  return blok({ klucz: "konfiguracja-plik", tytul: sciezka, klasaTytulu: "k-tytul-karty konfiguracja-plik-sciezka", kicker: nowy ? "Nowy plik repozytorium" : "Plik repozytorium" },
    nowy ? null : nawigacjaKartPliku(serwer, sciezka, karta, rewizja), h("div", { klasa: "configuration-file-tresc-karty", klucz: "plik|panel|" + karta }, tresc));
}
