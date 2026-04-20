Pythonimport yfinance as yf
import pandas as pd
import requests
import schedule
import time
import os
import json

# ---------------- CONFIGURATION ----------------
STOCK_SYMBOLS = ["AAPL", "TSLA", "MSFT", "GOOG"]  # Stocks to monitor
UPPER_THRESHOLD = 60
LOWER_THRESHOLD = 40

# Load from environment variables (set in Render dashboard)
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
CHECK_INTERVAL_HOURS = int(os.getenv("CHECK_INTERVAL_HOURS", 1))  # Default: 1 hour

# File to store last RSI states
STATE_FILE = "rsi_state.json"

# Timeframes: name -> (period, interval)
TIMEFRAMES = {
    "Daily": ("1y", "1d"),
    "Weekly": ("5y", "1wk"),
    "Monthly": ("10y", "1mo")
}
# ------------------------------------------------

def load_state():
    """Load last RSI states from file."""
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_state(state):
    """Save RSI states to file."""
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)

def calculate_rsi(data, period=14):
    """Calculate RSI for given price data."""
    delta = data['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def send_telegram_alert(timeframe, alerts):
    """Send a Telegram alert for a specific timeframe."""
    if not alerts:
        return
    message = f"⚠ RSI Drop Alert ({timeframe})\nFrom >{UPPER_THRESHOLD} to <{LOWER_THRESHOLD}:\n" + "\n".join(alerts)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": CHAT_ID, "text": message})
        print(f"📲 Sent Telegram alert for {timeframe}:\n{message}")
    except Exception as e:
        print(f"❌ Failed to send Telegram alert: {e}")

def check_rsi_alerts():
    """Check RSI for all stocks and timeframes, send separate alerts."""
    state = load_state()
    timeframe_alerts = {tf: [] for tf in TIMEFRAMES.keys()}

    for symbol in STOCK_SYMBOLS:
        for tf_name, (period, interval) in TIMEFRAMES.items():
            try:
                df = yf.download(symbol, period=period, interval=interval, progress=False)
                df['RSI'] = calculate_rsi(df)
                latest_rsi = df['RSI'].iloc[-1]
                prev_rsi = df['RSI'].iloc[-2] if len(df) > 1 else latest_rsi

                key = f"{symbol}_{tf_name}"
                last_state = state.get(key, "neutral")

                print(f"{symbol} [{tf_name}] - Prev RSI: {prev_rsi:.2f}, Latest RSI: {latest_rsi:.2f}, Last State: {last_state}")

                # Detect crossing from above UPPER_THRESHOLD to below LOWER_THRESHOLD
                if last_state != "alerted":
                    if prev_rsi > UPPER_THRESHOLD and latest_rsi < LOWER_THRESHOLD:
                        timeframe_alerts[tf_name].append(f"{symbol}: {prev_rsi:.2f} → {latest_rsi:.2f}")
                        state[key] = "alerted"
                    else:
                        state[key] = "neutral"
                else:
                    # Reset state if RSI goes back above UPPER_THRESHOLD
                    if latest_rsi > UPPER_THRESHOLD:
                        state[key] = "neutral"

            except Exception as e:
                print(f"❌ Error fetching {tf_name} data for {symbol}: {e}")

    # Send separate alerts for each timeframe
    for tf_name, alerts in timeframe_alerts.items():
        send_telegram_alert(tf_name, alerts)

    save_state(state)

# Schedule the job
schedule.every(CHECK_INTERVAL_HOURS).hours.do(check_rsi_alerts)

if __name__ == "__main__":
    print(f"🚀 RSI Drop bot started. Checking every {CHECK_INTERVAL_HOURS} hour(s).")
    check_rsi_alerts()  # Run immediately at startup
    while True:
        schedule.run_pending()
        time.sleep(1)
