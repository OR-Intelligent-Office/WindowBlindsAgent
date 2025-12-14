#!/usr/bin/env python3
"""
WindowBlindsAgent - Inteligentny agent zarządzający roletami okiennymi budynku.

Uruchomienie:
    python main.py [--url URL] [--interval SECONDS] [--quiet]

Przykłady:
    python main.py
    python main.py --url http://192.168.1.100:8080
    python main.py --interval 1.0 --quiet
"""

import asyncio
import argparse
import signal
import sys
from rich.console import Console
from rich.panel import Panel

from src.simulator_client import SimulatorClient
from src.blinds_agent import BlindsAgent
from src.config import BlindsAgentConfig

console = Console()


def parse_args() -> argparse.Namespace:
    """Parsuje argumenty wiersza poleceń."""
    parser = argparse.ArgumentParser(
        description="WindowBlindsAgent - Inteligentny agent zarządzający roletami",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Przykłady użycia:
  python main.py                          # Domyślne ustawienia
  python main.py --url http://server:8080 # Własny serwer
  python main.py --interval 1.0           # Odpytywanie co 1 sekundę
  python main.py --quiet                  # Tryb cichy
  python main.py --heat-temp 30           # Próg temperatury ochrony przed upałem
        """
    )
    
    parser.add_argument(
        "--url", "-u",
        type=str,
        default="http://localhost:8080",
        help="URL symulatora (domyślnie: http://localhost:8080)"
    )
    
    parser.add_argument(
        "--interval", "-i",
        type=float,
        default=0.5,
        help="Interwał odpytywania w sekundach (domyślnie: 0.5)"
    )
    
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Tryb cichy - tylko akcje"
    )
    
    parser.add_argument(
        "--night-threshold",
        type=float,
        default=0.2,
        help="Próg światła dla nocy (0.0-1.0, domyślnie: 0.2)"
    )
    
    parser.add_argument(
        "--day-threshold",
        type=float,
        default=0.4,
        help="Próg światła dla dnia (0.0-1.0, domyślnie: 0.4)"
    )
    
    parser.add_argument(
        "--heat-temp",
        type=float,
        default=28.0,
        help="Próg temperatury ochrony przed upałem (°C, domyślnie: 28.0)"
    )
    
    parser.add_argument(
        "--no-close-at-night",
        action="store_true",
        help="Nie zamykaj rolet w nocy"
    )
    
    return parser.parse_args()


async def main():
    """Główna funkcja programu."""
    args = parse_args()
    
    # Konfiguracja agenta
    config = BlindsAgentConfig(
        poll_interval=args.interval,
        night_threshold=args.night_threshold,
        day_threshold=args.day_threshold,
        heat_protection_temp=args.heat_temp,
        close_at_night=not args.no_close_at_night,
    )
    
    console.print(Panel(
        f"[bold]URL symulatora:[/bold] {args.url}\n"
        f"[bold]Interwał:[/bold] {config.poll_interval}s\n"
        f"[bold]Próg nocy:[/bold] {config.night_threshold:.0%}\n"
        f"[bold]Próg dnia:[/bold] {config.day_threshold:.0%}\n"
        f"[bold]Temp. ochrony:[/bold] {config.heat_protection_temp}°C\n"
        f"[bold]Zamykanie w nocy:[/bold] {'Tak' if config.close_at_night else 'Nie'}",
        title="⚙️ Konfiguracja WindowBlindsAgent",
        border_style="blue"
    ))
    console.print()
    
    # Uruchomienie agenta
    async with SimulatorClient(args.url) as client:
        agent = BlindsAgent(client, config)
        
        # Obsługa sygnałów (Ctrl+C)
        loop = asyncio.get_event_loop()
        
        def signal_handler():
            console.print("\n[yellow]Otrzymano sygnał zatrzymania...[/yellow]")
            agent.stop()
        
        # Windows nie wspiera add_signal_handler w asyncio
        if sys.platform != "win32":
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, signal_handler)
        
        try:
            await agent.run(verbose=not args.quiet)
        except KeyboardInterrupt:
            agent.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[bold red]Przerwano przez użytkownika[/bold red]")
        sys.exit(0)
