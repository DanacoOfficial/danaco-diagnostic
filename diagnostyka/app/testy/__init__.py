"""Testy programu diagnostycznego: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`"""

from diagnostyka.dziennik import dziennik

# Wpisy z testów nie trafiają do dziennika systemowego pod identyfikatorem działającej usługi (danaco-diagnostyka),
# gdzie wyglądałyby jak jej prawdziwe błędy; testy sprawdzające wpisy podstawiają własnego odbiorcę.
dziennik.ustaw_odbiorce(lambda poziom, tekst: None)
