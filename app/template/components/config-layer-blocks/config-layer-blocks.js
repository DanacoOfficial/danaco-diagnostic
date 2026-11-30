// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu } from "../config-resource-preview/config-resource-preview.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";

/* ---------- Edytor bloków warstwy konta: treść aktywnego pliku (-0) każdego z pięciu bloków oraz wybór aktywnego wariantu (-0 ↔ -1, pole `aktywny`) ---------- */
const LAYERS_PATH = "/api/danaco-config/layers";
const BLOCKS_PATH = "/api/danaco-config/layer-blocks?id=";
const AUTHORS = [["wlasciciel", "Przygotowałem tę zmianę sam"], ["agent", "Zmianę przygotował agent, ja ją zatwierdzam"]];
const state = { place: "", editors: new Map() };

/* Miejsce wybrane w edytorze (używa go okno „Instrukcja” przy przejściu z konta tylko do odczytu). */
export function selectLayerPlace(place) {
  state.place = typeof place === "string" ? place : "";
}

/* Stan edytora jednego katalogu bloku; pola `podglad`, `trwa`, `blad` i `wygasaO` czyta wspólny blok podglądu zasobu (`blokPodgladuZasobu`). */
function editorFor(entry) {
  const key = entry.numer + "|" + (entry.serwer || "");
  if (!state.editors.has(key)) {
    const switcher = { key: key + "|wariant", selected: "", author: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0 };
    state.editors.set(key, { key, marker: null, original: "", current: "", author: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0, round: 0, switcher });
  }
  return state.editors.get(key);
}

function syncEditor(editor, placeId, entry) {
  const marker = [placeId, entry.baza, entry.aktywny_plik, tablica(entry.warianty).map((v) => v.name + v.state).join(",")].join("|");
  if (editor.marker === marker) return;
  Object.assign(editor, { marker, original: entry.tresc || "", current: entry.tresc || "", author: "wlasciciel", podglad: null, trwa: false, blad: null, round: editor.round + 1 });
  Object.assign(editor.switcher, { selected: "", author: "wlasciciel", podglad: null, trwa: false, blad: null });
}

function changed(editor, text) {
  editor.current = text;
  editor.podglad = null;
  editor.blad = null;
  odswiezWidok();
}

function requestBody(data, entry, editor) {
  return { rodzaj: "blok-warstwy", miejsce: data.id, numer: entry.numer, ...(entry.per_server ? { serwer: entry.serwer } : {}), baza: entry.baza, tresc: editor.current };
}

/* Żądanie zmiany aktywnego wariantu: nazwa pliku `-1`, który ma stać się aktywny; bez pola `tresc` (treść plików się nie zmienia). */
function switchBody(data, entry, switcher) {
  return { rodzaj: "blok-warstwy", miejsce: data.id, numer: entry.numer, ...(entry.per_server ? { serwer: entry.serwer } : {}), baza: entry.baza, aktywny: switcher.selected };
}

function switchChanged(switcher, update) {
  update();
  switcher.podglad = null;
  switcher.blad = null;
  odswiezWidok();
}

