import { ocenaObszaruProcesy, trescProcesy } from "../komponenty/procesy/procesy.js";
import { ocenaObszaruProcesor, trescProcesor } from "../komponenty/procesor/procesor.js";
import { ocenaObszaruPamiec, trescPamiec } from "../komponenty/pamiec/pamiec.js";
import { ocenaObszaruDyski, trescDyski } from "../komponenty/dyski/dyski.js";
import { ocenaObszaruUslugi, trescUslugi } from "../komponenty/uslugi/uslugi.js";
import { ocenaObszaruKontenery, trescKontenery } from "../komponenty/kontenery/kontenery.js";
import { ocenaObszaruMaszyny, trescMaszyny } from "../komponenty/maszyny/maszyny.js";
import { ocenaObszaruSiec, trescSiec } from "../komponenty/siec/siec.js";
import { ocenaObszaruSesje, trescSesje } from "../komponenty/sesje-claude/sesje-claude.js";
import { ocenaObszaruAgenci, trescAgenciLadowanie } from "../komponenty/agenci-modelu/agenci-modelu-ladowanie.js";
import { ocenaObszaruKosz, trescKosz } from "../komponenty/kosz/kosz.js";
import { ocenaObszaruKopie, trescKopie } from "../komponenty/kopie/kopie.js";
import { ocenaObszaruDostep, trescDostep } from "../komponenty/dostep/dostep.js";
import { ocenaObszaruZadania, trescZadania } from "../komponenty/zadania/zadania.js";
import { ocenaObszaruAktualizacje, trescAktualizacje } from "../komponenty/aktualizacje/aktualizacje.js";
import { ocenaObszaruTrend, trescTrend } from "../komponenty/wykres/wykres.js";
import { ocenaObszaruAlarmy, trescAlarmy } from "../komponenty/alarmy/alarmy.js";
import { ocenaObszaruNaprawy, trescNaprawy } from "../komponenty/historia-napraw/historia-napraw.js";
import { ocenaObszaruKonta, trescKontaLadowanie } from "../komponenty/konta/konta-ladowanie.js";
import { ocenaObszaruZapora, trescZaporaLadowanie } from "../komponenty/zapora/zapora-ladowanie.js";
import { ocenaObszaruDzienniki, trescDzienniki } from "../komponenty/dzienniki/dzienniki.js";
import { ocenaObszaruWitryny, trescWitryny } from "../komponenty/witryny/witryny.js";
import { ocenaObszaruDanacoToo, trescDanacoTooLadowanie } from "../komponenty/danaco-too/danaco-too-ladowanie.js";
import { ocenaObszaruCentrumNapraw, trescCentrumNaprawLadowanie } from "../komponenty/centrum-napraw/centrum-napraw-ladowanie.js";
import { ocenaObszaruPolaczenia, trescPolaczeniaLadowanie } from "../komponenty/polaczenia/polaczenia-ladowanie.js";
import { ocenaObszaruAutomatyzacje, trescAutomatyzacjeLadowanie } from "../komponenty/automatyzacje/automatyzacje-ladowanie.js";
import { ocenaObszaruUwierzytelnienia, trescUwierzytelnieniaLadowanie } from "../komponenty/uwierzytelnienia/uwierzytelnienia-ladowanie.js";

/* ---------- Rejestr obszarów (kolejność wiążąca) ---------- */
export const OBSZARY = [
  { id: "alarmy", tytul: "Alarmy", ocena: ocenaObszaruAlarmy, tresc: trescAlarmy, lead: null },
  { id: "procesor", tytul: "Procesor", ocena: ocenaObszaruProcesor, tresc: trescProcesor, lead: null },
  { id: "pamiec", tytul: "Pamięć", ocena: ocenaObszaruPamiec, tresc: trescPamiec, lead: null },
  { id: "dyski", tytul: "Dyski", ocena: ocenaObszaruDyski, tresc: trescDyski, lead: null },
  { id: "uslugi", tytul: "Usługi", ocena: ocenaObszaruUslugi, tresc: trescUslugi, lead: null },
  { id: "zadania", tytul: "Zadania", ocena: ocenaObszaruZadania, tresc: trescZadania, lead: null },
  { id: "automatyzacje", tytul: "Automatyzacje", ocena: ocenaObszaruAutomatyzacje, tresc: trescAutomatyzacjeLadowanie, lead: null },
  { id: "kontenery", tytul: "Kontenery", ocena: ocenaObszaruKontenery, tresc: trescKontenery, lead: null },
  { id: "procesy", tytul: "Procesy", ocena: ocenaObszaruProcesy, tresc: trescProcesy, lead: null },
  { id: "maszyny", tytul: "Maszyny wirtualne", ocena: ocenaObszaruMaszyny, tresc: trescMaszyny, lead: null },
  { id: "siec", tytul: "Sieć", ocena: ocenaObszaruSiec, tresc: trescSiec, lead: null },
  { id: "polaczenia", tytul: "Połączenia", ocena: ocenaObszaruPolaczenia, tresc: trescPolaczeniaLadowanie, lead: null },
  { id: "sesje", tytul: "Sesje Claude", ocena: ocenaObszaruSesje, tresc: trescSesje, lead: null },
  { id: "agenci", tytul: "Agenci i konta modelu", ocena: ocenaObszaruAgenci, tresc: trescAgenciLadowanie, lead: null },
  { id: "kosz", tytul: "Kosz", ocena: ocenaObszaruKosz, tresc: trescKosz, lead: null },
  { id: "kopie", tytul: "Kopie zapasowe", ocena: ocenaObszaruKopie, tresc: trescKopie, lead: null },
  { id: "aktualizacje", tytul: "Aktualizacje", ocena: ocenaObszaruAktualizacje, tresc: trescAktualizacje, lead: null },
  { id: "dostep", tytul: "Dostęp", ocena: ocenaObszaruDostep, tresc: trescDostep, lead: null },
  { id: "uwierzytelnienia", tytul: "Uwierzytelnienia", ocena: ocenaObszaruUwierzytelnienia, tresc: trescUwierzytelnieniaLadowanie, lead: null },
  { id: "konta", tytul: "Konta", ocena: ocenaObszaruKonta, tresc: trescKontaLadowanie, lead: null },
  { id: "zapora", tytul: "Zapora", ocena: ocenaObszaruZapora, tresc: trescZaporaLadowanie, lead: null },
  { id: "dzienniki", tytul: "Dzienniki", ocena: ocenaObszaruDzienniki, tresc: trescDzienniki, lead: null },
  { id: "witryny", tytul: "Witryny", ocena: ocenaObszaruWitryny, tresc: trescWitryny, lead: null },
  { id: "danaco-too", tytul: "Danaco Too", ocena: ocenaObszaruDanacoToo, tresc: trescDanacoTooLadowanie, lead: null },
  { id: "trend", tytul: "Ostatnia godzina", ocena: ocenaObszaruTrend, tresc: trescTrend, lead: null },
  { id: "centrum-napraw", tytul: "Centrum napraw", ocena: ocenaObszaruCentrumNapraw, tresc: trescCentrumNaprawLadowanie, lead: "Problemy wykryte w stanie serwera z gotową naprawą: pojedynczo albo hurtem, zawsze przez okno skutków." },
  { id: "naprawy", tytul: "Naprawy", ocena: ocenaObszaruNaprawy, tresc: trescNaprawy, lead: null },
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
