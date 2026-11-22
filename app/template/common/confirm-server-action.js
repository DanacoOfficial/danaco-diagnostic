// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "./stale.js";
import { runServerAction, serverActionFacts, serverActionList, serverActionNotice } from "./server-action.js";
import { confirmAction } from "../components/confirm/confirm.js";
import { powiadom } from "../components/notification/notification.js";

/* ---------- Czynność serwera z oknem potwierdzenia (zgłoszenie wspólnego klocka czynności serwera) ----------
   `confirmServerAction({ client, action | actions, verb, title, target, facts, effects, warnings, risk, reversible, preview, danger, server, errorTexts, onError, successMessage, onSuccess })`
   otwiera okno klocka `confirm`; dopiero po zgodzie woła usługę (`actionPrepare` → `actionExecute`, część bez DOM w `server-action.js`). Kilka czynności (`actions`) to jedno okno
   i jedna pętla; po błędzie ten sam przycisk ponawia tylko niewykonane czynności. Zwraca obietnicę: true po wykonaniu, false po „Anuluj”. Po sukcesie: powiadomienie, `onSuccess(wynik)`
   (jedna czynność — odpowiedź usługi, kilka — tablica odpowiedzi) i unieważnienie odczytu dziennika czynności. */
export function confirmServerAction(spec) {
  const actions = serverActionList(spec);
  const results = [];
  return confirmAction({
    verb: spec.verb, title: spec.title, target: spec.target || null, facts: serverActionFacts(spec), preview: spec.preview || [],
    danger: spec.danger === true, risk: spec.risk, reversible: spec.reversible,
    onConfirm: async () => {
      for (let index = results.length; index < actions.length; index += 1) results.push(await runServerAction(spec.client, actions[index], spec));
    },
  }).then((confirmed) => {
    if (!confirmed) return false;
    app.dziennik.pobrano = 0;
    powiadom(serverActionNotice(spec, results), "ok");
    if (typeof spec.onSuccess === "function") spec.onSuccess(results.length === 1 ? results[0] : results);
    return true;
  });
}
