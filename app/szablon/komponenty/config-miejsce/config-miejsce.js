import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../wspolne/trasy.js";
import { ETYKIETY_KATEGORII, etykietaElementu, etykietyPol, opisBinarki, pokazWartosc, splaszczPola } from "../../wspolne/config-model.js";
import { katalogConfig, miejsceConfig, pobierzKatalog, pobierzMiejsce, raportConfig } from "../../wspolne/config-dane.js";
import { bladPobierania, czasZWiekiem, ladowanie, plakietkaStatusu, plakietkaWyniku } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { tabela } from "../tabela/tabela.js";
import { faktySzczegolow } from "../szczegoly/szczegoly.js";
import { listaZmian } from "../config-zmiany/config-zmiany.js";
import { sekcjaCodeCli } from "../config-code-cli/config-code-cli.js";
import { naglowekConfig, polaczonyZUsluga, przyciskiSkladania } from "../zakladka-config/zakladka-config.js";

function tabelaElementow(wiersz) {
  const elementy = tablica((wiersz.zgodnosc || {}).elementy);
  if (!elementy.length) return h("p", { klasa: "przyciszone", klucz: "miejsce|bez-elementow|" + wiersz.serwer }, "Dla tego uruchomienia nie porównywano elementów profilu: grupa nie ma miejsca w rejestrze.");
  return tabela({
    id: "tabela-config-zgodnosc-" + wiersz.serwer, rejestr: "configZgodnosc", etykieta: "Elementy profilu, serwer " + wiersz.serwer,
    kolumny: [{ id: "element", naglowek: "Element", glowna: true }, { id: "wynik", naglowek: "Wynik" }, { id: "powod", naglowek: "Powód" }],
    wiersze: elementy.map((e) => ({ klucz: e.element, komorki: { element: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, etykietaElementu(e.element)) }, wynik: { tresc: plakietkaWyniku(e.wynik) }, powod: e.powod } })),
  });
}

function faktyUruchomienia(u) {
  const bin = opisBinarki(u.binarka);
  return faktySzczegolow([
    ["Początek", czasZWiekiem(u.start)], ["Koniec", u.koniec ? czasZWiekiem(u.koniec) : "trwa"], ["Numer procesu", u.pid === undefined ? null : String(u.pid)], ["Kategoria", ETYKIETY_KATEGORII[u.kategoria] || u.kategoria],
    ["Tryb", u.tryb], ["Model", u.model], ["Wysiłek", u.wysilek], ["Program Code CLI", bin ? bin.rodzaj + (bin.wersja ? " " + bin.wersja : "") : null], ["Katalog roboczy", u.katalog_roboczy, null, "mono"], ["Polecenie", u.polecenie, null, "mono"],
  ]);
}

function blokZgodnosci(wiersz) {
  const z = wiersz.zgodnosc || {};
  const b = z.binarka;
  const klucz = "config-miejsce-zgodnosc|" + wiersz.serwer;
  return blok({ klucz, tytul: "Zgodność na serwerze " + wiersz.serwer, klasaTytulu: "k-tytul-karty", podtytul: tablica(z.powody).join(" · ") || null },
    h("div", { klasa: "config-miejsce-podsumowanie", klucz: klucz + "|podsumowanie" }, plakietkaStatusu(z.status),
      h("span", { klasa: "przyciszone" }, ilosc(wiersz.uruchomienia.razem, "uruchomienie", "uruchomienia", "uruchomień") + " w oknie, " + liczba(wiersz.uruchomienia.doba, 0) + " w dobie, " + liczba(wiersz.uruchomienia.trwajace, 0) + " trwa teraz")),
    b ? komunikat(b.zgodna === false ? "uwaga" : "info", ["Program Code CLI: " + (opisBinarki(b).rodzaj || "nieznany") + (b.wersja ? " " + b.wersja : ""), b.powod, b.uwaga].filter(Boolean).join(" — ") + ".", null) : null,
    tabelaElementow(wiersz),
    z.ocenione_uruchomienie ? rozwijanyBlok(klucz + "|ostatnie", "Ostatnie ocenione uruchomienie", faktyUruchomienia(z.ocenione_uruchomienie), false) : null);
}

