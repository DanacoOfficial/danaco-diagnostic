// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { ocenaObszaruProcesy, trescProcesy } from "../components/processes/processes.js";
import { ocenaObszaruProcesor, trescProcesor } from "../components/processor/processor.js";
import { ocenaObszaruPamiec, trescPamiec } from "../components/memory/memory.js";
import { ocenaObszaruDyski, trescDyski } from "../components/disks/disks.js";
import { ocenaObszaruUslugi, trescUslugi } from "../components/services/services.js";
import { ocenaObszaruKontenery, trescKontenery } from "../components/containers/containers.js";
import { ocenaObszaruMaszyny, trescMaszyny } from "../components/vms/vms.js";
import { ocenaObszaruSiec, trescSiec } from "../components/network/network.js";
import { ocenaObszaruSesje, trescSesje } from "../components/code-cli-sessions/code-cli-sessions.js";
import { ocenaObszaruAgenci, trescAgenciLadowanie } from "../components/model-agents/model-agents-loading.js";
import { ocenaObszaruKosz, trescKosz } from "../components/trash/trash.js";
import { ocenaObszaruKopie, trescKopie } from "../components/backups/backups.js";
import { ocenaObszaruDostep, trescDostep } from "../components/access/access.js";
import { ocenaObszaruZadania, trescZadania } from "../components/tasks/tasks.js";
import { ocenaObszaruAktualizacje, trescAktualizacje } from "../components/updates/updates.js";
import { ocenaObszaruTrend, trescTrend } from "../components/chart/chart.js";
import { ocenaObszaruAlarmy, trescAlarmy } from "../components/alerts/alerts.js";
import { ocenaObszaruNaprawy, trescNaprawy } from "../components/repair-history/repair-history.js";
import { ocenaObszaruKonta, trescKontaLadowanie } from "../components/accounts/accounts-loading.js";
import { ocenaObszaruZapora, trescZaporaLadowanie } from "../components/firewall/firewall-loading.js";
import { ocenaObszaruDzienniki, trescDzienniki } from "../components/logs/logs.js";
import { ocenaObszaruWitryny, trescWitryny } from "../components/sites/sites.js";
import { ocenaObszaruDanacoToo, trescDanacoTooLadowanie } from "../components/danaco-too/danaco-too-loading.js";
import { ocenaObszaruCentrumNapraw, trescCentrumNaprawLadowanie } from "../components/repair-center/repair-center-loading.js";
import { ocenaObszaruPolaczenia, trescPolaczeniaLadowanie } from "../components/connections/connections-loading.js";
import { ocenaObszaruAutomatyzacje, trescAutomatyzacjeLadowanie } from "../components/automations/automations-loading.js";
import { ocenaObszaruUwierzytelnienia, trescUwierzytelnieniaLadowanie } from "../components/credentials/credentials-loading.js";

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
