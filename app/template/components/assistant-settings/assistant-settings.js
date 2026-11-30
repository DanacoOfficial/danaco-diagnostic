// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, ilosc, pierwszaWielka, tablica, wiek, zakres } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { uzgodnijZawartosc } from "../../common/negotiation.js";
import { adresMiejscaConfig } from "../../common/routes.js";
import { komunikat } from "../message/message.js";
import { oglos, powiadom } from "../notification/notification.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import {
  ASYST,
  ASYST_BLEDY,
  ASYST_DYKTOWANIE_MIN_B,
  ASYST_KROK_PRZESUNIECIA,
  ASYST_LIMITY,
  ASYST_SZEROKOSC,
  ASYST_ZALACZNIKI,
  asystBlad,
  asystBladMikrofonu,
  asystMikrofonMozliwy,
  asystMoznaWyslac,
  asystNowaRozmowa,
  asystOdswiezPrzyciskWyslij,
  asystPelnaSzerokosc,
  asystPlanujKontekst,
  asystPobierzStan,
  asystPolozenieBiezace,
  asystPrzelaczRozmoweGlosowa,
  asystPrzelaczSzczegolyPaska,
  asystPrzelaczZapisDuzy,
  asystPrzelaczTryb,
  asystPrzelaczWyciszenie,
  asystPrzerwijMowe,
  asystPrzesunOkno,
  asystPrzypnijWRogu,
  asystRozpoznaj,
  asystRysujRozmowe,
  asystRysujSterowanie,
  asystRysujSzczegolyPaska,
  asystRysujTranskrypcje,
  asystRysujWyborGlosu,
  asystSkroc,
  asystTypNagrania,
  asystUmiescOkno,
  asystUstawWidocznosc,
  asystWczytajGlosy,
  asystWiadomoscZHistorii,
  asystWybranyGlos,
  asystWyslij,
  asystZacznijPoGescie,
  asystZadanie,
  asystZakonczRozmoweGlosowa,
  asystZapamietajGlos,
  asystZapamietajRozmowe,
  asystZapiszUstawienia,
  asystZatrzymajOdpowiedz,
  asystZatrzymajRozmowe,
  asystZmienWidok,
  asystZwinPasek,
  zamaskujTekst,
} from "../assistant/assistant.js";
import { ASYST_GLOS } from "../../common/assistant-constants.js";
import { PASEK_WIERZCH_OPIS, pasekWierzchDostepny, pasekWierzchPrzelacz, pasekWierzchZamknij } from "../top-bar/top-bar.js";
import { LABELS } from "../../common/labels.js";
import { createResource, bindResource } from "../../common/resource-model.js";
import { dropForm, ensureForm } from "../../common/form-model.js";
import { unregisterLeaveGuard } from "../../common/leave-guard.js";
import { confirmAction } from "../confirm/confirm.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { formView } from "../form/form.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";

/* ---------- Ustawienia asystenta: okno z historią i pamięcią, głosem, mikrofonem, instrukcją systemową i podglądem modelu na wspólnych klockach widoków ----------
   Historia, głos i instrukcja leżą na serwerze i obowiązują od następnego pytania; mikrofon dotyczy urządzenia, więc zostaje w tej przeglądarce. Zakładki (`tablist`) zostają w oknie, a ich treść to:
   formularze `form` + `form-actions` (walidacja przy opuszczeniu pola, licznik zmian, „Zastosuj” z oknem potwierdzenia i podglądem „było → będzie”), sekcje `section`, fakty `fact-list`,
   rozmowy i wersje instrukcji w `data-table` (działania zbiorcze jednym oknem potwierdzenia) oraz odczyty jako zasoby `Resource` (ładowanie, błąd z „Spróbuj ponownie”).
   Klocki rysują stronę pod oknem, więc okno rysuje się też po zdarzeniach pól, kliknięciach i zamknięciu okna potwierdzenia (`ustawieniaAsystentaUruchom`). */
const SETTINGS_DEFAULTS = {
  pamietaj_rozmowy: true, retencja_dni: 30, maks_rozmow: 8, pamiec_modelu_dni: 30, glos: "", tempo: 1, czytaj_odpowiedzi: false, wypelniacz: true,
  koniec_po_ciszy_min: 0, pasek_na_wierzchu_automatycznie: true,
  glos_zdania_max: 4, glos_bez_sciezek: true, glos_bez_kodu: true, glos_bez_list: true, glos_szczegoly_na_prosbe: true,
};
const SETTINGS_NAMES = {
  pamietaj_rozmowy: "powrót do ostatniej rozmowy", retencja_dni: "czas przechowywania rozmów", maks_rozmow: "liczba zapamiętanych rozmów", pamiec_modelu_dni: "czas pamięci modelu",
  glos: "domyślny głos", tempo: "tempo mowy", czytaj_odpowiedzi: "czytanie odpowiedzi na pytania pisane", wypelniacz: "wypełniacz „Odpowiem za moment.”",
  koniec_po_ciszy_min: "koniec rozmowy głosowej", pasek_na_wierzchu_automatycznie: "samoczynny pasek na wierzchu",
  glos_zdania_max: "najdłuższa odpowiedź głosowa", glos_bez_sciezek: "bez ścieżek i poleceń", glos_bez_kodu: "bez kodu", glos_bez_list: "bez list i tabel",
  glos_szczegoly_na_prosbe: "szczegóły tylko na prośbę",
};
const SETTINGS_TABS = [["historia", "Historia i pamięć"], ["glos", "Głos"], ["mikrofon", "Mikrofon"], ["instrukcja", "Instrukcja"], ["model", "Model"], ["diagnoza", "Diagnoza"]];
const SETTINGS_EFFORT = { low: "niski", medium: "średni", high: "wysoki", xhigh: "bardzo wysoki", max: "najwyższy" };
const SETTINGS_NO_CONNECTION = "Brak połączenia z usługą diagnostyki. Sprawdź połączenie i spróbuj ponownie.";
const SETTINGS_SAMPLE = "Tak będę czytać odpowiedzi asystenta.";
const SETTINGS_MIC_KEY = "danaco-diagnostic-asystent-mikrofon";
/* Czułość 1–5 to próg poziomu mowy: 3 odpowiada dotychczasowemu progowi ASYST_GLOS.minProg; wyższa czułość słyszy cichszą mowę, ale też hałas. */
const SETTINGS_MIC_THRESHOLDS = [0.034, 0.025, ASYST_GLOS.minProg, 0.013, 0.009];
const SETTINGS_SENSITIVITY = ["bardzo niska", "niska", "średnia", "wysoka", "bardzo wysoka"];
const SETTINGS_MIC_DEFAULTS = { czulosc: 3, ciszaMs: ASYST_GLOS.koniecCiszyMs, ciszaMinMs: 600, ciszaMaksMs: 3000, urzadzenie: "" };
const SETTINGS_LABELS = {
  title: "Ustawienia asystenta", close: "Zamknij", open: "Otwórz", remove: "Usuń", restore: "Przywróć", preview: "Podgląd", retry: "Spróbuj ponownie",
  conversation: "Rozmowa", changed: "Zmieniona", messages: "Wiadomości", version: "Wersja", size: "Rozmiar", checkAgain: "Sprawdź ponownie", micTest: "Próbne nagranie", listen: "Odsłuchaj",
  refreshList: "Odśwież listę", micDefaults: "Domyślne wartości", defaultInstruction: "Przywróć domyślną", removeAll: "Usuń wszystkie", removeSelected: "Usuń zaznaczone",
};
const SETTINGS_FORMS = ["assistant-history", "assistant-voice", "assistant-mic", "assistant-instruction"];
const SETTINGS_LEVELS = { ok: ["ok", "Działa"], uwaga: ["uwaga", "Uwaga"], blad: ["krytyczne", "Nie działa"] };

const SETTINGS = {
  tab: "historia", source: null, message: null, busy: null, devices: null, mic: null, listening: null, lastSilence: 10,
  instructionErrors: [], conflict: false, preview: null, instructionForm: null, diagnosis: { browser: null, probe: null },
};

const settingsDialog = id("ustawienia-asystenta");

/* --- odczyty dla bloku asystenta --- */
export function ustawieniaAsystentaWartosc(nazwa) {
  const u = ASYST.stan && ASYST.stan.ustawienia;
  return u && Object.prototype.hasOwnProperty.call(u, nazwa) ? u[nazwa] : SETTINGS_DEFAULTS[nazwa];
}

export function ustawieniaAsystentaCzytajTekst() {
  return !!(ustawieniaAsystentaWartosc("czytaj_odpowiedzi") && ASYST.stan && ASYST.stan.mowa && ASYST.stan.mowa.synteza && !ASYST.glos.aktywna);
}

/* Ustawienia mikrofonu z tej przeglądarki; wynik jest trzymany w pamięci, bo pętla wykrywania mowy pyta o próg co 40 ms. */
export function ustawieniaAsystentaMikrofon() {
  if (!SETTINGS.mic) {
    const d = SETTINGS_MIC_DEFAULTS;
    let z = null;
    try { z = JSON.parse(window.localStorage.getItem(SETTINGS_MIC_KEY) || "null"); } catch (_) { z = null; }
    if (!z || typeof z !== "object") z = {};
    const czulosc = Number.isInteger(z.czulosc) && z.czulosc >= 1 && z.czulosc <= 5 ? z.czulosc : d.czulosc;
    const ciszaMs = Number.isFinite(z.ciszaMs) ? zakres(Math.round(z.ciszaMs / 100) * 100, d.ciszaMinMs, d.ciszaMaksMs) : d.ciszaMs;
    const urzadzenie = typeof z.urzadzenie === "string" && z.urzadzenie.length <= 200 ? z.urzadzenie : d.urzadzenie;
    SETTINGS.mic = { czulosc, ciszaMs, urzadzenie, prog: SETTINGS_MIC_THRESHOLDS[czulosc - 1] };
  }
  return SETTINGS.mic;
}

export function ustawieniaAsystentaAudio(podstawa) {
  const urzadzenie = ustawieniaAsystentaMikrofon().urzadzenie;
  return urzadzenie ? Object.assign({}, podstawa, { deviceId: { ideal: urzadzenie } }) : podstawa;
}

/* --- komunikacja z usługą (odpowiedź: { dane } albo { kod, bledy, blad }) --- */
async function settingsAnswer(odp) {
  let dane = null;
  try { dane = await odp.json(); } catch (_) { dane = null; }
  if (odp.ok && dane && dane.ok === true) return { dane };
  const kod = dane && dane.kod;
  return { kod, bledy: dane && Array.isArray(dane.bledy) ? dane.bledy : null, blad: (dane && dane.komunikat) || KOMUNIKATY_BLEDOW[kod] || "Usługa nie wykonała zmiany. Spróbuj ponownie." };
}

async function settingsGet(sciezka) {
  try {
    return await settingsAnswer(await asystZadanie(sciezka, undefined, { metoda: "GET" }));
  } catch (_) {
    return { blad: SETTINGS_NO_CONNECTION };
  }
}

async function settingsPost(sciezka, cialo) {
  try {
    return await settingsAnswer(await asystZadanie(sciezka, cialo));
  } catch (_) {
    return { blad: SETTINGS_NO_CONNECTION };
  }
}

/* Zasób z odczytu GET: `side` dostaje dane i zwraca to, co ma trafić do zasobu. */
function settingsResource(sciezka, side) {
  return bindResource(createResource({ source: "manual", isEmpty: () => false }), async () => {
    const w = await settingsGet(sciezka());
    if (!w.dane) throw new Error(w.blad);
    return side ? side(w.dane) : w.dane;
  }, { onChange: () => assistantSettingsDraw() });
}

const settingsData = settingsResource(() => "/api/asystent/ustawienia", (dane) => {
  if (ASYST.stan) ASYST.stan.ustawienia = dane.ustawienia;
  if (dane.ustawienia.koniec_po_ciszy_min > 0) SETTINGS.lastSilence = dane.ustawienia.koniec_po_ciszy_min;
  return dane;
});
const settingsConversations = settingsResource(() => "/api/asystent/rozmowy", (dane) => tablica(dane.rozmowy));
/* Pole instrukcji po wczytaniu, zapisie albo przywróceniu dostaje treść z serwera także wtedy, gdy już istnieje: nowa generacja formularza zmusza pole do narysowania się od nowa. */
function settingsSyncInstruction(tekst) {
  const form = SETTINGS.instructionForm;
  if (!form) return;
  form.values.tekst = tekst;
  form.initial.tekst = tekst;
  form.touched = {};
  form.errors = {};
  form.generation += 1;
}

