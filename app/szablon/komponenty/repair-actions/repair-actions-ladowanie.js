import { pakietNaZadanieGotowy, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";

/* Przyciski „Przygotuj naprawę” w karcie alarmu (kopia Veeam, zombie, dysk, kosz, zapis na dysk, pamięć, pamięci podręczne, wdrożenie konfiguracji): logika w pakiecie na żądanie „repairs”. */
const NAPRAWY_ALARMOW = /^(kopie:(nieudana|brak):|proces:zombie-|dysk:|pamiec:|kontrola:zajetosc-dysku:pamiec-|kontrola:danaco-config:wdrozenie-danaco-[a-z]+-danaco-server-config:)/;

export function przyciskiNaprawyAlarmu(a, nazwa, st, ctx) {
  if (!NAPRAWY_ALARMOW.test(a.id)) return [];
  const api = pakietNaZadanieGotowy("repairs");
  if (api) return api.przyciskiNaprawy(a, nazwa, st, ctx);
  zaladujPakietNaZadanie("repairs");
  return [];
}
