"""
Konfiguracja WindowBlindsAgent.
Można załadować z zmiennych środowiskowych lub .env
"""

from dataclasses import dataclass


@dataclass
class BlindsAgentConfig:
    """Konfiguracja agenta rolet."""
    
    # Próg światła dziennego - poniżej tej wartości zamykamy rolety (noc)
    night_threshold: float = 0.3
    
    # Próg światła dziennego - powyżej tej wartości otwieramy rolety (dzień)
    day_threshold: float = 0.4
    
    # Próg temperatury zewnętrznej - powyżej tej wartości zamykamy rolety
    # aby chronić przed upałem (°C)
    heat_protection_temp: float = 28.0
    
    # Próg różnicy temperatur wewnątrz i na zewnątrz dla ochrony przed upałem
    temp_diff_threshold: float = 5.0
    
    # Czy zamykać rolety w nocy (dla prywatności)
    close_at_night: bool = True
    
    # Interwał odpytywania symulatora (sekundy)
    poll_interval: float = 0.5