const settingsInstruction = settingsResource(() => "/api/asystent/instrukcja", (dane) => { SETTINGS.instructionErrors = []; SETTINGS.conflict = false; settingsSyncInstruction(dane.tekst); return dane; });
const settingsDiagnosis = bindResource(createResource({ source: "manual", isEmpty: () => false }), async () => {
  const [przegladarka, serwer] = await Promise.all([settingsBrowserChecks(), settingsGet("/api/asystent/diagnoza")]);
  SETTINGS.diagnosis.browser = przegladarka;
  if (!serwer.dane) throw new Error(serwer.blad);
  return serwer.dane;
}, { onChange: () => assistantSettingsDraw() });

/* zrodlo: element, na który wraca fokus po zamknięciu (pozycja menu albo panelu znika razem z nim, więc wołający podaje przycisk, który zostaje). */
export function ustawieniaAsystentaOtworz(zakladka, zrodlo) {
  if (!app.sesja) return;
  if (!settingsDialog.open) SETTINGS.source = zrodlo || document.activeElement;
  if (zakladka) SETTINGS.tab = zakladka;
  SETTINGS.message = null;
  if (!settingsDialog.open) settingsDialog.showModal();
  assistantSettingsDraw();
  const karta = settingsDialog.querySelector('[role="tab"][aria-selected="true"]');
  if (karta) karta.focus();
  assistantSettingsLoad();
}

function ustawieniaAsystentaZamknij() {
  if (settingsDialog.open) settingsDialog.close();
}

function assistantSettingsLoad() {
  Promise.resolve(asystWczytajGlosy()).then(assistantSettingsDraw);
  settingsLoadDevices();
  settingsData.reload();
  settingsConversations.reload();
  if (!settingsInstruction.data) settingsInstruction.reload();
  if (SETTINGS.tab === "diagnoza") settingsDiagnosis.reload();
}

function settingsMessage(tekst, rodzaj) {
  SETTINGS.message = tekst ? { tekst, rodzaj } : null;
  assistantSettingsDraw();
  if (tekst) oglos(tekst);
}

async function settingsLoadDevices() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) { SETTINGS.devices = false; assistantSettingsDraw(); return; }
  try {
    const lista = await navigator.mediaDevices.enumerateDevices();
    // Bez zgody na mikrofon przeglądarka podaje urządzenia bez identyfikatorów i nazw; „default” i „communications” to aliasy urządzeń z listy.
    SETTINGS.devices = lista.filter((d) => d.kind === "audioinput" && d.deviceId && d.deviceId !== "default" && d.deviceId !== "communications")
      .map((d, i) => ({ id: d.deviceId, nazwa: d.label || "Mikrofon " + (i + 1) }));
  } catch (_) {
    SETTINGS.devices = false;
  }
  assistantSettingsDraw();
}

/* --- formularze: wspólne opisy pól --- */
function settingsRange(nazwa) {
  const d = settingsData.data;
  const z = d && d.zakresy && d.zakresy[nazwa];
  return z ? [Math.max(1, z.min), z.max] : [1, 365];
}

function settingsInteger(nazwa, label, hint, extra) {
  const [od, doo] = settingsRange(nazwa);
  return Object.assign({ id: nazwa, type: "number", label, hint, required: true, min: od, max: doo,
    validate: (value) => (Number.isInteger(Number(value)) ? null : "Podaj liczbę całkowitą od " + od + " do " + doo + ".") }, extra || {});
}

function settingsSwitch(nazwa, label, hint, readOnly) {
  return { id: nazwa, type: "switch", label, hint, readOnly: !!readOnly };
}

/* Zapis ustawień właściciela na serwerze: tylko zmienione pola; wyjątek z powodem zostaje w oknie potwierdzenia. */
async function settingsSave(zmiany) {
  const opis = Object.keys(zmiany).map((n) => SETTINGS_NAMES[n] || n).join(", ");
  const w = await settingsPost("/api/asystent/ustawienia", { ustawienia: zmiany });
  if (!w.dane) throw new Error(w.blad);
  if (settingsData.data) settingsData.data = Object.assign({}, settingsData.data, { ustawienia: w.dane.ustawienia });
  if (ASYST.stan) ASYST.stan.ustawienia = w.dane.ustawienia;
  if (w.dane.ustawienia.koniec_po_ciszy_min > 0) SETTINGS.lastSilence = w.dane.ustawienia.koniec_po_ciszy_min;
  if ("retencja_dni" in zmiany || "maks_rozmow" in zmiany) settingsConversations.reload();
  setTimeout(() => settingsMessage("Zapisano: " + opis + ". Obowiązuje od następnego pytania.", "ok"), 60);
}

function settingsApplyOptions(opis, extra) {
  return Object.assign({ target: SETTINGS_LABELS.title, confirmTitle: "Zastosować zmiany?", risk: { level: "niskie", reason: "Zmiana dotyczy asystenta i obowiązuje od następnego pytania." },
    reversible: { value: "yes", note: "Wpisz poprzednią wartość i zastosuj jeszcze raz." }, successMessage: "Zapisano: " + opis + "." }, extra);
}

function settingsFormNode(form, label, options) {
  return [formView(form, { label, onApply: () => applyForm(form, options) }), formActions(form, options)];
}

/* --- zakładka „Historia i pamięć” --- */
function settingsHistory(d) {
  const s = d.ustawienia;
  const form = ensureForm("assistant-history", [{ id: "store", title: "Zapis i przechowywanie", fields: [
    settingsSwitch("pamietaj_rozmowy", "Wracaj do rozmowy", "Po przeładowaniu strony wraca ostatnia rozmowa. Po wyłączeniu każde wejście zaczyna nową; wcześniejsze zostają na liście niżej, dopóki nie minie czas przechowywania."),
    settingsInteger("retencja_dni", "Czas przechowywania", "Dni, przez które rozmowy zostają na liście. Starsze znikają razem z pamięcią modelu i załącznikami."),
    settingsInteger("maks_rozmow", "Limit rozmów", "Najwięcej zapamiętanych rozmów; po przekroczeniu znikają najstarsze."),
    settingsInteger("pamiec_modelu_dni", "Pamięć modelu", "Dni bez użycia, po których usługa usuwa zapis sesji rozmowy i asystent przestaje pamiętać jej kontekst; historia na stronie zostaje." + settingsMemoryLimit(d)),
  ] }], { pamietaj_rozmowy: !!s.pamietaj_rozmowy, retencja_dni: s.retencja_dni, maks_rozmow: s.maks_rozmow, pamiec_modelu_dni: s.pamiec_modelu_dni });
  const options = settingsApplyOptions("ustawienia historii", { onApply: async (changed) => { await settingsSave(changed); settingsFormRedraw(); } });
  return [
    section({ key: "ua-pamiec", title: "Pamięć rozmów" }, settingsFormNode(form, "Ustawienia zapisu rozmów", options),
      h("p", { klasa: "assistant-settings-uwaga", klucz: "ua|uwaga-pamiec", "data-widok": "uwaga-pamiec" },
        "Zapis sesji modelu zawiera pełne, niezamaskowane wyniki poleceń uruchomionych przez asystenta, także fragmenty plików konfiguracyjnych. Leży w katalogu danych asystenta, "
        + "do którego dostęp ma tylko konto asystenta i root. Dłuższa pamięć oznacza więcej takich danych na dysku.")),
    section({ key: "ua-rozmowy", title: "Zapamiętane rozmowy", actions: settingsRemoveAllButton() }, resourceView(settingsConversations, { key: "ua-rozmowy", what: "rozmowy", emptyWhat: "rozmów", height: 120, render: settingsConversationsTable })),
  ];
}

/* Code CLI sam usuwa zapis sesji po czasie z miejsca (cleanupPeriodDays), więc dłuższa pamięć z tego okna nie zadziała, dopóki miejsce tego nie zmieni. */
function settingsMemoryLimit(d) {
  const granica = d && d.model ? d.model.pamiec_dni : null;
  return Number.isInteger(granica) && d.ustawienia.pamiec_modelu_dni > granica ? " Miejsce Code CLI asystenta usuwa zapisy sesji po " + granica + " dniach, więc dłuższa pamięć zadziała dopiero po zmianie w konfiguracji miejsca." : "";
}

function settingsFormRedraw() {
  setTimeout(assistantSettingsDraw, 60);
}

/* --- rozmowy: tabela, otwarcie, usunięcie pojedynczej, zaznaczonych i wszystkich (jedno okno potwierdzenia) --- */
function settingsTime(sekundy) {
  return Number.isFinite(sekundy) ? dataGodzina(new Date(sekundy * 1000).toISOString(), Date.now()) : "—";
}

function settingsConversationsTable(rozmowy) {
  return dataTable({
    key: "asystent-rozmowy", label: "Zapamiętane rozmowy", rows: rozmowy.map((r) => Object.assign({ title: r.pierwsze_pytanie || "Rozmowa bez pytania" }, r)), select: true, rowLabel: (row) => row.title,
    emptyText: "Nie ma zapamiętanych rozmów.",
    columns: [
      { id: "a-title", label: SETTINGS_LABELS.conversation, priority: 1, main: true, value: (row) => row.title,
        render: (row) => h("span", { klasa: "assistant-settings-rozmowa-tytul" }, row.title, ASYST.rozmowa === row.id ? h("span", { klasa: "assistant-settings-znacznik" }, "Otwarta") : null, row.aktywna ? h("span", { klasa: "assistant-settings-znacznik" }, "Trwa odpowiedź") : null) },
      { id: "a-changed", label: SETTINGS_LABELS.changed, priority: 2, value: (row) => row.zmieniona, render: (row) => settingsTime(row.zmieniona) },
      { id: "a-messages", label: SETTINGS_LABELS.messages, priority: 2, numeric: true, value: (row) => row.wiadomosci, render: (row) => ilosc(row.wiadomosci, "wiadomość", "wiadomości", "wiadomości") },
    ],
    actions: (row) => ({ main: { label: SETTINGS_LABELS.open, icon: "strzalka", onclick: () => settingsOpenConversation(row.id) },
      more: [{ id: "remove", label: SETTINGS_LABELS.remove, danger: true, disabled: !!row.aktywna, reason: "Asystent odpowiada teraz w tej rozmowie; usunąć ją można po zakończeniu odpowiedzi.", onclick: () => settingsRemoveConversations([row]) }] }),
    bulk: (wybrane) => h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", "data-akcja": "conversations-remove-selected", klucz: "ua|usun-zaznaczone", onclick: () => settingsRemoveConversations(wybrane) }, SETTINGS_LABELS.removeSelected),
  });
}

function settingsRemoveAllButton() {
  const rozmowy = settingsConversations.data;
  if (!rozmowy || !rozmowy.length) return null;
  return h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "conversations-remove-all", klucz: "ua|usun-wszystkie", disabled: rozmowy.some((r) => r.aktywna) ? true : null,
    onclick: () => settingsRemoveConversations(rozmowy, true) }, SETTINGS_LABELS.removeAll);
}

function settingsRemoveConversations(rozmowy, wszystkie) {
  const aktywne = rozmowy.filter((r) => r.aktywna);
  if (aktywne.length) { settingsMessage("Asystent odpowiada teraz w jednej z wybranych rozmów; usunąć ją można po zakończeniu odpowiedzi.", "blad"); return; }
  const nazwy = rozmowy.map((r) => r.pierwsze_pytanie || "Rozmowa bez pytania");
  confirmAction({
    verb: LABELS.delete, title: wszystkie ? "Usunąć wszystkie zapamiętane rozmowy (" + rozmowy.length + ")?" : (rozmowy.length > 1 ? "Usunąć rozmowy (" + rozmowy.length + ")?" : "Usunąć rozmowę?"),
    target: wszystkie ? "Wszystkie zapamiętane rozmowy" : nazwy.join(", "), danger: true,
    risk: { level: "srednie", reason: "Znikną wiadomości i załączniki rozmowy, a zapis sesji Code CLI (pamięć modelu) trafi do kosza serwera i zniknie z niego po dobie." },
    reversible: { value: "no", note: "Rozmów nie da się odtworzyć; zapis sesji w koszu serwera wraca tylko ręcznie, przez ok. dobę." },
    preview: rozmowy.slice(0, 8).map((r, i) => ({ id: r.id, label: nazwy[i], before: "zapamiętana", after: "usunięta" })),
    onConfirm: async () => {
      SETTINGS.busy = "rozmowy";
      assistantSettingsDraw();
      try {
        // Usługa usuwa jedną rozmowę (`id`) albo wszystkie naraz (`wszystkie`); zaznaczone idą po kolei, a pierwszy błąd zostaje w oknie z powodem.
        const zadania = wszystkie ? [{ wszystkie: true }] : rozmowy.map((r) => ({ id: r.id }));
        for (const cialo of zadania) {
          const w = await settingsPost("/api/asystent/rozmowy/usun", cialo);
          if (!w.dane) throw new Error(w.blad);
        }
        if (wszystkie || rozmowy.some((r) => ASYST.rozmowa === r.id)) settingsForgetOpen();
      } finally {
        SETTINGS.busy = null;
      }
    },
  }).then((ok) => {
    if (ok) settingsMessage("Usunięto " + (wszystkie ? "wszystkie rozmowy" : ilosc(rozmowy.length, "rozmowę", "rozmowy", "rozmów")) + " razem z pamięcią modelu i załącznikami.", "ok");
    settingsConversations.reload();
  });
}

