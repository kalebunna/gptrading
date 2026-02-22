import os
import json
import logging
import socket
import threading
import pandas as pd
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters
from scraper import scrape_forex_factory
from visualizer import create_chart
import requests

# Load configuration
load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
MT5_API_PORT = int(os.getenv("MT5_API_PORT", 5555))
ALLOWED_GROUP_ID = os.getenv("ALLOWED_GROUP_ID")
TRIGGER_TEXT = os.getenv("TRIGGER_TEXT", "/analyze")

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# Global for MT5 Connection
mt5_client = None
mt5_lock = threading.Lock()

def start_mt5_server():
    """TCP Server that listens for GoldApiClient.mq5."""
    global mt5_client
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        server.bind(("0.0.0.0", MT5_API_PORT))
        server.listen(5) # Increase backlog
        logging.info(f"MT5 Socket Server listening on port {MT5_API_PORT}...")
    except Exception as e:
        logging.error(f"Could not start Socket Server: {e}")
        return

    while True:
        try:
            conn, addr = server.accept()
            conn.settimeout(5.0)
            
            # Wait for Handshake from MT5
            try:
                # MT5 should speak first
                resp = conn.recv(32).decode().strip()
                if "MT5_CONNECT" in resp:
                    conn.sendall(b"SERVER_OK")
                    with mt5_lock:
                        if mt5_client:
                            try: mt5_client.close()
                            except: pass
                        mt5_client = conn
                        logging.info(f"✅ MT5 Handshake successful from {addr}")
                else:
                    logging.warning(f"Handshake failed from {addr}: Expected 'MT5_CONNECT', got '{resp}'")
                    conn.close()
            except Exception as e:
                logging.warning(f"Handshake timeout/error from {addr}: {e}")
                conn.close()
        except Exception as e:
            logging.error(f"Server accept error: {e}")

async def handle_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check the status of the MT5 connection."""
    global mt5_client
    with mt5_lock:
        is_connected = False
        if mt5_client:
            try:
                # Ping the client to see if it's actually alive
                mt5_client.sendall(b"PING")
                is_connected = True
            except:
                mt5_client = None
                is_connected = False

    status = "✅ Connected" if is_connected else "❌ Disconnected"
    msg = f"🛡️ **Gold Bot Status**\n\n"
    msg += f"MT5 Connection: {status}\n"
    msg += f"Timeframe Request: M1, M5, M15\n"
    
    if not is_connected:
        msg += "\n⚠️ *EA GoldApiClient.mq5 is not connected. Re-attach it in MT5.*"
        
    await update.message.reply_text(msg, parse_mode='Markdown')

def fetch_data_from_mt5(timeframe):
    """Fetch data from the connected GoldApiClient.mq5 with retry logic."""
    global mt5_client
    
    max_retries = 3
    for attempt in range(max_retries):
        with mt5_lock:
            client = mt5_client
            if not client:
                logging.warning(f"No MT5 client connected (Attempt {attempt+1}/{max_retries}). Waiting...")
                # Release lock and sleep outside to allow server thread to accept new conn
        
        if not client:
            import time
            time.sleep(2.0) # Wait for EA to reconnect
            continue

        try:
            client.sendall(timeframe.encode())
            data_chunks = []
            client.settimeout(15.0)
            
            while True:
                try:
                    chunk = client.recv(65536)
                    if not chunk:
                        logging.warning("Received empty chunk (MT5 side closed).")
                        break
                    data_chunks.append(chunk)
                    
                    combined = b"".join(data_chunks).strip()
                    if combined.startswith(b"[") and combined.endswith(b"]"):
                        break
                except socket.timeout:
                    logging.warning(f"Timeout receiving {timeframe}")
                    break
            
            full_data = b"".join(data_chunks)
            if not full_data:
                raise ConnectionError("No data received from client")
            
            clean_json = full_data.decode().strip()
            start_idx = clean_json.find("[")
            end_idx = clean_json.rfind("]")
            if start_idx != -1 and end_idx != -1:
                clean_json = clean_json[start_idx:end_idx+1]
            
            json_data = json.loads(clean_json)
            return pd.DataFrame(json_data)

        except (socket.error, ConnectionError, json.JSONDecodeError) as e:
            logging.error(f"Attempt {attempt+1} failed: {e}")
            with mt5_lock:
                if mt5_client == client: # Only reset if it's the same client
                    mt5_client = None
            if attempt < max_retries - 1:
                import time
                time.sleep(2.0)
            else:
                return None
    return None

def get_ai_analysis(m1_data, m5_data, m15_data, news):
    """Calls OpenRouter for Gold-specific multi-timeframe analysis."""
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    prompt = f"""
You are an expert XAUUSD (Gold) Quantitative Analyst and Price Action Trader.
Analyze the provided market data across three timeframes (M1, M5, M15) and USD economic news.

MARKET DATA (XAUUSD):
- M15 (Longer Trend/Structure): {m15_data.tail(10).to_string()}
- M5 (Mid-term Momentum/Pivot): {m5_data.tail(10).to_string()}
- M1 (Short-term Execution/Noise): {m1_data.tail(10).to_string()}

HIGH-IMPACT USD NEWS:
{news}

TASKS:
1. Provide a DESCRIPTIVE analysis of the current market structure. How do the M1, M5, and M15 timeframes align or conflict?
2. Analyze the NEWS: Explain how the specific USD news events (Actual vs Forecast) are impacting or will likely impact Gold price volatility.
3. PREDICTION: Describe the likely next move. Is there a liquidity grab or a trend continuation? Explain WHY.
4. TRADE SETUP: Identify Supply/Demand zones based on volume and price action. Provide a clear Entry, SL, and TP.

