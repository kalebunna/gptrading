//+------------------------------------------------------------------+
//|                                              GoldApiClient.mq5   |
//|                                  Copyright 2024, Trading Bot EA  |
//|                                             https://www.mql5.com |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, Trading Bot EA"
#property link      "https://www.mql5.com"
#property version   "1.02"
#property strict

input string ServerIP = "127.0.0.1"; // Python Server IP
input int ServerPort = 5555;        // Python Server Port
input string InpSymbolName = "";    // Your gold symbol (leave empty for current chart)

int socket_handle = INVALID_HANDLE;
string active_symbol;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   if(InpSymbolName == "")
      active_symbol = _Symbol;
   else
      active_symbol = InpSymbolName;

   Print("Bot initialized for symbol: ", active_symbol);
   EventSetTimer(1); // Check connection and requests every second
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(socket_handle != INVALID_HANDLE)
      SocketClose(socket_handle);
   EventKillTimer();
}

//+------------------------------------------------------------------+
//| Timer function                                                   |
//+------------------------------------------------------------------+
void OnTimer()
{
   if(socket_handle == INVALID_HANDLE)
   {
      socket_handle = SocketCreate();
      if(socket_handle != INVALID_HANDLE)
      {
         Print("📡 Connecting to Python Server at ", ServerIP, ":", ServerPort, "...");
         if(!SocketConnect(socket_handle, ServerIP, ServerPort, 1000))
         {
            int err = _LastError;
            Print("❌ Connect failed. Error code: ", err);
            SocketClose(socket_handle);
            socket_handle = INVALID_HANDLE;
         }
         else
         {
            Print("🤝 Connected. Sending Handshake...");
            uchar connect_msg[];
            StringToCharArray("MT5_CONNECT", connect_msg);
            if(SocketSend(socket_handle, connect_msg, ArraySize(connect_msg)))
            {
               uchar data[];
               int res = SocketRead(socket_handle, data, 10, 5000);
               string welcome = CharArrayToString(data, 0, res);
               if(StringFind(welcome, "SERVER_OK") >= 0)
               {
                  Print("✅ Handshake SUCCESS. Bot Ready.");
               }
               else
               {
                  Print("❌ Handshake FAILED. Server sent: ", welcome);
                  SocketClose(socket_handle);
                  socket_handle = INVALID_HANDLE;
               }
            }
            else
            {
               Print("❌ Failed to send handshake.");
               SocketClose(socket_handle);
               socket_handle = INVALID_HANDLE;
            }
         }
      }
   }
   else
   {
      uint len = SocketIsReadable(socket_handle);
      if(len > 0)
      {
         uchar data[];
         int res = SocketRead(socket_handle, data, 1024, 1000); 
         if(res > 0)
         {
            string request = CharArrayToString(data, 0, res);
            request = StringSubstr(request, 0, res);
            
            // Handle PING from server
            if(StringFind(request, "PING") >= 0)
            {
               return; // Just keep connection alive
            }

            if(StringFind(request, "M") < 0) return;

            Print("📥 Server Requested: ", request);
            
            string response = ProcessRequest(request);
            if(StringFind(response, "error") >= 0)
            {
               Print("⚠️ ProcessRequest returned error: ", response);
            }
            
            Print("📤 Sending data (", StringLen(response), " chars)...");
            
            uchar resp_data[];
            int total_len = StringToCharArray(response, resp_data);
            if(!SocketSend(socket_handle, resp_data, total_len))
            {
               Print("❌ Send failed. Error: ", _LastError);
               SocketClose(socket_handle);
               socket_handle = INVALID_HANDLE;
            }
            else
            {
               Print("✅ Data sent successfully.");
            }
         }
         else if(res == -1)
         {
            Print("🔌 Connection lost (Read error)");
            SocketClose(socket_handle);
            socket_handle = INVALID_HANDLE;
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Process incoming request and return JSON data                    |
//+------------------------------------------------------------------+
string ProcessRequest(string request)
{
   ENUM_TIMEFRAMES period = PERIOD_M15;
   if(StringFind(request, "M1") >= 0 && StringFind(request, "M15") < 0) period = PERIOD_M1;
   else if(StringFind(request, "M5") >= 0) period = PERIOD_M5;
   else if(StringFind(request, "M15") >= 0) period = PERIOD_M15;
   
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(active_symbol, period, 0, 100, rates);
   
   if(copied <= 0) 
   {
      Print("❌ ERROR: Could not fetch data for ", active_symbol, ". Code: ", _LastError);
      return "[{\"error\": \"Could not fetch data for " + request + "\"}]";
   }
   
   string json = "[";
   for(int i = copied - 1; i >= 0; i--)
   {
      string item = "{";
      item += "\"Time\": \"" + TimeToString(rates[i].time, TIME_DATE|TIME_MINUTES|TIME_SECONDS) + "\",";
      item += "\"Open\": " + DoubleToString(rates[i].open, 2) + ",";
      item += "\"High\": " + DoubleToString(rates[i].high, 2) + ",";
      item += "\"Low\": " + DoubleToString(rates[i].low, 2) + ",";
      item += "\"Close\": " + DoubleToString(rates[i].close, 2) + ",";
      item += "\"TickVolume\": " + (string)rates[i].tick_volume;
      item += "}";
      json += item;
      if(i > 0) json += ",";
   }
   json += "]";
   
   return json;
}