async function preview(editor, body) {
  Object.assign(editor, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const answer = await podgladZasobu({ ...body, autor: editor.author });
  editor.trwa = false;
  if (answer.ok) {
    editor.podglad = answer.dane;
    editor.wygasaO = Date.now() + (answer.dane.wygasa_s || 1800) * 1000;
  } else {
    editor.blad = answer;
  }
  odswiezWidok();
}

function loadBadge(entry) {
  const text = entry.zaladowany === true ? "Blok ładowany" : (entry.zaladowany === false ? "Blok wyłączony" : "Stan ładowania nieznany");
  const tip = entry.load_variable + " jest tylko do odczytu w tym edytorze; zmienia ją edytor „Zmienne Danaco”.";
  return plakietka(entry.zaladowany === true ? "ok" : (entry.zaladowany === false ? "neutralna" : "uwaga"), text, tip);
}

function variantList(entry) {
  const labels = { "-0": "aktywny (-0)", "-1": "pomijany (-1)" };
  return h("ul", { klasa: "config-layer-blocks-warianty", klucz: "warstwa|warianty|" + entry.numer + "|" + (entry.serwer || "") },
    tablica(entry.warianty).map((v) => h("li", { klucz: "warstwa|wariant|" + v.path, opis: v.path }, v.name, h("span", { klasa: "przyciszone" }, " — " + (labels[v.state] || "pomijany przez generator") + (v.symlink ? ", dowiązanie" : "")))));
}

function textField(entry, editor) {
  const id = "config-layer-blocks-tekst-" + editor.key.replace("|", "-");
  return h("div", { klasa: "field config-layer-blocks-szerokie", klucz: "warstwa|pole|" + editor.key + "|" + editor.round },
    h("label", { for: id }, "Treść aktywnego pliku", h("span", { klasa: "przyciszone config-layer-blocks-licznik" }, " " + editor.current.length + " znaków")),
    h("p", { klasa: "field-podpowiedz", id: id + "-opis" }, "Plik: " + entry.aktywny_plik + "."),
    h("textarea", { klasa: "config-layer-blocks-tekst", id, rows: "14", klucz: "warstwa|tekst|" + editor.key + "|" + editor.round, "aria-describedby": id + "-opis", spellcheck: "false",
      disabled: entry.editable ? null : true, wartosc: editor.current, oninput: (ev) => changed(editor, ev.target.value) }));
}

function authorChoice(owner, onChange) {
  return h("fieldset", { klasa: "config-layer-blocks-zestaw", klucz: "warstwa|autor|" + owner.key }, h("legend", null, "Kto przygotował zmianę"),
    AUTHORS.map(([value, text]) => h("label", { klasa: "config-layer-blocks-opcja", klucz: "warstwa|autor|" + owner.key + "|" + value },
      h("input", { type: "radio", name: "config-layer-blocks-autor-" + owner.key, value, checked: owner.author === value ? true : null, onchange: () => { owner.author = value; onChange(); } }), h("span", null, text))));
}

/* Warianty, między którymi można przełączać: pliki `-0` i `-1` niebędące dowiązaniami. */
function switchableVariants(entry) {
  return tablica(entry.warianty).filter((v) => (v.state === "-0" || v.state === "-1") && !v.symlink);
}

function variantChoice(entry, switcher) {
  const choices = switchableVariants(entry);
  const active = choices.find((v) => v.state === "-0");
  const chosen = switcher.selected || (active ? active.name : "");
  return h("fieldset", { klasa: "config-layer-blocks-zestaw", klucz: "warstwa|wybor-wariantu|" + switcher.key }, h("legend", null, "Aktywny wariant"),
    h("p", { klasa: "field-podpowiedz" }, "Przełączenie zmienia tylko nazwy plików (-0 ↔ -1); treść żadnego pliku się nie zmienia."),
    choices.map((v) => h("label", { klasa: "config-layer-blocks-opcja", klucz: "warstwa|wariant-opcja|" + switcher.key + "|" + v.name },
      h("input", { type: "radio", name: "config-layer-blocks-wariant-" + switcher.key, value: v.name, checked: chosen === v.name ? true : null,
        onchange: () => switchChanged(switcher, () => { switcher.selected = active && v.name === active.name ? "" : v.name; }) }),
      h("span", null, v.name + (v.state === "-0" ? " — aktywny" : " — pomijany")))));
}

function switchActions(data, entry, editor, serverWrite) {
  const switcher = editor.switcher;
  const textPending = editor.current !== editor.original;
  const ready = !!switcher.selected && !textPending && !switcher.trwa;
  return [
    variantChoice(entry, switcher),
    switcher.selected ? [authorChoice(switcher, () => switchChanged(switcher, () => {}))] : null,
    h("div", { klasa: "config-layer-blocks-przyciski", klucz: "warstwa|wariant-przyciski|" + switcher.key },
      h("p", { klasa: "config-layer-blocks-zmiany", "aria-live": "polite" }, textPending ? "Najpierw zapisz albo odrzuć zmiany treści tego bloku." : (switcher.selected ? "Wybrano wariant " + switcher.selected + "." : "Aktywny wariant bez zmian.")),
      h("button", { type: "button", klasa: "button window-przycisk", disabled: ready ? null : true, opis: "Sprawdza przełączenie i składa wszystkie miejsca tej warstwy na próbę, niczego nie zapisując.",
        onclick: () => preview(switcher, switchBody(data, entry, switcher)) }, switcher.trwa ? "Przygotowuję podgląd…" : "Podgląd przełączenia"),
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", disabled: switcher.selected ? null : true, opis: "Przywraca dotychczasowy wybór aktywnego wariantu.",
        onclick: () => switchChanged(switcher, () => { switcher.selected = ""; }) }, "Odrzuć wybór")),
    blokPodgladuZasobu(switcher, { serwerZapisu: serverWrite, klucz: "blok-warstwy-wariant-" + switcher.key, tytul: "Podgląd przełączenia wariantu bloku " + entry.numer, poSukcesie: () => { editor.marker = null; } }),
  ];
}

function actions(data, entry, editor, serverWrite) {
  const isChanged = editor.current !== editor.original;
  return [
    authorChoice(editor, () => changed(editor, editor.current)),
    h("div", { klasa: "config-layer-blocks-przyciski", klucz: "warstwa|przyciski|" + editor.key },
      h("p", { klasa: "config-layer-blocks-zmiany", "aria-live": "polite" }, isChanged ? "Treść zmieniona." : "Nic nie zmieniono."),
      h("button", { type: "button", klasa: "button window-przycisk", disabled: isChanged && !editor.trwa ? null : true, opis: "Sprawdza zmianę i składa wszystkie miejsca tej warstwy na próbę, niczego nie zapisując.",
        onclick: () => preview(editor, requestBody(data, entry, editor)) }, editor.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", disabled: isChanged ? null : true, opis: "Przywraca treść z odczytu i odrzuca wpisane zmiany.",
        onclick: () => changed(editor, editor.original) }, "Odrzuć zmiany")),
    blokPodgladuZasobu(editor, { serwerZapisu: serverWrite, klucz: "blok-warstwy-" + editor.key, tytul: "Podgląd zmiany bloku " + entry.numer, poSukcesie: () => { editor.marker = null; } }),
  ];
}