async function settingsOpenConversation(identyfikator) {
  if (ASYST.trwa) { settingsMessage("Asystent odpowiada teraz na pytanie. Poczekaj, aż skończy, i otwórz rozmowę ponownie.", "blad"); return; }
  const w = await settingsGet("/api/asystent/rozmowa?id=" + encodeURIComponent(identyfikator));
  if (!w.dane || w.dane.rozmowa !== identyfikator) {
    settingsMessage(w.blad || "Tej rozmowy już nie ma na serwerze. Lista rozmów została odświeżona.", "blad");
    settingsConversations.reload();
    return;
  }
  if (ASYST.glos.aktywna) asystZakonczRozmoweGlosowa();
  asystPrzerwijMowe();
  asystZapamietajRozmowe(identyfikator);
  ASYST.przywrocona = true;
  ASYST.wiadomosci = tablica(w.dane.wiadomosci).map(asystWiadomoscZHistorii);
  ASYST.zalaczniki = [];
  asystRysujZalaczniki();
  asystRysujRozmowe();
  ustawieniaAsystentaZamknij();
  asystZmienWidok("panel", true);
  oglos("Otwarto rozmowę z historii.");
}

/* Rozmowa otwarta na stronie zniknęła z serwera: strona zaczyna nową, tak jak po „Nowa rozmowa”. */
function settingsForgetOpen() {
  asystZapamietajRozmowe(null);
  ASYST.przywrocona = true;
  ASYST.wiadomosci = [];
  ASYST.zalaczniki = [];
  asystRysujZalaczniki();
  asystRysujRozmowe();
}

/* --- zakładka „Głos” --- */
function settingsTempoText(tempo) {
  return Number(tempo).toFixed(2).replace(".", ",") + "×";
}

function settingsVoice(d) {
  const w = d.ustawienia;
  const mowa = !!(ASYST.stan && ASYST.stan.mowa && ASYST.stan.mowa.synteza);
  const glosy = ASYST.glosy ? ASYST.glosy.lista : null;
  const wybrany = asystWybranyGlos();
  const wierzch = pasekWierzchDostepny() ? "" : " Ta przeglądarka nie ma paska na wierzchu (działa w Edge i Chrome na komputerze), więc ustawienie zadziała dopiero tam.";
  const polaGlosu = [];
  if (glosy && glosy.length) polaGlosu.push({ id: "glos", type: "select", label: "Domyślny głos", options: glosy.map((g) => ({ value: g.id, label: g.nazwa })), hint: "Głos, którym asystent czyta odpowiedzi. Wybór obowiązuje na serwerze i w tej przeglądarce." });
  polaGlosu.push(
    { id: "tempo", type: "number", label: "Tempo mowy", required: true, min: 0.75, max: 1.5, hint: "Od 0,75 (wolniej) do 1,50 (szybciej); 1,00 to tempo naturalne. Dotyczy rozmowy głosowej i czytania odpowiedzi." },
    settingsSwitch("czytaj_odpowiedzi", "Czytaj odpowiedzi", mowa ? "Odpowiedź na pytanie wpisane w pole jest też czytana na głos, zdanie po zdaniu. Esc przerywa samo czytanie, a „Zatrzymaj” — czytanie razem z odpowiedzią." : "Niedostępne: na tym serwerze nie działa czytanie na głos.", !mowa),
    settingsSwitch("wypelniacz", "Wypełniacz „Odpowiem…”", "W rozmowie głosowej mówi „Odpowiem za moment.”, gdy asystent pracuje dłużej niż 4,5 s, zanim powie pierwsze zdanie."));
  const cisza = w.koniec_po_ciszy_min > 0;
  const form = ensureForm("assistant-voice", [
    { id: "voice", title: "Głos i czytanie", fields: polaGlosu },
    { id: "short", title: "Odpowiedzi głosowe", fields: [
      settingsInteger("glos_zdania_max", "Najdłuższa odpowiedź", "Ile krótkich zdań najwyżej może mieć odpowiedź czytana na głos (zdań). Obowiązuje od następnego pytania."),
      settingsSwitch("glos_bez_sciezek", "Bez ścieżek i poleceń", "Asystent opisuje ścieżki plików i nazwy poleceń słowami zamiast odczytywać je znak po znaku."),
      settingsSwitch("glos_bez_kodu", "Bez kodu", "Fragmenty kodu i konfiguracji pomija w odpowiedzi głosowej."),
      settingsSwitch("glos_bez_list", "Bez list i tabel", "Odpowiedź głosowa jest zwykłym tekstem w zdaniach."),
      settingsSwitch("glos_szczegoly_na_prosbe", "Szczegóły na prośbę", "Asystent mówi wniosek, a szczegóły podaje, gdy o nie poprosisz."),
    ] },
    { id: "end", title: "Koniec rozmowy", fields: [
      { id: "koniec", type: "select", label: "Koniec rozmowy", options: [{ value: "reczny", label: "Trwa, dopóki jej nie zakończę" }, { value: "cisza", label: "Kończy się sama po ciszy" }],
        hint: "„Trwa, dopóki jej nie zakończę”: przyciskiem rozmowy, skrótem Ctrl+Shift+Spacja albo z paska na wierzchu. „Kończy się sama po ciszy”: gdy asystent czeka na Twoje pytanie dłużej, niż ustawisz niżej; czas odpowiedzi i czytania się nie liczy." },
      settingsInteger("koniec_po_ciszy_min", "Cisza przed końcem", "Minuty ciszy, po których rozmowa kończy się sama (min); dotyczy tylko opcji „Kończy się sama po ciszy”.",
        { required: false, validate: (value, values) => {
          if (values.koniec !== "cisza") return null;
          const [od, doo] = settingsRange("koniec_po_ciszy_min");
          const n = Number(value);
          return Number.isInteger(n) && n >= od && n <= doo ? null : "Podaj liczbę całkowitą od " + od + " do " + doo + ".";
        } }),
      settingsSwitch("pasek_na_wierzchu_automatycznie", "Pasek na wierzchu", "Otwiera pasek na wierzchu przy przejściu do innej karty w trakcie rozmowy głosowej, tam, gdzie przeglądarka na to pozwala." + wierzch),
    ] },
  ], Object.assign({}, SETTINGS_DEFAULTS, w, { glos: wybrany || "", tempo: Number(w.tempo) || 1, koniec: cisza ? "cisza" : "reczny", koniec_po_ciszy_min: cisza ? w.koniec_po_ciszy_min : SETTINGS.lastSilence }));
  const options = settingsApplyOptions("ustawienia głosu", { onApply: async (changed, current) => {
    const zmiany = {};
    for (const [nazwa, wartosc] of Object.entries(changed)) if (nazwa !== "koniec" && nazwa !== "koniec_po_ciszy_min") zmiany[nazwa] = wartosc;
    if ("koniec" in changed || "koniec_po_ciszy_min" in changed) zmiany.koniec_po_ciszy_min = current.values.koniec === "cisza" ? Number(current.values.koniec_po_ciszy_min) : 0;
    await settingsSave(zmiany);
    if (zmiany.glos !== undefined) { asystZapamietajGlos(zmiany.glos); if (ASYST.glosy) ASYST.glosy.domyslny = zmiany.glos; asystRysujWyborGlosu(); }
    settingsFormRedraw();
  } });
  const listen = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "voice-listen", klucz: "ua|odsluchaj", disabled: mowa ? null : true,
    opis: "Czyta zdanie próbne wybranym głosem i tempem z formularza, także przed zapisem.", onclick: () => settingsListen(form) }, SETTINGS_LABELS.listen);
  // Lista głosów ładuje się osobno (`asystWczytajGlosy`): do czasu jej wczytania i bez głosów pole wyboru jest zastąpione wyjaśnieniem.
  const brakGlosow = glosy && glosy.length ? null : h("p", { klasa: "assistant-settings-opis", klucz: "ua|bez-glosow" },
    !glosy && ASYST.glosyPobieranie ? "Wczytuję listę głosów…" : "Na tym serwerze nie ma głosów do wyboru: czytanie na głos działa po włączeniu mowy w usłudze diagnostyki.");
  return [section({ key: "ua-glos", title: "Głos i mowa", actions: listen }, brakGlosow, settingsFormNode(form, "Ustawienia głosu", options))];
}

/* Próbka czytana wybranym głosem i tempem z formularza (także przed zapisem), w osobnym elemencie audio, żeby nie przerwać rozmowy. */
async function settingsListen(form) {
  const wpisane = Number(form.values.tempo);
  const tempo = Number.isFinite(wpisane) && wpisane >= 0.75 && wpisane <= 1.5 ? wpisane : ustawieniaAsystentaWartosc("tempo");
  const glos = form.values.glos || asystWybranyGlos();
  settingsStopListening();
  settingsMessage("Pobieram próbkę głosu…", "info");
  try {
    const odp = await asystZadanie("/api/asystent/mowa", Object.assign({ tekst: SETTINGS_SAMPLE, tempo }, glos ? { glos } : {}));
    if (!odp.ok) throw new Error((await settingsAnswer(odp)).blad);
    const adres = URL.createObjectURL(await odp.blob());
    const audio = new Audio(adres);
    SETTINGS.listening = { audio, adres };
    audio.onended = settingsStopListening;
    await audio.play();
    settingsMessage("Odtwarzam próbkę: tempo " + settingsTempoText(tempo) + ".", "ok");
  } catch (blad) {
    settingsStopListening();
    settingsMessage("Nie udało się odtworzyć próbki. " + (blad && blad.message && blad.message !== "synteza" ? blad.message : "Spróbuj ponownie."), "blad");
  }
}

function settingsStopListening() {
  const o = SETTINGS.listening;
  SETTINGS.listening = null;
  if (!o) return;
  o.audio.pause();
  URL.revokeObjectURL(o.adres);
}

/* --- zakładka „Mikrofon” (tylko ta przeglądarka) --- */
function settingsSilenceText(ms) {
  return (ms / 1000).toFixed(1).replace(".", ",") + " s";
}

function settingsApplyMic(zmiany, opis) {
  const m = Object.assign({}, ustawieniaAsystentaMikrofon(), zmiany);
  m.prog = SETTINGS_MIC_THRESHOLDS[m.czulosc - 1];
  SETTINGS.mic = m;
  let zapisano = true;
  try {
    window.localStorage.setItem(SETTINGS_MIC_KEY, JSON.stringify({ czulosc: m.czulosc, ciszaMs: m.ciszaMs, urzadzenie: m.urzadzenie }));
  } catch (_) {
    zapisano = false;
  }
  setTimeout(() => settingsMessage(zapisano ? "Zapisano w tej przeglądarce: " + opis + "." : "Ta przeglądarka nie pozwala zapisać ustawień: " + opis + " obowiązuje do odświeżenia strony.", zapisano ? "ok" : "blad"), 60);
}

