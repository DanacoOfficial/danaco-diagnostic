// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { serviceConnected } from "../../common/service-connection.js";
import { dataGodzina, liczbaLub, tablica } from "../../common/formatting.js";
import { obszarPolaczony, obszarZPakietuLubBrak } from "../alerts/area-load.js";
import { pustyKomunikat } from "../message/message.js";
import { blokPunktowKopii } from "../backup-point-restore/backup-point-restore.js";
import { alarmyPosortowane } from "../alarm/alarm.js";
import { LIMIT_ZARZADZANIA_MS, wpisZarzadzania } from "../../common/management.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { odswiezWidok } from "../../common/view-rendering.js";

/* ---------- Kopie zapasowe (Veeam): ocena kafla, pomocniki odczytów stronicowanych i ładowanie rendering z pakietu „obszary” (README); widok (`backups-view.js`) leży w pakiecie ---------- */
export function ocenaObszaruKopie(ctx) {
  const k = ctx.st.kopie;
  if (!k || typeof k !== "object") return { poziom: "neutralna", fakt: "Brak danych o kopiach" };
  if (k.brak_agenta) return { poziom: "neutralna", fakt: "Brak agenta kopii" };
  const alarmy = alarmyPosortowane(ctx.st).filter((a) => a.obszar === "kopie");
  const poziom = alarmy.some((a) => a.poziom === "krytyczny") ? "krytyczne" : alarmy.length ? "uwaga" : "ok";
  return { poziom, fakt: k.ostatnia_udana ? "Ostatnia udana: " + dataGodzina(k.ostatnia_udana) : "Brak udanej kopii" };
}

/* Strony wyników pobieranych na żądanie (starsze kopie, historia instalacji): kolejne strony dopisują się do listy bez powtórzeń. */
export const odczytyNaZadanieDostepne = serviceConnected;

export function stronaOdczytu(klucz) {
  const w = wpisZarzadzania(klucz);
  if (!w.strona) w.strona = { wpisy: [], razem: null, trwa: false, blad: null };
  return w.strona;
}

export async function pobierzStroneOdczytu(serwer, odczyt, strona, parametry, opcje) {
  if (strona.trwa) return;
  strona.trwa = true;
  strona.blad = null;
  odswiezWidok();
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt, parametry }, LIMIT_ZARZADZANIA_MS);
  strona.trwa = false;
  if (r.ok) {
    const nowe = tablica(r.dane[opcje.pole]).filter((x) => x && typeof x === "object");
    const znane = new Set(strona.wpisy.map(opcje.klucz));
    strona.wpisy = strona.wpisy.concat(nowe.filter((x) => !znane.has(opcje.klucz(x))));
    strona.razem = liczbaLub(r.dane.razem, strona.wpisy.length);
  } else {
    strona.blad = r.blad || "Nie udało się pobrać danych z serwera.";
  }
  odswiezWidok();
}

/* Bez połączenia z usługą (strona z pliku) pakietu nie da się pobrać: lista punktów kopii z zapisanego stanu zostaje, przeglądanie i sesje wymagają połączenia. */
export function trescKopie(ctx) {
  if (obszarPolaczony()) return obszarZPakietuLubBrak(ctx, "backupsAreaContent", "Kopie zapasowe", "kopie");
  return { statystyki: [], tresc: [pustyKomunikat("Sesje kopii i dzienniki są dostępne, gdy strona ma połączenie z usługą diagnostyki. Poniżej punkty kopii z ostatniego zapisanego stanu.", "info"), blokPunktowKopii(ctx)] };
}
