# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Testy programu diagnostycznego: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`"""

from danaco_diagnostic.log import dziennik

# Wpisy z testów nie trafiają do dziennika systemowego pod identyfikatorem działającej usługi (danaco-diagnostic),
# gdzie wyglądałyby jak jej prawdziwe błędy; testy sprawdzające wpisy podstawiają własnego odbiorcę.
dziennik.ustaw_odbiorce(lambda poziom, tekst: None)

# Testy dróg SSH zakładają usługę root (polecenia z setpriv); gałąź usługi bez roota (sudo) sprawdza osobny test.
from unittest import mock as _mock

_mock.patch("danaco_diagnostic.neighbors._dziala_jako_root", return_value=True).start()