function settingsMic() {
  const m = ustawieniaAsystentaMikrofon();
  const d = SETTINGS_MIC_DEFAULTS;
  const urzadzenia = SETTINGS.devices || [];
  const opcje = [{ value: "", label: "Domyślny mikrofon systemu" }].concat(urzadzenia.map((x) => ({ value: x.id, label: x.nazwa })));
  if (m.urzadzenie && !urzadzenia.some((x) => x.id === m.urzadzenie)) opcje.push({ value: m.urzadzenie, label: "Wybrany wcześniej mikrofon (teraz niewidoczny)" });
  const cisze = [];
  for (let ms = d.ciszaMinMs; ms <= d.ciszaMaksMs; ms += 100) cisze.push({ value: String(ms), label: settingsSilenceText(ms) });
  const pola = [
    { id: "czulosc", type: "select", label: "Czułość mowy", options: SETTINGS_SENSITIVITY.map((nazwa, i) => ({ value: String(i + 1), label: nazwa })),
      hint: "Wyższa czułość wyłapuje cichszą mowę, ale łatwiej uznaje hałas w tle za początek wypowiedzi. Domyślnie średnia." },
    { id: "cisza", type: "select", label: "Koniec po ciszy", options: cisze, hint: "Tyle ciszy kończy Twoją wypowiedź i wysyła ją do asystenta. Krótszy czas przyspiesza odpowiedź, ale może uciąć zdanie przy chwili namysłu. Domyślnie " + settingsSilenceText(d.ciszaMs) + "." },
  ];
  if (SETTINGS.devices !== false) pola.push({ id: "urzadzenie", type: "select", label: "Mikrofon", options: opcje, hint: "Nazwy mikrofonów przeglądarka pokazuje dopiero po zgodzie na mikrofon na tej stronie, np. po pierwszej rozmowie głosowej. Gdy wybranego mikrofonu nie ma, rozmowa użyje domyślnego." });
  const form = ensureForm("assistant-mic", [{ id: "mic", title: "Wykrywanie mowy", fields: pola }], { czulosc: String(m.czulosc), cisza: String(m.ciszaMs), urzadzenie: m.urzadzenie });
  const options = {
    target: "Ta przeglądarka", confirmTitle: "Zapisać ustawienia mikrofonu?", successMessage: "Ustawienia mikrofonu zapisane.", risk: { level: "niskie", reason: "Zmiana dotyczy tylko mikrofonu tej przeglądarki." },
    reversible: { value: "yes", note: "„Domyślne wartości” i „Zastosuj” przywracają ustawienia fabryczne." },
    onApply: (changed, current) => {
      const zmiany = { czulosc: Number(current.values.czulosc), ciszaMs: Number(current.values.cisza) };
      if (SETTINGS.devices !== false) zmiany.urzadzenie = String(current.values.urzadzenie || "");
      settingsApplyMic(zmiany, "ustawienia mikrofonu");
    },
  };
  const defaults = () => { Object.assign(form.values, { czulosc: String(d.czulosc), cisza: String(d.ciszaMs), urzadzenie: d.urzadzenie }); form.generation += 1; form.errors = {}; assistantSettingsDraw(); };
  const refresh = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mic-refresh", klucz: "ua|odswiez-mikrofony", onclick: settingsLoadDevices }, SETTINGS_LABELS.refreshList);
  const reset = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "mic-defaults", klucz: "ua|mikrofon-domyslne", onclick: defaults }, SETTINGS_LABELS.micDefaults);
  return [
    h("p", { klasa: "assistant-settings-wstep", klucz: "ua|mik-wstep" },
      "Te ustawienia dotyczą mikrofonu tego urządzenia, więc zapisują się tylko w tej przeglądarce. Czułość i czas ciszy działają od następnej wypowiedzi, wybór mikrofonu — od następnej rozmowy głosowej."),
    section({ key: "ua-mikrofon", title: "Mikrofon i mowa", actions: h("div", { klasa: "assistant-settings-przyciski", klucz: "ua|mik-przyciski" }, SETTINGS.devices === false ? null : refresh, reset) },
      SETTINGS.devices === false ? h("p", { klasa: "assistant-settings-opis", klucz: "ua|bez-listy" }, "Ta przeglądarka nie podaje listy mikrofonów; rozmowa użyje mikrofonu domyślnego.") : null,
      settingsFormNode(form, "Ustawienia mikrofonu", options)),
  ];
}

/* --- zakładka „Instrukcja” --- */
async function settingsSaveInstruction(sciezka, cialo) {
  const w = await settingsPost(sciezka, Object.assign({ wersja: settingsInstruction.data.wersja }, cialo));
  if (!w.dane) {
    SETTINGS.instructionErrors = w.kod === "instrukcja-niepoprawna" && w.bledy ? w.bledy.map((b) => pierwszaWielka(b) + ".") : [];
    SETTINGS.conflict = w.kod === "instrukcja-zmieniona";
    throw new Error(w.kod === "instrukcja-niepoprawna" ? "Instrukcja nie została zapisana. Popraw błędy: " + SETTINGS.instructionErrors.join(" ") : (w.kod === "instrukcja-zmieniona" ? w.blad + " Zamknij to okno i użyj „Wczytaj obecną”." : w.blad));
  }
  SETTINGS.preview = null;
  SETTINGS.instructionErrors = [];
  SETTINGS.conflict = false;
  settingsInstruction.data = w.dane;
  settingsInstruction.fetchedAt = Date.now();
  settingsSyncInstruction(w.dane.tekst);
}

function settingsRestoreDefault(zmieniona) {
  confirmAction({
    verb: SETTINGS_LABELS.restore, title: "Przywrócić instrukcję domyślną?", target: "Instrukcja systemowa asystenta", danger: true,
    risk: { level: "wysokie", reason: "Asystent pracuje z uprawnieniami administratora serwerów, a instrukcja decyduje, co zrobi bez pytania; domyślna z programu zastąpi obecną od następnego pytania." },
    reversible: { value: "yes", note: "Obecna treść trafia do poprzednich wersji" + (zmieniona ? ", ale niezapisane zmiany w polu przepadną." : ".") },
    preview: [{ label: "Instrukcja", before: "obecna treść", after: "domyślna z programu" }],
    onConfirm: () => settingsSaveInstruction("/api/asystent/instrukcja/przywroc", { id: "domyslna" }),
  }).then((ok) => { if (ok) settingsMessage("Przywrócono instrukcję domyślną. Obowiązuje od następnego pytania.", "ok"); });
}

function settingsRestoreVersion(v) {
  const nazwa = "wersję z " + settingsIso(v.zapisana);
  confirmAction({
    verb: SETTINGS_LABELS.restore, title: "Przywrócić " + nazwa + "?", target: "Instrukcja systemowa asystenta", danger: true,
    risk: { level: "wysokie", reason: "Asystent pracuje z uprawnieniami administratora serwerów, a instrukcja decyduje, co zrobi bez pytania; przywrócona wersja obowiązuje od następnego pytania." },
    reversible: { value: "yes", note: "Obecna treść trafia do poprzednich wersji." },
    preview: [{ label: "Instrukcja", before: "obecna treść", after: nazwa }],
    onConfirm: () => settingsSaveInstruction("/api/asystent/instrukcja/przywroc", { id: v.id }),
  }).then((ok) => { if (ok) settingsMessage("Przywrócono " + nazwa + ". Obowiązuje od następnego pytania.", "ok"); });
}

async function settingsPreview(identyfikator) {
  SETTINGS.preview = { id: identyfikator, tekst: null, blad: null };
  assistantSettingsDraw();
  const w = await settingsGet("/api/asystent/instrukcja/wersja?id=" + encodeURIComponent(identyfikator));
  if (!SETTINGS.preview || SETTINGS.preview.id !== identyfikator) return;
  if (w.dane) SETTINGS.preview.tekst = String(w.dane.tekst || "");
  else SETTINGS.preview.blad = w.blad;
  assistantSettingsDraw();
  const pole = settingsDialog.querySelector('[data-podglad="tekst"]');
  if (pole) { pole.value = SETTINGS.preview.tekst || ""; pole.focus(); }
}

function settingsIso(iso) {
  return dataGodzina(iso, Date.now()) || "—";
}

function settingsInstructionView(ins) {
  const pola = tablica(ins.pola).join(", ");
  const form = ensureForm("assistant-instruction", [{ id: "text", title: "Treść", fields: [
    { id: "tekst", type: "textarea", label: "Treść instrukcji", required: true, mono: true, rows: 16, maxLength: ins.limit_znakow,
      hint: "Znacznik " + ins.znacznik + " i pola " + pola + " muszą zostać: w ich miejsce usługa wstawia dane rozmowy. Limit: " + ins.limit_znakow.toLocaleString("pl-PL") + " znaków." },
  ] }], { tekst: ins.tekst });
  SETTINGS.instructionForm = form;
  const options = {
    target: "Instrukcja systemowa asystenta", confirmTitle: "Zapisać instrukcję?", successMessage: "Zapisano instrukcję. Obowiązuje od następnego pytania.",
    risk: { level: "wysokie", reason: "Asystent pracuje z uprawnieniami administratora serwerów, a instrukcja decyduje, co zrobi bez pytania." },
    reversible: { value: "yes", note: "Poprzednia treść zostaje w poprzednich wersjach (najwyżej 20); można ją przywrócić." },
    onApply: async (changed, current) => {
      await settingsSaveInstruction("/api/asystent/instrukcja", { tekst: current.values.tekst });
      setTimeout(() => settingsMessage("Zapisano instrukcję. Obowiązuje od następnego pytania.", "ok"), 60);
    },
  };
  const zmieniona = form.values.tekst !== ins.tekst;
  return [
    h("p", { klasa: "assistant-settings-wstep", klucz: "ua|ins-wstep" }, "Instrukcja systemowa to stały tekst, z którym asystent zaczyna każdą rozmowę: kim jest, co mu wolno i jak ma odpowiadać. Zmiana obowiązuje od następnego pytania."),
    komunikat("uwaga", "Asystent pracuje z uprawnieniami administratora serwerów, a instrukcja decyduje, co zrobi bez pytania. Zmieniaj ją rozważnie."),
    section({ key: "ua-instrukcja", title: "Instrukcja systemowa",
      actions: h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "instruction-default", klucz: "ua|ins-domyslna", disabled: ins.domyslna && !zmieniona ? true : null,
        onclick: () => settingsRestoreDefault(zmieniona) }, SETTINGS_LABELS.defaultInstruction) },
    factList({ key: "ua-ins-fakty", label: "Obowiązująca instrukcja", items: [{ id: "obowiazuje", label: "Obowiązuje", value: ins.domyslna ? "instrukcja domyślna z programu" : "instrukcja zmieniona" + (ins.zmieniona ? " " + dataGodzina(ins.zmieniona, Date.now()) : "") }] }),
    SETTINGS.instructionErrors.length ? h("ul", { klasa: "assistant-settings-bledy", id: "ustawienia-asystenta-bledy", klucz: "ua|ins-bledy" }, SETTINGS.instructionErrors.map((b, i) => h("li", { klucz: "ua|ins-blad|" + i }, b))) : null,
    SETTINGS.conflict ? komunikat("uwaga", "Ktoś zmienił instrukcję w międzyczasie. Wczytaj obecną treść; Twoje zmiany trzeba będzie nanieść jeszcze raz.", h("p", { klasa: "button-rzad" },
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "instruction-reload", klucz: "ua|ins-wczytaj", onclick: () => settingsInstruction.reload() }, "Wczytaj obecną"))) : null,
    settingsFormNode(form, "Treść instrukcji", options)),
    section({ key: "ua-wersje", title: "Poprzednie wersje" }, settingsVersions(ins)),
  ];
}

function settingsVersions(ins) {
  const wersje = tablica(ins.wersje);
  const p = SETTINGS.preview;
  return [
    dataTable({
      key: "asystent-wersje", label: "Poprzednie wersje instrukcji", rows: wersje.map((v) => Object.assign({}, v, { id: String(v.id) })), rowLabel: (row) => "wersja z " + settingsIso(row.zapisana),
      emptyText: "Nie ma jeszcze poprzednich wersji. Każdy zapis zachowuje poprzednią treść (najwyżej 20 wersji).",
      columns: [
        { id: "v-saved", label: SETTINGS_LABELS.version, priority: 1, main: true, value: (row) => row.zapisana, render: (row) => h("span", { klasa: "assistant-settings-rozmowa-tytul" }, "Obowiązywała od " + settingsIso(row.zapisana), row.domyslna ? h("span", { klasa: "assistant-settings-znacznik" }, "domyślna") : null) },
        { id: "v-size", label: SETTINGS_LABELS.size, priority: 2, numeric: true, value: (row) => row.znakow, render: (row) => ilosc(row.znakow, "znak", "znaki", "znaków") },
      ],
      actions: (row) => ({ main: { label: SETTINGS_LABELS.preview, icon: "lupa", attrs: { "aria-pressed": p && p.id === row.id ? "true" : "false" }, onclick: () => settingsPreview(row.id) },
        more: [{ id: "restore", label: SETTINGS_LABELS.restore, onclick: () => settingsRestoreVersion(row) }] }),
    }),
    p ? settingsPreviewView(p) : null,
  ];
}

function settingsPreviewView(p) {
  const zamknij = h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "preview-close", klucz: "ua|podglad-zamknij", onclick: () => { SETTINGS.preview = null; assistantSettingsDraw(); } }, "Zamknij podgląd");
  if (p.blad) return h("div", { klasa: "assistant-settings-podglad", klucz: "ua|podglad" }, h("p", null, p.blad), h("div", { klasa: "assistant-settings-przyciski" }, zamknij));
  if (p.tekst === null) return h("div", { klasa: "assistant-settings-podglad", klucz: "ua|podglad" }, h("p", { klasa: "assistant-settings-pusto", rola: "status" }, h("span", { klasa: "loading-kolko", "aria-hidden": "true" }), " Wczytuję wersję…"));
  return h("div", { klasa: "assistant-settings-podglad", klucz: "ua|podglad" },
    h("label", { klasa: "assistant-settings-etykieta", for: "ustawienia-asystenta-podglad" }, "Treść wersji (tylko do odczytu)"),
    h("textarea", { id: "ustawienia-asystenta-podglad", klucz: "ua|podglad-tekst", "data-podglad": "tekst", klasa: "assistant-settings-tekst", readonly: true, spellcheck: "false", wartosc: p.tekst, "data-bez-asystenta": "" }),
    h("div", { klasa: "assistant-settings-przyciski" }, zamknij));
}

