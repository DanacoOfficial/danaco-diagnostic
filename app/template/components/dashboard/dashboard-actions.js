// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { ilosc } from "../../common/formatting.js";
import { MESSAGES } from "../../common/labels.js";
import { zadanieJson, cyklTeraz } from "../../common/communication.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../notification/notification.js";
import { wykonajNaprawe } from "../bulk-selection/bulk-selection.js";
import { pulpitSkroc } from "./dashboard.js";
import { pulpitDoWyciszenia, pulpitDoZatwierdzenia, pulpitNajwyzszeRyzyko, pulpitPodsumowanie } from "./dashboard-model.js";

/* ---------- Pulpit: działania zbiorcze na zaznaczonych alarmach (pakiet na żądanie „szczegoly”) ----------
   Jedno okno potwierdzenia dla wszystkich zaznaczonych; po zatwierdzeniu czynności idą kolejno zwykłą drogą akcji (przygotuj → wykonaj), więc działają prawa sesji, ponowna kontrola celu i dziennik akcji. */
function pulpitListaDoOkna(teksty) {
  return teksty.slice(0, 8).join("; ") + (teksty.length > 8 ? "; i " + (teksty.length - 8) + " więcej" : "");
}

async function pulpitWykonajSerie(wiersze, czasownik, wykonaj) {
  const wyniki = [];
  for (const w of wiersze) {
    const wynik = await wykonaj(w);
    wyniki.push({ ok: wynik.ok, nazwa: pulpitSkroc(w.tekst, 60), komunikat: wynik.komunikat });
  }
  cyklTeraz();
  const podsumowanie = pulpitPodsumowanie(czasownik, wyniki);
  if (podsumowanie.bledy.length) throw new Error(podsumowanie.tekst + "; " + podsumowanie.bledy.join("; "));
  powiadom(podsumowanie.tekst + ".", "ok");
}

function pulpitOdznacz(grupa) {
  const przycisk = document.querySelector('[data-table="uwaga-' + grupa + '"] [data-akcja="table-clear-selection"]');
  if (przycisk) przycisk.click();
}

export function pulpitAkcjaWycisz(wiersze, czas, grupa) {
  const cele = pulpitDoWyciszenia(wiersze);
  return confirmAction({
    verb: "Wycisz", title: "Wyciszyć " + ilosc(cele.length, "alarm", "alarmy", "alarmów") + "?", target: MESSAGES.selectedCount(wiersze.length),
    facts: [["Alarmy", pulpitListaDoOkna(cele.map((w) => w.serwer + ": " + pulpitSkroc(w.tekst, 70)))], ["Na", czas.opis], ["Pominięte", wiersze.length > cele.length ? String(wiersze.length - cele.length) + " (niekrytyczne albo już wyciszone)" : null]],
    risk: { level: "srednie", reason: "O krytycznym problemie nie dostaniesz wiadomości, dopóki wyciszenie trwa." },
    reversible: { value: "yes", note: "Wyciszenie można zdjąć w panelu alarmu w każdej chwili, a samo wygasa o podanej godzinie." },
    onConfirm: () => pulpitWykonajSerie(cele, "Wyciszono", (w) => wykonajNaprawe(w.serwer, "wycisz-alarm", { alarm: w.alarm.id, na: czas.na })),
  }).then((gotowe) => { if (gotowe) pulpitOdznacz(grupa); });
}

/* Zatwierdzenie naprawy z kolejki w trybie zbiorczym: ta sama droga co w Centrum napraw (przygotuj → wykonaj z `tryb: "bulk"`), z kontrolą celu po stronie usługi. */
async function pulpitZatwierdzNaprawe(p) {
  if (!app.adres) return { ok: false, komunikat: "Brak połączenia z usługą diagnostyki." };
  const przygotowanie = await zadanieJson(app.adres, "/api/akcje/przygotuj", { metoda: "POST", cialo: { serwer: p.server, akcja: p.action, cel: p.target, queue_id: p.id }, limit: CZAS.limitStan });
  if (!przygotowanie.siec) return { ok: false, komunikat: "Usługa diagnostyki nie odpowiedziała." };
  if (!przygotowanie.dane || przygotowanie.dane.ok !== true || typeof przygotowanie.dane.token !== "string") return { ok: false, komunikat: (przygotowanie.dane && przygotowanie.dane.komunikat) || "Odmowa przygotowania." };
  const wykonanie = await zadanieJson(app.adres, "/api/akcje/wykonaj", { metoda: "POST", cialo: { token: przygotowanie.dane.token, tryb: "bulk" }, limit: CZAS.limitAkcja });
  if (!wykonanie.siec) return { ok: false, komunikat: "Utracono połączenie w trakcie — sprawdź stan napraw." };
  if (wykonanie.dane && wykonanie.dane.ok === true) return { ok: true, komunikat: wykonanie.dane.komunikat || "" };
  return { ok: false, komunikat: (wykonanie.dane && wykonanie.dane.komunikat) || "Naprawa nie powiodła się." };
}

export function pulpitAkcjaZatwierdz(wiersze, grupa) {
  const cele = pulpitDoZatwierdzenia(wiersze);
  return confirmAction({
    verb: "Zatwierdź", title: "Zatwierdzić " + ilosc(cele.length, "naprawę", "naprawy", "napraw") + "?", target: MESSAGES.selectedCount(wiersze.length),
    facts: [["Naprawy", pulpitListaDoOkna(cele.map((w) => w.naprawa.name + " (" + w.serwer + ")"))], ["Polecenia", pulpitListaDoOkna(cele.map((w) => (w.naprawa.plan && w.naprawa.plan.command) || "—")), "mono"],
      ["Pominięte", wiersze.length > cele.length ? String(wiersze.length - cele.length) + " (bez gotowej naprawy albo o wysokim ryzyku: zatwierdzasz je pojedynczo w panelu)" : null]],
    risk: { level: pulpitNajwyzszeRyzyko(cele.map((w) => w.naprawa)), reason: "Naprawy wykonają się po kolei; usługa sprawdza skutek każdej i zapisuje wynik w historii." },
    reversible: { value: "partly", note: "Zależnie od naprawy: „Cofnij” jest przy naprawie w Centrum napraw, w sekcji „W toku i ostatnie”." },
    onConfirm: () => pulpitWykonajSerie(cele, "Zatwierdzono", (w) => pulpitZatwierdzNaprawe(w.naprawa)),
  }).then((gotowe) => { if (gotowe) pulpitOdznacz(grupa); });
}
