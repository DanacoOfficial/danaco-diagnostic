import { CZAS, WERSJA_KONTRAKTU, app } from "../../wspolne/stale.js";
import { godzina, wiek } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";
import { wiekStanuS } from "../stan-polaczenia/stan-polaczenia.js";

export function rysujBaner() {
  const kontener = id("baner");
  let tresc = null;
  if (app.tryb === "brak-polaczenia" && app.stan) {
    const godz = godzina(app.stan.wygenerowano);
    const wiekS = wiekStanuS();
    const skad = app.zrodloStanu === "usluga" ? "ostatni odebrany stan z " : "stan zapisany o ";
    tresc = { klasa: "baner-uwaga", ikona: "uwaga", tytul: "Brak połączenia z usługą diagnostyki", tekst: " — widzisz " + skad + godz + (wiekS !== null && wiekS >= 60 ? " (" + wiek(wiekS) + " temu)" : "") + ". Naprawy są wyłączone.", ponow: true };
  } else if (app.tryb === "brak-polaczenia") {
    tresc = { klasa: "baner-uwaga", ikona: "uwaga", tytul: "Brak połączenia z usługą diagnostyki", tekst: " i brak zapisanego stanu do pokazania.", ponow: true };
  } else if (app.tryb === "blad") {
    tresc = { klasa: "baner-blad", ikona: "krytyczne", tytul: "Usługa diagnostyki odpowiada błędnie", tekst: " " + (app.bladPolaczenia || "Strona nie rozumie jej odpowiedzi.") + " Widzisz ostatnie znane dane, a naprawy są wyłączone.", ponow: true };
  } else if (app.tryb === "na-zywo" && app.stan && app.stan.wersja_kontraktu !== WERSJA_KONTRAKTU) {
    tresc = { klasa: "baner-uwaga", ikona: "uwaga", tytul: "Strona i usługa mają różne wersje", tekst: " Część danych może się wyświetlać niepoprawnie. Otwórz stronę ponownie z adresu usługi, żeby pobrać jej aktualną wersję.", ponow: false };
  } else if (app.tryb === "na-zywo" && wiekStanuS() !== null && wiekStanuS() > CZAS.staroscStanuS) {
    tresc = { klasa: "baner-uwaga", ikona: "uwaga", tytul: "Dane są nieaktualne", tekst: " Usługa odpowiada, ale jej dane mają już " + wiek(wiekStanuS()) + ". Zbieranie danych mogło się zatrzymać.", ponow: false };
  }
  kontener.hidden = !tresc;
  if (!tresc) { uzgodnijZawartosc(kontener, []); return; }
  kontener.className = "baner " + tresc.klasa;
  const szczegoly = app.tryb === "brak-polaczenia" && app.adresySprawdzone.length
    ? h("details", { klucz: "baner|szczegoly" }, h("summary", { opis: "Pokazuje, które adresy usługi strona sprawdziła i co z nich wyszło." }, "Szczegóły połączenia"),
      h("ul", null, app.adresySprawdzone.map((w) => h("li", { klucz: "baner|adres|" + w.adres }, h("span", { klasa: "mono" }, w.adres), " — " + (w.ok ? "odpowiada" : (w.powod || "nie odpowiada"))))))
    : null;
  uzgodnijZawartosc(kontener, [h("div", { klasa: "opakowanie baner-wnetrze", klucz: "baner|wnetrze", rola: tresc.klasa === "baner-blad" ? "alert" : "status" },
    ikona(tresc.ikona, "baner-ikona"),
    h("div", { klasa: "baner-tresc" }, h("span", { klasa: "baner-tytul" }, tresc.tytul), tresc.tekst, szczegoly),
    tresc.ponow ? h("button", { type: "button", klasa: "przycisk przycisk-obrys baner-przycisk-obrys przycisk-maly", klucz: "baner|ponow", opis: OPISY.przyciski.ponow, onclick: () => { powiadom("Łączę się z usługą diagnostyki…", "info"); cyklTeraz(); } }, "Spróbuj ponownie") : null)]);
}
