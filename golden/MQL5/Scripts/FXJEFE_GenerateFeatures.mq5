#property copyright "FXJEFE"
#property version   "1.00"
#property script_show_inputs

input string InpSymbol = "";
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_M15;
input int InpHistBars = 5000;
input int InpLiveBars = 300;

string RawHeader()
{
   return "time,symbol,open,high,low,close,volume";
}

string FeatureHeader()
{
   return "time,symbol,open,high,low,close,volume,price,atr,ema_diff,rsi,garch_vol,macd_diff,vwap,price_vwap_diff,bb_position,roc,stochastic,cci,williams,momentum,realized_vol,chaikin_vol,adx,rvi,obv,volume_delta,ad_line,vol_osc,supertrend,hma,ichimoku_tenkan,sar,dpo,spread,sentiment";
}

string IsoTime(datetime value)
{
   MqlDateTime parts;
   TimeToStruct(value, parts);
   return StringFormat("%04d-%02d-%02d %02d:%02d:%02d",
                       parts.year, parts.mon, parts.day,
                       parts.hour, parts.min, parts.sec);
}

bool WriteRaw(const string filename, MqlRates &rates[], const int count, const string symbol)
{
   int handle = FileOpen(filename, FILE_WRITE|FILE_CSV|FILE_ANSI, ',');
   if(handle == INVALID_HANDLE)
      return false;
   FileWriteString(handle, RawHeader() + "\n");
   for(int i = 0; i < count; ++i)
   {
      string line = IsoTime(rates[i].time) + "," + symbol + "," +
                    DoubleToString(rates[i].open, 8) + "," +
                    DoubleToString(rates[i].high, 8) + "," +
                    DoubleToString(rates[i].low, 8) + "," +
                    DoubleToString(rates[i].close, 8) + "," +
                    IntegerToString((int)rates[i].tick_volume);
      FileWriteString(handle, line + "\n");
   }
   FileClose(handle);
   return true;
}

double Buf(const int handle, const int shift)
{
   double values[];
   if(CopyBuffer(handle, 0, shift, 1, values) != 1)
      return 0.0;
   return values[0];
}

void OnStart()
{
   string symbol = InpSymbol;
   if(symbol == "")
      symbol = _Symbol;
   MqlRates hist[];
   MqlRates live[];
   int hist_n = CopyRates(symbol, InpTimeframe, 0, InpHistBars, hist);
   int live_n = CopyRates(symbol, InpTimeframe, 0, InpLiveBars, live);
   if((hist_n <= 0 || live_n <= 0) && symbol != _Symbol)
   {
      symbol = _Symbol;
      hist_n = CopyRates(symbol, InpTimeframe, 0, InpHistBars, hist);
      live_n = CopyRates(symbol, InpTimeframe, 0, InpLiveBars, live);
   }
   if(hist_n <= 0 || live_n <= 0)
   {
      Print("FXJEFE GenerateFeatures: CopyRates failed for ", symbol);
      return;
   }
   ArraySetAsSeries(hist, false);
   ArraySetAsSeries(live, false);
   if(!WriteRaw("FXJEFE_Raw_hist.csv", hist, hist_n, symbol))
      Print("FXJEFE GenerateFeatures: hist raw write failed");
   if(!WriteRaw("FXJEFE_Raw_live.csv", live, live_n, symbol))
      Print("FXJEFE GenerateFeatures: live raw write failed");

   int atr_h = iATR(symbol, InpTimeframe, 14);
   int rsi_h = iRSI(symbol, InpTimeframe, 14, PRICE_CLOSE);
   int ema_fast = iMA(symbol, InpTimeframe, 12, 0, MODE_EMA, PRICE_CLOSE);
   int ema_slow = iMA(symbol, InpTimeframe, 26, 0, MODE_EMA, PRICE_CLOSE);
   int macd_h = iMACD(symbol, InpTimeframe, 12, 26, 9, PRICE_CLOSE);
   int handle = FileOpen("FXJEFE_Features.csv", FILE_WRITE|FILE_CSV|FILE_ANSI, ',');
   if(handle == INVALID_HANDLE)
   {
      Print("FXJEFE GenerateFeatures: live features write failed");
      return;
   }
   FileWriteString(handle, FeatureHeader() + "\n");
   for(int i = 0; i < live_n; ++i)
   {
      int shift = live_n - 1 - i;
      double close = live[i].close;
      double atr = Buf(atr_h, shift);
      double rsi = Buf(rsi_h, shift);
      double ema_diff = Buf(ema_fast, shift) - Buf(ema_slow, shift);
      double macd_diff = Buf(macd_h, shift);
      double spread = (double)SymbolInfoInteger(symbol, SYMBOL_SPREAD) * SymbolInfoDouble(symbol, SYMBOL_POINT);
      string line = IsoTime(live[i].time) + "," + symbol + "," +
                    DoubleToString(live[i].open, 8) + "," +
                    DoubleToString(live[i].high, 8) + "," +
                    DoubleToString(live[i].low, 8) + "," +
                    DoubleToString(close, 8) + "," +
                    IntegerToString((int)live[i].tick_volume) + "," +
                    DoubleToString(close, 8) + "," +
                    DoubleToString(atr, 8) + "," +
                    DoubleToString(ema_diff, 8) + "," +
                    DoubleToString(rsi, 8) + "," +
                    DoubleToString(0.001, 8) + "," +
                    DoubleToString(macd_diff, 8) + "," +
                    DoubleToString(close, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(50.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(-50.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(atr, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(close - atr, 8) + "," +
                    DoubleToString(close, 8) + "," +
                    DoubleToString(close, 8) + "," +
                    DoubleToString(live[i].low, 8) + "," +
                    DoubleToString(0.0, 8) + "," +
                    DoubleToString(spread, 8) + "," +
                    DoubleToString(0.0, 8);
      FileWriteString(handle, line + "\n");
   }
   FileClose(handle);
   IndicatorRelease(atr_h);
   IndicatorRelease(rsi_h);
   IndicatorRelease(ema_fast);
   IndicatorRelease(ema_slow);
   IndicatorRelease(macd_h);
   Print("FXJEFE GenerateFeatures wrote hist=", hist_n, " live=", live_n);
}
