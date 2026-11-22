// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h, id, ikona } from "../../common/dom-tree.js";
import { dropNotice, noticeCountLabel, noticeDuration, noticeKind, registerNotice } from "../../common/notification-model.js";

/* ---------- Powiadomienia i ogłoszenia dla czytników ekranu ----------
   `powiadom(tekst, rodzaj)` pokazuje okienko w prawym dolnym rogu (rodzaj: „ok”, „blad”, inny to „info”). Identyczne notification w ciągu 5 s od poprzedniego nie tworzy drugiego
   okienka: rośnie licznik „×N” (`data-notification-licznik`), a czas wyświetlania liczy się od ostatniego zdarzenia (reguły w `common/notification-model.js`). */
const AKTYWNE = [];

function ustawLicznik(wpis) {
  const znacznik = wpis.el.querySelector("[data-notification-licznik]");
  const tekst = noticeCountLabel(wpis.count);
  if (!znacznik) return;
  znacznik.textContent = tekst;
  znacznik.hidden = tekst === "";
  if (tekst) znacznik.setAttribute("aria-label", "powtórzone " + wpis.count + " razy");
}

function zaplanujZniknienie(wpis) {
  clearTimeout(wpis.czasZnikniecia);
  wpis.czasZnikniecia = setTimeout(() => { wpis.el.remove(); dropNotice(AKTYWNE, wpis); }, noticeDuration(wpis.kind));
}

export function powiadom(tekst, rodzaj) {
  const kontener = id("powiadomienia");
  const wynik = registerNotice(AKTYWNE, tekst, rodzaj, Date.now());
  if (!wynik) return;
  const wpis = wynik.entry;
  // Wpis, którego okienko wypadło z dokumentu poza naszą wiedzą (np. przerysowanie kontenera), zaczyna się od nowa.
  if (wynik.merged && wpis.el && !wpis.el.isConnected) { dropNotice(AKTYWNE, wpis); powiadom(tekst, rodzaj); return; }
  if (wynik.merged) {
    ustawLicznik(wpis);
    zaplanujZniknienie(wpis);
    return;
  }
  const typ = noticeKind(rodzaj);
  wpis.el = h("div", { klasa: ["notification", "notification-" + typ], "data-notification": typ },
    ikona(typ === "blad" ? "krytyczne" : (typ === "ok" ? "ok" : "info")), h("span", { klasa: "notification-tekst" }, wpis.text),
    h("span", { klasa: "notification-licznik", "data-notification-licznik": "", hidden: "" }));
  kontener.appendChild(wpis.el);
  zaplanujZniknienie(wpis);
}

export function oglos(tekst) {
  const el = id("ogloszenie");
  el.textContent = "";
  setTimeout(() => { el.textContent = tekst; }, 60);
}
