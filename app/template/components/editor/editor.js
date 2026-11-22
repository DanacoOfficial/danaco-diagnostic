// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { ukryjDymek } from "../tooltip/tooltip.js";
import { poZmianieAdresu } from "../../common/browser-history.js";
import { trescEdytora } from "../explorer/explorer.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { pakietNaZadanieGotowy, widokZPakietuNaZadanie } from "../../common/on-demand-package.js";

/* Widok edytora (karty plików, podgląd różnic, zapis z potwierdzeniem, wykrycie zmiany na dysku, formatowanie) jest w pakiecie na żądanie
   „edytor-plikow”; tu zostaje to, czego potrzebują inne części strony: szkic niezapisanych zmian, pytanie przy opuszczaniu edytora, montowanie
   edytora kodu i skrót Ctrl+S, który zleca pakietowi przygotowanie zapisu. */
const PAKIET_EDYTORA = "file-editor";

/* ---------- Szkic niezapisanych zmian (telefon wyrzuca kartę z pamięci przy przełączeniu aplikacji) ---------- */
const PREFIKS_SZKICU = "danaco-edytor-szkic|";

function kluczSzkicu(t) { return PREFIKS_SZKICU + t.serwer + "|" + t.sciezka; }

function zapiszSzkic(zKarty) {
  if (!edycjaNiezapisana()) return;
  try {
    sessionStorage.setItem(kluczSzkicu(app.trasa), JSON.stringify({ tresc: trescEdytora(), wersja: app.edycja.dane.zmieniono_ns, karta: zKarty === true }));
  } catch (_) { /* brak pamięci karty albo za duży tekst: szkic jest tylko wygodą */ }
}

function usunSzkic(t) {
  try { sessionStorage.removeItem(kluczSzkicu(t)); } catch (_) { /* jak wyżej */ }
}

export function szkicDoPrzywrocenia(t, dane) {
  let szkic = null;
  try { szkic = JSON.parse(sessionStorage.getItem(kluczSzkicu(t)) || "null"); } catch (_) { szkic = null; }
  if (!szkic || typeof szkic.tresc !== "string" || szkic.tresc === (dane.tresc || "")) {
    if (szkic) usunSzkic(t);
    return null;
  }
  return { tresc: szkic.tresc, karta: szkic.karta === true, wersja: szkic.wersja === undefined ? null : szkic.wersja, rozni: (szkic.wersja === undefined ? null : szkic.wersja) !== (dane.zmieniono_ns === undefined ? null : dane.zmieniono_ns) };
}

export function przywrocSzkic(t) {
  const ed = app.edycja;
  const szkic = ed.szkic;
  if (!szkic) return;
  // Gdy plik zmienił się po zapisaniu szkicu, szkic zachowuje starą wersję, więc zapis zgłosi konflikt zamiast po cichu nadpisać cudze zmiany.
  if (szkic.rozni) ed.dane = Object.assign({}, ed.dane, { zmieniono_ns: szkic.wersja });
  ed.szkic = null;
  usunSzkic(t);
  if (ed.instancja) ed.instancja.edytor.zastapTresc(szkic.tresc);
  else {
    ed.tresc = szkic.tresc;
    const pole = id("edytor-pliku");
    if (pole) pole.value = szkic.tresc;
    ed.zmienione = true;
  }
  odswiezWidok();
}

export function odrzucSzkic(t) {
  app.edycja.szkic = null;
  usunSzkic(t);
  odswiezWidok();
}

window.addEventListener("pagehide", () => zapiszSzkic());

document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") zapiszSzkic(); });

export function edycjaNiezapisana() {
  const ed = app.edycja;
  return !!(app.trasa && app.trasa.widok === "edycja" && ed.zmienione && ed.dane && !ed.dane.kosz && !ed.dane.kopia);
}

