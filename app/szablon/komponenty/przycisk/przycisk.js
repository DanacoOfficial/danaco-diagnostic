import { app } from "../../wspolne/stale.js";
import { pobierz, tekstLub } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";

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
    klasa: ["przycisk", o.maly !== false && "przycisk-maly", o.wariant || (o.maly !== false ? "przycisk-obrys" : null)],
    klucz: o.klucz,
    tabindex: o.wSiatce ? "-1" : null,
    "aria-disabled": dostepna ? null : "true",
    "aria-label": o.etykietaDostepna,
    opis: o.opis,
    onclick: () => {
      if (dostepna) o.dziala(); else powiadom(o.powodBlokady || "Ta czynność jest teraz niedostępna.", "info");
    },
  }, o.ikona ? ikona(o.ikona) : null, o.tekst);
}

const ETYKIETY_BLOKADY = {
  "watek-jadra": "Wątek jądra", "pierwszy-proces": "Proces systemu", diagnostyka: "Usługa tej strony", "usluga-chroniona": "Usługa chroniona",
  zombie: "Zakończony", "stan-d": "Czeka na dysk", "sesja-aktywna": "Sesja w użyciu",
};

function etykietaBlokady(p) {
  if (p && ETYKIETY_BLOKADY[p.blokada_rodzaj]) return ETYKIETY_BLOKADY[p.blokada_rodzaj];
  const t = String((p && p.blokada) || "").toLowerCase();
  if (t.includes("wątek jądra")) return "Wątek jądra";
  if (t.includes("pierwszy proces systemu")) return "Proces systemu";
  if (t.includes("usługa diagnostyki") || t.includes("usługi diagnostyki")) return "Usługa tej strony";
  if (t.includes("sesja claude") || t.includes("sesji claude")) return "Sesja w użyciu";
  if (t.includes("chronionej usługi")) return "Usługa chroniona";
  if (t.includes("(zombie)")) return "Zakończony";
  if (t.includes("(stan d)")) return "Czeka na dysk";
  return "Chroniony";
}

export function blokadaWKomorce(p, klucz) {
  const powod = tekstLub(p && p.blokada, "Tego procesu nie można zakończyć z tej strony.");
  return h("span", { klasa: "przycisk-blokada", klucz, opis: "Niedostępne: " + powod },
    ikona("blokada"), h("span", null, etykietaBlokady(p)), h("span", { klasa: "tylko-czytnik" }, ": " + powod));
}
