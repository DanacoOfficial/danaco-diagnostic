"""Warstwa 3: zbieracze stanu serwera. Każdy moduł czyta jedno źródło (/proc, systemd, Docker, pliki, agent kopii) i oddaje jedną sekcję
stanu; `stan.zbierz_serwer` składa z nich próbkę serwera. Zbieracze importują tylko warstwy 0–2 i siebie nawzajem, nigdy domen ani akcji."""