function blokKonfiguracji(dane, katalog) {
  const etykiety = etykietyPol(katalog.dane);
  const pary = splaszczPola(dane.pola).map(([sciezka, w]) => [etykiety[sciezka] || sciezka, pokazWartosc(w)]);
  return blok({ klucz: "config-miejsce-pola", tytul: "Konfiguracja miejsca", klasaTytulu: "k-tytul-karty", podtytul: "Wartości z pliku miejsca w repozytorium. Zmienia się je przyciskiem „Zmień konfigurację”." }, faktySzczegolow(pary));
}

function blokKatalogOpcji(katalog) {
  return blok({ klucz: "config-miejsce-pola", tytul: "Konfiguracja miejsca", klasaTytulu: "k-tytul-karty" },
    katalog.blad ? bladPobierania(katalog.blad, () => pobierzKatalog(true), "config-miejsce|blad-katalogu") : ladowanie("Wczytuję katalog opcji…", "config-miejsce|ladowanie-katalogu"));
}

function blokTresciMiejsca(dane) {
  const sekcje = tablica(dane.sekcje);
  return blok({ klucz: "config-miejsce-tresc", tytul: "Treść", klasaTytulu: "k-tytul-karty", podtytul: "Instrukcje i opisy miejsca. Treść wpisuje właściciel; agent przygotowuje tylko strukturę." },
    h("div", { klasa: "config-miejsce-sekcje" }, sekcje.map((s) => rozwijanyBlok("config-miejsce-sekcja|" + dane.id + "|" + s.sekcja, [s.etykieta,
      plakietka(s.wypelniona ? "ok" : "neutralna", s.wypelniona ? "Wypełniona, " + ilosc(s.znaki, "znak", "znaki", "znaków") : "Pusta", s.opis)],
    s.tresc ? h("pre", { klasa: "config-miejsce-tresc-sekcji", tabindex: "0", "aria-label": "Treść sekcji " + s.etykieta }, s.tresc) : h("p", { klasa: "przyciszone" }, s.opis), false))));
}

function blokZlozonej(dane) {
  const z = dane.zlozone;
  return blok({ klucz: "config-miejsce-zlozona", tytul: "Konfiguracja złożona", klasaTytulu: "k-tytul-karty", podtytul: "Pliki, które Code CLI faktycznie wczytuje; powstają z pliku miejsca i profilu programem danaco-code-cli." },
    dane.nieaktualne ? komunikat("uwaga", "Konfiguracja złożona jest nieaktualna: " + dane.nieaktualne, null) : null,
    z ? faktySzczegolow([
      ["Zatwierdzenie repozytorium", z.rewizja], ["Wersja Claude", z.wersja_claude], ["Do uzupełnienia", tablica(z.do_uzupelnienia).join(", ") || null], ["Zmienione pliki", tablica(z.zmienione_pliki).join(", ") || null],
    ]) : komunikat("info", "Miejsce nie ma jeszcze konfiguracji złożonej na tym serwerze.", null));
}

/* Zakładki kont i miejsc konta: właściciel wybiera konto, potem jego miejsce (terminal, aplikacja…), i od razu ma konfigurację Code CLI tego miejsca. */
const KOLEJNOSC_KONT = ["danaco-official", "danaco-agent", "danaco-diagnostic-agent"];

