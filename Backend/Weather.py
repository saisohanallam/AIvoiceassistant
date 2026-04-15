"""
Weather.py  –  Real-time weather updates using OpenWeatherMap API.

Setup:
  1. Get a free API key from https://openweathermap.org/api
  2. Add to your .env file:  OpenWeatherAPIKey=your_key_here
  3. Optionally set a default city: DefaultCity=Warangal

Supported queries (routed from Model.py):
  "weather in Mumbai"
  "weather today"          ← uses DefaultCity from .env
  "weather London"
  "forecast Delhi"
"""

import requests
from dotenv import dotenv_values
from datetime import datetime

env_vars         = dotenv_values(".env")
OWM_API_KEY      = env_vars.get("OpenWeatherAPIKey", "")
DEFAULT_CITY     = env_vars.get("DefaultCity", "Hyderabad")
Assistantname    = env_vars.get("Assistantname", "Assistant")

BASE_URL         = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL     = "https://api.openweathermap.org/data/2.5/forecast"

# ── Emoji map for weather conditions ──────────────────────────────────────────
_CONDITION_EMOJI = {
    "clear":        "☀️",
    "clouds":       "☁️",
    "rain":         "🌧️",
    "drizzle":      "🌦️",
    "thunderstorm": "⛈️",
    "snow":         "❄️",
    "mist":         "🌫️",
    "fog":          "🌫️",
    "haze":         "🌁",
    "dust":         "💨",
    "smoke":        "💨",
    "tornado":      "🌪️",
}

def _emoji(condition: str) -> str:
    c = condition.lower()
    for key, val in _CONDITION_EMOJI.items():
        if key in c:
            return val
    return "🌡️"


def _extract_city(query: str) -> str:
    """
    Pull the city name out of a query string.
    Handles patterns like:
      'weather in Mumbai'  →  'Mumbai'
      'weather today'      →  DEFAULT_CITY
      'weather'            →  DEFAULT_CITY
      'forecast Delhi'     →  'Delhi'
      'weather London'     →  'London'
    """
    q = query.lower().strip()

    # Remove common prefixes (longest first so "weather in" beats "weather")
    for prefix in [
        "whats the weather in", "whats the weather at", "whats the weather for",
        "whats the weather", "what's the weather in", "what's the weather at",
        "what's the weather for", "what's the weather",
        "how is the weather in", "how is the weather at", "how is the weather",
        "temperature in", "temperature at", "temperature for", "temperature",
        "forecast for", "forecast in", "forecast at", "forecast",
        "weather for", "weather in", "weather at", "weather",
        "see you the weather in", "see you the weather",
    ]:
        if q.startswith(prefix):
            q = q[len(prefix):].strip()
            break

    # Strip any leftover leading prepositions/articles Whisper sometimes adds
    for word in ("in ", "at ", "for ", "the ", "of "):
        if q.startswith(word):
            q = q[len(word):].strip()

    # Also handle "tomorrow in <city>", "today in <city>" patterns
    for skip in ("today in ", "tomorrow in ", "today at ", "tomorrow at "):
        if q.startswith(skip):
            q = q[len(skip):].strip()

    # If nothing meaningful left, use default
    if not q or q in ("today", "now", "current", "currently", "outside",
                      "tomorrow", "tonight", "here", "there"):
        return DEFAULT_CITY

    # Capitalise each word so the OWM API finds it
    return q.title()


def _kelvin_to_celsius(k: float) -> float:
    return round(k - 273.15, 1)


def GetWeather(query: str) -> str:
    """
    Main entry-point called by Main.py.
    Returns a natural-language weather report string.
    """
    if not OWM_API_KEY:
        return (
            "Weather feature is not configured. "
            "Please add OpenWeatherAPIKey to your .env file."
        )

    city = _extract_city(query)

    try:
        # ── Current weather ───────────────────────────────────────────────────
        resp = requests.get(
            BASE_URL,
            params={"q": city, "appid": OWM_API_KEY},
            timeout=8,
        )

        if resp.status_code == 401:
            return "Invalid OpenWeatherMap API key. Please check your .env file."

        if resp.status_code == 404:
            return (
                f"Sorry, I couldn't find weather data for '{city}'. "
                "Please check the city name and try again."
            )

        resp.raise_for_status()
        data = resp.json()

        # Parse current weather
        condition     = data["weather"][0]["description"].capitalize()
        temp_c        = _kelvin_to_celsius(data["main"]["temp"])
        feels_like_c  = _kelvin_to_celsius(data["main"]["feels_like"])
        humidity      = data["main"]["humidity"]
        wind_kph      = round(data["wind"]["speed"] * 3.6, 1)   # m/s → km/h
        visibility_km = round(data.get("visibility", 0) / 1000, 1)
        city_name     = data["name"]
        country       = data["sys"]["country"]
        emoji         = _emoji(condition)

        # ── 3-hour forecast (next 3 slots = ~9 hours) ─────────────────────────
        forecast_text = ""
        try:
            fc_resp = requests.get(
                FORECAST_URL,
                params={"q": city, "appid": OWM_API_KEY, "cnt": 4},
                timeout=8,
            )
            if fc_resp.status_code == 200:
                fc_data  = fc_resp.json()
                fc_items = fc_data["list"][1:4]   # skip current slot
                parts    = []
                for item in fc_items:
                    slot_time = datetime.fromtimestamp(item["dt"]).strftime("%I:%M %p")
                    slot_temp = _kelvin_to_celsius(item["main"]["temp"])
                    slot_desc = item["weather"][0]["description"].capitalize()
                    parts.append(f"{slot_time}: {slot_temp}°C, {slot_desc}")
                forecast_text = "\n  ".join(parts)
        except Exception:
            pass   # forecast is bonus info, don't crash if it fails

        # ── Build reply ───────────────────────────────────────────────────────
        reply = (
            f"{emoji} Weather in {city_name}, {country}:\n"
            f"  Condition  : {condition}\n"
            f"  Temperature: {temp_c}°C  (feels like {feels_like_c}°C)\n"
            f"  Humidity   : {humidity}%\n"
            f"  Wind       : {wind_kph} km/h\n"
            f"  Visibility : {visibility_km} km"
        )

        if forecast_text:
            reply += f"\n\nUpcoming forecast:\n  {forecast_text}"

        # Short spoken version (TTS will use this via TextToSpeech logic)
        spoken = (
            f"Currently in {city_name} it is {temp_c} degrees Celsius with {condition}. "
            f"Humidity is {humidity} percent and wind speed is {wind_kph} kilometres per hour."
        )
        if forecast_text:
            spoken += " I've shown the full forecast on screen."

        # Return both: spoken answer is first 2 sentences, full info on screen
        return f"{spoken}\n\n{reply}"

    except requests.exceptions.ConnectionError:
        return "I couldn't connect to the weather service. Please check your internet connection."
    except requests.exceptions.Timeout:
        return "The weather service took too long to respond. Please try again."
    except Exception as e:
        print(f"[Weather] Unexpected error: {e}")
        return f"Sorry, I encountered an error fetching weather for {city}."


if __name__ == "__main__":
    # Quick test
    test_queries = [
        "weather in Mumbai",
        "weather today",
        "forecast Delhi",
        "weather London",
    ]
    for q in test_queries:
        print(f"\nQuery: {q}")
        print(GetWeather(q))
        print("-" * 60)