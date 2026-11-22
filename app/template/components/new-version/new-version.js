// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { id } from "../../common/dom-tree.js";
import { zapiszMiejsce } from "../../common/browser-history.js";
import { skryptPowiadomienPrzegladarki } from "../phone/phone.js";
import { edycjaNiezapisana } from "../editor/editor.js";
import { TERMINALE } from "../terminal/terminal.js";
import { zadanieJson } from "../../common/communication.js";
import { ASYST, asystWidok } from "../assistant/assistant.js";
import { PASEK_WIERZCH } from "../top-bar/top-bar.js";
import { ustawieniaAsystentaWartosc } from "../assistant-settings/assistant-settings.js";
import { LABELS } from "../../common/labels.js";
import { hasUnsavedChanges } from "../../common/leave-guard.js";
import { confirmAction } from "../confirm/confirm.js";

/* ---------- Nowa wersja programu ---------- */
const WERSJA_STRONY = "{{VERSION}}";

const KLUCZ_PRZELADOWANIA = "danaco-diagnostic-przeladowanie";

const ODSTEP_SPRAWDZEN_WERSJI_MS = 30000;

const ODSTEP_SPRAWDZEN_PO_POWROCIE_MS = 2000;

const POKOJ_PO_DZIALANIU_MS = 1000;

export const AKTUALIZACJA = { docelowa: null, trwa: false, sprawdzono: 0, powrot: 0, zegar: 0, ostatniaAkcja: 0, rejestracja: null };

function wersjaStronyZnana() {
  return WERSJA_STRONY !== "nieznana" && /^[A-Za-z0-9._-]{1,64}$/.test(WERSJA_STRONY);
}

/* Czynności, których przeładowanie by zniszczyło: niezapisany plik, otwarte okno, trwające wysyłanie, terminal i rozmowa z asystentem. */
function czynnoscBlokujacaPrzeladowanie() {
  if (edycjaNiezapisana() || hasUnsavedChanges() || document.querySelector("dialog[open]")) return true;
  if (app.pliki.wysylanie || app.pliki.zajete || app.kosz.zajete || app.edycja.zapisywanie || app.profil.zajete || app.telefon.zajete || app.serwery.zajete || app.poczta.zajete || app.logowanieTrwa) return true;
  for (const ts of TERMINALE.mapa.values()) if (!ts.zakonczony && !ts.usuniety) return true;
  if (ASYST.trwa || ASYST.glos.faza || ASYST.glos.aktywna || PASEK_WIERZCH.okno || ASYST.mowca || ASYST.dyktowanie.stan !== "bezczynne" || (ASYST.audio && !ASYST.audio.paused && !ASYST.audio.ended)) return true;
  // Załączniki żyją tylko w pamięci strony. Rozmowę zapamiętaną w usłudze (pamięć rozmów włączona, rozmowa ma identyfikator) strona odtwarza po przeładowaniu,
  // więc wstrzymuje ono tylko rozmowę niezapamiętaną; inaczej otwarty panel asystenta blokował samoczynną aktualizację na stałe.
  const zapamietana = !!(ASYST.rozmowa && ustawieniaAsystentaWartosc("pamietaj_rozmowy"));
  if (ASYST.zalaczniki.length || (ASYST.wiadomosci.length && asystWidok() !== "pasek" && !zapamietana)) return true;
  if (["asystent-pole", "asystent-pole-pasek"].some((nazwa) => { const p = document.getElementById(nazwa); return p && p.value.trim(); })) return true;
  const pole = document.activeElement;
  return !!(pole && pole.matches && pole.matches("textarea, input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit])") && pole.value);
}

function pokazNowaWersje(widoczna) {
  id("nowa-wersja").hidden = !widoczna;
}

/* Jedno samoczynne przeładowanie na wersję: jeśli po nim strona nadal ma starą wersję, dalej decyduje przycisk, a pętli nie ma. */
function zapamietajProbePrzeladowania(wersja) {
  try {
    if (sessionStorage.getItem(KLUCZ_PRZELADOWANIA) === wersja) return false;
    sessionStorage.setItem(KLUCZ_PRZELADOWANIA, wersja);
    return sessionStorage.getItem(KLUCZ_PRZELADOWANIA) === wersja;
  } catch (_) {
    // Bez pamięci karty nie da się odróżnić pierwszej próby od kolejnej, więc samoczynnego przeładowania nie ma.
    return false;
  }
}

function przeladujNaNowaWersje() {
  zapiszMiejsce();
  location.reload();
}

/* Przycisk „Odśwież teraz”: gdy nic nie trwa, przeładowuje od razu; gdy przeładowanie zniszczyłoby niezapisaną pracę (formularz, plik, terminal, rozmowa), pyta w oknie potwierdzenia
   z ryzykiem i informacją, że zmian nie da się odzyskać. */