/* Przejście na inną kartę edytora tego samego serwera nie pyta o zmiany: szkic karty zostaje w pamięci karty przeglądarki i wraca przy powrocie do niej. */
export function kartaEdytora(nowa) {
  const t = app.trasa;
  if (!t || t.widok !== "edycja" || !nowa || nowa.widok !== "edycja" || nowa.serwer !== t.serwer) return false;
  if (nowa.sciezka !== t.sciezka) zapiszSzkic(true);
  return true;
}

/* ---------- Edytor kodu: pakiet ładowany dopiero przy otwarciu pliku ---------- */
let obietnicaPakietuEdytora = null;

export function zaladujPakietEdytora() {
  if (window.DanacoEdytor) return Promise.resolve(true);
  if (obietnicaPakietuEdytora) return obietnicaPakietuEdytora;
  // Polityka treści wpuszcza skrypt tylko ze skrótem, więc pakiet jest pobierany i wstawiany jako skrypt o dokładnie tej treści.
  obietnicaPakietuEdytora = (async () => {
    try {
      const odp = await fetch(app.adres + "/edytor.js", { credentials: "omit", referrerPolicy: "no-referrer", cache: "no-cache" });
      if (!odp.ok) return false;
      const skrypt = document.createElement("script");
      skrypt.textContent = await odp.text();
      document.head.appendChild(skrypt);
      return !!(window.DanacoEdytor && window.DanacoEdytor.utworz);
    } catch (_) {
      return false;
    }
  })().then((ok) => { if (!ok) obietnicaPakietuEdytora = null; return ok; });
  return obietnicaPakietuEdytora;
}

function zapisPrzezPakiet(opcje) {
  const api = pakietNaZadanieGotowy(PAKIET_EDYTORA);
  if (api && app.trasa && app.trasa.widok === "edycja") api.prepareFileSave(app.trasa, opcje);
}

function tylkoDoOdczytu(ed) {
  return !!(ed.dane.kosz || ed.dane.kopia || (ed.stanPliku && ed.stanPliku.zapis && ed.stanPliku.zapis.mozliwy === false));
}

export function zamontujEdytor(t) {
  const ed = app.edycja;
  const api = pakietNaZadanieGotowy(PAKIET_EDYTORA);
  if (api) api.mountFileEditor(t);
  const wEdycji = !!t && t.widok === "edycja";
  const klucz = wEdycji ? t.serwer + "|" + t.sciezka : null;
  if (ed.instancja && ed.instancja.klucz !== klucz) {
    ed.instancja.edytor.zniszcz();
    ed.instancja = null;
  }
  if (!wEdycji) {
    if (ed.klucz && !ed.trwa) Object.assign(ed, { klucz: null, dane: null, blad: null, tresc: "", zmienione: false, komunikat: null, konflikt: false, stanPliku: undefined, zewn: null, formatowanie: null });
    return;
  }
  if (!ed.dane || ed.klucz !== klucz || ed.pakiet !== "gotowy" || ed.stanPliku === undefined) return;
  const gospodarz = id("edytor-gospodarz");
  if (!gospodarz) return;
  if (ed.instancja) {
    if (!gospodarz.contains(ed.instancja.edytor.element)) gospodarz.appendChild(ed.instancja.edytor.element);
    return;
  }
  const edytor = window.DanacoEdytor.utworz({
    rodzic: gospodarz, tresc: ed.tresc, nazwa: t.sciezka, tylkoOdczyt: tylkoDoOdczytu(ed),
    przyZapisie: () => zapisPrzezPakiet(),
    przyZmianie: (zmienione) => { ed.zmienione = zmienione; odswiezWidok(); },
  });
  ed.instancja = { klucz, edytor };
  ed.zmienione = false;
  if (ed.szkic) odswiezWidok();
}

/* ---------- Niezapisane zmiany: pytanie przy opuszczaniu edytora ---------- */
const oknoEdytora = id("okno-edytora");

export function zapytajOWyjscieZEdytora(cel, przezCofniecie) {
  app.edycja.wyjscie = { cel, przezCofniecie: !!przezCofniecie };
  ukryjDymek();
  rysujOknoEdytora();
  if (!oknoEdytora.open) oknoEdytora.showModal();
  const przycisk = id("edytor-wroc");
  if (przycisk) przycisk.focus();
}

