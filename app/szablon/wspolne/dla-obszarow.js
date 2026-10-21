import { app } from "./stale.js";
import { bezUslugi, pobierz } from "./formatowanie.js";
import { h, ikona } from "./drzewo-dom.js";
import { OPISY } from "./opisy.js";
import { plakietka } from "../komponenty/plakietka/plakietka.js";

export const POZIOM_PLAKIETKI = { krytyczny: "krytyczne", ostrzezenie: "uwaga", informacja: "info" };

export const OBSZARY_ALARMOW = {
  dysk: "Dysk", pamiec: "Pamięć", procesor: "Procesor", usluga: "Usługa", kontener: "Kontener", proces: "Proces",
  maszyna: "Maszyna wirtualna", siec: "Sieć", sasiad: "Drugi serwer", kosz: "Kosz", kopie: "Kopie zapasowe", strony: "Strony i usługi", kontrola: "Kontrola aplikacji", aktualizacje: "Aktualizacje", powiadomienie: "Powiadomienie", zadanie: "Zadanie zaplanowane", config: "Danaco Config", naprawa: "Naprawa z kolejki",
};

export const ETYKIETY_RYZYKA = { niskie: "niskie", srednie: "średnie", wysokie: "wysokie" };

const IKONY_RYZYKA = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };

export const ETYKIETY_OCENY_OBSZARU = { ok: "W normie", uwaga: "Wymaga uwagi", krytyczne: "Wymaga reakcji", info: "Informacja", neutralna: "Bez oceny" };

export const ROLE_PROCESOW = {
  "glowny-uslugi": "Główny proces usługi", "czesc-uslugi": "Część usługi", "glowny-kontenera": "Główny proces kontenera", "w-kontenerze": "W kontenerze",
  "glowny-maszyny": "Maszyna wirtualna", "w-maszynie": "W maszynie", "sesja-claude": "Sesja Claude", zbedny: "Zbędny",
};

export const KATEGORIE_PROCESOW = [
  { id: "zombie", pojedyncza: "Zakończony", mnoga: "Zakończone, nieodebrane", formy: ["nieodebrany", "nieodebrane", "nieodebranych"], poziom: "neutralna" },
  { id: "sieroty", pojedyncza: "Pozostawiony", mnoga: "Pozostawione po sesjach", formy: ["pozostawiony", "pozostawione", "pozostawionych"], poziom: "uwaga" },
  { id: "wiszace", pojedyncza: "Czeka na dysk", mnoga: "Czekające na dysk", formy: ["czekający na dysk", "czekające na dysk", "czekających na dysk"], poziom: "uwaga" },
  { id: "zapomniane", pojedyncza: "Bezczynny po próbach", mnoga: "Bezczynne po próbach", formy: ["bezczynny", "bezczynne", "bezczynnych"], poziom: "info" },
  { id: "zatrzymane", pojedyncza: "Wstrzymany", mnoga: "Wstrzymane", formy: ["wstrzymany", "wstrzymane", "wstrzymanych"], poziom: "neutralna" },
];

export const ETYKIETY_RODZAJU_GRUPY = {
  usluga: "Usługa", kontener: "Kontener", sesja: "Sesja Claude", maszyna: "Maszyna wirtualna", uzytkownik: "Sesja użytkownika", jadro: "Jądro systemu", inne: "Inne",
};

export function ryzykoPlakietka(poziom, tekst) {
  const p = ETYKIETY_RYZYKA[poziom] ? poziom : "srednie";
  return h("span", { klasa: ["okno-naprawy-ryzyko", "okno-naprawy-ryzyko-" + p], opis: OPISY.ryzyko[p] }, ikona(IKONY_RYZYKA[p]), tekst || "Ryzyko " + ETYKIETY_RYZYKA[p]);
}

export function notatkaNapraw(ctx) {
  if (!ctx.blokada) return null;
  return h("p", { klasa: "komunikat-uwaga-naprawy", klucz: "notatka-napraw" }, ikona("blokada"), "Przyciski napraw są wyłączone: " + ctx.blokada);
}

export function plakietkaObszaru(o) {
  return plakietka(o.poziom, ETYKIETY_OCENY_OBSZARU[o.poziom] || "Bez oceny", null);
}

export function etykietaGrupy(grupa) {
  if (typeof grupa !== "string" || !grupa) return null;
  if (grupa.startsWith("kontener ")) return "Kontener " + grupa.slice(9);
  if (grupa.startsWith("maszyna ")) return "Maszyna " + grupa.slice(8);
  if (grupa === "wątki jądra") return "Jądro systemu";
  if (grupa === "init.scope") return "System (init)";
  if (grupa.endsWith(".service")) return "Usługa " + bezUslugi(grupa);
  const konto = /^(\S+) \((.+)\)$/.exec(grupa);
  if (konto) return (konto[1].startsWith("session-") ? "Sesja " : "Konto ") + konto[2];
  return grupa;
}

export function komorkaGrupy(grupa) {
  const e = etykietaGrupy(grupa);
  return e ? { tresc: e, opis: "Pełna nazwa grupy: " + grupa } : null;
}

export function stanSerwera(wpis) {
  if (!wpis || typeof wpis !== "object") return null;
  if (wpis.osiagalny === false) return wpis.ostatni_stan && typeof wpis.ostatni_stan === "object" ? wpis.ostatni_stan : null;
  return wpis;
}

export function stanSerweraPoNazwie(nazwa) {
  return stanSerwera(pobierz(app.stan, "serwery", nazwa));
}
