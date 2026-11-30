// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu } from "../config-resource-preview/config-resource-preview.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";

/* ---------- Okno „Nowe miejsce”: zakładanie miejsca Code CLI z szablonu (osiem plików, podstawa instrukcji, README katalogów) ---------- */
const SZCZEGOLY_POLA = "/api/danaco-config/szablony";

function pustyFormularz() {
  return { szablon: "", projekt: "", miejsce: "", nazwa: "", opis: "", serwery: ["danaco-server"], konto: "", wersja: "", zakres: "", pamiec_dni: "", wariant: "podprofil", sudo: false };
}

const stanNowegoMiejsca = { f: pustyFormularz(), autor: "danaco_official", podglad: null, trwa: false, blad: null, wygasaO: 0, numer: 0 };

function zmianaNowegoMiejsca() {
  Object.assign(stanNowegoMiejsca, { podglad: null, blad: null });
  odswiezWidok();
}

function cichaZmiana() {
  Object.assign(stanNowegoMiejsca, { podglad: null, blad: null });
}

async function przygotujPodgladNowegoMiejsca() {
  Object.assign(stanNowegoMiejsca, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const f = stanNowegoMiejsca.f;
  const odp = await podgladZasobu({ rodzaj: "nowe-miejsce", szablon: f.szablon, projekt: f.projekt.trim(), miejsce: f.miejsce.trim(), nazwa: f.nazwa, opis: f.opis, serwery: f.serwery, konto: f.konto.trim(),
    wariant: wariantDlaSzablonu(f), sudo: f.sudo === true,
    ...(f.wersja ? { wersja: f.wersja } : {}), ...(f.zakres ? { zakres: f.zakres } : {}),
    ...(String(f.pamiec_dni).trim() ? { pamiec_dni: Number(f.pamiec_dni) } : {}), autor: stanNowegoMiejsca.autor });
  stanNowegoMiejsca.trwa = false;
  if (odp.ok) {
    stanNowegoMiejsca.podglad = odp.dane;
    stanNowegoMiejsca.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanNowegoMiejsca.blad = odp;
  }
  odswiezWidok();
}

function poleTekstuNowegoMiejsca(pole, etykieta, opis, opcje) {
  const id = "config-nowe-miejsce-" + pole;
  return h("div", { klasa: "field", klucz: "nowe|pole|" + stanNowegoMiejsca.numer + "|" + pole },
    h("label", { for: id }, etykieta), opis ? h("p", { klasa: "field-podpowiedz", id: id + "-opis" }, opis) : null,
    h("input", { type: opcje && opcje.liczba ? "number" : "text", id, klucz: "nowe|" + stanNowegoMiejsca.numer + "|" + pole, "aria-describedby": opis ? id + "-opis" : null, wartosc: String(stanNowegoMiejsca.f[pole] ?? ""), autocomplete: "off", spellcheck: "false",
      list: opcje && opcje.lista ? opcje.lista : null, min: opcje && opcje.liczba ? "1" : null, max: opcje && opcje.liczba ? "365" : null, oninput: (e) => { stanNowegoMiejsca.f[pole] = e.target.value; cichaZmiana(); } }));
}

function poleWyboruNowegoMiejsca(pole, etykieta, opcje, domyslna) {
  const id = "config-nowe-miejsce-" + pole;
  return h("div", { klasa: "field", klucz: "nowe|pole|" + stanNowegoMiejsca.numer + "|" + pole }, h("label", { for: id }, etykieta),
    h("select", { id, klucz: "nowe|" + stanNowegoMiejsca.numer + "|" + pole, onchange: (e) => { stanNowegoMiejsca.f[pole] = e.target.value; zmianaNowegoMiejsca(); } },
      domyslna ? h("option", { value: "", selected: !stanNowegoMiejsca.f[pole] ? true : null }, domyslna) : null,
      opcje.map((o) => h("option", { value: o, selected: stanNowegoMiejsca.f[pole] === o ? true : null, klucz: "nowe|o|" + pole + "|" + o }, o))));
}

/* Nowe konto najwyższego poziomu powstaje tylko z szablonu w układzie kont (dane.szablony[].konta); inny szablon zawsze daje podprofil. */
let szablonyKont = {};

function wariantDlaSzablonu(f) {
  return f.wariant === "konto" && szablonyKont[f.szablon] ? "konto" : "podprofil";
}

function wyborWariantu(f) {
  const opcje = [["podprofil", "Podprofil istniejącego konta", "Katalog profilu powstaje w danaco-users-config/<konto>/<miejsce>/."],
    ["konto", "Nowe konto", "Własny account.json w danaco-users-config/<konto>/, bez rodzica; miejsce zostaje identyfikatorem profilu (projekt/miejsce)."]];
  return h("fieldset", { klasa: "config-new-profile-zestaw", klucz: "nowe|wariant|" + stanNowegoMiejsca.numer }, h("legend", null, "Rodzaj"),
    opcje.map(([wartosc, tekst, opis]) => {
      const dostepny = wartosc === "podprofil" || szablonyKont[f.szablon] === true;
      return h("label", { klasa: "config-new-profile-opcja", klucz: "nowe|wariant|" + wartosc, opis },
        h("input", { type: "radio", name: "config-nowe-miejsce-wariant", checked: wariantDlaSzablonu(f) === wartosc ? true : null, disabled: dostepny ? null : true,
          onchange: () => { f.wariant = wartosc; zmianaNowegoMiejsca(); } }), h("span", null, tekst));
    }));
}

function przelacznikSudo(f) {
  return h("label", { klasa: "config-new-profile-opcja", klucz: "nowe|sudo|" + stanNowegoMiejsca.numer, opis: "Włączone zapisuje sudo „full”, wyłączone „none”. Domyślnie wyłączone." },
    h("input", { type: "checkbox", checked: f.sudo ? true : null, onchange: (e) => { f.sudo = e.target.checked; zmianaNowegoMiejsca(); } }),
    h("span", null, "Sudo: " + (f.sudo ? "włączone (full)" : "wyłączone (none)")));
}

function wyborSzablonu(dane) {
  szablonyKont = Object.fromEntries(dane.szablony.map((s) => [s.nazwa, s.konta === true]));
  return blok({ klucz: "config-nowe-miejsce-szablon", tytul: "1. Szablon", klasaTytulu: "k-tytul-karty", podtytul: "Miejsce dostaje kopię plików szablonu i od razu jest samodzielne (nie dziedziczy z szablonu)." },
    h("div", { klasa: "config-new-profile-szablony", klucz: "nowe|szablony", rola: "radiogroup", "aria-label": "Szablon miejsca" }, dane.szablony.map((s) => h("label", { klasa: "config-new-profile-szablon", klucz: "nowe|szablon|" + s.nazwa },
      h("input", { type: "radio", name: "config-nowe-miejsce-szablon", checked: stanNowegoMiejsca.f.szablon === s.nazwa ? true : null, onchange: () => { stanNowegoMiejsca.f.szablon = s.nazwa; stanNowegoMiejsca.f.uruchomienie = ""; zmianaNowegoMiejsca(); } }),
      h("span", null, h("strong", null, s.tytul), h("span", { klasa: "przyciszone" }, " (" + s.nazwa + ")"), h("br"), s.opis || "Szablon bez opisu.",
        h("span", { klasa: "config-new-profile-znaczniki" }, s.polityka ? plakietka("info", "ma politykę miejsca", null) : null,
          s.agenci.length ? plakietka("info", "agenci: " + s.agenci.length, null) : null))))));
}

function formularzNowegoMiejsca(dane, serwerZapisu) {
  const f = stanNowegoMiejsca.f;
  const gotowy = f.szablon && f.projekt.trim() && f.miejsce.trim() && f.nazwa.trim() && f.konto.trim() && f.serwery.length;
  return [
    wyborSzablonu(dane),
    blok({ klucz: "config-nowe-miejsce-pola", tytul: "2. Dane miejsca", klasaTytulu: "k-tytul-karty", podtytul: "Nazwy mają małe litery, cyfry i myślniki. Treść instrukcji uzupełnisz po założeniu w oknie „Instrukcja”." },
      h("div", { klasa: "config-new-profile-siatka" },
        poleTekstuNowegoMiejsca("projekt", "Projekt", "Katalog projektu; istniejący projekt dostanie nowy wiersz w wykazie.", { lista: "config-nowe-miejsce-projekty" }),
        h("datalist", { id: "config-nowe-miejsce-projekty" }, tablica(dane.projekty).map((p) => h("option", { value: p, klucz: "nowe|p|" + p }))),
        poleTekstuNowegoMiejsca("miejsce", "Miejsce", "Nazwa katalogu miejsca, np. asystent.", null), poleTekstuNowegoMiejsca("nazwa", "Nazwa", "Czytelna nazwa wyświetlana w panelu.", null),
        poleTekstuNowegoMiejsca("opis", "Opis", "Do czego służy miejsce (do README).", null), poleTekstuNowegoMiejsca("konto", "Konto systemowe", wariantDlaSzablonu(f) === "konto" ? "Nazwa nowego konta (i jego katalogu w danaco-users-config); konto systemowe musi istnieć na wybranym serwerze."
          : "Konto, na którym działa sesja miejsca; musi istnieć na wybranym serwerze.", null),
        poleWyboruNowegoMiejsca("wersja", "Wersja Code CLI", dane.etapy, "(produkcja)"), poleWyboruNowegoMiejsca("zakres", "Terytorium miejsca", dane.zakresy, "(z szablonu, a bez niego: projekt)"),
        poleTekstuNowegoMiejsca("pamiec_dni", "Pamięć sesji (dni)", "Puste: wartość z szablonu, a bez niej " + dane.pamiec_dni + " dni.", { liczba: true })),
      wyborWariantu(f), przelacznikSudo(f),
      h("fieldset", { klasa: "config-new-profile-zestaw", klucz: "nowe|serwery|" + stanNowegoMiejsca.numer }, h("legend", null, "Serwery"),
        dane.serwery.map((s) => h("label", { klasa: "config-new-profile-opcja", klucz: "nowe|serwer|" + s },
          h("input", { type: "checkbox", checked: f.serwery.includes(s) ? true : null, onchange: (e) => { f.serwery = e.target.checked ? f.serwery.concat(s) : f.serwery.filter((x) => x !== s); zmianaNowegoMiejsca(); } }), h("span", null, s))))),
    blok({ klucz: "config-nowe-miejsce-dzialania", tytul: "3. Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      komunikat("info", "Założenia miejsca panel nie cofa: usuwanie plików wymaga osobnej zgody właściciela. Dlatego przed zapisem sprawdź podgląd.", null),
      h("div", { klasa: "config-new-profile-przyciski", klucz: "nowe|przyciski" },
        h("button", { type: "button", klasa: "button window-przycisk", disabled: gotowy && !stanNowegoMiejsca.trwa ? null : true, opis: "Sprawdza dane, buduje pliki miejsca i składa je na próbę, niczego nie zapisując.", onclick: przygotujPodgladNowegoMiejsca },
          stanNowegoMiejsca.trwa ? "Przygotowuję podgląd…" : "Podgląd nowego miejsca"),
        h("button", { type: "button", klasa: "button window-przycisk button-obrys", opis: "Czyści formularz.", onclick: () => { stanNowegoMiejsca.f = pustyFormularz(); stanNowegoMiejsca.numer += 1; zmianaNowegoMiejsca(); } }, "Wyczyść formularz")),
      blokPodgladuZasobu(stanNowegoMiejsca, { serwerZapisu, klucz: "nowe-miejsce", tytul: "Podgląd nowego miejsca", poSukcesie: () => { stanNowegoMiejsca.f = pustyFormularz(); stanNowegoMiejsca.numer += 1; } })),
  ];
}

export function trescNowegoMiejsca(raport) {
  const serwerZapisu = raport.serwer_zapisu;
  const wpis = wpisZasobu(SZCZEGOLY_POLA);
  pobierzZasob(SZCZEGOLY_POLA, false);
  if (!wpis.dane) return [stanOdczytu(wpis, () => pobierzZasob(SZCZEGOLY_POLA, true), "szablony miejsc", "nowe")];
  return formularzNowegoMiejsca(wpis.dane, serwerZapisu);
}
