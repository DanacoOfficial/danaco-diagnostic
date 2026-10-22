import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { dropNotice, noticeCountLabel, noticeDuration, noticeKind, registerNotice } from "../../wspolne/powiadomienie-model.js";

/* ---------- Powiadomienia i ogłoszenia dla czytników ekranu ----------
   `powiadom(tekst, rodzaj)` pokazuje okienko w prawym dolnym rogu (rodzaj: „ok”, „blad”, inny to „info”). Identyczne powiadomienie w ciągu 5 s od poprzedniego nie tworzy drugiego
   okienka: rośnie licznik „×N” (`data-powiadomienie-licznik`), a czas wyświetlania liczy się od ostatniego zdarzenia (reguły w `wspolne/powiadomienie-model.js`). */
const AKTYWNE = [];

function ustawLicznik(wpis) {
  const znacznik = wpis.el.querySelector("[data-powiadomienie-licznik]");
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
  wpis.el = h("div", { klasa: ["powiadomienie", "powiadomienie-" + typ], "data-powiadomienie": typ },
    ikona(typ === "blad" ? "krytyczne" : (typ === "ok" ? "ok" : "info")), h("span", { klasa: "powiadomienie-tekst" }, wpis.text),
    h("span", { klasa: "powiadomienie-licznik", "data-powiadomienie-licznik": "", hidden: "" }));
  kontener.appendChild(wpis.el);
  zaplanujZniknienie(wpis);
}

export function oglos(tekst) {
  const el = id("ogloszenie");
  el.textContent = "";
  setTimeout(() => { el.textContent = tekst; }, 60);
}
