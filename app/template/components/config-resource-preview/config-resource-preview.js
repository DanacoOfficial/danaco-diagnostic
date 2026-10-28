import { h } from "../../common/dom-tree.js";
import { tablica } from "../../common/formatting.js";
import { pokazWartosc } from "../../common/config-model.js";
import { plikiRoznicZlozonych } from "../../common/differences-model.js";
import { ladowanie } from "../../common/elements-config.js";
import { kontekstZapisuZasobu } from "../../common/config-resources-actions.js";
import { blok } from "../block/block.js";
import { komunikat } from "../message/message.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { widokRoznic } from "../differences/differences.js";

/* ---------- Podgląd zmiany spoza katalogu miejsca: ryzyko, różnice, złożone pliki miejsc, instrukcja po złożeniu i przycisk zapisu z oknem potwierdzenia ---------- */
const OCENY_RYZYKA_PODGLADU = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };

function listaRoznic(podglad) {
  const roznice = tablica(podglad.roznice);
  if (!roznice.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-roznic" }, "Zmiana nie ma opisu różnic.");
  return h("dl", { klasa: "config-resource-preview-roznice", klucz: "podglad-zasobu|roznice" }, roznice.map((r, i) => [
    h("dt", { klucz: "r-dt|" + i }, r.etykieta),
    h("dd", { klucz: "r-dd|" + i }, h("span", { klasa: "config-resource-preview-bylo" }, pokazWartosc(r.bylo)), " → ", h("strong", null, pokazWartosc(r.jest))),
  ]));
}

function roznicePlikow(podglad) {
  const miejsca = Object.entries(podglad.roznice_zlozone || {});
  if (!miejsca.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-skladania" }, "Żadne miejsce tej zmiany nie działa na tym serwerze, więc złożenie nastąpi przy wdrożeniu na drugim.");
  return miejsca.map(([miejsce, lista]) => {
    const pliki = plikiRoznicZlozonych(lista);
    return rozwijanyBlok("config-podglad-zasobu-miejsce|" + miejsce, [miejsce, plakietka(pliki.length ? "info" : "neutralna", pliki.length ? "zmienia " + pliki.length + " plików" : "bez zmian", null)],
      pliki.length ? pliki.map((p, i) => rozwijanyBlok("config-podglad-zasobu-plik|" + miejsce + "|" + p.plik, [p.plik, plakietka(p.rodzaj === "zmieniony" ? "info" : "neutralna", p.rodzaj, null)],
        widokRoznic({ klucz: "podglad-zasobu-" + miejsce + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik + " (" + miejsce + ")", wiersze: p.wiersze }), i === 0))
        : h("p", { klasa: "przyciszone" }, "Złożone pliki nie różnią się od obecnych."), false);
  });
}

/* `stan`: `{podglad, trwa, blad, wygasaO}` edytora; `opcje`: `{serwerZapisu, poSukcesie, tytul}`. */
export function blokPodgladuZasobu(stan, opcje) {
  const klucz = opcje.klucz || "zasoby";
  if (stan.trwa) return ladowanie("Sprawdzam zmianę i składam dotknięte miejsca na próbę…", "podglad-zasobu|ladowanie|" + klucz);
  if (stan.blad) return h("div", { klucz: "podglad-zasobu|blad|" + klucz }, komunikat("krytyczne", stan.blad.blad, null));
  const podglad = stan.podglad;
  if (!podglad) return null;
  const wygaslo = stan.wygasaO && Date.now() > stan.wygasaO;
  return blok({ klucz: "config-podglad-zasobu-" + klucz, tytul: opcje.tytul || "Podgląd zmiany", klasaTytulu: "k-tytul-karty", podtytul: "Nic nie zostało jeszcze zapisane. Tak będzie po zapisie." },
    h("div", { klasa: "config-resource-preview-ryzyko", klucz: "podglad-zasobu|ryzyko|" + klucz }, plakietka(OCENY_RYZYKA_PODGLADU[podglad.ryzyko.poziom] || "uwaga", "Ryzyko: " + podglad.ryzyko.poziom, null), h("span", null, podglad.ryzyko.powod)),
    listaRoznic(podglad),
    tablica(podglad.uwagi).length ? h("ul", { klasa: "config-resource-preview-lista", klucz: "podglad-zasobu|uwagi|" + klucz }, podglad.uwagi.map((u, i) => h("li", { klucz: "uwaga|" + i }, u))) : null,
    podglad.wdrozenie_probne ? komunikat("info", "Wdrożenie próbne polityki przeszło: " + podglad.wdrozenie_probne, null) : null,
    h("h3", { klasa: "k-etykieta" }, "Jak zmienią się miejsca, których dotyczy zmiana"),
    roznicePlikow(podglad),
    podglad.podglad_instrukcji ? rozwijanyBlok("config-podglad-zasobu-instrukcja|" + klucz, "Instrukcja po złożeniu (cała)", h("pre", { klasa: "config-resource-preview-plik", tabindex: "0", "aria-label": "Instrukcja po złożeniu" }, podglad.podglad_instrukcji), false) : null,
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : h("p", { klasa: "k-maly" }, "Podgląd jest ważny 30 minut. Zapis wymaga potwierdzenia w oknie."),
    h("div", { klasa: "config-resource-preview-przyciski", klucz: "podglad-zasobu|zapisz|" + klucz },
      h("button", {
        type: "button", klasa: "button window-przycisk", disabled: wygaslo || !opcje.serwerZapisu ? true : null, klucz: "podglad-zasobu|zapisz|przycisk|" + klucz,
        opis: "Otwiera okno potwierdzenia zapisu. Zmiana zostanie zatwierdzona w historii konfiguracji i sprawdzona prawdziwym złożeniem miejsc.",
        onclick: () => otworzOknoAkcji(kontekstZapisuZasobu(opcje.serwerZapisu, podglad, opcje.poSukcesie)),
      }, "Zapisz zmianę…")));
}
