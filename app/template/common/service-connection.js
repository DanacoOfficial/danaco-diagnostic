// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "./stale.js";

/* Połączenie strony z usługą: tryb „na żywo”, sesja i adres (stan strony `app` albo podany obiekt). Zastępuje `printerConnected`, `cloudConnected`, `viewConnected`… */
export function serviceConnected(state = app) {
  return !!state && state.tryb === "na-zywo" && !!state.sesja && !!state.adres;
}