function przeladujPrzyciskiem(wersja) {
  const przeladuj = () => { zapamietajProbePrzeladowania(wersja); przeladujNaNowaWersje(); };
  if (!czynnoscBlokujacaPrzeladowanie()) { przeladuj(); return; }
  confirmAction({
    verb: LABELS.refresh, title: "Odświeżyć stronę teraz?", target: "Nowa wersja programu", danger: true,
    risk: { level: "srednie", reason: "Strona ma niezapisaną pracę albo trwającą czynność (formularz, plik, terminal lub rozmowę z asystentem); odświeżenie ją przerwie." },
    reversible: { value: "no", note: "Niezapisanych zmian i trwającej rozmowy nie da się odzyskać." },
    preview: [{ label: "Wersja programu", before: "bieżąca", after: "nowa" }],
  }).then((ok) => { if (ok) przeladuj(); });
}

function sprobujPrzeladowac(przyciskiem) {
  const wersja = AKTUALIZACJA.docelowa;
  if (!wersja) { pokazNowaWersje(false); return; }
  if (przyciskiem) {
    przeladujPrzyciskiem(wersja);
    return;
  }
  if (czynnoscBlokujacaPrzeladowanie()) { pokazNowaWersje(true); return; }
  // Komunikat zostaje bez zmian: ukrycie go między pointerdown a click zabrałoby spod palca przycisk „Odśwież teraz”.
  if (Date.now() - AKTUALIZACJA.ostatniaAkcja < POKOJ_PO_DZIALANIU_MS) return;
  if (!zapamietajProbePrzeladowania(wersja)) { pokazNowaWersje(true); return; }
  przeladujNaNowaWersje();
}

function odswiezSkryptAplikacji() {
  if (!skryptPowiadomienPrzegladarki()) return;
  const rejestracja = AKTUALIZACJA.rejestracja ? Promise.resolve(AKTUALIZACJA.rejestracja) : navigator.serviceWorker.getRegistration("/");
  // Bez sieci sprawdzenie się nie uda; kolejne nastąpi przy następnym powrocie na pierwszy plan.
  rejestracja.then((r) => (r ? r.update() : null)).catch(() => null);
}

function ustawNowaWersje(wersja) {
  if (wersja === AKTUALIZACJA.docelowa) return;
  AKTUALIZACJA.docelowa = wersja;
  if (!wersja) {
    clearInterval(AKTUALIZACJA.zegar);
    AKTUALIZACJA.zegar = 0;
    pokazNowaWersje(false);
    return;
  }
  odswiezSkryptAplikacji();
  if (!AKTUALIZACJA.zegar) AKTUALIZACJA.zegar = setInterval(() => sprobujPrzeladowac(false), 1000);
  sprobujPrzeladowac(false);
}

/* Wersję programu porównuje z tą, którą zwraca usługa ze strony, z której pochodzi ta strona (lekka trasa /api/zdrowie). */
export async function sprawdzWersjeProgramu(poPowrocie) {
  if (AKTUALIZACJA.trwa || !wersjaStronyZnana() || !/^https?:$/.test(location.protocol)) return;
  const teraz = Date.now();
  if (teraz - AKTUALIZACJA.sprawdzono < (poPowrocie ? ODSTEP_SPRAWDZEN_PO_POWROCIE_MS : ODSTEP_SPRAWDZEN_WERSJI_MS)) return;
  AKTUALIZACJA.trwa = true;
  AKTUALIZACJA.sprawdzono = teraz;
  const r = await zadanieJson(location.origin, "/api/zdrowie", { limit: CZAS.limitZdrowie });
  AKTUALIZACJA.trwa = false;
  const wersja = r.status === 200 && r.dane && r.dane.ok === true ? r.dane.wersja_programu : null;
  if (typeof wersja !== "string" || !wersja || wersja === "nieznana") return;
  ustawNowaWersje(wersja === WERSJA_STRONY ? null : wersja);
}

function poPowrocieNaPierwszyPlan() {
  if (document.visibilityState === "hidden") return;
  const teraz = Date.now();
  if (teraz - AKTUALIZACJA.powrot < ODSTEP_SPRAWDZEN_PO_POWROCIE_MS) return;
  AKTUALIZACJA.powrot = teraz;
  odswiezSkryptAplikacji();
  sprawdzWersjeProgramu(true);
}

export function przygotujSprawdzanieWersji() {
  try {
    if (sessionStorage.getItem(KLUCZ_PRZELADOWANIA) === WERSJA_STRONY) sessionStorage.removeItem(KLUCZ_PRZELADOWANIA);
  } catch (_) {
    // Bez pamięci karty strona nie przeładowuje się sama, więc nie ma czego czyścić.
  }
  document.addEventListener("visibilitychange", poPowrocieNaPierwszyPlan);
  window.addEventListener("pageshow", (zdarzenie) => { if (zdarzenie.persisted) poPowrocieNaPierwszyPlan(); });
  window.addEventListener("focus", poPowrocieNaPierwszyPlan);
  for (const zdarzenie of ["pointerdown", "keydown", "touchstart"]) document.addEventListener(zdarzenie, () => { AKTUALIZACJA.ostatniaAkcja = Date.now(); }, { passive: true, capture: true });
  id("nowa-wersja-odswiez").addEventListener("click", () => sprobujPrzeladowac(true));
}
