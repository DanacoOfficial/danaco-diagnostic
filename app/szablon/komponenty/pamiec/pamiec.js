import { ROZMIAR_STRONY_B } from "../../wspolne/stale.js";
import { bajty, bajtyCzesci, ilosc, liczba, liczbaLub, pobierz, procent, tablica, tekstLub, zakres } from "../../wspolne/formatowanie.js";
import { h, s } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { PODWIDOKI_PAMIECI, adresGrupy, adresObszaru } from "../../wspolne/trasy.js";
import { gorszy, progi, stopien } from "../../wspolne/oceny.js";
import { plakietka, plakietkaOceny } from "../plakietka/plakietka.js";
import { miernik } from "../miernik/miernik.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { blok } from "../blok/blok.js";
import { komunikat, niedostepna } from "../komunikat/komunikat.js";
import { ETYKIETY_OCENY_OBSZARU, ETYKIETY_RODZAJU_GRUPY, etykietaGrupy, notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { wierszProcesu } from "../procesy/procesy.js";

/* ---------- Pamięć ---------- */
export function ocenaPamieci(m) {
  if (!m || typeof m !== "object" || !(m.razem_b > 0) || !Number.isFinite(m.dostepne_b)) return null;
  return stopien((m.dostepne_b / m.razem_b) * 100, progi().pamiec_dostepna_proc, true);
}

/* Ruch wymiany to suma stron wczytywanych i zapisywanych na sekundę — tak samo liczy ją alarm „wymiana” w zapleczu (`alarmy.py`), więc ocena kafelka,
   zdanie o pamięci zapasowej i statystyka mówią to samo (A08-04). */
export function ruchWymiany(m) {
  return liczbaLub(m.wymiana_we_na_s, 0) + liczbaLub(m.wymiana_wy_na_s, 0);
}

export function ocenaSwapu(st) {
  const m = st.pamiec;
  if (!m || typeof m !== "object" || !(m.swap_razem_b > 0)) return null;
  return gorszy(stopien((liczbaLub(m.swap_uzyte_b, 0) / m.swap_razem_b) * 100, progi().swap_proc), stopien(ruchWymiany(m), progi().wymiana_strony_na_s));
}

export function grupyPamieci(st) {
  return tablica(pobierz(st, "pamiec", "grupy")).filter((g) => g && typeof g === "object").slice().sort((a, b) => liczbaLub(b.pamiec_b, 0) - liczbaLub(a.pamiec_b, 0));
}

export function ocenaObszaruPamiec(ctx) {
  const m = ctx.st.pamiec;
  if (!m || typeof m !== "object" || m.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o pamięci" };
  const poziom = gorszy(gorszy(ocenaPamieci(m), ocenaSwapu(ctx.st)), stopien(pobierz(ctx.st, "procesor", "psi", "pamiec_full10"), progi().psi_pamiec_full10)) || "ok";
  const doSprawdzenia = grupyPamieci(ctx.st).filter((g) => g.uwaga).length;
  return {
    poziom: poziom === "ok" && doSprawdzenia ? "uwaga" : poziom,
    fakt: (bajty(m.dostepne_b) || "—") + " dostępne z " + (bajty(m.razem_b) || "—") + (liczbaLub(m.swap_razem_b, 0) > 0 ? ", w pamięci zapasowej " + (bajty(m.swap_uzyte_b) || "—") : ""),
    znacznik: doSprawdzenia ? { tekst: String(doSprawdzenia), poziom: poziom === "krytyczne" ? "krytyczne" : "uwaga", etykieta: ilosc(doSprawdzenia, "grupa do sprawdzenia", "grupy do sprawdzenia", "grup do sprawdzenia") }
      : (poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] }),
  };
}

