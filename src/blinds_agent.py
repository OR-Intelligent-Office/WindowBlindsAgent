"""
BlindsAgent - Inteligentny agent zarządzający roletami okiennymi.

Agent podejmuje decyzje na podstawie:
- Stanu świateł (jeśli włączone - zamyka rolety)
- Poziomu światła dziennego (daylightIntensity)
- Temperatury zewnętrznej (externalTemperature)
- Temperatury w pokoju (temperatureSensor)
- Liczby osób w pomieszczeniu (peopleCount)
- Stanu awarii zasilania
"""

import asyncio
from dataclasses import dataclass
from typing import Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .models import SimulatorState, Room, BlindsState, LightState
from .simulator_client import SimulatorClient
from .config import BlindsAgentConfig

console = Console()


@dataclass
class RoomState:
    """Stan pokoju śledzony przez agenta."""
    room_id: str
    blinds_open: bool = False


class BlindsAgent:
    """
    Inteligentny agent zarządzający roletami okiennymi budynku.
    
    Logika działania:
    1. Otwórz rolety gdy:
       - Jest awaria zasilania I są osoby w pokoju (bezpieczeństwo i ewakuacja)
       - Jest dzień I są osoby w pokoju (dostęp do światła)
       - Jest dzień I nie jest gorąco (dostęp do światła)
       
    2. Zamknij rolety gdy:
       - Jest awaria zasilania I brak osób (bezpieczeństwo)
       - Jest noc (daylightIntensity < night_threshold) - bezpieczeństwo
       - Jest gorąco na zewnątrz I nie ma osób w pokoju (ochrona przed upałem)
       - Jest gorąco na zewnątrz I nie jest jasny dzień (ochrona przed upałem)
       - Światła są włączone (zasłonięcie)
       
    3. Priorytet dostępu do światła dziennego nad ochroną przed upałem (tylko gdy są osoby)
    """

    def __init__(
        self, 
        client: SimulatorClient, 
        config: Optional[BlindsAgentConfig] = None
    ):
        """
        Inicjalizacja agenta.
        
        Args:
            client: Klient symulatora
            config: Konfiguracja agenta
        """
        self.client = client
        self.config = config or BlindsAgentConfig()
        self.room_states: dict[str, RoomState] = {}
        self.running = False
        self._last_state: Optional[SimulatorState] = None

    def _get_room_state(self, room_id: str) -> RoomState:
        """Pobiera lub tworzy stan pokoju."""
        if room_id not in self.room_states:
            self.room_states[room_id] = RoomState(room_id=room_id)
        return self.room_states[room_id]

    def _is_night(self, daylight_intensity: float) -> bool:
        """Sprawdza czy jest noc."""
        return daylight_intensity < self.config.night_threshold

    def _is_day(self, daylight_intensity: float) -> bool:
        """Sprawdza czy jest dzień."""
        return daylight_intensity > self.config.day_threshold

    def _needs_heat_protection(
        self, 
        external_temp: float, 
        room_temp: Optional[float],
        daylight_intensity: float
    ) -> bool:
        """
        Sprawdza czy potrzebna ochrona przed upałem.
        
        Zamykamy rolety gdy:
        - Jest gorąco na zewnątrz (> heat_protection_temp)
        - Jest dzień (jasno)
        - Temperatura w pokoju jest niższa niż na zewnątrz
        """
        if external_temp < self.config.heat_protection_temp:
            return False
        
        if not self._is_day(daylight_intensity):
            return False
        
        if room_temp is not None:
            return external_temp > room_temp + self.config.temp_diff_threshold
        
        return True

    def _should_blinds_be_open(
        self, 
        room: Room, 
        state: SimulatorState
    ) -> tuple[bool, str]:
        """
        Decyduje czy rolety powinny być otwarte.
        
        Returns:
            Tuple (czy_otwarte, powód)
        """
        # Brak rolet w pokoju
        if room.blinds is None:
            return False, "Brak rolet"
        
        # Priorytet 1: Awaria zasilania - OTWIERAMY tylko gdy są osoby w pokoju
        if state.power_outage:
            if room.people_count > 0:
                return True, f"Awaria zasilania - odsłonięcie dla bezpieczeństwa ({room.people_count} osób)"
            else:
                return False, "Awaria zasilania - brak osób"
        
        # Priorytet 2: Sprawdzamy czy są włączone światła - jeśli tak, zamykamy rolety
        lights_on = any(light.state == LightState.ON for light in room.lights)
        if lights_on:
            return False, "Światła włączone - zasłonięcie rolet"
        
        # Pobieramy temperaturę pokoju
        room_temp = room.temperature_sensor.temperature if room.temperature_sensor else None
        
        # Priorytet 1: Dzień - dostęp do światła dziennego
        if self._is_day(state.daylight_intensity):
            # Gdy są osoby - zawsze otwieramy dla światła
            if room.people_count > 0:
                return True, f"Dzień - światło naturalne ({room.people_count} osób)"
            # Gdy nie ma osób - sprawdzamy ochronę przed upałem
            elif self._needs_heat_protection(
                state.external_temperature, 
                room_temp,
                state.daylight_intensity
            ):
                return False, f"Ochrona przed upałem ({state.external_temperature:.1f}°C, brak osób)"
            else:
                return True, "Dzień - światło naturalne"
        
        # Priorytet 2: Noc - zamykamy ze względu na bezpieczeństwo
        if self._is_night(state.daylight_intensity):
            return False, "Noc - bezpieczeństwo"
        
        # Priorytet 3: Ochrona przed upałem (w zmierzchu gdy nie ma jasnego dnia)
        if self._needs_heat_protection(
            state.external_temperature, 
            room_temp,
            state.daylight_intensity
        ):
            return False, f"Ochrona przed upałem ({state.external_temperature:.1f}°C)"
        
        # Zmierzch - utrzymujemy obecny stan
        current_open = room.blinds.state == BlindsState.OPEN
        return current_open, "Zmierzch - bez zmian"

    async def _process_room(self, room: Room, state: SimulatorState) -> list[str]:
        """
        Przetwarza pojedynczy pokój i podejmuje decyzje o roletach.
        
        Returns:
            Lista wykonanych akcji
        """
        actions = []
        
        # Pomijamy pokoje bez rolet
        if room.blinds is None:
            return actions
        
        room_state = self._get_room_state(room.id)
        
        should_be_open, reason = self._should_blinds_be_open(room, state)
        current_open = room.blinds.state == BlindsState.OPEN
        
        if should_be_open and not current_open:
            # Otwieramy rolety
            success = await self.client.open_blinds(room.blinds.id)
            if success:
                actions.append(
                    f"[green]⬆ OTWARTO[/green] {room.blinds.id} ({reason})"
                )
                room_state.blinds_open = True
                
        elif not should_be_open and current_open:
            # Zamykamy rolety
            success = await self.client.close_blinds(room.blinds.id)
            if success:
                actions.append(
                    f"[red]⬇ ZAMKNIĘTO[/red] {room.blinds.id} ({reason})"
                )
                room_state.blinds_open = False
        
        return actions

    async def process_state(self, state: SimulatorState) -> list[str]:
        """
        Przetwarza stan symulatora i podejmuje decyzje dla wszystkich pokoi.
        """
        all_actions = []
        
        for room in state.rooms:
            actions = await self._process_room(room, state)
            all_actions.extend(actions)
        
        self._last_state = state
        return all_actions

    def _print_status(self, state: SimulatorState, actions: list[str]):
        """Wyświetla status agenta."""
        console.print(Panel(
            f"[bold cyan]Czas symulacji:[/bold cyan] {state.simulation_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"[bold cyan]Światło dzienne:[/bold cyan] {state.daylight_intensity:.1%}\n"
            f"[bold cyan]Temperatura zewn.:[/bold cyan] {state.external_temperature:.1f}°C\n"
            f"[bold cyan]Awaria zasilania:[/bold cyan] {'[red]TAK[/red]' if state.power_outage else '[green]NIE[/green]'}",
            title="🪟 WindowBlindsAgent Status",
            border_style="cyan"
        ))
        
        table = Table(title="Stan pokoi", show_header=True, header_style="bold magenta")
        table.add_column("Pokój", style="cyan")
        table.add_column("Osoby", justify="center")
        table.add_column("Rolety", justify="center")
        table.add_column("Temp. pokoju", justify="center")
        
        for room in state.rooms:
            blinds_status = "-"
            if room.blinds:
                blinds_status = "🟢 Otwarte" if room.blinds.state == BlindsState.OPEN else "🔴 Zamknięte"
            
            room_temp = "-"
            if room.temperature_sensor:
                room_temp = f"{room.temperature_sensor.temperature:.1f}°C"
            
            table.add_row(
                room.name,
                str(room.people_count),
                blinds_status,
                room_temp
            )
        
        console.print(table)
        
        if actions:
            console.print("\n[bold yellow]Wykonane akcje:[/bold yellow]")
            for action in actions:
                console.print(f"  {action}")
        console.print()

    async def run(self, verbose: bool = True):
        """
        Uruchamia główną pętlę agenta.
        """

        self.running = True
        console.print("[bold green]🚀 WindowBlindsAgent uruchomiony[/bold green]")
        console.print(f"[dim]Odpytywanie co {self.config.poll_interval}s...[/dim]\n")
        
        while self.running:
            try:
                state = await self.client.get_state()
                
                if state is None:
                    console.print("[yellow]⚠ Nie udało się pobrać stanu symulatora[/yellow]")
                    await asyncio.sleep(self.config.poll_interval)
                    continue
                
                actions = await self.process_state(state)
                
                if verbose:
                    console.clear()
                    self._print_status(state, actions)
                elif actions:
                    for action in actions:
                        console.print(action)
                
                await asyncio.sleep(self.config.poll_interval)
                
            except asyncio.CancelledError:
                console.print("\n[yellow]Agent zatrzymany[/yellow]")
                break
            except Exception as e:
                console.print(f"[red]Błąd: {e}[/red]")
                await asyncio.sleep(self.config.poll_interval)
        
        console.print("[bold red]🛑 WindowBlindsAgent zatrzymany[/bold red]")

    def stop(self):
        """Zatrzymuje agenta."""
        self.running = False
