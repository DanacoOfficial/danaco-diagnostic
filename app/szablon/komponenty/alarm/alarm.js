import { dataGodzina, tablica, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import {
  adresAlarmu,
  adresCelu,
  adresDanacoConfig,
  adresKontenera,
  adresMaszyny,
  adresObszaru,
  adresProcesu,
  adresSerwera,
  adresStron,
  adresUslugi,
  idAlarmu,
} from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { OBSZARY_ALARMOW, POZIOM_PLAKIETKI } from "../../wspolne/dla-obszarow.js";
import { znajdzProcesPoPid } from "../procesy/procesy.js";
import { adresZadania } from "../zadania/zadania.js";
import { alarmyDzialaniaKarty, plakietkaWyciszenia, wyciszenieAlarmu } from "../alarmy-dzialania/alarmy-dzialania.js";

/* ---------- Wspólne dla obszarów ---------- */
export const KOLEJNOSC_ALARMOW = { krytyczny: 0, ostrzezenie: 1, informacja: 2 };

export const ETYKIETY_ALARMOW = { krytyczny: "Krytyczny", ostrzezenie: "Ostrzeżenie", informacja: "Informacja" };

export function liczbaAlarmow(st, poziom) {
  return tablica(st && st.alarmy).filter((a) => a && a.poziom === poziom).length;
}

export function alarmyPosortowane(st) {
  return tablica(st && st.alarmy).filter((a) => a && typeof a === "object").slice().sort((a, b) => {
    const ra = KOLEJNOSC_ALARMOW[a.poziom] === undefined ? 9 : KOLEJNOSC_ALARMOW[a.poziom];
    const rb = KOLEJNOSC_ALARMOW[b.poziom] === undefined ? 9 : KOLEJNOSC_ALARMOW[b.poziom];
    return ra - rb || String(a.od).localeCompare(String(b.od));
  });
}

/* Adres elementu, którego dotyczy alarm (strona szczegółów albo obszar). */
export function adresElementuAlarmu(nazwa, a, st) {
  const cel = a.cel;
  switch (a.obszar) {
    case "usluga":
    case "powiadomienie":
      return typeof cel === "string" && cel ? { adres: adresUslugi(nazwa, cel), tekst: "Usługa " + cel } : null;
    case "kontener":
      return typeof cel === "string" && cel ? { adres: adresKontenera(nazwa, cel), tekst: "Kontener " + cel } : null;
    case "proces": {
      const p = Number.isFinite(cel) ? znajdzProcesPoPid(st, cel) : null;
      if (p && p.start !== undefined) return { adres: adresProcesu(nazwa, p), tekst: "Proces " + p.nazwa + " (PID " + p.pid + ")" };
      return { adres: adresObszaru(nazwa, "procesy"), tekst: "Procesy" };
    }
    case "maszyna":
      return cel && typeof cel === "object" && cel.strefa ? { adres: adresMaszyny(nazwa, cel.strefa, cel.gniazdo), tekst: "Maszyna " + cel.strefa + ", gniazdo " + cel.gniazdo } : null;
    case "sasiad":
      return typeof cel === "string" && cel ? { adres: adresSerwera(cel), tekst: "Serwer " + cel } : null;
    case "dysk": return { adres: adresObszaru(nazwa, "dyski"), tekst: "Dyski" };
    case "pamiec": return { adres: adresObszaru(nazwa, "pamiec"), tekst: "Pamięć" };
    case "procesor": return { adres: adresObszaru(nazwa, "procesor"), tekst: "Procesor" };
    case "siec": return { adres: adresObszaru(nazwa, "siec"), tekst: "Sieć" };
    case "kosz": return { adres: adresObszaru(nazwa, "kosz"), tekst: "Kosz" };
    case "kopie": return { adres: adresObszaru(nazwa, "kopie"), tekst: "Kopie zapasowe" };
    case "strony": return typeof cel === "string" && cel.includes(":") ? { adres: adresCelu(cel), tekst: "Strona lub usługa" } : { adres: adresStron(), tekst: "Strony i usługi" };
    case "zadanie":
      return typeof cel === "string" && cel ? { adres: adresZadania(nazwa, cel), tekst: "Zadanie " + cel.replace(/\.timer$/, "") } : null;
    case "aktualizacje": return { adres: adresObszaru(nazwa, "aktualizacje"), tekst: "Aktualizacje" };
    case "config": return { adres: adresDanacoConfig(typeof cel === "string" && cel.startsWith("wersje:") ? "wersje" : "alarmy"), tekst: "Danaco Config" };
    default: return null;
  }
}

/* Karta „Brak łączności” z serwerem (pulpit): ten sam układ co karta alarmu — klasy `alarm-*` należą do tego komponentu — ale bez działań alarmu
   i z odnośnikiem do strony serwera zamiast do szczegółów alarmu (alarmu w stanie serwera wtedy nie ma). */
export function kartaBrakuLacznosci(nazwa, powod, pozycja) {
  return h("li", { klasa: "alarm alarm-krytyczny", klucz: "problem|" + nazwa + "|brak", "data-pozycja": String(pozycja) },
    plakietka("krytyczne", "Brak łączności"),
    h("div", { klasa: "alarm-tresc" },
      h("p", { klasa: "alarm-tekst" }, tekstLub(powod, "Serwer " + nazwa + " nie odpowiada.")),
      h("p", { klasa: "alarm-rada" }, h("strong", null, "Co zrobić: "), "Sprawdź, czy serwer działa i czy działa na nim usługa danaco-diagnostic."),
      h("p", { klasa: "alarm-pigulki" }, h("a", { href: adresSerwera(nazwa), klasa: "plakietka-rola" }, nazwa))),
    h("div", { klasa: "alarm-boczne" }, linkStrzalka("Serwer", adresSerwera(nazwa))));
}

export function kartaAlarmu(a, nazwa, st, opcje) {
  const o = opcje || {};
  const poziom = POZIOM_PLAKIETKI[a.poziom] || "neutralna";
  const element = adresElementuAlarmu(nazwa, a, st);
  const wyciszenie = wyciszenieAlarmu(a);
  return h("li", { klasa: ["alarm", KOLEJNOSC_ALARMOW[a.poziom] !== undefined && "alarm-" + a.poziom, wyciszenie && "alarmy-dzialania-wyciszony"], klucz: "alarm|" + nazwa + "|" + idAlarmu(a), "data-pozycja": o.pozycja === undefined ? null : String(o.pozycja) },
    plakietka(poziom, ETYKIETY_ALARMOW[a.poziom] || "Alarm", OPISY.stany.alarm[a.poziom] || null),
    h("div", { klasa: "alarm-tresc" },
      h("p", { klasa: "alarm-tekst" }, tekstLub(a.tekst, "Alarm bez opisu.")),
      typeof a.rada === "string" && a.rada ? h("p", { klasa: "alarm-rada" }, h("strong", null, "Co zrobić: "), a.rada) : null,
      h("p", { klasa: "alarm-pigulki" },
        o.zSerwerem ? h("a", { href: adresSerwera(nazwa), klasa: "plakietka-rola" }, nazwa) : null,
        element ? h("a", { href: element.adres }, element.tekst) : h("span", { klasa: "przyciszone", opis: OPISY.stany.alarmObszar }, "Dotyczy: " + (OBSZARY_ALARMOW[a.obszar] || String(a.obszar || "—"))),
        wyciszenie ? plakietkaWyciszenia(wyciszenie, "wyciszenie") : null),
      o.bezDzialan ? null : alarmyDzialaniaKarty(a, nazwa, st)),
    h("div", { klasa: "alarm-boczne" },
      a.od ? h("span", { klasa: "k-maly", opis: OPISY.stany.alarmCzas + " Początek: " + (dataGodzina(a.od) || "nieznany") + ".", tabindex: "-1" }, "od " + (wiekOd(a.od) || "chwili")) : null,
      linkStrzalka("Szczegóły", adresAlarmu(nazwa, a))));
}