/* --- zakładka „Model” --- */
function settingsModel(d) {
  const m = d.model || {};
  const items = [
    { id: "miejsce", label: "Miejsce Code CLI", value: m.miejsce },
    { id: "model", label: "Model", value: m.model },
    { id: "wysilek", label: "Wysiłek", value: m.wysilek ? (SETTINGS_EFFORT[m.wysilek] || m.wysilek) : "domyślny modelu" },
    { id: "limit", label: "Limit czasu", value: Number.isFinite(m.limit_czasu_s) ? wiek(m.limit_czasu_s) : null, hint: "Najdłuższy czas jednej odpowiedzi." },
    { id: "kroki", label: "Najwięcej kroków", value: m.maks_krokow, hint: "Kroków asystenta w jednej odpowiedzi." },
    { id: "konto", label: "Konto systemowe", value: m.konto, hint: "Konto, na którym pracuje asystent." },
  ];
  const change = m.miejsce ? h("a", { klasa: "button button-obrys button-maly", "data-akcja": "model-change", klucz: "ua|model-zmien", href: adresMiejscaConfig(m.miejsce, true), onclick: ustawieniaAsystentaZamknij,
    opis: "Zamyka to okno i otwiera w zakładce Danaco Config edycję miejsca Code CLI asystenta: model, wysiłek, limity i narzędzia." }, "Zmień w Danaco Config") : null;
  return [
    h("p", { klasa: "assistant-settings-wstep", klucz: "ua|model-wstep" },
      "Model, wysiłek i limity ustawia plik miejsca Code CLI asystenta (zmienisz go w zakładce Danaco Config), a nie to okno. Po ponownym złożeniu miejsca nowe wartości obowiązują od następnego pytania."),
    section({ key: "ua-model", title: "Model asystenta", actions: change },
      m.blad ? komunikat("krytyczne", m.blad) : null,
      factList({ key: "ua-model-fakty", label: "Model asystenta", items })),
  ];
}

/* --- zakładka „Diagnoza”: cały tor rozmowy głosowej — przeglądarka (HTTPS, dostęp do mikrofonu, zgoda, próbne nagranie) i serwer (proces asystenta,
   konta, rozpoznawanie i synteza mowy). Kontrole serwera nie wołają modelu: próbny start jednostki to `/bin/true` na koncie asystenta. --- */
async function settingsBrowserChecks() {
  const wynik = [];
  const dodaj = (klucz, nazwa, stan, opis, rada) => wynik.push({ klucz, nazwa, stan, opis, rada: rada || null });
  dodaj("https", "Bezpieczne połączenie (HTTPS)", window.isSecureContext ? "ok" : "blad",
    window.isSecureContext ? "Strona jest otwarta bezpiecznie, więc przeglądarka może udostępnić mikrofon." : "Strona nie jest otwarta przez HTTPS: przeglądarka blokuje mikrofon.",
    window.isSecureContext ? null : "Otwórz panel pod adresem https://diagnostyka.danaco-group.pl.");
  const api = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  dodaj("api", "Dostęp do mikrofonu w przeglądarce", api && typeof MediaRecorder !== "undefined" ? "ok" : "blad",
    api ? (typeof MediaRecorder !== "undefined" ? "Przeglądarka umie nagrywać dźwięk." : "Przeglądarka nie umie nagrywać dźwięku (brak MediaRecorder).") : "Przeglądarka nie udostępnia mikrofonu tej stronie.",
    api && typeof MediaRecorder !== "undefined" ? null : "Użyj aktualnej przeglądarki Chrome, Edge albo Safari.");
  let zgoda = null;
  try { zgoda = navigator.permissions ? (await navigator.permissions.query({ name: "microphone" })).state : null; } catch (_) { zgoda = null; }
  dodaj("zgoda", "Zgoda na mikrofon", zgoda === "denied" ? "blad" : (zgoda === "granted" ? "ok" : "uwaga"),
    zgoda === "granted" ? "Strona ma zgodę na mikrofon." : (zgoda === "denied" ? "Zgoda na mikrofon jest zablokowana dla tej strony." : "Przeglądarka zapyta o zgodę przy pierwszym nagraniu."),
    zgoda === "denied" ? "Kliknij ikonę kłódki obok adresu strony i zezwól na mikrofon, potem odśwież stronę." : null);
  return wynik;
}

async function settingsMicProbe() {
  const d = SETTINGS.diagnosis;
  d.probe = { trwa: true };
  assistantSettingsDraw();
  let strumien = null;
  try {
    strumien = await navigator.mediaDevices.getUserMedia({ audio: true });
    const kontekst = new AudioContext();
    const analizator = kontekst.createAnalyser();
    kontekst.createMediaStreamSource(strumien).connect(analizator);
    const probki = new Float32Array(analizator.fftSize);
    let szczyt = 0;
    const koniec = performance.now() + 1500;
    await new Promise((gotowe) => {
      const krok = () => {
        analizator.getFloatTimeDomainData(probki);
        for (const x of probki) szczyt = Math.max(szczyt, Math.abs(x));
        if (performance.now() < koniec) requestAnimationFrame(krok); else gotowe();
      };
      krok();
    });
    kontekst.close();
    d.probe = { stan: szczyt > 0.01 ? "ok" : "uwaga", opis: szczyt > 0.01 ? "Mikrofon nagrywa (poziom szczytowy " + Math.min(100, Math.round(szczyt * 100)) + "%)." : "Mikrofon działa, ale przez 1,5 s był prawie cichy.",
      rada: szczyt > 0.01 ? null : "Powiedz coś w trakcie próby albo wybierz inny mikrofon w zakładce Mikrofon." };
  } catch (blad) {
    d.probe = { stan: "blad", opis: asystBladMikrofonu(blad), rada: null };
  } finally {
    if (strumien) for (const sciezka of strumien.getTracks()) sciezka.stop();
  }
  d.browser = await settingsBrowserChecks();
  assistantSettingsDraw();
}

function settingsCheckItem(k) {
  const [poziom, tekst] = SETTINGS_LEVELS[k.stan] || SETTINGS_LEVELS.uwaga;
  return { id: "diag-" + k.klucz, label: k.nazwa, value: k.opis, state: { level: poziom, text: tekst }, hint: k.rada ? "Co zrobić: " + k.rada : null };
}

function settingsDiagnosisView() {
  const d = SETTINGS.diagnosis;
  const proba = d.probe && !d.probe.trwa ? [{ klucz: "proba", nazwa: "Próbne nagranie", stan: d.probe.stan, opis: d.probe.opis, rada: d.probe.rada }] : [];
  const przegladarka = (d.browser || []).concat(proba);
  const przyciski = h("div", { klasa: "assistant-settings-przyciski", klucz: "ua|diag-przyciski" },
    h("button", { type: "button", klasa: "button button-maly", "data-akcja": "diagnosis-check", klucz: "ua|diag-sprawdz", disabled: settingsDiagnosis.state === "loading" || settingsDiagnosis.state === "refreshing" ? true : null, onclick: () => settingsDiagnosis.reload(),
      opis: "Powtarza wszystkie kontrole przeglądarki i serwera. Niczego nie zmienia." }, SETTINGS_LABELS.checkAgain),
    h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "diagnosis-mic", klucz: "ua|diag-mikrofon", disabled: d.probe && d.probe.trwa ? true : null, onclick: settingsMicProbe,
      opis: "Włącza mikrofon na 1,5 s i mierzy poziom dźwięku; nagranie nie jest nigdzie wysyłane." }, d.probe && d.probe.trwa ? "Nagrywam 1,5 s…" : SETTINGS_LABELS.micTest));
  return [
    h("p", { klasa: "assistant-settings-wstep", klucz: "ua|diag-wstep" },
      "Sprawdza po kolei cały tor rozmowy głosowej: przeglądarkę i mikrofon, rozpoznawanie mowy, start procesu asystenta na serwerze i czytanie odpowiedzi. Kontrole nie wysyłają pytania do modelu."),
    section({ key: "ua-diagnoza-przegladarka", title: "Przeglądarka", actions: przyciski },
      przegladarka.length ? factList({ key: "ua-diag-p", label: "Kontrole przeglądarki", items: przegladarka.map(settingsCheckItem) })
        : h("p", { klasa: "assistant-settings-pusto", rola: "status", klucz: "ua|diag-p-laduje" }, h("span", { klasa: "loading-kolko", "aria-hidden": "true" }), " Sprawdzam przeglądarkę…")),
    section({ key: "ua-diagnoza-serwer", title: "Serwer" },
      resourceView(settingsDiagnosis, { key: "ua-diag-s", what: "kontrole serwera", height: 120, render: (dane) => factList({ key: "ua-diag-s", label: "Kontrole serwera", items: tablica(dane.kontrole).map(settingsCheckItem) }) })),
  ];
}

/* --- rysowanie okna --- */
function assistantSettingsDraw() {
  // Zamknięte okno się nie rysuje: formularze nie mogą rejestrować ochrony przed utratą zmian, gdy nikt ich nie widzi.
  if (!settingsDialog.open) return;
  const naglowek = h("div", { klasa: "window-naglowek", klucz: "ua|naglowek" },
    h("div", null, h("p", { klasa: "k-kicker" }, "Asystent AI"), h("h2", { id: "ustawienia-asystenta-tytul" }, SETTINGS_LABELS.title)),
    h("button", { type: "button", klasa: "button-ikona assistant-przycisk-ikona", etykieta: "Zamknij okno", klucz: "ua|zamknij", onclick: ustawieniaAsystentaZamknij }, ikona("zamknij")));
  const zakladki = h("div", { klasa: "assistant-settings-zakladki", rola: "tablist", etykieta: "Części ustawień asystenta", klucz: "ua|zakladki", onkeydown: settingsTabKeys },
    SETTINGS_TABS.map(([nazwa, tekst]) => h("button", {
      type: "button", rola: "tab", id: "ustawienia-asystenta-karta-" + nazwa, klucz: "ua|karta|" + nazwa, klasa: "assistant-settings-zakladka", "data-zakladka": nazwa,
      "aria-selected": SETTINGS.tab === nazwa ? "true" : "false", "aria-controls": "ustawienia-asystenta-panel", tabindex: SETTINGS.tab === nazwa ? "0" : "-1",
      onclick: () => settingsTab(nazwa, false),
    }, tekst)));
  const panel = h("div", { klasa: "window-tresc", id: "ustawienia-asystenta-panel", rola: "tabpanel", "aria-labelledby": "ustawienia-asystenta-karta-" + SETTINGS.tab, klucz: "ua|panel|" + SETTINGS.tab },
    h("div", { klasa: "assistant-settings-panel", "data-widok": "ustawienia-asystenta" }, settingsContent()));
  const stopka = h("div", { klasa: "window-stopka", klucz: "ua|stopka" },
    h("p", { klasa: "assistant-settings-stan", klucz: "ua|stan", rola: "status", "data-ustawienia": "stan", "data-rodzaj": SETTINGS.message ? SETTINGS.message.rodzaj : null }, SETTINGS.message ? SETTINGS.message.tekst : ""),
    h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "ua|zamknij-stopka", onclick: ustawieniaAsystentaZamknij }, SETTINGS_LABELS.close));
  settingsDialog.setAttribute("aria-busy", SETTINGS.busy || settingsData.state === "loading" ? "true" : "false");
  uzgodnijZawartosc(settingsDialog, [h("div", { klasa: "window-wnetrze", klucz: "ua|wnetrze" }, naglowek, zakladki, panel, stopka)]);
}

function settingsTab(nazwa, fokus) {
  SETTINGS.tab = nazwa;
  assistantSettingsDraw();
  if (nazwa === "mikrofon") settingsLoadDevices();
  if (nazwa === "diagnoza") settingsDiagnosis.reload();
  if (fokus) settingsDialog.querySelector('[data-zakladka="' + nazwa + '"]').focus();
}

function settingsTabKeys(e) {
  const nazwy = SETTINGS_TABS.map(([n]) => n);
  const i = nazwy.indexOf(SETTINGS.tab);
  const cel = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: nazwy.length - 1 }[e.key];
  if (cel === undefined || !e.target.matches('[role="tab"]')) return;
  e.preventDefault();
  settingsTab(nazwy[(cel + nazwy.length) % nazwy.length], true);
}

