import { ocenaObszaruProcesy, trescProcesy } from "../komponenty/procesy/procesy.js";
import { ocenaObszaruProcesor, trescProcesor } from "../komponenty/procesor/procesor.js";
import { ocenaObszaruPamiec, trescPamiec } from "../komponenty/pamiec/pamiec.js";
import { ocenaObszaruDyski, trescDyski } from "../komponenty/dyski/dyski.js";
import { ocenaObszaruUslugi, trescUslugi } from "../komponenty/uslugi/uslugi.js";
import { ocenaObszaruKontenery, trescKontenery } from "../komponenty/kontenery/kontenery.js";
import { ocenaObszaruMaszyny, trescMaszyny } from "../komponenty/maszyny/maszyny.js";
import { ocenaObszaruSiec, trescSiec } from "../komponenty/siec/siec.js";
import { ocenaObszaruSesje, trescSesje } from "../komponenty/sesje-claude/sesje-claude.js";
import { ocenaObszaruKosz, trescKosz } from "../komponenty/kosz/kosz.js";
import { ocenaObszaruKopie, trescKopie } from "../komponenty/kopie/kopie.js";
import { ocenaObszaruDostep, trescDostep } from "../komponenty/dostep/dostep.js";
import { ocenaObszaruZadania, trescZadania } from "../komponenty/zadania/zadania.js";
import { ocenaObszaruAktualizacje, trescAktualizacje } from "../komponenty/aktualizacje/aktualizacje.js";
import { ocenaObszaruTrend, trescTrend } from "../komponenty/wykres/wykres.js";
import { ocenaObszaruAlarmy, trescAlarmy } from "../komponenty/alarmy/alarmy.js";
import { ocenaObszaruNaprawy, trescNaprawy } from "../komponenty/historia-napraw/historia-napraw.js";
import { ocenaObszaruKonta, trescKonta } from "../komponenty/konta/konta.js";
import { ocenaObszaruZapora, trescZapora } from "../komponenty/zapora/zapora.js";
import { ocenaObszaruDzienniki, trescDzienniki } from "../komponenty/dzienniki/dzienniki.js";
import { ocenaObszaruWitryny, trescWitryny } from "../komponenty/witryny/witryny.js";
import { ocenaObszaruDanacoToo, trescDanacoTooLadowanie } from "../komponenty/danaco-too/danaco-too-ladowanie.js";
import { ocenaObszaruCentrumNapraw, trescCentrumNaprawLadowanie } from "../komponenty/centrum-napraw/centrum-napraw-ladowanie.js";
import { ocenaObszaruPolaczenia, trescPolaczeniaLadowanie } from "../komponenty/polaczenia/polaczenia-ladowanie.js";
import { ocenaObszaruAutomatyzacje, trescAutomatyzacjeLadowanie } from "../komponenty/automatyzacje/automatyzacje-ladowanie.js";
import { ocenaObszaruUwierzytelnienia, trescUwierzytelnieniaLadowanie } from "../komponenty/uwierzytelnienia/uwierzytelnienia-ladowanie.js";

