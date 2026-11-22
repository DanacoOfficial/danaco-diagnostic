// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { ilosc, liczba, tablica } from "../../common/formatting.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../common/routes.js";
import { ETYKIETY_KATEGORII, etykietaElementu, etykietyPol, opisBinarki, pokazWartosc, splaszczPola } from "../../common/config-model.js";
import { katalogConfig, miejsceConfig, pobierzKatalog, pobierzMiejsce, pobierzRaport, raportConfig } from "../../common/config-data.js";
import { czasZWiekiem, plakietkaStatusu, plakietkaWyniku } from "../../common/elements-config.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { pageTabs } from "../page-tabs/page-tabs.js";
import { stanOdczytu, zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { resourceView } from "../resource-state/resource-state.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { section } from "../section/section.js";
import { listaZmian } from "../config-changes/config-changes.js";
import { sekcjaCodeCli } from "../config-code-cli/config-code-cli.js";
import { composeMenuItems, naglowekConfig } from "../config-tab/config-tab.js";

/* ---------- Strona miejsca Code CLI: konto i miejsce jako karty (`page-tabs`, `?karta=` w pasku kont), zgodność na serwerze (data-table), konfiguracja i treść (fact-list, section),
   historia (data-table z filter-list) i stany odczytów (Resource) ---------- */
function tabelaElementow(wiersz) {
  const elementy = tablica((wiersz.zgodnosc || {}).elementy).map((e) => Object.assign({ id: e.element }, e));
  if (!elementy.length) return h("p", { klasa: "przyciszone", klucz: "miejsce|bez-elementow|" + wiersz.serwer }, "Dla tego uruchomienia nie porównywano elementów profilu: grupa nie ma miejsca w rejestrze.");
  return dataTable({
    key: "config-zgodnosc-" + wiersz.serwer, label: "Elementy profilu, serwer " + wiersz.serwer, rows: elementy, rowLabel: (e) => etykietaElementu(e.element), emptyText: "Brak elementów.",
    columns: [{ id: "element", label: "Element", priority: 1, main: true, value: (e) => etykietaElementu(e.element) }, { id: "wynik", label: "Wynik", priority: 1, value: (e) => e.wynik, render: (e) => plakietkaWyniku(e.wynik) }, { id: "powod", label: "Powód", priority: 2, value: (e) => e.powod || "" }],
  });
}

function faktyUruchomienia(u) {
  const bin = opisBinarki(u.binarka);
  return factList({ key: "uruchomienie-miejsca", label: "Ostatnie ocenione uruchomienie", items: [
    { id: "start", label: "Początek", value: czasZWiekiem(u.start) }, { id: "koniec", label: "Koniec", value: u.koniec ? czasZWiekiem(u.koniec) : "trwa" }, { id: "pid", label: "Numer procesu", value: u.pid === undefined ? null : String(u.pid) },
    { id: "kategoria", label: "Kategoria", value: ETYKIETY_KATEGORII[u.kategoria] || u.kategoria }, { id: "tryb", label: "Tryb", value: u.tryb }, { id: "model", label: "Model", value: u.model }, { id: "wysilek", label: "Wysiłek", value: u.wysilek },
    { id: "binarka", label: "Binarka", value: bin ? bin.rodzaj + (bin.wersja ? " " + bin.wersja : "") : null }, { id: "katalog", label: "Katalog roboczy", value: u.katalog_roboczy, mono: true }, { id: "polecenie", label: "Polecenie", value: u.polecenie, mono: true },
  ] });
}

function sekcjaZgodnosci(wiersz) {
  const z = wiersz.zgodnosc || {};
  const b = z.binarka;
  const klucz = "config-miejsce-zgodnosc-" + wiersz.serwer;
  return section({ key: klucz, title: "Zgodność na serwerze " + wiersz.serwer, collapsible: true, collapsed: true, subtitle: tablica(z.powody).join(" · ") || null, actions: plakietkaStatusu(z.status) },
    h("p", { klasa: "przyciszone", klucz: klucz + "|podsumowanie" }, ilosc(wiersz.uruchomienia.razem, "uruchomienie", "uruchomienia", "uruchomień") + " w oknie, " + liczba(wiersz.uruchomienia.doba, 0) + " w dobie, " + liczba(wiersz.uruchomienia.trwajace, 0) + " trwa teraz"),
    b ? komunikat(b.zgodna === false ? "uwaga" : "info", ["Binarka: " + (opisBinarki(b).rodzaj || "nieznana") + (b.wersja ? " " + b.wersja : ""), b.powod, b.uwaga].filter(Boolean).join(" — ") + ".", null) : null,
    tabelaElementow(wiersz),
    z.ocenione_uruchomienie ? rozwijanyBlok(klucz + "|ostatnie", "Ostatnie ocenione uruchomienie", faktyUruchomienia(z.ocenione_uruchomienie), false) : null);
}

function sekcjaKonfiguracji(dane, katalog) {
  const etykiety = etykietyPol(katalog.dane);
  const pary = splaszczPola(dane.pola).map(([sciezka, w], i) => ({ id: "pole-" + i, label: etykiety[sciezka] || sciezka, value: pokazWartosc(w) }));
  return section({ key: "config-miejsce-pola", title: "Konfiguracja miejsca", collapsible: true, collapsed: true, subtitle: "Wartości z pliku miejsca w repozytorium. Zmienia się je przyciskiem „Zmień konfigurację”." }, factList({ key: "config-miejsce-pola", label: "Konfiguracja miejsca", items: pary }));
}

function sekcjaTresci(dane) {
  const sekcje = tablica(dane.sekcje);
  return section({ key: "config-miejsce-tresc", title: "Treść", subtitle: "Instrukcje i opisy miejsca. Treść wpisuje właściciel; agent przygotowuje tylko strukturę." },
    h("div", { klasa: "config-profile-sekcje" }, sekcje.map((s) => rozwijanyBlok("config-miejsce-sekcja|" + dane.id + "|" + s.sekcja, [s.etykieta,
      plakietka(s.wypelniona ? "ok" : "neutralna", s.wypelniona ? "Wypełniona, " + ilosc(s.znaki, "znak", "znaki", "znaków") : "Pusta", s.opis)],
    s.tresc ? h("pre", { klasa: "config-profile-tresc-sekcji", tabindex: "0", "aria-label": "Treść sekcji " + s.etykieta }, s.tresc) : h("p", { klasa: "przyciszone" }, s.opis), false))));
}

function sekcjaZlozonej(dane) {
  const z = dane.zlozone;
  return section({ key: "config-miejsce-zlozona", title: "Konfiguracja złożona", collapsible: true, collapsed: true, subtitle: "Pliki, które Code CLI faktycznie wczytuje; powstają z pliku miejsca i profilu programem danaco-code-cli." },
    dane.nieaktualne ? komunikat("uwaga", "Konfiguracja złożona jest nieaktualna: " + dane.nieaktualne, null) : null,
    z ? factList({ key: "config-miejsce-zlozona", label: "Konfiguracja złożona", items: [
      { id: "rewizja", label: "Rewizja repozytorium", value: z.rewizja }, { id: "wersja", label: "Wersja Claude", value: z.wersja_claude }, { id: "uzupelnic", label: "Do uzupełnienia", value: tablica(z.do_uzupelnienia).join(", ") || null },
      { id: "zmienione", label: "Zmienione pliki", value: tablica(z.zmienione_pliki).join(", ") || null },
    ] }) : komunikat("info", "Miejsce nie ma jeszcze konfiguracji złożonej na tym serwerze.", null));
}

/* Karty kont i miejsc konta: właściciel wybiera konto, potem jego miejsce (terminal, aplikacja…), i od razu ma konfigurację Code CLI tego miejsca. */
const KOLEJNOSC_KONT = ["danaco-official", "danaco-diagnostic"];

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
  // Karty konta i miejsca to adresy tras (`#/danaco-config/miejsce/<id>`), więc to ten sam klocek kart (`pageTabs`) co karty szkieletu.
  const wezel = (etykieta, pozycje, aktywnaId, klucz) => pageTabs({ label: etykieta, key: klucz, active: aktywnaId, items: pozycje.map((p) => ({ id: p.id, label: p.label, address: p.adres })) });
  return h("div", { klasa: "config-profile-konta", klucz: "config-miejsce|konta", "data-config": "konta" },
    wezel("Konta", lista.map((k) => ({ id: k, label: k, adres: adresMiejscaConfig(miejscaKonta(k)[0]) })), biezace, "config-miejsce|konto"),
    wezel("Miejsca konta " + biezace, miejscaKonta(biezace).map((i) => ({ id: i, label: i.split("/").pop(), adres: adresMiejscaConfig(i) })), id, "config-miejsce|miejsce"));
}