function settingsContent() {
  if (SETTINGS.tab === "mikrofon") return settingsMic();
  if (SETTINGS.tab === "diagnoza") return settingsDiagnosisView();
  const wybor = { historia: settingsHistory, glos: settingsVoice, model: settingsModel }[SETTINGS.tab];
  if (SETTINGS.tab === "instrukcja") return resourceView(settingsInstruction, { key: "ua-instrukcja", what: "instrukcję", height: 240, render: settingsInstructionView });
  return resourceView(settingsData, { key: "ua-ustawienia", what: "ustawienia", height: 240, render: wybor });
}

export function ustawieniaAsystentaUruchom() {
  settingsDialog.addEventListener("cancel", (e) => { if (SETTINGS.busy) e.preventDefault(); });
  settingsDialog.addEventListener("close", () => {
    settingsStopListening();
    SETTINGS.preview = null;
    SETTINGS.message = null;
    for (const key of SETTINGS_FORMS) { unregisterLeaveGuard(key); dropForm(key); }
    SETTINGS.instructionForm = null;
    const zrodlo = SETTINGS.source;
    SETTINGS.source = null;
    if (zrodlo && zrodlo.isConnected && zrodlo.getClientRects().length) zrodlo.focus();
  });
  // Klocki widoków rysują stronę pod oknem, więc po zdarzeniach pól, kliknięciach i zamknięciu okna potwierdzenia okno ustawień rysuje się samo.
  const redraw = () => queueMicrotask(() => { if (settingsDialog.open) assistantSettingsDraw(); });
  // Zdarzenie „input” pól wyboru i przełączników poprzedza „change”, na którym klocek zapisuje wartość, więc rysowanie między nimi cofnęłoby wybór; dla nich rysuje „change”.
  for (const type of ["input", "change", "focusout"]) settingsDialog.addEventListener(type, (e) => {
    if (!(e.target instanceof Element) || e.target.closest(".action-menu")) return;
    if (type === "input" && !e.target.matches("textarea, input:not([type=checkbox]):not([type=radio])")) return;
    redraw();
  });
  // Kliknięcie rysuje okno tylko na pasku formularza („Przywróć wartości”) i pasku zbiorczym tabeli; menu „Więcej ▾” zamyka się przy każdym rysowaniu, więc inne kliknięcia go nie rysują.
  settingsDialog.addEventListener("click", (e) => { if (e.target instanceof Element && e.target.closest(".form-actions, .data-table-bulk")) redraw(); });
  id("okno-potwierdzenia").addEventListener("close", () => setTimeout(() => { if (settingsDialog.open) assistantSettingsDraw(); }, 0));
  // Ustawienia mikrofonu zmienione w innej karcie obowiązują także tutaj.
  window.addEventListener("storage", (e) => { if (e.key === SETTINGS_MIC_KEY) SETTINGS.mic = null; });
  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
    navigator.mediaDevices.addEventListener("devicechange", () => { if (settingsDialog.open) settingsLoadDevices(); });
  }
}

/* --- dyktowanie do pola (jak useDyktowanie.ts w Nexusie): nagranie, rozpoznanie tym samym engine co rozmowa, tekst do poprawienia przed wysłaniem --- */
function asystUstawDyktowanie(stan) {
  ASYST.dyktowanie.stan = stan;
  asystRysujSterowanie();
}

function asystZwolnijDyktowanie() {
  const d = ASYST.dyktowanie;
  if (d.strumien) d.strumien.getTracks().forEach((sciezka) => sciezka.stop());
  d.strumien = null;
  d.nagrywarka = null;
}

async function asystPrzelaczDyktowanie(pole) {
  const d = ASYST.dyktowanie;
  if (d.stan === "nagrywanie") { d.nagrywarka.stop(); return; }
  if (d.stan !== "bezczynne" || ASYST.glos.aktywna || !asystMikrofonMozliwy()) return;
  d.pole = pole;
  // Do chwili zgody na mikrofon stan nie jest „bezczynne”: drugie kliknięcie nie otwiera drugiego strumienia, którego nikt by nie zwolnił.
  asystUstawDyktowanie("start");
  let strumien;
  try {
    strumien = await navigator.mediaDevices.getUserMedia({ audio: ustawieniaAsystentaAudio({ echoCancellation: true, noiseSuppression: true }) });
  } catch (blad) {
    if (d.stan === "start") asystUstawDyktowanie("bezczynne");
    powiadom(asystBladMikrofonu(blad), "blad");
    return;
  }
  // Dyktowanie anulowano (zmiana strony, wylogowanie), zanim przeglądarka oddała mikrofon.
  if (d.stan !== "start") { strumien.getTracks().forEach((sciezka) => sciezka.stop()); return; }
  d.strumien = strumien;
  const typ = asystTypNagrania();
  const nagrywarka = new MediaRecorder(d.strumien, typ ? { mimeType: typ } : undefined);
  d.kawalki = [];
  nagrywarka.ondataavailable = (e) => { if (e.data && e.data.size) d.kawalki.push(e.data); };
  nagrywarka.onstop = async () => {
    const nagranie = new Blob(d.kawalki, { type: typ || "audio/webm" });
    asystZwolnijDyktowanie();
    // Stuknięcie zamiast wypowiedzi: nie ma czego rozpoznawać.
    if (nagranie.size < ASYST_DYKTOWANIE_MIN_B) { asystUstawDyktowanie("bezczynne"); return; }
    asystUstawDyktowanie("rozpoznawanie");
    d.kontroler = new AbortController();
    try {
      const tekst = await asystRozpoznaj(nagranie, d.kontroler);
      if (tekst) asystWstawTekst(d.pole, tekst);
      else powiadom("Nic nie usłyszałem — spróbuj jeszcze raz.", "info");
    } catch (blad) {
      if (!(blad && blad.name === "AbortError")) powiadom(blad && blad.komunikatAsystenta ? blad.message : "Nie udało się rozpoznać wypowiedzi.", "blad");
    }
    d.kontroler = null;
    asystUstawDyktowanie("bezczynne");
  };
  d.nagrywarka = nagrywarka;
  nagrywarka.start();
  asystUstawDyktowanie("nagrywanie");
}

export function asystAnulujDyktowanie() {
  const d = ASYST.dyktowanie;
  if (d.kontroler) d.kontroler.abort();
  if (d.nagrywarka && d.nagrywarka.state !== "inactive") { d.nagrywarka.onstop = null; try { d.nagrywarka.stop(); } catch (_) { /* już zatrzymana */ } }
  asystZwolnijDyktowanie();
  if (d.stan !== "bezczynne") asystUstawDyktowanie("bezczynne");
}

/* Tekst z dyktowania i zaznaczenia ekranu dopisuje się do tego, co już jest w polu. */
function asystWstawTekst(pole, tekst) {
  if (!pole) return;
  pole.value = (pole.value.trim() ? pole.value.replace(/\s*$/, " ") : "") + tekst;
  pole.dispatchEvent(new Event("input"));
  pole.focus();
}

/* --- załączniki: pliki wysyłane do katalogu rozmowy na serwerze, asystent czyta je narzędziem Read --- */
function asystRozszerzenie(nazwa) {
  const kropka = nazwa.lastIndexOf(".");
  return kropka > 0 ? nazwa.slice(kropka + 1).toLowerCase() : "";
}

function asystSprawdzPlik(plik) {
  const rozszerzenie = asystRozszerzenie(plik.name);
  const obraz = ASYST_ZALACZNIKI.obrazy.includes(rozszerzenie);
  if (!obraz && !ASYST_ZALACZNIKI.tekst.includes(rozszerzenie)) return ASYST_BLEDY["zalacznik-niedozwolony"];
  if (plik.size === 0) return "Plik „" + plik.name + "” jest pusty.";
  if (plik.size > (obraz ? ASYST_ZALACZNIKI.obrazMaksB : ASYST_ZALACZNIKI.tekstMaksB)) return ASYST_BLEDY["zalacznik-za-duzy"];
  return "";
}

async function asystDolaczPliki(pliki) {
  for (const plik of Array.from(pliki)) {
    if (ASYST.zalaczniki.length >= ASYST_ZALACZNIKI.maksSztuk) { powiadom("Do jednego pytania można dołączyć najwyżej " + ASYST_ZALACZNIKI.maksSztuk + " plików.", "info"); break; }
    const blad = asystSprawdzPlik(plik);
    if (blad) { powiadom(blad, "blad"); continue; }
    const wpis = { nazwa: plik.name, stan: "wysyla", serwerowa: "" };
    ASYST.zalaczniki.push(wpis);
    asystRysujZalaczniki();
    try {
      const adres = "/api/asystent/plik?nazwa=" + encodeURIComponent(plik.name) + (ASYST.rozmowa ? "&rozmowa=" + ASYST.rozmowa : "");
      const odp = await asystZadanie(adres, undefined, { surowe: plik, naglowki: { "Content-Type": plik.type || "application/octet-stream" } });
      if (!odp.ok) { const b = await asystBlad(odp); throw Object.assign(new Error(b.komunikat), { komunikatAsystenta: true }); }
      const dane = await odp.json();
      asystZapamietajRozmowe(dane.rozmowa);
      Object.assign(wpis, { stan: "gotowy", serwerowa: dane.nazwa });
    } catch (b) {
      ASYST.zalaczniki = ASYST.zalaczniki.filter((z) => z !== wpis);
      powiadom(b && b.komunikatAsystenta ? b.message : "Nie udało się wysłać pliku „" + plik.name + "”. Sprawdź połączenie i spróbuj jeszcze raz.", "blad");
    }
    asystRysujZalaczniki();
  }
}

function asystUsunZalacznik(wpis) {
  ASYST.zalaczniki = ASYST.zalaczniki.filter((z) => z !== wpis);
  asystRysujZalaczniki();
}

export function asystRysujZalaczniki() {
  for (const miejsce of document.querySelectorAll("[data-asystent-zalaczniki]")) {
    miejsce.hidden = ASYST.zalaczniki.length === 0;
    miejsce.replaceChildren(...ASYST.zalaczniki.map((z) => h("span", { klasa: "assistant-zalacznik", "data-zalacznik": "", "data-stan": z.stan },
      h("span", { klasa: "assistant-zalacznik-nazwa", "data-zalacznik-nazwa": "" }, z.stan === "wysyla" ? z.nazwa + " (wysyłam…)" : z.nazwa),
      h("button", { type: "button", etykieta: "Usuń załącznik " + z.nazwa, opis: "Usuwa plik z tego pytania.", onclick: () => asystUsunZalacznik(z) }, ikona("zamknij")))));
  }
  asystOdswiezPrzyciskWyslij();
}

/* --- pasek i okno: przeciąganie, menu „+”, klawiatura --- */

/* Przeciąganie okna za dowolne miejsce uchwytu poza elementami z `pomin`; ruch dalej niż kilka pikseli to przeciąganie i wtedy kliknięcie na końcu jest połykane. */
function asystPrzygotujPrzeciaganie(uchwyt, opcje) {
  const okno = id("asystent-okno");
  let stan = null;
  const ruch = (e) => {
    if (!stan || e.pointerId !== stan.wskaznik) return;
    const dx = e.clientX - stan.x0;
    const dy = e.clientY - stan.y0;
    if (!stan.przesuniety && Math.hypot(dx, dy) > ASYST_GLOS.ruchPx) {
      stan.przesuniety = true;
      okno.classList.add("assistant-przeciaganie");
    }
    if (stan.przesuniety) asystPrzesunOkno({ x: stan.poz0.x + dx, y: stan.poz0.y + dy }, false);
  };
  const zakoncz = (e) => {
    if (!stan || e.pointerId !== stan.wskaznik) return;
    const s = stan;
    stan = null;
    document.removeEventListener("pointermove", ruch);
    document.removeEventListener("pointerup", zakoncz);
    document.removeEventListener("pointercancel", zakoncz);
    okno.classList.remove("assistant-przeciaganie");
    if (!s.przesuniety) return;
    // Puszczenie po przeciągnięciu nie jest kliknięciem przycisku, za który chwycono.
    const pomin = (zdarzenie) => { zdarzenie.preventDefault(); zdarzenie.stopPropagation(); };
    document.addEventListener("click", pomin, { capture: true, once: true });
    setTimeout(() => document.removeEventListener("click", pomin, true), 0);
    asystZapiszUstawienia();
  };
  uchwyt.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || (opcje.pomin && e.target.closest(opcje.pomin)) || asystPelnaSzerokosc()) return;
    stan = { x0: e.clientX, y0: e.clientY, poz0: asystPolozenieBiezace(), przesuniety: false, wskaznik: e.pointerId };
    document.addEventListener("pointermove", ruch);
    document.addEventListener("pointerup", zakoncz);
    document.addEventListener("pointercancel", zakoncz);
  });
}