/* ---------- Rejestr obszarów (kolejność wiążąca) ---------- */
export const OBSZARY = [
  { id: "alarmy", tytul: "Alarmy", ocena: ocenaObszaruAlarmy, tresc: trescAlarmy, wstep: null },
  { id: "procesor", tytul: "Procesor", ocena: ocenaObszaruProcesor, tresc: trescProcesor, wstep: null },
  { id: "pamiec", tytul: "Pamięć", ocena: ocenaObszaruPamiec, tresc: trescPamiec, wstep: null },
  { id: "dyski", tytul: "Dyski", ocena: ocenaObszaruDyski, tresc: trescDyski, wstep: null },
  { id: "uslugi", tytul: "Usługi", ocena: ocenaObszaruUslugi, tresc: trescUslugi, wstep: null },
  { id: "zadania", tytul: "Zadania", ocena: ocenaObszaruZadania, tresc: trescZadania, wstep: null },
  { id: "automatyzacje", tytul: "Automatyzacje", ocena: ocenaObszaruAutomatyzacje, tresc: trescAutomatyzacjeLadowanie, wstep: null },
  { id: "kontenery", tytul: "Kontenery", ocena: ocenaObszaruKontenery, tresc: trescKontenery, wstep: null },
  { id: "procesy", tytul: "Procesy", ocena: ocenaObszaruProcesy, tresc: trescProcesy, wstep: null },
  { id: "maszyny", tytul: "Maszyny wirtualne", ocena: ocenaObszaruMaszyny, tresc: trescMaszyny, wstep: null },
  { id: "siec", tytul: "Sieć", ocena: ocenaObszaruSiec, tresc: trescSiec, wstep: null },
  { id: "polaczenia", tytul: "Połączenia", ocena: ocenaObszaruPolaczenia, tresc: trescPolaczeniaLadowanie, wstep: null },
  { id: "sesje", tytul: "Sesje Claude", ocena: ocenaObszaruSesje, tresc: trescSesje, wstep: null },
  { id: "kosz", tytul: "Kosz", ocena: ocenaObszaruKosz, tresc: trescKosz, wstep: null },
  { id: "kopie", tytul: "Kopie zapasowe", ocena: ocenaObszaruKopie, tresc: trescKopie, wstep: null },
  { id: "aktualizacje", tytul: "Aktualizacje", ocena: ocenaObszaruAktualizacje, tresc: trescAktualizacje, wstep: null },
  { id: "dostep", tytul: "Dostęp", ocena: ocenaObszaruDostep, tresc: trescDostep, wstep: null },
  { id: "uwierzytelnienia", tytul: "Uwierzytelnienia", ocena: ocenaObszaruUwierzytelnienia, tresc: trescUwierzytelnieniaLadowanie, wstep: null },
  { id: "konta", tytul: "Konta", ocena: ocenaObszaruKonta, tresc: trescKonta, wstep: null },
  { id: "zapora", tytul: "Zapora", ocena: ocenaObszaruZapora, tresc: trescZapora, wstep: null },
  { id: "dzienniki", tytul: "Dzienniki", ocena: ocenaObszaruDzienniki, tresc: trescDzienniki, wstep: null },
  { id: "witryny", tytul: "Witryny", ocena: ocenaObszaruWitryny, tresc: trescWitryny, wstep: null },
  { id: "danaco-too", tytul: "Danaco Too", ocena: ocenaObszaruDanacoToo, tresc: trescDanacoTooLadowanie, wstep: null },
  { id: "trend", tytul: "Ostatnia godzina", ocena: ocenaObszaruTrend, tresc: trescTrend, wstep: null },
  { id: "centrum-napraw", tytul: "Centrum napraw", ocena: ocenaObszaruCentrumNapraw, tresc: trescCentrumNaprawLadowanie, wstep: "Problemy wykryte w stanie serwera z gotową naprawą: pojedynczo albo hurtem, zawsze przez okno skutków." },
  { id: "naprawy", tytul: "Naprawy", ocena: ocenaObszaruNaprawy, tresc: trescNaprawy, wstep: null },
];

export function obszarPoId(idObszaru) {
  return OBSZARY.find((o) => o.id === idObszaru) || null;
}

export function bezpiecznie(idObszaru, funkcja, zapasowy) {
  try {
    return funkcja();
  } catch (blad) {
    console.error("Nie udało się zbudować sekcji " + idObszaru, blad);
    return zapasowy;
  }
}

export function ocenyObszarow(ctx) {
  const wynik = {};
  for (const o of OBSZARY) wynik[o.id] = bezpiecznie(o.id, () => o.ocena(ctx), { poziom: "neutralna", fakt: "Nie udało się ocenić tego obszaru" });
  return wynik;
}
