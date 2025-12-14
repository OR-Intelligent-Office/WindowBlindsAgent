# 🪟 WindowBlindsAgent

Inteligentny agent w Pythonie zarządzający roletami okiennymi budynku na podstawie danych z symulatora.

## 📋 Opis

WindowBlindsAgent to autonomiczny agent, który:

- **Cyklicznie odpytuje symulator** (domyślnie co 0.5s) przez HTTP
- **Automatycznie otwiera rolety** w ciągu dnia dla dostępu do światła naturalnego
- **Automatycznie zamyka rolety** w nocy dla prywatności
- **Chroni przed upałem** zamykając rolety przy wysokiej temperaturze zewnętrznej
- **Reaguje na obecność osób** w pomieszczeniach

## 🚀 Instalacja

```bash
# Klonowanie repozytorium
cd WindowBlindsAgent

# Utworzenie wirtualnego środowiska (opcjonalne)
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# Instalacja zależności
pip install -r requirements.txt
```

## ▶️ Uruchomienie

```bash
# Domyślne ustawienia (localhost:8080)
python main.py

# Własny serwer symulatora
python main.py --url http://192.168.1.100:8080

# Odpytywanie co 1 sekundę
python main.py --interval 1.0

# Tryb cichy (tylko akcje)
python main.py --quiet

# Wyższa temperatura ochrony przed upałem
python main.py --heat-temp 30
```

## ⚙️ Opcje konfiguracji

| Parametr | Skrót | Domyślnie | Opis |
|----------|-------|-----------|------|
| `--url` | `-u` | `http://localhost:8080` | URL symulatora |
| `--interval` | `-i` | `0.5` | Interwał odpytywania (sekundy) |
| `--quiet` | `-q` | `false` | Tryb cichy |
| `--night-threshold` | - | `0.2` | Próg światła dla nocy (0.0-1.0) |
| `--day-threshold` | - | `0.4` | Próg światła dla dnia (0.0-1.0) |
| `--heat-temp` | - | `28.0` | Próg temperatury ochrony (°C) |
| `--no-close-at-night` | - | `false` | Nie zamykaj rolet w nocy |

## 🏗️ Struktura projektu

```
WindowBlindsAgent/
├── main.py                 # Punkt wejścia
├── requirements.txt        # Zależności Python
├── README.md               # Dokumentacja
└── src/
    ├── __init__.py
    ├── config.py           # Konfiguracja z .env
    ├── models.py           # Modele danych (Pydantic)
    ├── simulator_client.py # Klient HTTP
    └── blinds_agent.py     # Agent rolet
```

## 📡 API Symulatora

Agent oczekuje następujących endpointów:

### GET `/api/state`
Pobiera aktualny stan wszystkich pomieszczeń.

### POST `/api/blinds/control`
Steruje roletami.

```json
{
  "blindsId": "blinds_room_208",
  "state": "OPEN"
}
```

## 🔧 Logika działania

```
┌─────────────────────────────────────────────────────────┐
│                    CYKL AGENTA                          │
├─────────────────────────────────────────────────────────┤
│  1. Pobierz stan symulatora (GET /api/state)            │
│  2. Dla każdego pokoju z roletami:                      │
│     ├─ Priorytet 1: Awaria zasilania + osoby? → OTWÓRZ │
│     ├─ Priorytet 2: Światła włączone? → ZAMKNIJ        │
│     ├─ Priorytet 3: Dzień (jasno)? → OTWÓRZ            │
│     ├─ Priorytet 4: Noc? → ZAMKNIJ (bezpieczeństwo)   │
│     └─ Priorytet 5: Upał (>28°C)? → ZAMKNIJ            │
│  3. Wyślij komendy sterujące                            │
│  4. Czekaj (interval) i wróć do 1.                      │
└─────────────────────────────────────────────────────────┘
```

### Szczegółowa logika decyzyjna

**OTWÓRZ rolety gdy (najwyższy priorytet):**
- Jest awaria zasilania I są osoby w pokoju (bezpieczeństwo i ewakuacja)

**ZAMKNIJ rolety gdy:**
- Jest awaria zasilania I brak osób (bezpieczeństwo)
- Światła są włączone (zasłonięcie rolet)
- Jest noc (światło <30%) - bezpieczeństwo (zawsze)
- Jest gorąco na zewnątrz (≥28°C) I NIE jest jasny dzień (ochrona przed upałem) I nie ma ludzi w środku

**OTWÓRZ rolety gdy:**
- Jest dzień (światło ≥40%) - dostęp do światła naturalnego

**Strefy działania:**
- **Noc**: daylightIntensity < 0.2 (20%)
- **Zmierzch**: 0.2 ≤ daylightIntensity < 0.4
- **Dzień**: daylightIntensity ≥ 0.4 (40%)

## 📊 Przykładowy output

```
╭──────────────────── 🪟 WindowBlindsAgent Status ─────────────╮
│ Czas symulacji: 2025-12-22 10:39:48                          │
│ Światło dzienne: 70.7%                                        │
│ Temperatura zewn.: 30.7°C                                     │
│ Awaria zasilania: NIE                                         │
╰───────────────────────────────────────────────────────────────╯

                    Stan pokoi
┏━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━┳━━━━━━━━━━━━━┓
┃ Pokój      ┃ Osoby  ┃ Rolety       ┃ Temp. pokoju┃
┡━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━╇━━━━━━━━━━━━━┩
│ Sala 208   │   0    │ 🔴 Zamknięte │   22.2°C    │
│ Sala 209   │   0    │ 🔴 Zamknięte │   21.2°C    │
│ Sala 210   │   2    │ 🔴 Zamknięte │   23.0°C    │
│ Biuro 101  │   0    │ 🔴 Zamknięte │   22.0°C    │
└────────────┴────────┴──────────────┴─────────────┘

Wykonane akcje:
  ⬇ ZAMKNIĘTO blinds_room_208 (Ochrona przed upałem (30.7°C))
  ⬇ ZAMKNIĘTO blinds_room_210 (Ochrona przed upałem (30.7°C))
```

## 🌡️ Zarządzanie temperaturą

Agent inteligentnie zarządza temperaturą w pomieszczeniach:

- **Upał (>28°C na zewnątrz)**: Zamyka rolety aby zablokować ciepło słoneczne
- **Komfortowa temp**: Otwiera rolety dla światła naturalnego
- **Monitorowanie różnicy**: Sprawdza różnicę temp. wewnątrz vs. na zewnątrz

## 🌙 Bezpieczeństwo nocne

W nocy (światło <30%):
- Rolety są **ZAWSZE ZAMKNIĘTE** ze względu na bezpieczeństwo budynku
- Niezależnie od liczby osób w pokoju

## 📝 Wymagania

- Python 3.10+
- Symulator budynku działający na określonym URL

## 👥 Autorzy

Projekt stworzony na potrzeby zajęć z Badań Operacyjnych.

## 📄 Licencja

MIT License