/* Przesuwanie z klawiatury: Shift ze strzałkami na pasku, pigułce i przycisku „Przesuń”; w polu tekstowym Shift ze strzałkami zaznacza tekst, więc tam nie działa. */
function asystPrzesunKlawiatura(e) {
  if (e.target.closest && e.target.closest("textarea, select")) return false;
  const krok = ASYST_KROK_PRZESUNIECIA;
  const kroki = { ArrowLeft: [-krok, 0], ArrowRight: [krok, 0], ArrowUp: [0, -krok], ArrowDown: [0, krok] }[e.key];
  if (!kroki || !e.shiftKey) return false;
  e.preventDefault();
  const p = asystPolozenieBiezace();
  asystPrzesunOkno({ x: p.x + kroki[0], y: p.y + kroki[1] }, true);
  return true;
}

export function asystZamknijMenu() {
  if (!ASYST.menuPole) return;
  ASYST.menuPole = null;
  for (const menu of document.querySelectorAll("[data-asystent-menu]")) menu.hidden = true;
  for (const przycisk of document.querySelectorAll("[data-asystent-plus]")) przycisk.setAttribute("aria-expanded", "false");
}

function asystZaznaczenieEkranu() {
  return (window.getSelection ? String(window.getSelection()).trim() : "") || ASYST.zaznaczenie;
}

function asystWstawZaznaczenie(pole) {
  const zaznaczenie = asystZaznaczenieEkranu();
  if (!zaznaczenie) return;
  const cytat = asystSkroc(zamaskujTekst(zaznaczenie), ASYST_LIMITY.zaznaczenie).split("\n").map((w) => "> " + w).join("\n");
  asystWstawTekst(pole, (pole.value.trim() ? "\n" : "") + cytat + "\n");
}

function asystOtworzMenu(przycisk, nazwaPola) {
  const otwarte = ASYST.menuPole === nazwaPola;
  asystZamknijMenu();
  if (otwarte) return;
  const menu = przycisk.parentElement.querySelector("[data-asystent-menu]");
  menu.hidden = false;
  przycisk.setAttribute("aria-expanded", "true");
  ASYST.menuPole = nazwaPola;
  const zaznaczenie = menu.querySelector("[data-asystent-menu-zaznaczenie]");
  if (zaznaczenie) zaznaczenie.disabled = !asystZaznaczenieEkranu();
  const pierwszy = menu.querySelector("button:not(:disabled)");
  if (pierwszy) pierwszy.focus();
}

/* Przycisk „+” z menu funkcji dodatkowych: w pasku komplet, w panelu tylko załączniki. */
function asystBudujPlus(nazwaPola, pole, pelne) {
  const przycisk = h("button", { type: "button", klasa: nazwaPola === "pasek" ? "assistant-pasek-przycisk" : "button-ikona assistant-przycisk-ikona assistant-ikona", "data-asystent-plus": "",
    "aria-haspopup": "menu", "aria-expanded": "false", etykieta: "Dodatkowe funkcje", opis: "Menu: dołącz plik albo zaznaczenie z ekranu" + (pelne ? ", nowa rozmowa, panel boczny, zwinięcie paska, pasek na wierzchu i ustawienia asystenta." : "."),
    onclick: () => asystOtworzMenu(przycisk, nazwaPola) }, ikona("plus"));
  const pozycje = [
    ["zalacznik", "Dołącz plik", "Wysyła obraz albo plik tekstowy (np. log, JSON, YAML) do tej rozmowy; asystent przeczyta go przy następnym pytaniu.", () => id("asystent-plik-wejscie").click(), {}],
    ["zaznaczenie", "Dołącz zaznaczenie z ekranu", "Wstawia do pola jako cytat tekst, który zaznaczyłeś na stronie.", () => asystWstawZaznaczenie(pole()), { "data-asystent-menu-zaznaczenie": "" }],
  ];
  if (pelne) {
    pozycje.push(
      ["nowa", "Nowa rozmowa", "Czyści rozmowę i załączniki; asystent nie pamięta wtedy wcześniejszych pytań.", asystNowaRozmowa, {}],
      ["panel", "Otwórz panel", "Otwiera panel boczny z pełną historią rozmowy.", () => asystZmienWidok("panel", true), {}],
      ["szewron", "Zwiń pasek", "Zostawia małą pigułkę z przyciskiem pola i rozmowy głosowej.", () => asystZwinPasek(true, true), {}],
      ["na-wierzchu", "Pasek na wierzchu", PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz, { "data-pasek-wierzch-menu": "", "aria-keyshortcuts": "Control+Alt+P" }],
      ["ustawienia", "Ustawienia asystenta", "Historia rozmów i pamięć, głos, mikrofon i instrukcja systemowa asystenta.", () => ustawieniaAsystentaOtworz(null, przycisk), { "aria-haspopup": "dialog" }],
    );
  }
  const menu = h("div", { klasa: "assistant-menu", rola: "menu", "data-asystent-menu": "", "aria-label": "Dodatkowe funkcje asystenta", hidden: true,
    onkeydown: (e) => {
      const aktywne = Array.from(menu.querySelectorAll("button:not(:disabled)"));
      const i = aktywne.indexOf(document.activeElement);
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); asystZamknijMenu(); przycisk.focus(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); aktywne[(i + 1) % aktywne.length].focus(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); aktywne[(i - 1 + aktywne.length) % aktywne.length].focus(); }
      else if (e.key === "Tab") asystZamknijMenu();
    } },
  pozycje.map(([ikonka, etykieta, opis, akcja, atrybuty]) => h("button", Object.assign({ type: "button", rola: "menuitem", opis, onclick: () => { asystZamknijMenu(); akcja(); } }, atrybuty), ikona(ikonka), etykieta)));
  return h("div", { klasa: "assistant-menu-opakowanie" }, przycisk, menu);
}

function asystPrzygotujPole(pole, wyslij) {
  const dopasuj = () => { pole.style.height = "auto"; pole.style.height = Math.min(pole.scrollHeight, 140) + "px"; asystOdswiezPrzyciskWyslij(); };
  pole.addEventListener("input", dopasuj);
  pole.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); wyslij(); }
  });
}

/* Wysłanie z paska: odpowiedź płynie do panelu bocznego (ma historię, kroki pracy i przyciski napraw), więc panel otwiera się sam. */
async function asystWyslijZPaska() {
  const pole = id("asystent-pole-pasek");
  const tresc = pole.value.trim();
  if (!asystMoznaWyslac(tresc)) return;
  pole.value = "";
  pole.style.height = "auto";
  asystZmienWidok("panel", true);
  await asystWyslij(tresc, { glos: false });
}

async function asystWyslijZPanelu() {
  const pole = id("asystent-pole");
  const tresc = pole.value.trim();
  if (!asystMoznaWyslac(tresc)) return;
  pole.value = "";
  pole.style.height = "auto";
  await asystWyslij(tresc, { glos: false });
}

/* --- panel: zmiana szerokości i budowa --- */
export function asystUstawSzerokosc(szerokosc, zapisz) {
  const maks = Math.min(ASYST_SZEROKOSC.max, Math.round(window.innerWidth * 0.6));
  ASYST.szerokosc = zakres(Math.round(szerokosc), ASYST_SZEROKOSC.min, Math.max(ASYST_SZEROKOSC.min, maks));
  document.documentElement.style.setProperty("--asystent-szerokosc", ASYST.szerokosc + "px");
  const uchwyt = id("asystent-uchwyt");
  uchwyt.setAttribute("aria-valuenow", String(ASYST.szerokosc));
  uchwyt.setAttribute("aria-valuemax", String(Math.max(ASYST_SZEROKOSC.min, maks)));
  if (zapisz) asystZapiszUstawienia();
}

function asystPrzygotujUchwyt() {
  const uchwyt = id("asystent-uchwyt");
  uchwyt.setAttribute("aria-valuemin", String(ASYST_SZEROKOSC.min));
  let start = null;
  uchwyt.addEventListener("pointerdown", (e) => {
    start = { x: e.clientX, szerokosc: ASYST.szerokosc };
    uchwyt.setPointerCapture(e.pointerId);
    document.body.classList.add("assistant-zmiana-szerokosci");
  });
  uchwyt.addEventListener("pointermove", (e) => { if (start) asystUstawSzerokosc(start.szerokosc + (start.x - e.clientX), false); });
  const koniec = () => { if (!start) return; start = null; document.body.classList.remove("assistant-zmiana-szerokosci"); asystZapiszUstawienia(); };
  uchwyt.addEventListener("pointerup", koniec);
  uchwyt.addEventListener("pointercancel", koniec);
  uchwyt.addEventListener("keydown", (e) => {
    const zmiana = { ArrowLeft: 24, ArrowRight: -24, Home: ASYST_SZEROKOSC.min - ASYST.szerokosc, End: ASYST_SZEROKOSC.max - ASYST.szerokosc }[e.key];
    if (zmiana === undefined) return;
    e.preventDefault();
    asystUstawSzerokosc(ASYST.szerokosc + zmiana, true);
  });
}

function asystPrzyciskIkona(nazwa, etykieta, opis, onclick, atrybuty) {
  return h("button", Object.assign({ type: "button", klasa: "button-ikona assistant-przycisk-ikona assistant-ikona", etykieta, opis, onclick }, atrybuty || {}), ikona(nazwa));
}

export function asystBudujPanel() {
  const panel = id("asystent-panel");
  const pole = h("textarea", { id: "asystent-pole", rows: "1", maxlength: String(ASYST_LIMITY.pytanie), placeholder: "Zapytaj o stan serwerów…", enterkeyhint: "send", "aria-label": "Pytanie do asystenta" });
  panel.replaceChildren(
    h("div", { klasa: "assistant-uchwyt", id: "asystent-uchwyt", rola: "separator", "aria-orientation": "vertical", tabindex: "0", etykieta: "Szerokość panelu asystenta",
      "aria-valuenow": String(ASYST.szerokosc), opis: "Przeciągnij, żeby zmienić szerokość panelu. Na klawiaturze użyj strzałek w lewo i w prawo." }),
    h("div", { klasa: "assistant-naglowek" },
      h("div", { klasa: "assistant-tytuly" }, h("h2", { id: "asystent-tytul" }, "Asystent"), h("p", { klasa: "assistant-konto", id: "asystent-konto", tabindex: "0" })),
      h("div", { klasa: "assistant-narzedzia" },
        asystPrzyciskIkona("nowa", "Nowa rozmowa", "Czyści rozmowę i zaczyna od początku. Asystent nie pamięta wtedy wcześniejszych pytań.", asystNowaRozmowa),
        asystPrzyciskIkona("fala", "Rozmowa głosowa", "Chowa panel, otwiera małe okno z rozmową głosową i podglądem tego, co asystent widzi na ekranie, i od razu włącza mikrofon. Historia zostaje w panelu.", asystPrzelaczRozmoweGlosowa, { "data-asystent-tryb-glosowy": "", hidden: true }),
        asystPrzyciskIkona("zamknij", "Zamknij panel", "Chowa panel i zostawia pływający pasek asystenta. Rozmowa zostaje do wylogowania.", () => asystZmienWidok("pasek", true)))),
    h("div", { klasa: "assistant-rozmowa", id: "asystent-rozmowa", rola: "log", "aria-live": "polite", "aria-label": "Rozmowa z asystentem", tabindex: "0" }),
    h("form", { klasa: "assistant-formularz", id: "asystent-formularz", novalidate: true, autocomplete: "off" },
      h("div", { klasa: "assistant-zalaczniki", "data-asystent-zalaczniki": "", hidden: true }),
      h("div", { klasa: "assistant-pole-wiersz" }, asystBudujPlus("panel", () => pole, false), pole),
      h("div", { klasa: "assistant-przyciski" },
        h("button", { type: "button", klasa: "button-ikona assistant-przycisk-ikona assistant-ikona", "data-asystent-dyktuj": "", etykieta: "Dyktuj pytanie", hidden: true, onclick: () => asystPrzelaczDyktowanie(pole) }, ikona("mikrofon")),
        h("button", { type: "button", klasa: "button window-przycisk button-obrys", "data-asystent-zatrzymaj": "", hidden: true, "aria-disabled": "true", onclick: asystZatrzymajOdpowiedz, opis: "Przerywa odpowiedź asystenta. To, co zdążył napisać, zostaje." }, ikona("stop"), "Zatrzymaj"),
        h("button", { type: "submit", klasa: "button window-przycisk", "data-asystent-wyslij": "", opis: "Wysyła pytanie razem z opisem tego, co masz teraz na ekranie. Enter wysyła, Shift+Enter dodaje nowy wiersz." }, ikona("wyslij"), "Wyślij"))));
  asystPrzygotujPole(pole, asystWyslijZPanelu);
  id("asystent-formularz").addEventListener("submit", (e) => { e.preventDefault(); asystWyslijZPanelu(); });
  asystPrzygotujUchwyt();
  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !ASYST.menuPole && !document.querySelector("dialog[open]")) { e.preventDefault(); asystZmienWidok("pasek", true); }
  });
}