function zamknijOknoEdytora() {
  if (oknoEdytora.open) oknoEdytora.close();
}

function przejdzPoPytaniu(wyjscie) {
  if (wyjscie.przezCofniecie) {
    // Wyjście po „Wstecz”: ten wpis historii dostaje adres docelowy, żeby nie przybył nowy, a „Dalej” znów prowadziło do edytora.
    history.replaceState(history.state, "", wyjscie.cel);
    poZmianieAdresu();
  } else {
    location.hash = wyjscie.cel;
  }
}

function rozstrzygnijWyjscie(wybor) {
  const wyjscie = app.edycja.wyjscie;
  if (!wyjscie) return;
  app.edycja.wyjscie = null;
  zamknijOknoEdytora();
  if (wybor === "zapisz") {
    // Zapis jest czynnością z potwierdzeniem: przejście następuje dopiero po udanym zapisie.
    zapisPrzezPakiet({ poZapisie: () => przejdzPoPytaniu(wyjscie) });
    return;
  }
  if (wybor === "odrzuc") {
    app.edycja.zmienione = false;
    usunSzkic(app.trasa);
  } else {
    return;
  }
  przejdzPoPytaniu(wyjscie);
}

function rysujOknoEdytora() {
  const wyjscie = app.edycja.wyjscie;
  const nazwa = app.trasa && app.trasa.sciezka ? app.trasa.sciezka.split("/").pop() : "pliku";
  if (!wyjscie) { oknoEdytora.replaceChildren(); return; }
  oknoEdytora.replaceChildren(h("div", { klasa: "window-wnetrze" },
    h("div", { klasa: "window-naglowek" },
      h("div", null, h("p", { klasa: "k-kicker" }, "Edytor"), h("h2", { id: "okno-edytora-tytul" }, "Masz niezapisane zmiany")),
      h("button", { type: "button", klasa: "button-ikona", "aria-label": "Zamknij okno", onclick: () => rozstrzygnijWyjscie(null) }, ikona("zamknij"))),
    h("div", { klasa: "window-tresc" }, h("p", { klasa: "window-pytanie-w-tresci" }, "Zmiany w pliku " + nazwa + " nie zostały zapisane.")),
    h("div", { klasa: "window-stopka" },
      h("button", { type: "button", klasa: "button editor-przycisk window-przycisk button-niebezpieczny", onclick: () => rozstrzygnijWyjscie("odrzuc") }, "Odrzuć zmiany"),
      h("button", { type: "button", klasa: "button editor-przycisk window-przycisk button-obrys", onclick: () => rozstrzygnijWyjscie("zapisz") }, "Zapisz i wyjdź"),
      h("button", { type: "button", klasa: "button editor-przycisk window-przycisk", id: "edytor-wroc", onclick: () => rozstrzygnijWyjscie(null) }, "Wróć do edycji"))));
}

oknoEdytora.addEventListener("close", () => {
  // Zdarzenie zamknięcia może dotrzeć dopiero po ponownym otwarciu okna; wtedy nie wolno go wyczyścić.
  if (oknoEdytora.open) return;
  app.edycja.wyjscie = null;
  oknoEdytora.replaceChildren();
});

window.addEventListener("beforeunload", (e) => {
  if (!edycjaNiezapisana()) return;
  e.preventDefault();
  e.returnValue = "";
});

export function widokEdycji(t) {
  const katalog = t.sciezka.slice(0, t.sciezka.lastIndexOf("/")) || "/";
  const nazwa = t.sciezka.slice(katalog === "/" ? 1 : katalog.length + 1);
  return widokZPakietuNaZadanie(t, "fileEditorView", { h1: nazwa, lead: null, noConnection: "Pliki są dostępne, gdy strona ma połączenie z usługą diagnostyki." }, PAKIET_EDYTORA);
}
