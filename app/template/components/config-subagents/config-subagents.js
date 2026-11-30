// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { dataTable } from "../data-table/data-table.js";
import { stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu } from "../config-resource-preview/config-resource-preview.js";
import { komunikat } from "../message/message.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";

/* ---------- Okno „Podagenci w tle”: modele i limity podagentów (agenci.json), które serwer MCP danaco-agents czyta przy każdym uruchomieniu podagenta ---------- */
const SCIEZKA = "/api/danaco-config/podagenci";
const stanPodagentow = { baza: null, numer: 0, poczatek: null, biezace: null, autor: "danaco_official", podglad: null, trwa: false, blad: null, wygasaO: 0 };

function kopiaPodagentow(x) {
  return JSON.parse(JSON.stringify(x));
}

function przygotuj(dane) {
  if (stanPodagentow.baza === dane.baza && stanPodagentow.poczatek) return;
  const poczatek = { model_domyslny: dane.model_domyslny, model_wymuszony: dane.model_wymuszony, ...dane.liczby };
  Object.assign(stanPodagentow, { baza: dane.baza, numer: stanPodagentow.numer + 1, poczatek, biezace: kopiaPodagentow(poczatek), podglad: null, trwa: false, blad: null });
}

function zmianaPodagentow() {
  Object.assign(stanPodagentow, { podglad: null, blad: null });
  odswiezWidok();
}

function zmienione() {
  const wynik = {};
  for (const pole of Object.keys(stanPodagentow.poczatek)) {
    if (JSON.stringify(stanPodagentow.biezace[pole]) !== JSON.stringify(stanPodagentow.poczatek[pole])) wynik[pole] = stanPodagentow.biezace[pole];
  }
  return wynik;
}

async function podgladPodagentow(dane) {
  Object.assign(stanPodagentow, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "podagenci", baza: dane.baza, autor: stanPodagentow.autor, ...zmienione() });
  stanPodagentow.trwa = false;
  if (odp.ok) {
    stanPodagentow.podglad = odp.dane;
    stanPodagentow.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanPodagentow.blad = odp;
  }
  odswiezWidok();
}

function wyborModelu(id, etykieta, wartosc, modele, pusty, przyZmianie) {
  return h("select", { id, "aria-label": etykieta, klucz: "podagenci|" + id + "|" + stanPodagentow.numer, onchange: (e) => przyZmianie(e.target.value) },
    pusty ? h("option", { value: "", selected: wartosc ? null : true }, pusty) : null,
    modele.map((m) => h("option", { value: m, selected: m === wartosc ? true : null, klucz: "podagenci|opcja|" + id + "|" + m }, m)));
}

function blokModeli(dane) {
  const b = stanPodagentow.biezace;
  const modele = tablica(dane.modele);
  return blok({ klucz: "config-podagenci-modele", tytul: "Modele według typu podagenta", klasaTytulu: "k-tytul-karty", podtytul: dane.opisy.model_domyslny + " " + dane.opisy.model_wymuszony },
    dataTable({
      key: "podagenci-modele-" + stanPodagentow.numer, label: "Modele według typu podagenta", rowLabel: (typ) => "Typ " + typ.id, rows: tablica(dane.typy).map((typ) => ({ id: typ })),
      columns: [
        { id: "typ", label: "Typ", priority: 1, main: true, render: (typ) => typ.id },
        { id: "domyslny", label: "Model domyślny", priority: 1, render: (typ) => wyborModelu("podagenci-domyslny-" + typ.id, "Model domyślny typu " + typ.id, b.model_domyslny[typ.id], modele, null, (w) => { b.model_domyslny[typ.id] = w; zmianaPodagentow(); }) },
        { id: "wymuszony", label: "Model wymuszony", priority: 1, render: (typ) => wyborModelu("podagenci-wymuszony-" + typ.id, "Model wymuszony typu " + typ.id, b.model_wymuszony[typ.id] || "", modele, "(bez wymuszenia)", (w) => {
          if (w) b.model_wymuszony[typ.id] = w; else delete b.model_wymuszony[typ.id];
          zmianaPodagentow();
        }) },
      ],
    }));
}

