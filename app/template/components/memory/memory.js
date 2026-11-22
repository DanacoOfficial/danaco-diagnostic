// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { bajty, ilosc, liczbaLub, pobierz, tablica } from "../../common/formatting.js";
import { gorszy, progi, stopien } from "../../common/ratings.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../common/for-areas.js";

/* ---------- Pamięć ---------- */
export function ocenaPamieci(m) {
  if (!m || typeof m !== "object" || !(m.razem_b > 0) || !Number.isFinite(m.dostepne_b)) return null;
  return stopien((m.dostepne_b / m.razem_b) * 100, progi().pamiec_dostepna_proc, true);
}

export function ocenaSwapu(st) {
  const m = st.pamiec;
  if (!m || typeof m !== "object" || !(m.swap_razem_b > 0)) return null;
  return gorszy(stopien((liczbaLub(m.swap_uzyte_b, 0) / m.swap_razem_b) * 100, progi().swap_proc), stopien(Math.max(liczbaLub(m.wymiana_we_na_s, 0), liczbaLub(m.wymiana_wy_na_s, 0)), progi().wymiana_strony_na_s));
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
    fakt: (bajty(m.dostepne_b) || "—") + " dostępne z " + (bajty(m.razem_b) || "—") + (liczbaLub(m.swap_razem_b, 0) > 0 ? ", swap " + (bajty(m.swap_uzyte_b) || "—") : ""),
    znacznik: doSprawdzenia ? { tekst: String(doSprawdzenia), poziom: poziom === "krytyczne" ? "krytyczne" : "uwaga", etykieta: ilosc(doSprawdzenia, "grupa do sprawdzenia", "grupy do sprawdzenia", "grup do sprawdzenia") }
      : (poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] }),
  };
}

export function zdanieSwapu(m) {
  const pr = progi();
  const razem = liczbaLub(m.swap_razem_b, 0);
  const uzyte = liczbaLub(m.swap_uzyte_b, 0);
  const ruch = Math.max(liczbaLub(m.wymiana_we_na_s, 0), liczbaLub(m.wymiana_wy_na_s, 0));
  if (razem <= 0) return "Ten serwer nie ma pamięci zapasowej na dysku (swap).";
  if ((stopien(ruch, pr.wymiana_strony_na_s) || "ok") !== "ok") return "System bez przerwy przenosi dane między pamięcią a dyskiem, przez co serwer zwalnia. Brakuje pamięci RAM.";
  if ((stopien((uzyte / razem) * 100, pr.swap_proc) || "ok") !== "ok") return "Pamięć zapasowa jest mocno zajęta, ale system teraz prawie z niej nie korzysta. To nie bieżący problem, tylko ślad wcześniejszego braku pamięci RAM.";
  if (uzyte > 0) return "Pamięć zapasowa jest częściowo zajęta, ale system teraz z niej nie korzysta. To nie szkodzi.";
  return "Pamięć zapasowa jest pusta.";
}

export const ZDANIA_PAMIECI = { ok: "Pamięci wystarczy.", uwaga: "Pamięci robi się mało: serwer zacznie zwalniać.", krytyczne: "Pamięci prawie nie ma: system może zacząć zamykać programy." };

export const PODWIDOKI_PAMIECI_NAZWY = { grupy: "Grupy", procesy: "Największe procesy", swap: "Pamięć zapasowa (swap)" };

/* Treść obszaru jest w pakiecie „obszary” (`memory-view.js`); karta (`podwidok`) wynika z adresu. Do czasu załadowania pakietu — komunikat, po błędzie — ponowienie. */
export function trescPamiec(ctx) { return trescObszaruZPakietu(ctx, "trescPamiecWidok", "Pamięć", "pamiec"); }