RESPONSE FORMAT:
You MUST respond in two parts:
1. ANALYSIS: A detailed, professional, and descriptive narrative (Bahasa Indonesia or English). Explain the role of each timeframe.
2. JSON_DATA: A JSON block for the charting tool (based on M15 coordinates):
{{
  "zones": [
    {{"type": "SUPPLY", "top": value, "bottom": value, "color": "red"}},
    {{"type": "DEMAND", "top": value, "bottom": value, "color": "blue"}}
  ],
  "trade": {{
    "type": "Long/Short",
    "entry": value,
    "sl": value,
    "tp": value
  }}
}}
"""
    
    payload = {
        "model": "arcee-ai/trinity-large-preview:free",
        "messages": [{"role": "user", "content": prompt}]
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
    except Exception as e:
        logging.error(f"OpenRouter Error: {e}")
        return None

async def handle_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check the status of the MT5 connection."""
    global mt5_client
    with mt5_lock:
        status = "✅ Connected" if mt5_client else "❌ Disconnected"
    
    msg = f"🛡️ **Gold Bot Status**\n\n"
    msg += f"MT5 Connection: {status}\n"
    msg += f"Trigger Command: `{TRIGGER_TEXT}`\n"
    msg += f"Timeframe Request: M1, M5, M15\n"
    
    if not mt5_client:
        msg += "\n⚠️ *Ensure GoldApiClient.mq5 is running in MT5 and connected to 127.0.0.1:5555.*"
        
    await update.message.reply_text(msg, parse_mode='Markdown')

async def handle_analysis(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    message_text = update.message.text.strip().lower()
    
    # Handle /status first
    if message_text == "/status":
        await handle_status(update, context)
        return

    # Debug: Log incoming messages
    logging.info(f"Incoming message: {message_text}")

    # Check for trigger
    trigger = TRIGGER_TEXT.lower()
    if not (message_text == trigger or message_text.startswith(f"{trigger}@")):
        return

    global mt5_client
    with mt5_lock:
        if not mt5_client:
            await update.message.reply_text("❌ Error: MT5 Client not connected. Please attach GoldApiClient.mq5 to a chart and check the Experts tab.")
            return

    await update.message.reply_text("⚜️ Performing Multi-Timeframe Analysis (M1, M5, M15) for Gold... Please wait.")
    
    # 1. Fetch Data
    try:
        m1_df = fetch_data_from_mt5("M1")
        m5_df = fetch_data_from_mt5("M5")
        m15_df = fetch_data_from_mt5("M15")
        news_summary = scrape_forex_factory()
        
        # Check if any fetch failed completely
        if m1_df is None or m5_df is None or m15_df is None:
            await update.message.reply_text("⚠️ Connection lost or timeout during data fetch. Please ensure MT5 EA is still active.")
            return

        # Check for error returned INSIDE the JSON from EA
        for df, tf in [(m1_df, "M1"), (m5_df, "M5"), (m15_df, "M15")]:
            if 'error' in df.columns:
                err_msg = df['error'].iloc[0]
                logging.error(f"EA Error for {tf}: {err_msg}")
                await update.message.reply_text(f"❌ MT5 Error ({tf}): {err_msg}\nCheck if the Symbol Name in EA inputs matches your broker (e.g. XAUUSD vs GOLD).")
                return

    except Exception as e:
        logging.error(f"Data fetch error: {e}")
        await update.message.reply_text("❌ An unexpected error occurred while fetching data.")
        return
    
    if m15_df.empty:
        await update.message.reply_text("⚠️ Received empty data from MT5. Ensure you have enough history on the chart.")
        return

    # 2. Get AI Analysis
    ai_response = get_ai_analysis(m1_df, m5_df, m15_df, news_summary)
    
    if not ai_response:
        await update.message.reply_text("❌ Error: Failed to get analysis from OpenRouter. Check your API key and balance.")
        return
    
    # 3. Parse and Chart
    try:
        parts = ai_response.split("JSON_DATA:")
        analysis_text = parts[0].replace("ANALYSIS:", "").strip()
        json_str = parts[1].strip()
        json_str = json_str.replace("```json", "").replace("```", "").strip()
        data = json.loads(json_str)
        
        chart_path = "gold_analysis.png"
        m15_df_viz = m15_df.copy()
        m15_df_viz.set_index('Time', inplace=True)
        create_chart(m15_df_viz, data.get('zones', []), data.get('trade', None), chart_path)
        
        await update.message.reply_photo(photo=open(chart_path, 'rb'), caption="📊 XAUUSD Multi-Timeframe Analysis")
        await update.message.reply_text(analysis_text)
        
    except Exception as e:
        logging.error(f"Parsing error: {e}")
        await update.message.reply_text(f"⚠️ Analysis received but chart generation failed. Review the text below:\n\n{ai_response}")

if __name__ == '__main__':
    # Start MT5 Socket Server in a background thread
    server_thread = threading.Thread(target=start_mt5_server, daemon=True)
    server_thread.start()

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    # Handle everything including commands and status
    app.add_handler(MessageHandler(filters.TEXT | filters.COMMAND, handle_analysis))
    
    print("-" * 30)
    print(f"Gold Bot Server is running!")
    print(f"Trigger: {TRIGGER_TEXT}")
    print(f"MT5 Port: {MT5_API_PORT}")
    print("-" * 30)
    
    app.run_polling()