function entryCard(data, entry, serverWrite) {
  const editor = editorFor(entry);
  syncEditor(editor, data.id, entry);
  const title = "Blok " + entry.numer + ": " + entry.katalog + (entry.serwer ? " (" + entry.serwer + ")" : "");
  const body = [];
  if (entry.error) body.push(komunikat("uwaga", entry.error, null));
  else if (!entry.aktywny_plik) body.push(komunikat("info", "Katalog nie ma aktywnego pliku (-0), więc generator pomija ten blok. Ten edytor nie tworzy plików; jeśli jest wariant -1, możesz go uaktywnić poniżej.", null));
  if (entry.zaladowany === false) body.push(komunikat("info", "Blok jest wyłączony, więc jego treść nie trafia do instrukcji, dopóki nie włączysz go w edytorze „Zmienne Danaco”.", null));
  if (entry.aktywny_plik && !entry.editable) body.push(komunikat("uwaga", "Aktywny plik jest dowiązaniem albo leży poza dozwolonymi plikami bloków warstwy, więc panel go nie zmienia.", null));
  return blok({ klucz: "config-warstwa-blok|" + editor.key, tytul: title, klasaTytulu: "k-tytul-karty", podtytul: entry.path },
    h("div", { klasa: "config-layer-blocks-znaczniki", klucz: "warstwa|znaczniki|" + editor.key }, loadBadge(entry), h("span", { klasa: "przyciszone" }, entry.directory_variable + ": " + entry.directory_template)),
    body, entry.warianty.length ? variantList(entry) : null,
    !entry.error && switchableVariants(entry).some((v) => v.state === "-1") ? switchActions(data, entry, editor, serverWrite) : null,
    entry.aktywny_plik && !entry.error ?[textField(entry, editor), entry.editable ? actions(data, entry, editor, serverWrite) : null] : null);
}

function placeChoice(places) {
  return h("div", { klasa: "field", klucz: "warstwa|wybor-konta" }, h("label", { for: "config-layer-blocks-miejsce" }, "Konto z warstwą"),
    h("select", { id: "config-layer-blocks-miejsce", klucz: "warstwa|miejsce", onchange: (ev) => { state.place = ev.target.value; odswiezWidok(); } },
      h("option", { value: "", selected: !state.place ? true : null }, "(wybierz konto)"),
      places.map((p) => h("option", { value: p.id, selected: p.id === state.place ? true : null, klucz: "warstwa|m|" + p.id }, p.id + " — warstwa " + p.layer))));
}

function layerView(data, serverWrite) {
  return [
    h("p", { klasa: "przyciszone", klucz: "warstwa|opis" }, "Warstwa " + data.layer + " (katalog " + data.layer_directory + ") jest czytana przez " + ilosc(tablica(data.places).length, "miejsce", "miejsca", "miejsc") + ": " + tablica(data.places).join(", ")
      + ". Zmiana treści bloku zmienia instrukcję wszystkich tych miejsc od następnego uruchomienia sesji."),
    !data.layer_exists ? komunikat("uwaga", "Katalog warstwy " + data.layer_directory + " nie istnieje.", null) : null,
    tablica(data.blocks).map((entry) => entryCard(data, entry, serverWrite)),
  ];
}

/* Zawartość karty „Bloki warstwy konta”: wybór konta z kluczem `layer`, pięć bloków z listą plików, stanem ładowania (tylko do odczytu) i edycją treści aktywnego pliku. */
export function layerBlocksContent(report) {
  const serverWrite = report.serwer_zapisu;
  const list = wpisZasobu(LAYERS_PATH);
  pobierzZasob(LAYERS_PATH, false);
  if (!list.dane) return [stanOdczytu(list, () => pobierzZasob(LAYERS_PATH, true), "konta z warstwą", "warstwa-lista")];
  const places = tablica(list.dane.places);
  if (!places.length) return [komunikat("info", "Żadne konto nie ma instrukcji z warstwy 5-blokowej (klucz layer w system-prompt.json).", null)];
  const choice = placeChoice(places);
  if (!state.place) return [choice, komunikat("info", "Wybierz konto, którego bloki warstwy chcesz zobaczyć albo zmienić.", null)];
  const path = BLOCKS_PATH + encodeURIComponent(state.place);
  const entry = wpisZasobu(path);
  pobierzZasob(path, false);
  if (!entry.dane) return [choice, stanOdczytu(entry, () => pobierzZasob(path, true), "bloki warstwy", "warstwa-bloki")];
  return [choice, ...layerView(entry.dane, serverWrite), !serverWrite ? plakietka("uwaga", "Brak serwera zapisu: zapis wyłączony", null) : null];
}
