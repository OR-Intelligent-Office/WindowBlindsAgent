#!/usr/bin/env python3
import asyncio
import aiohttp
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("WindowBlindsAgent")


class BlindsAgent:
    """Prosty agent rolet okiennych."""
    
    def __init__(self, simulator_url: str = "http://localhost:8080"):
        self.simulator_url = simulator_url
        self.session = None
        self.running = False
        
        # Konfiguracja
        self.poll_interval = 2.0  # sekundy
        self.night_threshold = 0.3  # próg światła dla nocy
        self.day_threshold = 0.4  # próg światła dla dnia
        self.heat_protection_temp = 28.0  # próg temperatury ochrony przed upałem
        self.temp_diff_threshold = 5.0  # różnica temp dla ochrony
    
    async def start(self):
        """Uruchamia agenta."""
        self.session = aiohttp.ClientSession()
        self.running = True
        logger.info(f"🚀 WindowBlindsAgent uruchomiony - {self.simulator_url}")
        
        try:
            while self.running:
                await self.run_cycle()
                await asyncio.sleep(self.poll_interval)
        finally:
            await self.session.close()
    
    def stop(self):
        """Zatrzymuje agenta."""
        self.running = False
        logger.info("🛑 WindowBlindsAgent zatrzymany")
    
    async def get_state(self) -> dict | None:
        """Pobiera stan środowiska z symulatora."""
        try:
            async with self.session.get(f"{self.simulator_url}/api/environment/state") as resp:
                if resp.status == 200:
                    return await resp.json()
                else:
                    logger.error(f"Błąd pobierania stanu: {resp.status}")
                    return None
        except Exception as e:
            logger.error(f"Błąd połączenia: {e}")
            return None
    
    async def set_blinds(self, blinds_id: str, state: str) -> bool:
        """Ustawia stan rolet."""
        try:
            payload = {"state": state}
            url = f"{self.simulator_url}/api/environment/devices/blinds/{blinds_id}/control"
            
            async with self.session.post(url, json=payload) as resp:
                if resp.status == 200:
                    result = await resp.json()
                    return result.get("success", False)
                else:
                    logger.error(f"Błąd sterowania {blinds_id}: {resp.status}")
                    return False
        except Exception as e:
            logger.error(f"Błąd wysyłania: {e}")
            return False
    
    def is_night(self, daylight: float) -> bool:
        """Sprawdza czy jest noc."""
        return daylight < self.night_threshold
    
    def is_day(self, daylight: float) -> bool:
        """Sprawdza czy jest dzień."""
        return daylight >= self.day_threshold
    
    def needs_heat_protection(self, external_temp: float, room_temp: float | None, daylight: float) -> bool:
        """Sprawdza czy potrzebna ochrona przed upałem."""
        if external_temp < self.heat_protection_temp:
            return False
        
        if not self.is_day(daylight):
            return False
        
        if room_temp is not None:
            return external_temp > room_temp + self.temp_diff_threshold
        
        return True
    
    def should_blinds_be_open(self, room: dict, state: dict) -> tuple[bool, str]:
        """Decyduje czy rolety powinny być otwarte."""
        # Brak rolet
        blinds = room.get("blinds")
        if not blinds:
            return False, "Brak rolet"
        
        power_outage = state.get("powerOutage", False)
        daylight = state.get("daylightIntensity", 1.0)
        external_temp = state.get("externalTemperature", 20.0)
        people_count = room.get("peopleCount", 0)
        
        # Sprawdź czy światła są włączone
        lights = room.get("lights", [])
        lights_on = any(light.get("state") == "ON" for light in lights)
        
        # Priorytet 1: Awaria zasilania - OTWIERAMY tylko gdy są osoby
        if power_outage:
            if people_count > 0:
                return True, f"Awaria zasilania - odsłonięcie dla bezpieczeństwa ({people_count} osób)"
            else:
                return False, "Awaria zasilania - brak osób"
        
        # Priorytet 2: Światła włączone - zamykamy
        if lights_on:
            return False, "Światła włączone - zasłonięcie rolet"
        
        # Pobierz temperaturę pokoju
        temp_sensor = room.get("temperatureSensor")
        room_temp = temp_sensor.get("temperature") if temp_sensor else None
        
        # Priorytet 3: Dzień - dostęp do światła dziennego
        if self.is_day(daylight):
            # Gdy są osoby - zawsze otwieramy
            if people_count > 0:
                return True, f"Dzień - światło naturalne ({people_count} osób)"
            # Gdy nie ma osób - sprawdzamy ochronę przed upałem
            elif self.needs_heat_protection(external_temp, room_temp, daylight):
                return False, f"Ochrona przed upałem ({external_temp:.1f}°C, brak osób)"
            else:
                return True, "Dzień - światło naturalne"
        
        # Priorytet 4: Noc - zamykamy ze względu na bezpieczeństwo
        if self.is_night(daylight):
            return False, "Noc - bezpieczeństwo"
        
        # Priorytet 5: Ochrona przed upałem (w zmierzchu)
        if self.needs_heat_protection(external_temp, room_temp, daylight):
            return False, f"Ochrona przed upałem ({external_temp:.1f}°C)"
        
        # Zmierzch - utrzymujemy obecny stan
        current_state = blinds.get("state", "CLOSED")
        return current_state == "OPEN", "Zmierzch - bez zmian"
    
    async def run_cycle(self):
        """Jeden cykl działania agenta."""
        state = await self.get_state()
        if not state:
            return
        
        rooms = state.get("rooms", [])
        
        for room in rooms:
            room_name = room.get("name", "?")
            blinds = room.get("blinds")
            
            if not blinds:
                continue
            
            blinds_id = blinds.get("id", "")
            current_state = blinds.get("state", "CLOSED")
            current_open = current_state == "OPEN"
            
            should_be_open, reason = self.should_blinds_be_open(room, state)
            
            # Otwórz rolety
            if should_be_open and not current_open:
                success = await self.set_blinds(blinds_id, "OPEN")
                if success:
                    logger.info(f"⬆ OTWARTO {blinds_id} w {room_name} ({reason})")
            
            # Zamknij rolety
            elif not should_be_open and current_open:
                success = await self.set_blinds(blinds_id, "CLOSED")
                if success:
                    logger.info(f"⬇ ZAMKNIĘTO {blinds_id} w {room_name} ({reason})")


async def main():
    """Główna funkcja."""
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
    
    agent = BlindsAgent(url)
    
    try:
        await agent.start()
    except KeyboardInterrupt:
        agent.stop()


if __name__ == "__main__":
    asyncio.run(main())