function pasekKont(raport, id, kontoMiejsca) {
  const konta = new Map();
  for (const m of tablica(raport && raport.miejsca)) if (m && m.id && m.konto && !konta.has(m.id)) konta.set(m.id, m.konto);
  if (kontoMiejsca && !konta.has(id)) konta.set(id, kontoMiejsca);
  const biezace = konta.get(id);
  if (!biezace) return null;
  const pozycja = (k) => (KOLEJNOSC_KONT.includes(k) ? KOLEJNOSC_KONT.indexOf(k) : KOLEJNOSC_KONT.length);
  const lista = [...new Set(konta.values())].sort((a, b) => pozycja(a) - pozycja(b) || a.localeCompare(b));
  const miejscaKonta = (k) => [...konta].filter(([, kk]) => kk === k).map(([i]) => i)
    .sort((a, b) => Number(b.endsWith("-terminal")) - Number(a.endsWith("-terminal")) || a.localeCompare(b));
  const zakladka = (tekst, adres, aktywna, klucz) => h("a", { klasa: ["config-miejsce-zakladka", aktywna && "config-miejsce-zakladka-aktywna"], href: adres, "aria-current": aktywna ? "page" : null, klucz }, tekst);
  return h("div", { klasa: "config-miejsce-konta", klucz: "config-miejsce|konta" },
    h("nav", { klasa: "config-miejsce-zakladki", "aria-label": "Konta" }, lista.map((k) => zakladka(k, adresMiejscaConfig(miejscaKonta(k)[0]), k === biezace, "config-miejsce|konto|" + k))),
    h("nav", { klasa: "config-miejsce-zakladki config-miejsce-zakladki-miejsc", "aria-label": "Miejsca konta " + biezace },
      miejscaKonta(biezace).map((i) => zakladka(i.split("/").pop(), adresMiejscaConfig(i), i === id, "config-miejsce|miejsce|" + i))));
}

export function widokMiejscaConfig(t) {
  const baza = naglowekConfig(t.id, null, [{ tekst: "Raport", adres: adresDanacoConfig("raport") }, { tekst: t.id }]);
  baza.kicker = "Miejsce Code CLI";
  if (!polaczonyZUsluga()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const r = raportConfig();
  const m = miejsceConfig(t.id);
  const katalog = katalogConfig();
  if (!m.dane) {
    return Object.assign(baza, { tresc: [m.blad ? bladPobierania(m.blad, () => pobierzMiejsce(t.id, true), "config-miejsce|blad") : ladowanie("Wczytuję miejsce…", "config-miejsce|ladowanie")] });
  }
  const wiersze = r.dane ? tablica(r.dane.miejsca).filter((x) => x.id === t.id) : [];
  const nazwa = (m.dane.pola || {}).nazwa || t.id;
  baza.h1 = nazwa;
  baza.tytul = nazwa;
  const opisPol = m.dane.pola || {};
  baza.lead = "Miejsce " + t.id + ": " + (opisPol.rodzaj || opisPol.nazwa || "bez opisu") + ", serwery: " + tablica(opisPol.serwery).join(", ") + ".";
  baza.akcjePasma.unshift(h("a", { klasa: "przycisk okno-przycisk przycisk-maly", href: adresMiejscaConfig(t.id, true), klucz: "config-miejsce|zmien", opis: "Otwiera formularz zmiany konfiguracji tego miejsca z podglądem i zapisem po potwierdzeniu." }, "Zmień konfigurację"));
  baza.akcjePasma.push(...przyciskiSkladania(tablica(opisPol.serwery)));
  return Object.assign(baza, {
    tresc: [
      m.blad ? komunikat("uwaga", m.blad + " Pokazuję dane sprzed chwili.", null) : null,
      r.dane ? pasekKont(r.dane, t.id, (m.dane.pola || {}).konto) : null,
      katalog.dane ? sekcjaCodeCli(m.dane, katalog.dane, r.dane && r.dane.serwer_zapisu) : null,
      r.dane ? (wiersze.length ? wiersze.map(blokZgodnosci) : blok({ klucz: "config-miejsce-bez-uruchomien", tytul: "Zgodność", klasaTytulu: "k-tytul-karty" }, komunikat("info", "Raport nie zawiera tego miejsca: nie działa na serwerach z raportu i nie było uruchamiane.", null)))
        : ladowanie("Wczytuję zgodność miejsca…", "config-miejsce|zgodnosc"),
      katalog.dane ? blokKonfiguracji(m.dane, katalog) : blokKatalogOpcji(katalog),
      m.dane.uklad === "dawny" ? blokTresciMiejsca(m.dane) : null,
      blokZlozonej(m.dane),
      blok({ klucz: "config-miejsce-historia", tytul: "Ostatnie zmiany", klasaTytulu: "k-tytul-karty", link: { tekst: "Cała historia", adres: adresDanacoConfig("historia") } }, listaZmian(m.dane.historia, r.dane && r.dane.serwer_zapisu, "Ta konfiguracja nie ma jeszcze zapisanych zmian.")),
    ],
  });
}
