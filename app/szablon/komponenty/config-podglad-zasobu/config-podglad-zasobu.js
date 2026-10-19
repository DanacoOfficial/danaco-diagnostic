import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { pokazWartosc } from "../../wspolne/config-model.js";
import { plikiRoznicZlozonych } from "../../wspolne/roznice-model.js";
import { ladowanie, plakietkaRyzyka } from "../../wspolne/elementy-config.js";
import { kontekstZapisuZasobu } from "../../wspolne/config-zasoby-akcje.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { widokRoznic } from "../roznice/roznice.js";

/* ---------- Podgląd zmiany spoza katalogu miejsca: ryzyko, różnice, złożone pliki miejsc, instrukcja po złożeniu i przycisk zapisu z oknem potwierdzenia ---------- */

function listaRoznic(podglad) {
  const roznice = tablica(podglad.roznice);
  if (!roznice.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-roznic" }, "Zmiana nie ma opisu różnic.");
  return h("dl", { klasa: "config-podglad-zasobu-roznice", klucz: "podglad-zasobu|roznice" }, roznice.map((r, i) => [
    h("dt", { klucz: "r-dt|" + i }, r.etykieta),
    h("dd", { klucz: "r-dd|" + i }, h("span", { klasa: "config-podglad-zasobu-bylo" }, pokazWartosc(r.bylo)), " → ", h("strong", null, pokazWartosc(r.jest))),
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
    h("div", { klasa: "config-podglad-zasobu-ryzyko", klucz: "podglad-zasobu|ryzyko|" + klucz }, plakietkaRyzyka({ poziom: podglad.ryzyko.poziom }, "podglad-zasobu|ryzyko-plakietka|" + klucz), h("span", null, podglad.ryzyko.powod)),
    listaRoznic(podglad),
    tablica(podglad.uwagi).length ? h("ul", { klasa: "config-podglad-zasobu-lista", klucz: "podglad-zasobu|uwagi|" + klucz }, podglad.uwagi.map((u, i) => h("li", { klucz: "uwaga|" + i }, u))) : null,
    podglad.wdrozenie_probne ? komunikat("info", "Wdrożenie próbne polityki przeszło: " + podglad.wdrozenie_probne, null) : null,
    h("h3", { klasa: "k-etykieta" }, "Jak zmienią się miejsca, których dotyczy zmiana"),
    roznicePlikow(podglad),
    podglad.podglad_instrukcji ? rozwijanyBlok("config-podglad-zasobu-instrukcja|" + klucz, "Instrukcja po złożeniu (cała)", h("pre", { klasa: "config-podglad-zasobu-plik", tabindex: "0", "aria-label": "Instrukcja po złożeniu" }, podglad.podglad_instrukcji), false) : null,
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : h("p", { klasa: "k-maly" }, "Podgląd jest ważny 30 minut. Zapis wymaga potwierdzenia w oknie."),
    h("div", { klasa: "config-podglad-zasobu-przyciski", klucz: "podglad-zasobu|zapisz|" + klucz },
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk", disabled: wygaslo || !opcje.serwerZapisu ? true : null, klucz: "podglad-zasobu|zapisz|przycisk|" + klucz,
        opis: "Otwiera okno potwierdzenia zapisu. Zmiana zostanie zatwierdzona w historii konfiguracji i sprawdzona prawdziwym złożeniem miejsc.",
        // Podgląd czytamy w chwili kliknięcia: gdyby edytor go w międzyczasie unieważnił, nie zapiszemy propozycji, której już nie widać.
        onclick: () => { if (stan.podglad) otworzOknoAkcji(kontekstZapisuZasobu(opcje.serwerZapisu, stan.podglad, opcje.poSukcesie)); },
      }, "Zapisz zmianę…")));
}