/* Pasek: jedna pływająca forma (ciemna pigułka). Rozwinięty ma uchwyt, menu „+”, pole pytania, dyktowanie, wysłanie i rozmowę głosową; zwinięty to pigułka z przyciskiem pola i rozmowy głosowej. */
function asystBudujPasek() {
  const pole = h("textarea", { id: "asystent-pole-pasek", rows: "1", maxlength: String(ASYST_LIMITY.pytanie), placeholder: "Napisz do asystenta…", enterkeyhint: "send", "aria-label": "Pytanie do asystenta" });
  const przyciskGlosu = (atrybuty) => h("button", Object.assign({ type: "button", klasa: "assistant-pasek-przycisk assistant-glos", "data-asystent-glos": "", etykieta: "Rozmowa głosowa", "aria-keyshortcuts": "Control+Shift+Space", hidden: true, onclick: asystPrzelaczRozmoweGlosowa }, atrybuty || {}), ikona("fala"));
  const przyciskWyciszenia = () => h("button", { type: "button", klasa: "assistant-pasek-przycisk", "data-asystent-wycisz": "", etykieta: "Wycisz mikrofon", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", hidden: true, onclick: asystPrzelaczWyciszenie }, ikona("mikrofon-wyciszony"));
  const pasek = h("div", { klasa: "assistant-pasek", id: "asystent-pasek", rola: "group", "aria-label": "Pasek asystenta", hidden: true },
    h("div", { klasa: "assistant-zalaczniki", "data-asystent-zalaczniki": "", hidden: true }),
    h("div", { klasa: "assistant-pasek-wiersz" },
      h("button", { type: "button", klasa: "assistant-pasek-przycisk", "data-asystent-przesun": "", etykieta: "Przesuń pasek", opis: "Przeciągnij pasek albo naciśnij Shift ze strzałkami, żeby go przesunąć.", "aria-keyshortcuts": "Shift+ArrowLeft Shift+ArrowRight Shift+ArrowUp Shift+ArrowDown" }, ikona("przesun")),
      asystBudujPlus("pasek", () => pole, true),
      pole,
      h("button", { type: "button", klasa: "assistant-pasek-przycisk", "data-asystent-dyktuj": "", etykieta: "Dyktuj pytanie", hidden: true, onclick: () => asystPrzelaczDyktowanie(pole) }, ikona("mikrofon")),
      h("button", { type: "button", klasa: "assistant-pasek-przycisk", id: "asystent-wyslij-pasek", "data-asystent-wyslij-pasek": "", etykieta: "Wyślij pytanie", opis: "Wysyła pytanie razem z opisem ekranu; odpowiedź pojawia się w panelu bocznym. Enter wysyła, Shift+Enter dodaje nowy wiersz.", hidden: true, onclick: asystWyslijZPaska }, ikona("wyslij")),
      h("span", { klasa: "assistant-pasek-linia", "aria-hidden": "true" }),
      przyciskGlosu(),
      przyciskWyciszenia()));
  const zwiniety = h("div", { klasa: "assistant-pasek-zwiniety", id: "asystent-pasek-zwiniety", rola: "group", "aria-label": "Asystent", hidden: true },
    h("button", { type: "button", klasa: "assistant-pasek-przycisk", id: "asystent-pasek-rozwin", etykieta: "Napisz do asystenta", opis: "Rozwija pasek z polem pytania. Przeciągnij, żeby przesunąć pigułkę.", onclick: () => asystZwinPasek(false, true) }, ikona("nowa")),
    h("span", { klasa: "assistant-pasek-linia", "aria-hidden": "true" }),
    przyciskGlosu(),
    przyciskWyciszenia());
  asystPrzygotujPole(pole, asystWyslijZPaska);
  for (const element of [pasek, zwiniety]) {
    asystPrzygotujPrzeciaganie(element, { pomin: "textarea, .assistant-menu" });
    element.addEventListener("keydown", asystPrzesunKlawiatura);
  }
  pasek.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && ASYST.menuPole) { e.preventDefault(); const plus = pasek.querySelector("[data-asystent-plus]"); asystZamknijMenu(); plus.focus(); }
  });
  return [pasek, zwiniety];
}

export function asystBudujOkno() {
  const okno = id("asystent-okno");
  const [pasek, zwiniety] = asystBudujPasek();
  const przesun = h("button", { type: "button", klasa: "button-ikona assistant-przycisk-ikona", "data-asystent-przesun": "", etykieta: "Przesuń okno",
    opis: "Przeciągnij nagłówek okna albo naciśnij Shift ze strzałkami, żeby je przesunąć. „Przypnij w rogu” przenosi okno do rogu ekranu.",
    onkeydown: (e) => { asystPrzesunKlawiatura(e); } }, ikona("przesun"));
  const naglowekKarty = h("div", { klasa: "assistant-karta-naglowek", id: "asystent-karta-naglowek" },
    przesun,
    h("h2", { id: "asystent-okno-tytul" }, "Asystent głosowy"),
    asystPrzyciskIkona("przypnij", "Przypnij w rogu", "Przenosi okno do kolejnego rogu ekranu: prawy dolny, lewy dolny, lewy górny, prawy górny.", asystPrzypnijWRogu, { "data-asystent-przypnij": "" }),
    asystPrzyciskIkona("na-wierzchu", "Pasek na wierzchu", PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz, { "data-pasek-wierzch-przycisk": "", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+P" }),
    asystPrzyciskIkona("szewron", "Pokaż szczegóły", "", asystPrzelaczSzczegolyPaska, { id: "asystent-przelacznik-szczegolow", klasa: "button-ikona assistant-przycisk-ikona assistant-ikona assistant-przelacznik-szczegolow", "aria-expanded": "false", "aria-controls": "asystent-szczegoly" }),
    asystPrzyciskIkona("szewron-podwojny", "Powiększ zapis rozmowy", "Rozciąga okno i zapis rozmowy na większą część ekranu, żeby wygodnie czytać odpowiedzi; drugie kliknięcie wraca do zwykłego rozmiaru.", asystPrzelaczZapisDuzy, { id: "asystent-przelacznik-zapisu", "aria-pressed": "false" }),
    asystPrzyciskIkona("panel", "Panel boczny", "Wraca do panelu z rozmową tekstową i pełną historią.", asystPrzelaczTryb),
    asystPrzyciskIkona("zamknij", "Zwiń do paska", "Chowa okno i zostawia pływający pasek; rozmowa głosowa trwa dalej. Escape robi to samo (w czasie czytania odpowiedzi najpierw je przerywa).", () => asystZmienWidok("pasek", true)));
  okno.replaceChildren(
    pasek,
    zwiniety,
    h("div", { klasa: "assistant-karta", id: "asystent-karta", rola: "dialog", "aria-modal": "false", "aria-labelledby": "asystent-okno-tytul", tabindex: "-1", hidden: true },
      naglowekKarty,
      h("div", { klasa: "assistant-sterowanie" },
        h("div", { klasa: "assistant-wskaznik assistant-glos", id: "asystent-wskaznik", "aria-hidden": "true" }, ikona("fala")),
        h("p", { klasa: "assistant-stan-tekst", id: "asystent-stan-tekst" }, "Gotowy"),
        h("button", { type: "button", klasa: "button-ikona assistant-przycisk-ikona assistant-glos", id: "asystent-glos-okna", "data-asystent-glos": "", etykieta: "Rozmowa głosowa", "aria-keyshortcuts": "Control+Shift+Space", hidden: true, onclick: asystPrzelaczRozmoweGlosowa }, ikona("mikrofon")),
        h("button", { type: "button", klasa: "button-ikona assistant-przycisk-ikona", id: "asystent-wycisz-okna", "data-asystent-wycisz": "", etykieta: "Wycisz mikrofon", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", hidden: true, onclick: asystPrzelaczWyciszenie }, ikona("mikrofon-wyciszony")),
        h("button", { type: "button", klasa: "button-ikona assistant-przycisk-ikona", "data-asystent-stop": "", disabled: true, etykieta: "Zatrzymaj odpowiedź", onclick: asystZatrzymajRozmowe,
          opis: "Przerywa przetwarzanie pytania albo czytanie odpowiedzi; rozmowa głosowa trwa i mikrofon słucha dalej." }, ikona("stop"))),
      h("div", { klasa: "assistant-zacznij-glos", id: "asystent-zacznij-glos-wiersz", hidden: true },
        h("p", null, "Przeglądarka włącza mikrofon i dźwięk dopiero po kliknięciu."),
        h("button", { type: "button", klasa: "button window-przycisk", id: "asystent-zacznij-glos", onclick: asystZacznijPoGescie }, ikona("mikrofon"), "Zacznij rozmowę głosową")),
      h("div", { klasa: "assistant-glos-wybor", id: "asystent-glos-wybor-wiersz", hidden: true },
        h("label", { for: "asystent-glos-wybor" }, "Głos"),
        h("select", { id: "asystent-glos-wybor", etykieta: "Głos asystenta", opis: "Głos, którym asystent czyta odpowiedzi (Google Chirp 3 HD; wybór zapamiętuje ta przeglądarka).",
          onchange: (e) => asystZapamietajGlos(e.target.value) })),
      h("div", { klasa: "assistant-szczegoly", id: "asystent-szczegoly" },
        h("div", { klasa: "assistant-transkrypcja", id: "asystent-transkrypcja", rola: "region", etykieta: "Ostatnie pytanie i odpowiedź", tabindex: "0" }),
        h("details", { klasa: "assistant-kontekst", open: true },
          h("summary", null, "Kontekst"),
          h("dl", { id: "asystent-kontekst-lista" })))));
  asystPrzygotujPrzeciaganie(id("asystent-karta-naglowek"), { pomin: "button:not([data-asystent-przesun])" });
  // Wysokość okna zmienia się, gdy dochodzi lista głosów albo transkrypcja, więc położenie liczy się od nowa.
  new ResizeObserver(() => asystUmiescOkno()).observe(okno);
  asystRysujSzczegolyPaska();
  asystRysujTranskrypcje();
  okno.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !id("asystent-karta").hidden && !document.querySelector("dialog[open]")) { e.preventDefault(); asystZmienWidok("pasek", true); }
  });
  const plik = id("asystent-plik-wejscie");
  plik.setAttribute("accept", ASYST_ZALACZNIKI.obrazy.concat(ASYST_ZALACZNIKI.tekst).map((r) => "." + r).join(","));
  plik.addEventListener("change", () => { const pliki = Array.from(plik.files); plik.value = ""; asystDolaczPliki(pliki); });
  document.addEventListener("pointerdown", (e) => { if (ASYST.menuPole && !(e.target.closest && e.target.closest(".assistant-menu-opakowanie"))) asystZamknijMenu(); }, true);
}

/* Podgląd kontekstu odświeża się po zmianie widoku, zaznaczenia i otwartych okien; zaznaczenie jest zapamiętywane, bo wpisanie pytania kasuje je na stronie. */
export function asystSledzZmianyKontekstu() {
  document.addEventListener("selectionchange", () => {
    const wybor = window.getSelection();
    const tekst = String(wybor).trim();
    const wAsystencie = (el) => !!(el && el.closest && el.closest("#asystent-panel, #asystent-okno"));
    if (tekst) {
      const wezel = wybor.anchorNode;
      if (!wAsystencie(wezel && (wezel.nodeType === 1 ? wezel : wezel.parentElement))) ASYST.zaznaczenie = tekst;
    } else if (!wAsystencie(document.activeElement)) {
      ASYST.zaznaczenie = "";
    }
    asystPlanujKontekst();
  });
  window.addEventListener("hashchange", () => { ASYST.zaznaczenie = ""; asystPlanujKontekst(); });
  const obserwator = new MutationObserver(asystPlanujKontekst);
  obserwator.observe(id("widok"), { childList: true, subtree: true, characterData: true });
  obserwator.observe(document.body, { attributes: true, attributeFilter: ["open"], subtree: true });
}

export function asystPoZmianieSesji() {
  if (!ASYST.gotowy) return;
  if (!app.sesja) {
    if (ASYST.kontroler) ASYST.kontroler.abort();
    asystZakonczRozmoweGlosowa();
    asystAnulujDyktowanie();
    pasekWierzchZamknij();
    ustawieniaAsystentaZamknij();
    ASYST.stan = null;
    ASYST.glosy = null;
    // Identyfikator zostaje w przeglądarce: po ponownym zalogowaniu ten sam właściciel wraca do ostatniej rozmowy.
    ASYST.rozmowa = null;
    ASYST.przywrocona = false;
    ASYST.wiadomosci = [];
    ASYST.zalaczniki = [];
    ASYST.konto = null;
    asystRysujZalaczniki();
    asystRysujRozmowe();
    asystUstawWidocznosc();
    return;
  }
  asystPobierzStan();
}
