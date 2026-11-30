// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { tekstLub } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { adresEdycji, adresPlikow, sciezkaPoprawna } from "../../common/routes.js";
import { powiadom } from "../notification/notification.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { rodzicSciezki } from "../explorer/explorer.js";
import { adresTerminala } from "../terminal/terminal.js";
import { kopiujDoSchowka } from "../properties/properties.js";

/* ---------- Element ścieżki: pełna ścieżka pliku albo katalogu z działaniami, przedrostek klas „element-sciezki-” ----------
   Jedna funkcja dla wszystkich widoków: elementSciezki(serwer, ścieżka, { rodzaj, zwarty, etykieta, klucz }). Działania prowadzą do istniejących
   widoków (eksplorator z ?plik=, podgląd i edytor, terminal z ?katalog=) albo kopiują ścieżkę; ścieżka innego serwera otwiera jego eksplorator.
   Wariant pełny (fakty w szczegółach): cała ścieżka zawija się, działania w rzędzie, a na telefonie w rozwijanym menu. Wariant zwarty (komórka
   tabeli): skrót z pełną ścieżką w podpowiedzi, a po rozwinięciu cała ścieżka i działania. */
const ELEMENT_SCIEZKI = { otwarte: new Set() };

const SUFIKS_USUNIETEGO_KATALOGU = " (deleted)";

function dzialaniaSciezki(serwer, sciezka, rodzaj, usuniety, klucz) {
  const lista = [];
  if (!usuniety && moznaZmieniacSerwery()) {
    const nazwa = sciezka.slice(sciezka.lastIndexOf("/") + 1);
    if (rodzaj === "plik") {
      lista.push({ id: "eksplorator", tekst: "Otwórz w eksploratorze", adres: adresPlikow(serwer, rodzicSciezki(sciezka), { plik: nazwa }), opis: "Otwiera katalog tego pliku w eksploratorze serwera " + serwer + " i zaznacza plik." });
      lista.push({ id: "podglad", tekst: "Podgląd", adres: adresEdycji(serwer, sciezka), opis: "Pokazuje treść pliku. Zmiany zapiszesz dopiero przyciskiem w edytorze." });
    } else {
      lista.push({ id: "eksplorator", tekst: "Otwórz w eksploratorze", adres: adresPlikow(serwer, sciezka), opis: "Otwiera ten katalog w eksploratorze serwera " + serwer + "." });
      lista.push({ id: "terminal", tekst: "Otwórz w terminalu", adres: adresTerminala(serwer, { katalog: sciezka }), opis: "Otwiera terminal serwera " + serwer + " w tym katalogu." });
    }
  }
  lista.push({ id: "kopiuj", tekst: "Kopiuj ścieżkę", dzialanie: () => kopiujSciezke(sciezka), opis: "Kopiuje pełną ścieżkę do schowka." });
  return lista.map((d) => Object.assign(d, { zamknij: () => ELEMENT_SCIEZKI.otwarte.delete(klucz) }));
}

async function kopiujSciezke(sciezka) {
  if (await kopiujDoSchowka(sciezka)) powiadom("Skopiowano ścieżkę " + sciezka + ".", "ok");
  else powiadom("Przeglądarka nie pozwoliła skopiować. Zaznacz ścieżkę i skopiuj ją skrótem Ctrl+C.", "blad");
}

function przyciskDzialaniaSciezki(d, wMenu, etykieta) {
  const atrybuty = { klasa: wMenu ? "path-element-dzialanie" : "przycisk button-obrys button-maly", klucz: (wMenu ? "menu|" : "rzad|") + d.id, opis: d.opis, "aria-label": d.tekst + ": " + etykieta, "data-dzialanie-sciezki": d.id };
  if (d.adres) return h("a", Object.assign(atrybuty, { href: d.adres, onclick: () => { d.zamknij(); } }), d.tekst);
  return h("button", Object.assign(atrybuty, { type: "button", onclick: () => { d.zamknij(); d.dzialanie(); } }), d.tekst);
}

export function elementSciezki(serwer, sciezka, opcje) {
  const o = opcje || {};
  if (!sciezkaPoprawna(sciezka)) return h("span", { klasa: "mono" }, tekstLub(sciezka, "—"));
  const rodzaj = o.rodzaj === "plik" ? "plik" : "katalog";
  const usuniety = sciezka.endsWith(SUFIKS_USUNIETEGO_KATALOGU) && sciezka.length > SUFIKS_USUNIETEGO_KATALOGU.length;
  const widoczna = usuniety ? sciezka.slice(0, -SUFIKS_USUNIETEGO_KATALOGU.length) : sciezka;
  const klucz = "sciezka|" + (o.klucz || "") + "|" + serwer + "|" + widoczna;
  const etykieta = (o.etykieta || (rodzaj === "plik" ? "plik" : "katalog")) + " " + widoczna;
  const dzialania = dzialaniaSciezki(serwer, widoczna, rodzaj, usuniety, klucz);
  const uwaga = usuniety ? h("span", { klasa: "path-element-uwaga", klucz: "uwaga" }, "Katalog został usunięty, a proces nadal w nim pracuje.") : null;
  const menu = h("details", {
    klasa: "path-element-menu", "data-sciezka": "menu", klucz: "menu", open: ELEMENT_SCIEZKI.otwarte.has(klucz) ? true : null,
    ontoggle: (e) => { if (e.currentTarget.open) ELEMENT_SCIEZKI.otwarte.add(klucz); else ELEMENT_SCIEZKI.otwarte.delete(klucz); },
    onkeydown: (e) => { if (e.key === "Escape" && e.currentTarget.open) { e.preventDefault(); e.currentTarget.open = false; e.currentTarget.querySelector("summary").focus(); } },
  },
  h("summary", { klasa: "path-element-przelacznik", "aria-label": (o.zwarty ? "Pokaż całą ścieżkę i działania: " : "Działania: ") + etykieta, title: o.zwarty ? widoczna : null },
    o.zwarty ? h("span", { klasa: "path-element-skrot mono" }, widoczna) : h("span", null, "Działania"), ikona("szewron", "element-sciezki-szewron")),
  h("div", { klasa: "path-element-lista", "data-sciezka": "list", rola: "group", "aria-label": "Działania: " + etykieta },
    o.zwarty ? h("span", { klasa: "path-element-pelna mono", "data-sciezka": "full", klucz: "pelna" }, widoczna) : null,
    dzialania.map((d) => przyciskDzialaniaSciezki(d, true, etykieta))));
  if (o.zwarty) return h("div", { klasa: "path-element path-element-zwarty", klucz, "data-element-sciezki": widoczna, "data-sciezka": "compact" }, menu, uwaga);
  return h("div", { klasa: "path-element", klucz, "data-element-sciezki": widoczna },
    h("span", { klasa: "path-element-tekst mono", "data-sciezka": "text", klucz: "tekst" }, widoczna), uwaga,
    h("span", { klasa: "path-element-dzialania", "data-sciezka": "actions", klucz: "rzad", rola: "group", "aria-label": "Działania: " + etykieta }, dzialania.map((d) => przyciskDzialaniaSciezki(d, false, etykieta))),
    menu);
}
