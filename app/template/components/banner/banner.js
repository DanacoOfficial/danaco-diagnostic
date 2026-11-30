// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, WERSJA_KONTRAKTU, app } from "../../common/stale.js";
import { godzina, wiek } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { uzgodnijZawartosc } from "../../common/negotiation.js";
import { OPISY } from "../../common/descriptions.js";
import { powiadom } from "../notification/notification.js";
import { cyklTeraz } from "../../common/communication.js";
import { wiekStanuS } from "../connection-state/connection-state.js";

export function rysujBaner() {
  const kontener = id("baner");
  let tresc = null;
  if (app.tryb === "brak-polaczenia" && app.stan) {
    const godz = godzina(app.stan.wygenerowano);
    const wiekS = wiekStanuS();
    const skad = app.zrodloStanu === "usluga" ? "ostatni odebrany stan z " : "stan zapisany o ";
    tresc = { klasa: "banner-uwaga", ikona: "uwaga", tytul: "Brak połączenia z usługą diagnostyki", tekst: " — widzisz " + skad + godz + (wiekS !== null && wiekS >= 60 ? " (" + wiek(wiekS) + " temu)" : "") + ". Naprawy są wyłączone.", ponow: true };
  } else if (app.tryb === "brak-polaczenia") {
    tresc = { klasa: "banner-uwaga", ikona: "uwaga", tytul: "Brak połączenia z usługą diagnostyki", tekst: " i brak zapisanego stanu do pokazania.", ponow: true };
  } else if (app.tryb === "blad") {
    tresc = { klasa: "banner-blad", ikona: "krytyczne", tytul: "Usługa diagnostyki odpowiada błędnie", tekst: " " + (app.bladPolaczenia || "Strona nie rozumie jej odpowiedzi.") + " Widzisz ostatnie znane dane, a naprawy są wyłączone.", ponow: true };
  } else if (app.tryb === "na-zywo" && app.stan && app.stan.wersja_kontraktu !== WERSJA_KONTRAKTU) {
    tresc = { klasa: "banner-uwaga", ikona: "uwaga", tytul: "Strona i usługa mają różne wersje", tekst: " Część danych może się wyświetlać niepoprawnie. Otwórz stronę ponownie z adresu usługi, żeby pobrać jej aktualną wersję.", ponow: false };
  } else if (app.tryb === "na-zywo" && wiekStanuS() !== null && wiekStanuS() > CZAS.staroscStanuS) {
    tresc = { klasa: "banner-uwaga", ikona: "uwaga", tytul: "Dane są nieaktualne", tekst: " Usługa odpowiada, ale jej dane mają już " + wiek(wiekStanuS()) + ". Zbieranie danych mogło się zatrzymać.", ponow: false };
  }
  kontener.hidden = !tresc;
  if (!tresc) { uzgodnijZawartosc(kontener, []); return; }
  kontener.className = "banner " + tresc.klasa;
  const szczegoly = app.tryb === "brak-polaczenia" && app.adresySprawdzone.length
    ? h("details", { klucz: "baner|szczegoly" }, h("summary", { opis: "Pokazuje, które adresy usługi strona sprawdziła i co z nich wyszło." }, "Szczegóły połączenia"),
      h("ul", null, app.adresySprawdzone.map((w) => h("li", { klucz: "baner|adres|" + w.adres }, h("span", { klasa: "mono" }, w.adres), " — " + (w.ok ? "odpowiada" : (w.powod || "nie odpowiada"))))))
    : null;
  uzgodnijZawartosc(kontener, [h("div", { klasa: "opakowanie banner-wnetrze", klucz: "baner|wnetrze", rola: tresc.klasa === "baner-blad" ? "alert" : "status" },
    ikona(tresc.ikona, "baner-ikona"),
    h("div", { klasa: "banner-tresc" }, h("span", { klasa: "banner-tytul" }, tresc.tytul), tresc.tekst, szczegoly),
    tresc.ponow ? h("button", { type: "button", klasa: "button button-obrys banner-przycisk-obrys button-maly", klucz: "baner|ponow", opis: OPISY.przyciski.ponow, onclick: () => { powiadom("Łączę się z usługą diagnostyki…", "info"); cyklTeraz(); } }, "Spróbuj ponownie") : null)]);
}
