// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { tablica } from "../../common/formatting.js";
import { id } from "../../common/dom-tree.js";
import { powiadom } from "../notification/notification.js";
import { confirmAction } from "../confirm/confirm.js";
import { pobierzTelefon, powiadomieniaWPrzegladarce, uruchomionoJakoAplikacje, wlaczPowiadomienia } from "../phone/phone.js";

/* ---------- Propozycja powiadomień po instalacji aplikacji ---------- */
const KLUCZ_PROPOZYCJI = "danaco-diagnostic-propozycja-powiadomien";

const ODSTEP_PROPOZYCJI_MS = 60000;

export const PROPOZYCJA = { sprawdzona: false, proba: 0 };

function propozycjaOdrzucona() {
  try {
    return localStorage.getItem(KLUCZ_PROPOZYCJI) === "nie";
  } catch (_) {
    // Bez pamięci przeglądarki nie da się zapamiętać odmowy, więc lepiej nie proponować wcale niż przy każdym uruchomieniu.
    return true;
  }
}

export function ustawOdrzuceniePropozycji(odrzucona) {
  try {
    if (odrzucona) localStorage.setItem(KLUCZ_PROPOZYCJI, "nie"); else localStorage.removeItem(KLUCZ_PROPOZYCJI);
  } catch (_) {
    // Brak pamięci przeglądarki: propozycja i tak się nie pokaże (patrz propozycjaOdrzucona).
  }
}

/* Tylko w zainstalowanej aplikacji, raz na uruchomienie, gdy ten sprzęt nie ma jeszcze powiadomień i nie zablokowano ich w przeglądarce. */
export async function zaproponujPowiadomienia() {
  if (PROPOZYCJA.sprawdzona || !serviceConnected() || Date.now() - PROPOZYCJA.proba < ODSTEP_PROPOZYCJI_MS) return;
  if (!uruchomionoJakoAplikacje() || !powiadomieniaWPrzegladarce() || Notification.permission === "denied" || propozycjaOdrzucona()) { PROPOZYCJA.sprawdzona = true; return; }
  PROPOZYCJA.proba = Date.now();
  await pobierzTelefon(true);
  const t = app.telefon;
  if (!t.dane) return;
  PROPOZYCJA.sprawdzona = true;
  const wTymUrzadzeniu = tablica(t.dane.urzadzenia).some((u) => u.id === t.biezacy);
  if (!t.dane.dostepne || !t.dane.klucz_publiczny || wTymUrzadzeniu || (app.trasa && app.trasa.widok === "profil")) return;
  id("propozycja-powiadomien").hidden = false;
}

/* „Włącz” otwiera okno potwierdzenia (ryzyko, skutek, „Czy da się cofnąć”); zgodę na powiadomienia przeglądarka pyta dopiero po potwierdzeniu, a błąd zostaje w oknie z powodem. */
function przyjmijPropozycjePowiadomien() {
  confirmAction({
    verb: "Włącz", title: "Włączyć powiadomienia na tym urządzeniu?", target: "Powiadomienia o alarmach",
    risk: { level: "niskie", reason: "Przeglądarka poprosi o zgodę; powiadomienia dotyczą alarmów." }, reversible: { value: "yes", note: "Wyłączysz je w Profilu, na karcie Powiadomienia." },
    preview: [{ label: "Powiadomienia na tym urządzeniu", before: "wyłączone", after: "włączone" }],
    onConfirm: async () => { const wynik = await wlaczPowiadomienia(); if (!wynik.ok) throw new Error(wynik.tekst); },
  }).then((ok) => {
    if (!ok) return;
    id("propozycja-powiadomien").hidden = true;
    powiadom("Powiadomienia włączone na tym urządzeniu.", "ok");
  });
}

function odrzucPropozycjePowiadomien() {
  id("propozycja-powiadomien").hidden = true;
  ustawOdrzuceniePropozycji(true);
}

export function przygotujPropozycjePowiadomien() {
  id("propozycja-powiadomien-wlacz").addEventListener("click", przyjmijPropozycjePowiadomien);
  id("propozycja-powiadomien-pomin").addEventListener("click", odrzucPropozycjePowiadomien);
}
