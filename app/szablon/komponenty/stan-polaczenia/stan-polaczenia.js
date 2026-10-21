import { CZAS, app } from "../../wspolne/stale.js";
import { godzina, ms } from "../../wspolne/formatowanie.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { FRESHNESS_STATES } from "../../wspolne/labels.js";
import { plakietka } from "../plakietka/plakietka.js";
import { asystPobierzStanGdyPotrzebny } from "../asystent/asystent.js";

/* ---------- Stan połączenia i baner ----------
   Nazwy stanów to te same słowa co przy świeżości odczytu strony (`FRESHNESS_STATES`: „bieżący odczyt”, „brak połączenia”), z wielką literą na plakietce; bez określenia „na żywo”. */
function stateLabel(state) {
  const text = FRESHNESS_STATES[state];
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function wiekStanuS() {
  const t = app.stan ? ms(app.stan.wygenerowano) : null;
  return t === null ? null : Math.max(0, (Date.now() - t) / 1000);
}

export function rysujPolaczenie() {
  asystPobierzStanGdyPotrzebny();
  const kontener = id("stan-polaczenia");
  let plakietkaWezel;
  let opis = null;
  const godz = app.stan ? godzina(app.stan.wygenerowano, true) : null;
  if (app.tryb === "na-zywo" && wiekStanuS() !== null && wiekStanuS() > CZAS.staroscStanuS) {
    // Nieaktualne dane opisuje baner; zielone „Bieżący” obok niego byłoby sprzeczne.
    plakietkaWezel = plakietka("uwaga", "Dane nieaktualne", OPISY.polaczenie.nieaktualne, "polaczenie|plakietka");
    opis = godz ? "dane z " + godz : null;
  } else if (app.tryb === "na-zywo") {
    plakietkaWezel = plakietka("ok", stateLabel("current"), OPISY.polaczenie.zywo, "polaczenie|plakietka");
    opis = godz ? "dane z " + godz : null;
  } else if (app.tryb === "ladowanie") {
    plakietkaWezel = h("span", { klasa: "plakietka stan-polaczenia-plakietka plakietka-info", opis: OPISY.polaczenie.ladowanie, klucz: "polaczenie|plakietka" }, h("span", { klasa: "ladowanie-kolko" }), "Łączenie…");
    opis = godz ? "pokazuję stan zapisany o " + godz : null;
  } else if (app.tryb === "blad") {
    plakietkaWezel = plakietka("krytyczne", "Błąd usługi", OPISY.polaczenie.blad, "polaczenie|plakietka");
    opis = godz ? "ostatnie dane z " + godz : null;
  } else {
    plakietkaWezel = plakietka("uwaga", stateLabel("offline"), OPISY.polaczenie.brak, "polaczenie|plakietka");
    opis = godz ? (app.zrodloStanu === "usluga" ? "ostatnie dane z " + godz : "stan zapisany o " + godz) : "brak zapisanych danych";
  }
  plakietkaWezel.setAttribute("tabindex", "0");
  // Tekst w osobnym elemencie, żeby w wąskim nagłówku został sam znaczek (tekst zostaje dla czytnika ekranu).
  for (const wezel of Array.from(plakietkaWezel.childNodes)) {
    if (wezel.nodeType === 3) wezel.replaceWith(h("span", { klasa: "plakietka-tekst stan-polaczenia-plakietka-tekst" }, wezel.textContent));
  }
  uzgodnijZawartosc(kontener, [plakietkaWezel, opis ? h("span", { klasa: "stan-polaczenia-opis", klucz: "polaczenie|opis" }, opis) : null]);
}
