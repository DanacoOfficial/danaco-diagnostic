// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { pobierz, tekstLub } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { powiadom } from "../notification/notification.js";

/* ---------- Naprawy: blokada, przyciski ---------- */
export function powodBlokadyNapraw(nazwa) {
  if (app.tryb === "ladowanie") return "Trwa łączenie z usługą diagnostyki. Naprawy będą dostępne po połączeniu.";
  if (app.tryb !== "na-zywo") return "Brak połączenia z usługą diagnostyki. Naprawy są wyłączone.";
  const stan = app.stan;
  if (!stan || stan.akcje_mozliwe !== true) return tekstLub(stan && stan.akcje_powod, "Usługa diagnostyki nie przyjmuje teraz napraw.");
  const wpis = pobierz(stan, "serwery", nazwa);
  if (!wpis || wpis.osiagalny === false) return "Serwer " + nazwa + " nie odpowiada, więc nie można na nim niczego naprawiać.";
  return null;
}

export function przyciskAkcji(o) {
  const dostepna = o.dostepna === true;
  return h("button", {
    type: "button",
    klasa: ["button", o.maly !== false && "button-maly", o.wariant || (o.maly !== false ? "button-obrys" : null), o.zwarty && o.ikona && "button-zwarty"],
    klucz: o.klucz,
    tabindex: o.wSiatce ? "-1" : null,
    "aria-disabled": dostepna ? null : "true",
    "aria-label": o.etykietaDostepna,
    // Zwarty przycisk pokazuje samą ikonę; tekst czynności zostaje w atrybucie (testy i narzędzia wyszukują przycisk po nim).
    "data-tekst": o.zwarty && o.ikona ? o.tekst : null,
    opis: o.opis,
    onclick: () => {
      if (dostepna) o.dziala(); else powiadom(o.powodBlokady || "Ta czynność jest teraz niedostępna.", "info");
    },
  }, o.ikona ? ikona(o.ikona) : null, o.zwarty && o.ikona ? h("span", { klasa: "tylko-czytnik" }, o.tekst) : o.tekst);
}

/* Procesy, którym sygnał nic nie zrobi: wątek jądra i proces już zakończony. Żaden inny proces nie jest zablokowany. */
const ETYKIETY_NIEMOZLIWOSCI = { "watek-jadra": "Wątek jądra", zombie: "Zakończony" };

function etykietaNiemozliwosci(p) {
  if (p && ETYKIETY_NIEMOZLIWOSCI[p.niemozliwe_rodzaj]) return ETYKIETY_NIEMOZLIWOSCI[p.niemozliwe_rodzaj];
  const t = String((p && p.niemozliwe) || "").toLowerCase();
  if (t.includes("wątek jądra")) return "Wątek jądra";
  if (t.includes("(zombie)")) return "Zakończony";
  return "Bez sygnału";
}

export function niemozliwoscWKomorce(p, klucz) {
  const powod = tekstLub(p && p.niemozliwe, "Tego procesu nie da się zakończyć sygnałem.");
  return h("span", { klasa: "button-blokada", klucz, opis: "Niedostępne: " + powod },
    ikona("blokada"), h("span", null, etykietaNiemozliwosci(p)), h("span", { klasa: "tylko-czytnik" }, ": " + powod));
}

/* Przycisk „Kopiuj”: tekst do schowka, na 2 s zmienia podpis na wynik. Używają go widoki sesji i Poczty (widoki Poczty są w pakiecie na żądanie, więc przycisk jest w programie głównym). */
function kopiujZPrzycisku(tekst, przycisk) {
  const wynik = (t) => { przycisk.textContent = t; setTimeout(() => { przycisk.textContent = "Kopiuj"; }, 2000); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(tekst).then(() => wynik("Skopiowano"), () => wynik("Zaznacz i skopiuj ręcznie"));
  else wynik("Zaznacz i skopiuj ręcznie");
}

export function przyciskKopiuj(tekst, klucz, opis, etykieta) {
  return h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz, etykieta: etykieta || null, opis: opis || "Kopiuje tekst do schowka.", onclick: (e) => kopiujZPrzycisku(tekst, e.currentTarget) }, "Kopiuj");
}
