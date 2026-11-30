// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, tablica } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { LABELS } from "../../common/labels.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource, bindResource } from "../../common/resource-model.js";
import { komunikat } from "../message/message.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../notification/notification.js";
import { section } from "../section/section.js";
import { dataTable } from "../data-table/data-table.js";
import { plakietka } from "../badge/badge.js";
import { jestIos, mozliwaInstalacjaAplikacji, pobierzTelefon, powiadomieniaWPrzegladarce, uruchomionoJakoAplikacje, usunPowiadomieniaUrzadzenia, wlaczPowiadomienia, wyslijProbnePowiadomienie, zainstalujAplikacje } from "./phone.js";

/* ---------- Sekcja „Telefon i powiadomienia” (pakiet na żądanie „profile”) ----------
   Odczyt urządzeń z powiadomieniami to zasób `Resource` (stany ładowania i błędu z „Spróbuj ponownie”), urządzenia to `data-table` (nazwa, od kiedy, ostatnie powiadomienie, działanie „Wyłącz”),
   a włączenie, próba i wyłączenie idą przez okno potwierdzenia. Logika przeglądarki (subskrypcja, odnowienie, instalacja) jest w `phone.js` w programie głównym. */
const PHONE_LABELS = { title: "Telefon i powiadomienia", enable: "Włącz powiadomienia", test: "Wyślij próbne powiadomienie", install: "Zainstaluj aplikację", turnOff: "Wyłącz", name: "Urządzenie", since: "Włączone", last: "Ostatnie", here: "To urządzenie", devices: "Urządzenia z powiadomieniami" };
const PHONE_STATE = { owner: null };
const phoneResource = bindResource(createResource({ source: "manual", isEmpty: () => false }), async () => {
  await pobierzTelefon(true);
  const t = app.telefon;
  if (!t.dane) throw new Error(t.blad || "brak odpowiedzi");
  return t.dane;
}, { onChange: () => odswiezWidok() });

/* Po wylogowaniu `app.telefon` jest nowym obiektem: zasób zaczyna od zera, a nie pokazuje danych poprzedniej sesji. */
function phoneSync() {
  if (PHONE_STATE.owner !== app.telefon) {
    PHONE_STATE.owner = app.telefon;
    Object.assign(phoneResource, { state: "idle", data: null, error: null, fetchedAt: null, requestId: phoneResource.requestId + 1, pending: null });
  }
  if (phoneResource.state === "idle" && app.sesja && app.adres) phoneResource.reload();
}

export function phoneReload() {
  return phoneResource.reload();
}

function phoneButton(id, label, onclick, outline, hint) {
  return h("button", { type: "button", klasa: ["przycisk przycisk-maly", outline && "przycisk-obrys"], "data-akcja": id, klucz: "telefon|" + id, opis: hint, onclick }, label);
}

function phoneSteps() {
  return h("div", { klasa: "telefon-instrukcja", klucz: "telefon|ios" },
    h("p", null, h("strong", null, "Na iPhonie dodaj stronę do ekranu początkowego:")),
    h("ol", { klasa: "phone-kroki", klucz: "telefon|ios-kroki" },
      h("li", null, "W Safari dotknij „Udostępnij”."), h("li", null, "Wybierz „Dodaj do ekranu początkowego”."), h("li", null, "Otwórz „Diagnostyka” z ekranu i włącz powiadomienia tutaj.")));
}

function phoneEnable() {
  confirmAction({
    verb: "Włącz", title: "Włączyć powiadomienia na tym urządzeniu?", target: PHONE_LABELS.title,
    risk: { level: "niskie", reason: "Przeglądarka poprosi o zgodę; powiadomienia dotyczą alarmów." }, reversible: { value: "yes", note: "„" + PHONE_LABELS.turnOff + "” przy urządzeniu na liście wyłącza je z powrotem." },
    preview: [{ label: "Powiadomienia na tym urządzeniu", before: "wyłączone", after: "włączone" }],
    onConfirm: async () => { const wynik = await wlaczPowiadomienia(); if (!wynik.ok) throw new Error(wynik.tekst); },
  }).then((ok) => { if (ok) powiadom("Powiadomienia włączone na tym urządzeniu.", "ok"); phoneReload(); });
}

function phoneTest() {
  let result = "Próbne powiadomienie wysłane.";
  confirmAction({
    verb: "Wyślij", title: "Wysłać próbne powiadomienie?", target: "Wszystkie urządzenia z powiadomieniami",
    risk: { level: "niskie", reason: "Krótkie powiadomienie trafi na każde urządzenie z włączonymi powiadomieniami." }, reversible: { value: "no", note: "Wysłanego powiadomienia nie da się wycofać, ale nic nie zmienia." },
    onConfirm: async () => { result = await wyslijProbnePowiadomienie(); },
  }).then((ok) => { if (ok) powiadom(result, "ok"); phoneReload(); });
}

