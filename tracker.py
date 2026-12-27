import os
import json
import time
from datetime import datetime, timezone
import requests

WEBHOOK_LIVE = os.environ["WEBHOOK_LIVE"]
WEBHOOK_HOURLY = os.environ["WEBHOOK_HOURLY"]
WEBHOOK_DAILY = os.environ["WEBHOOK_DAILY"]

UNIVERSE_ID = "994732206"
HOST = "https://games." + "roblox.com"
ENDPOINT = "/v1/games?universeIds=" + UNIVERSE_ID
ROBLOX_API = HOST + ENDPOINT

STATE_FILE = "stats_3ch.json"
INTERVAL_SECONDS = 150  # 2.5 minutes
CHECKS_PER_RUN = 2      # 2 checks per 5-minute GitHub Actions cycle

def get_player_count():
    response = requests.get(ROBLOX_API, timeout=10)
    response.raise_for_status()
    game_info = response.json()["data"][0]
    return game_info["playing"], game_info["visits"]

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

def send_webhook(url, embed):
    res = requests.post(url, json={"embeds": [embed]}, timeout=10)
    res.raise_for_status()

def build_live_embed(playing, visits, unix_now):
    return {
        "title": "Blox Fruits Live Stats",
        "color": 16744192,
        "fields": [
            {"name": "Active Players", "value": f"**{playing:,}**", "inline": True},
            {"name": "Total Visits", "value": f"**{visits:,}**", "inline": True},
            {"name": "Checked", "value": f"<t:{unix_now}:R>", "inline": True}
        ],
        "footer": {"text": "Blox Fruits • 2.5-Minute Live Check"}
    }

def build_summary_embed(period_label, period_name, readings, unix_now):
    peak = max(readings)
    low = min(readings)
    avg = round(sum(readings) / len(readings))
    return {
        "title": f"Blox Fruits {period_label} Summary ({period_name})",
        "color": 3447003 if period_label == "Hourly" else 10181046,
        "fields": [
            {"name": f"{period_label} Peak", "value": f"**{peak:,}**", "inline": True},
            {"name": f"{period_label} Low", "value": f"**{low:,}**", "inline": True},
            {"name": f"{period_label} Average", "value": f"**{avg:,}**", "inline": True}
        ],
        "footer": {"text": f"Based on {len(readings)} checks • Posted at {datetime.fromtimestamp(unix_now, timezone.utc).strftime('%H:%M UTC')}"}
    }

def run_check(state):
    unix_now = int(time.time())
    now_utc = datetime.fromtimestamp(unix_now, timezone.utc)
    current_hour = now_utc.strftime("%Y-%m-%d %H:00 UTC")
    current_day = now_utc.strftime("%Y-%m-%d UTC")

    playing, visits = get_player_count()

    # 1. Check if a new UTC hour started -> Post previous hour's summary to Channel 2
    prev_hour = state.get("hour")
    if prev_hour and prev_hour != current_hour and state.get("hourly_readings"):
        hourly_embed = build_summary_embed("Hourly", prev_hour, state["hourly_readings"], unix_now)
        send_webhook(WEBHOOK_HOURLY, hourly_embed)
        print(f"[{now_utc.strftime('%H:%M:%S UTC')}] Posted HOURLY summary for {prev_hour}")
        state["hourly_readings"] = []

    # 2. Check if a new UTC day started -> Post previous day's summary to Channel 3
    prev_day = state.get("day")
    if prev_day and prev_day != current_day and state.get("daily_readings"):
        daily_embed = build_summary_embed("Daily", prev_day, state["daily_readings"], unix_now)
        send_webhook(WEBHOOK_DAILY, daily_embed)
        print(f"[{now_utc.strftime('%H:%M:%S UTC')}] Posted DAILY summary for {prev_day}")
        state["daily_readings"] = []

    # 3. Record current reading
    state["hour"] = current_hour
    state["day"] = current_day
    state.setdefault("hourly_readings", []).append(playing)
    state.setdefault("daily_readings", []).append(playing)

    # 4. Post live check to Channel 1
    live_embed = build_live_embed(playing, visits, unix_now)
    send_webhook(WEBHOOK_LIVE, live_embed)
    print(f"[{now_utc.strftime('%H:%M:%S UTC')}] Posted LIVE check: {playing:,} active")

state = load_state()

for i in range(CHECKS_PER_RUN):
    try:
        run_check(state)
    except Exception as e:
        print(f"Check {i+1} error: {e}")

    if i < CHECKS_PER_RUN - 1:
        # Sleep until the next exact 2.5-minute boundary
        now = time.time()
        next_tick = ((int(now) // INTERVAL_SECONDS) + 1) * INTERVAL_SECONDS
        time.sleep(max(1.0, next_tick - now))

save_state(state)