export function widokMiejscaConfig(t) {
  const baza = naglowekConfig(t.id, null);
  if (!serviceConnected()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const r = raportConfig();
  const m = miejsceConfig(t.id);
  const katalog = katalogConfig();
  if (!m.dane) return Object.assign(baza, { tresc: [stanOdczytu(m, () => pobierzMiejsce(t.id, true), "miejsce", "config-miejsce")] });
  const wiersze = r.dane ? tablica(r.dane.miejsca).filter((x) => x.id === t.id) : [];
  const nazwa = (m.dane.pola || {}).nazwa || t.id;
  baza.h1 = nazwa;
  baza.tytul = nazwa;
  const opisPol = m.dane.pola || {};
  baza.lead = "Miejsce " + t.id + ": " + (opisPol.rodzaj || opisPol.nazwa || "bez opisu") + ", serwery: " + tablica(opisPol.serwery).join(", ") + ".";
  // Akcja główna „Zmień konfigurację”, a złożenie miejsc na serwerach w menu „Więcej ▾” szkieletu strony.
  baza.actions = { main: { id: "change-config", label: "Zmień konfigurację", href: adresMiejscaConfig(t.id, true), opis: "Otwiera formularz zmiany konfiguracji tego miejsca z podglądem i zapisem po potwierdzeniu." },
    more: composeMenuItems(tablica(opisPol.serwery)) };
  const zasobKatalogu = zasobZWpisu(katalog, () => pobierzKatalog(true));
  return Object.assign(baza, {
    tresc: [
      m.blad ? komunikat("uwaga", m.blad + " Pokazuję dane sprzed chwili.", null) : null,
      r.dane ? pasekKont(r.dane, t.id, (m.dane.pola || {}).konto) : null,
      katalog.dane ? sekcjaCodeCli(m.dane, katalog.dane, r.dane && r.dane.serwer_zapisu) : null,
      r.dane ? (wiersze.length ? wiersze.map(sekcjaZgodnosci) : section({ key: "config-miejsce-bez-uruchomien", title: "Zgodność" }, komunikat("info", "Raport nie zawiera tego miejsca: nie działa na serwerach z raportu i nie było uruchamiane.", null)))
        : stanOdczytu(r, () => pobierzRaport(true), "raport zgodności miejsca", "config-miejsce-zgodnosc"),
      katalog.dane ? sekcjaKonfiguracji(m.dane, katalog) : section({ key: "config-miejsce-pola", title: "Konfiguracja miejsca" }, resourceView(zasobKatalogu, { key: "config-miejsce-katalog", what: "katalog opcji", height: 160 })),
      m.dane.uklad === "dawny" ? sekcjaTresci(m.dane) : null,
      sekcjaZlozonej(m.dane),
      section({ key: "config-miejsce-historia", title: "Ostatnie zmiany", actions: h("a", { klasa: "arrow-link", href: adresDanacoConfig("historia") }, "Cała historia") }, listaZmian(m.dane.historia, r.dane && r.dane.serwer_zapisu, "Ta konfiguracja nie ma jeszcze zapisanych zmian.", "config-miejsce-zmiany", 5)),
    ],
  });
}