function phoneRemove(devices) {
  const list = Array.isArray(devices) ? devices : [devices];
  const names = list.map((u) => u.nazwa).join(", ");
  confirmAction({
    verb: PHONE_LABELS.turnOff, title: list.length > 1 ? "Wyłączyć powiadomienia na " + list.length + " urządzeniach?" : "Wyłączyć powiadomienia na urządzeniu?", target: names, danger: true,
    risk: { level: "niskie", reason: "Urządzenie przestanie dostawać powiadomienia o alarmach." }, reversible: { value: "yes", note: "Włączysz je z powrotem na tym urządzeniu przyciskiem „" + PHONE_LABELS.enable + "”." },
    preview: list.map((u) => ({ id: u.id, label: u.nazwa, before: "włączone", after: "wyłączone" })),
    onConfirm: async () => { for (const u of list) await usunPowiadomieniaUrzadzenia(u); },
  }).then((ok) => { if (ok) powiadom(list.length > 1 ? "Powiadomienia wyłączone na wybranych urządzeniach." : "Powiadomienia wyłączone na urządzeniu „" + names + "”.", "ok"); phoneReload(); });
}

async function phoneInstall() {
  if (await zainstalujAplikacje()) powiadom("Aplikacja zainstalowana.", "ok");
}

function phoneTable(devices) {
  const current = app.telefon.biezacy;
  return dataTable({
    key: "telefon-urzadzenia", label: PHONE_LABELS.devices, rows: devices.map((u) => Object.assign({}, u, { id: String(u.id) })), select: true, defaultSort: "p-name", rowLabel: (row) => row.nazwa, emptyText: "Powiadomienia nie są włączone na żadnym urządzeniu.",
    columns: [
      { id: "p-name", label: PHONE_LABELS.name, priority: 1, main: true, sortable: true, value: (row) => row.nazwa, render: (row) => h("span", { klasa: "profil-nazwa" }, row.nazwa, row.id === current ? plakietka("info", PHONE_LABELS.here) : null) },
      { id: "p-added", label: PHONE_LABELS.since, priority: 2, sortable: true, value: (row) => row.dodano || "", render: (row) => dataGodzina(row.dodano) || "—" },
      { id: "p-last", label: PHONE_LABELS.last, priority: 3, sortable: true, value: (row) => row.ostatnio || "", render: (row) => (row.ostatnio ? dataGodzina(row.ostatnio) : "—") },
    ],
    actions: (row) => ({ main: { label: PHONE_LABELS.turnOff, icon: "stop", opis: OPISY.przyciski.usunPowiadomienia, onclick: () => phoneRemove(row) } }),
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", "data-akcja": "phone-remove-selected", klucz: "telefon|usun-zaznaczone", onclick: () => phoneRemove(chosen) }, PHONE_LABELS.turnOff + " zaznaczone"),
  });
}

function phoneData() {
  return app.telefon.dane || phoneResource.data;
}

function phoneBody() {
  const data = phoneData();
  const devices = tablica(data.urzadzenia);
  const expired = tablica(data.wygasle);
  const onIosBrowser = jestIos() && !uruchomionoJakoAplikacje();
  if (!data.dostepne) return [onIosBrowser ? phoneSteps() : null, komunikat("uwaga", "Powiadomienia nie są jeszcze gotowe na serwerze.")];
  return [
    onIosBrowser ? phoneSteps() : null,
    phoneTable(devices),
    expired.length ? komunikat("uwaga", "Wygasły powiadomienia na: " + expired.map((w) => "„" + w.nazwa + "” (" + (dataGodzina(w.kiedy) || "—") + ", kod " + w.status + ")").join(", ")
      + ". Usługa przeglądarki odrzuciła subskrypcję. Otwórz tę stronę na tym urządzeniu: odnowi je sama, a jeśli nie, użyj przycisku „" + PHONE_LABELS.enable + "”.") : null,
    !onIosBrowser && !powiadomieniaWPrzegladarce() ? h("p", { klucz: "telefon|brak-obslugi" }, "Tej przeglądarki nie da się użyć do powiadomień. Otwórz stronę pod adresem https w Chrome, Edge, Firefox albo Safari.") : null,
  ];
}

export function phoneSection() {
  phoneSync();
  const data = phoneData();
  const devices = tablica(data && data.urzadzenia);
  const here = devices.some((u) => u.id === app.telefon.biezacy);
  const onIosBrowser = jestIos() && !uruchomionoJakoAplikacje();
  const canEnable = !!data && !!data.dostepne && powiadomieniaWPrzegladarce() && !here && !onIosBrowser;
  const busy = !!app.telefon.zajete;
  const actions = h("div", { klasa: "telefon-akcje", klucz: "telefon|akcje" },
    canEnable ? phoneButton("phone-enable", busy ? LABELS.working : PHONE_LABELS.enable, phoneEnable, false, OPISY.przyciski.wlaczPowiadomienia) : null,
    devices.length ? phoneButton("phone-test", PHONE_LABELS.test, phoneTest, true, OPISY.przyciski.probnePowiadomienie) : null,
    mozliwaInstalacjaAplikacji() ? phoneButton("phone-install", PHONE_LABELS.install, phoneInstall, true, OPISY.przyciski.zainstalujAplikacje) : null);
  return section({ key: "profil-telefon", title: PHONE_LABELS.title, subtitle: "Urządzenia, na które trafiają powiadomienia o alarmach, i instalacja aplikacji.", actions, resource: phoneResource, render: () => phoneBody(), resourceOptions: { what: "powiadomienia", height: 160 } });
}