function blokLiczb(dane) {
  const b = stanPodagentow.biezace;
  return blok({ klucz: "config-podagenci-limity", tytul: "Limity i czasy", klasaTytulu: "k-tytul-karty", podtytul: "Wartości spoza podanych granic usługa odrzuci przy podglądzie." },
    rozwijanyBlok("config-podagenci-limity-pola", "Pokaż limity (" + Object.keys(dane.liczby).length + ")", h("div", { klasa: "config-subagents-liczby", klucz: "podagenci|liczby|" + stanPodagentow.numer }, Object.keys(dane.liczby).map((klucz) => {
      const [min, max] = tablica(dane.granice[klucz]);
      const id = "podagenci-" + klucz;
      return h("div", { klasa: "field", klucz: "podagenci|pole|" + klucz },
        h("label", { for: id }, dane.opisy[klucz] || klucz),
        h("input", { type: "number", id, min: String(min), max: String(max), step: "1", klucz: "podagenci|wartosc|" + klucz + "|" + stanPodagentow.numer, wartosc: String(b[klucz]),
          oninput: (e) => { const t = e.target.value.trim(); const n = Number(t); b[klucz] = t !== "" && Number.isInteger(n) ? n : t; Object.assign(stanPodagentow, { podglad: null, blad: null }); } }),
        h("span", { klasa: "przyciszone k-maly" }, klucz + ": od " + min + " do " + max));
    })), Object.keys(dane.liczby).some((klucz) => JSON.stringify(b[klucz]) !== JSON.stringify(stanPodagentow.poczatek[klucz]))));
}

function blokOdczytu(dane) {
  const t = dane.tylko_do_odczytu || {};
  return blok({ klucz: "config-podagenci-odczyt", tytul: "Konta i miejsca podagentów (tylko do odczytu)", klasaTytulu: "k-tytul-karty",
    podtytul: "Te pola wskazują konto i poświadczenia procesu podagenta, więc zmienia je administrator razem z miejscami podagentów." },
    rozwijanyBlok("config-podagenci-odczyt-szczegoly", "Pokaż konta, miejsca i plik", h("dl", { klasa: "config-subagents-odczyt", klucz: "podagenci|odczyt" },
      h("dt", null, "Konta z podagentami"), h("dd", null, tablica(t.konta).join(", ") || "brak"),
      h("dt", null, "Miejsca według typu"), h("dd", null, Object.entries(t.miejsca || {}).map(([typ, w]) => h("code", { klucz: "podagenci|miejsce|" + typ }, typ + ": " + w))),
      h("dt", null, "Dozwolone modele"), h("dd", null, tablica(t.modele).join(", ")),
      h("dt", null, "Plik"), h("dd", null, h("code", null, dane.sciezka))), false));
}

function formularz(dane, serwerZapisu) {
  przygotuj(dane);
  const liczba = Object.keys(zmienione()).length;
  return [
    komunikat("info", "Serwer MCP danaco-agents czyta te ustawienia przy każdym uruchomieniu podagenta: zapisana zmiana działa od razu na tym serwerze, a drugi serwer dostaje ją po publikacji.", null),
    blokModeli(dane), blokLiczb(dane), blokOdczytu(dane),
    blok({ klucz: "config-podagenci-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-subagents-przyciski", klucz: "podagenci|przyciski|" + stanPodagentow.numer },
        h("p", { klasa: "config-subagents-zmiany", "aria-live": "polite" }, liczba ? "Zmienione ustawienia: " + liczba + "." : "Nic nie zmieniono."),
        h("button", { type: "button", klasa: "button window-przycisk", disabled: liczba && !stanPodagentow.trwa ? null : true, opis: "Sprawdza modele i granice liczb; niczego nie zapisuje.", onclick: () => podgladPodagentow(dane) },
          stanPodagentow.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
        h("button", { type: "button", klasa: "button window-przycisk button-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { stanPodagentow.poczatek = null; zmianaPodagentow(); } }, "Odrzuć zmiany")),
      blokPodgladuZasobu(stanPodagentow, { serwerZapisu, klucz: "podagenci", tytul: "Podgląd zmiany podagentów", poSukcesie: () => { stanPodagentow.poczatek = null; } })),
  ];
}

export function trescPodagentow(raport) {
  const wpis = wpisZasobu(SCIEZKA);
  pobierzZasob(SCIEZKA, false);
  if (!wpis.dane) return [stanOdczytu(wpis, () => pobierzZasob(SCIEZKA, true), "konfigurację podagentów", "podagenci")];
  return formularz(wpis.dane, raport.serwer_zapisu);
}