function zdanieSwapu(m) {
  const pr = progi();
  const razem = liczbaLub(m.swap_razem_b, 0);
  const uzyte = liczbaLub(m.swap_uzyte_b, 0);
  const ruch = ruchWymiany(m);
  if (razem <= 0) return "Ten serwer nie ma pamięci zapasowej na dysku (swap).";
  if ((stopien(ruch, pr.wymiana_strony_na_s) || "ok") !== "ok") return "System bez przerwy przenosi dane między pamięcią a dyskiem, przez co serwer zwalnia. Brakuje pamięci RAM.";
  if ((stopien((uzyte / razem) * 100, pr.swap_proc) || "ok") !== "ok") return "Pamięć zapasowa jest mocno zajęta, ale system teraz prawie z niej nie korzysta. To nie bieżący problem, tylko ślad wcześniejszego braku pamięci RAM.";
  if (uzyte > 0) return "Pamięć zapasowa jest częściowo zajęta, ale system teraz z niej nie korzysta. To nie szkodzi.";
  return "Pamięć zapasowa jest pusta.";
}

const ZDANIA_PAMIECI = { ok: "Pamięci wystarczy.", uwaga: "Pamięci robi się mało: serwer zacznie zwalniać.", krytyczne: "Pamięci prawie nie ma: system może zacząć zamykać programy." };

/* Trzy odcinki paska sumują się do całej pamięci: zajęta przez programy (`uzyte_b` = razem − dostępna), do odzyskania (dostępna − wolna, czyli pamięć podręczna,
   którą system odda programom) i wolna. Pamięć podręczna liczona osobno (`podreczna_b`) zachodzi na „dostępną”, więc jako odcinek przekraczałaby 100 % (A08-13). */
export function doOdzyskania(m) {
  const razem = liczbaLub(m.razem_b, 0);
  if (!(razem > 0) || !Number.isFinite(m.uzyte_b) || !Number.isFinite(m.wolne_b)) return null;
  return Math.max(0, razem - m.uzyte_b - m.wolne_b);
}

function pasekPamieci(m) {
  const razem = liczbaLub(m.razem_b, 0);
  const odzyskiwalna = doOdzyskania(m);
  const udzial = (v) => (razem > 0 && Number.isFinite(v) ? zakres((v / razem) * 100, 0, 100) : 0);
  return h("div", { klasa: "blok", klucz: "pasek-pamieci" },
    h("span", { klasa: "pamiec-pasek", rola: "img", etykieta: "Podział pamięci: zajęta przez programy " + (bajty(m.uzyte_b) || "brak danych") + ", do odzyskania " + (bajty(odzyskiwalna) || "brak danych") + ", wolna " + (bajty(m.wolne_b) || "brak danych") },
      s("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false" },
        s("rect", { class: "miernik-tor pamiec-tor", x: 0, y: 0, width: 100, height: 10 }),
        s("rect", { class: "pamiec-seg-programy", x: 0, y: 0, width: udzial(m.uzyte_b).toFixed(2), height: 10 }),
        s("rect", { class: "pamiec-seg-podreczna", x: udzial(m.uzyte_b).toFixed(2), y: 0, width: udzial(odzyskiwalna).toFixed(2), height: 10 }))),
    h("div", { klasa: "pamiec-legenda", "data-przegladanie": "", klucz: "legenda-pamieci" },
      h("span", { opis: OPISY.zasoby.ramProgramy, klucz: "l1" }, h("i", { klasa: "pamiec-probka-programy" }), "Zajęta przez programy " + (bajty(m.uzyte_b) || "—")),
      h("span", { opis: OPISY.zasoby.ramPodreczna, klucz: "l2" }, h("i", { klasa: "pamiec-probka-podreczna" }), "Do odzyskania " + (bajty(odzyskiwalna) || "—")),
      h("span", { opis: OPISY.zasoby.ramWolna, klucz: "l3" }, h("i", { klasa: "pamiec-probka-wolna" }), "Wolna " + (bajty(m.wolne_b) || "—"))),
    h("p", { klasa: "blok-opis" }, (ZDANIA_PAMIECI[ocenaPamieci(m) || "ok"]) + " " + zdanieSwapu(m)));
}

export const PODWIDOKI_PAMIECI_NAZWY = { grupy: "Grupy", procesy: "Największe procesy", swap: "Pamięć zapasowa (swap)" };
const OPIS_JEDNOSTKI_WYMIANY = "Jednostka „stron/s” to strony pamięci (po 4 KiB) na sekundę.";

export function trescPamiec(ctx, podwidok) {
  const st = ctx.st;
  const m = st.pamiec;
  const brak = niedostepna(m);
  if (brak || !m || typeof m !== "object") return { statystyki: [], tresc: [brak || komunikat("uwaga", "Brak danych o pamięci.")] };
  const razem = liczbaLub(m.razem_b, 0);
  const swapRazem = liczbaLub(m.swap_razem_b, 0);
  const ruch = ruchWymiany(m);
  const czDost = bajtyCzesci(m.dostepne_b);
  const czSwap = bajtyCzesci(m.swap_uzyte_b);
  const pozDost = ocenaPamieci(m) || "ok";
  const statyst = [
    { etykieta: "Dostępna", wartosc: czDost && czDost.wartosc, jednostka: czDost && czDost.jednostka, kontekst: "z " + (bajty(razem) || "—"), plakietka: pozDost === "ok" ? null : plakietkaOceny(pozDost), opis: OPISY.zasoby.ramDostepna },
    { etykieta: "Zajęta przez programy", wartosc: bajty(m.uzyte_b), opis: OPISY.zasoby.ramProgramy, slowna: true },
    { etykieta: "Pamięć podręczna", wartosc: bajty(m.podreczna_b), opis: OPISY.zasoby.ramPodreczna, slowna: true },
    swapRazem > 0
      ? { etykieta: "Pamięć zapasowa zajęta", wartosc: czSwap && czSwap.wartosc, jednostka: czSwap && czSwap.jednostka, kontekst: "z " + bajty(swapRazem), opis: OPISY.zasoby.swapZajety }
      : { etykieta: "Pamięć zapasowa", wartosc: "Brak", slowna: true, opis: "Ten serwer nie ma pamięci zapasowej na dysku (swap)." },
    { etykieta: "Przenoszenie do pamięci zapasowej", wartosc: liczba(ruch, 0), jednostka: "stron/s", kontekst: ruch > 0 ? "ok. " + bajty(ruch * ROZMIAR_STRONY_B) + "/s" : null, opis: OPISY.zasoby.wymiana + " " + OPIS_JEDNOSTKI_WYMIANY },
    { etykieta: "Programy zamknięte z braku pamięci", wartosc: liczba(m.oom_od_rozruchu, 0), kontekst: "od uruchomienia serwera", opis: OPISY.zasoby.oom },
  ];
  const przelacznik = h("nav", { klasa: "obszary-przelacznik-serwera", "aria-label": "Widok pamięci", klucz: "podwidoki" }, PODWIDOKI_PAMIECI.map((p) => h("a", {
    klasa: "obszary-pigulka", href: adresObszaru(ctx.nazwa, "pamiec", p), "aria-current": p === podwidok ? "page" : null, klucz: "podwidok|" + p,
  }, PODWIDOKI_PAMIECI_NAZWY[p])));
  let lista;
  if (podwidok === "procesy" || podwidok === "swap") {
    const swapowe = podwidok === "swap";
    const procesy = tablica(swapowe ? m.najwieksze_swap : m.najwieksze).filter((p) => p && typeof p === "object");
    const idTab = swapowe ? "tabela-swap" : "tabela-najwieksze";
    lista = blok({ klucz: "lista-" + podwidok, tytul: PODWIDOKI_PAMIECI_NAZWY[podwidok], klasaTytulu: "k-tytul-karty", poziom: "h2",
      podtytul: swapowe ? (Number.isFinite(m.swap_procesow_b) ? "Dane procesów w pamięci zapasowej: razem " + bajty(m.swap_procesow_b) + "." : OPISY.procesy.swap) : "Każdy proces można zakończyć osobnym przyciskiem. Procesy ważne dla systemu też można zakończyć: okno potwierdzenia opisze skutek." },
      notatkaNapraw(ctx),
      h("div", { klucz: "lista|" + idTab, "data-lista": idTab }, tabelaStopniowa({
        id: idTab, rejestr: "procesy", etykieta: swapowe ? "Procesy z największą ilością danych w pamięci zapasowej" : "Największe procesy według pamięci", start: 10, krok: 20,
        kolumny: (swapowe
          ? [{ id: "proces", naglowek: "Proces", glowna: true }, { id: "swap", naglowek: "Na dysku (swap)", liczba: true, opisRef: "kolumny.procesy.swap" }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 2 }]
          : [{ id: "proces", naglowek: "Proces", glowna: true }, { id: "pamiec", naglowek: "Pamięć", liczba: true }])
          .concat([
            { id: "cpu", naglowek: "Procesor", liczba: true, priorytet: 3 }, { id: "grupa", naglowek: "Należy do", priorytet: 2, klasa: "tabela-kol-grupa" }, { id: "rola", naglowek: "Rola", priorytet: 2 },
            { id: "od", naglowek: "Działa od", priorytet: 4 }, { id: "uzytkownik", naglowek: "Użytkownik", priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true },
          ]),
        wiersze: procesy.map((p) => wierszProcesu(p, ctx, idTab, { swap: swapowe })), pusty: "Brak danych o procesach.",
      })));
  } else {
    const grupy = grupyPamieci(st);
    const maks = grupy.length ? liczbaLub(grupy[0].pamiec_b, 1) || 1 : 1;
    const wiersze = grupy.map((g) => ({
      klucz: g.rodzaj + ":" + g.nazwa, klasa: g.uwaga ? "tabela-problem" : null,
      komorki: {
        nazwa: { tresc: [linkWiersza(tekstLub(g.nazwa, "grupa"), adresGrupy(ctx.nazwa, g)), drugaLinia(etykietaGrupy(g.nazwa) !== g.nazwa ? etykietaGrupy(g.nazwa) : null)] },
        rodzaj: { tresc: ETYKIETY_RODZAJU_GRUPY[g.rodzaj] || String(g.rodzaj), opis: OPISY.stany.rodzajGrupy[g.rodzaj] || OPISY.stany.rodzajGrupy.inne },
        pamiec: { klasa: "tabela-komorka-miernik", tresc: [
          bajty(g.pamiec_b) || "—", razem > 0 && Number.isFinite(g.pamiec_b) ? h("span", { klasa: "tabela-pod-wartoscia" }, procent((g.pamiec_b / razem) * 100) + " pamięci") : null,
          miernik({ wartosc: liczbaLub(g.pamiec_b, 0), maks, poziom: "info", etykieta: "Udział grupy " + g.nazwa + " w pamięci" })] },
        swap: Number(g.swap_b) > 0 ? bajty(g.swap_b) : h("span", { klasa: "brak" }, "0"),
        procesy: liczba(g.procesy, 0),
        uwaga: g.uwaga ? { tresc: plakietka("uwaga", "Do przejrzenia"), opis: g.uwaga } : { tresc: h("span", { klasa: "przyciszone" }, "Nic podejrzanego"), opis: "Diagnostyka nie widzi nic niepokojącego w tej grupie: jej pamięć wygląda na potrzebną." },
      },
    }));
    lista = blok({ klucz: "lista-grupy", tytul: "Co zajmuje pamięć", klasaTytulu: "k-tytul-karty", podtytul: "Grupy programów: usługi, kontenery, sesje i maszyny. Nazwa prowadzi do szczegółów grupy z jej największymi procesami." },
      h("div", { klucz: "lista|tabela-grupy", "data-lista": "tabela-grupy" }, tabelaStopniowa({
        id: "tabela-grupy", rejestr: "grupy", etykieta: "Grupy programów zajmujące pamięć", start: 10, krok: 20,
        kolumny: [
          { id: "nazwa", naglowek: "Nazwa", glowna: true }, { id: "pamiec", naglowek: "Pamięć", liczba: true, klasa: "tabela-komorka-miernik" },
          { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "uwaga", naglowek: "Ocena", priorytet: 2 },
          { id: "swap", naglowek: "Na dysku (swap)", liczba: true, priorytet: 2 }, { id: "procesy", naglowek: "Procesy", liczba: true, priorytet: 3 },
        ],
        wiersze, pusty: "Brak danych o grupach pamięci.",
      })));
  }
  return { statystyki: statyst, tresc: [pasekPamieci(m), h("div", { klasa: "blok", klucz: "przelacznik" }, przelacznik), lista] };
}
