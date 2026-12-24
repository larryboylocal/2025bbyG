#property copyright "FXJEFE"
#property version   "1.00"
#property strict

input double InpGate = 0.77;
input int    InpTimerSeconds = 15;
input string InpSignalFile = "FXJEFE_Signal.csv";
input string InpChartFile = "FXJEFE_Chart.json";

string g_last_drawn = "";

string StripBrokerSuffix(string value)
{
   StringToUpper(value);
   string suffixes[] = {".RAW", ".PRO", ".I", ".R", ".P", ".A", ".M"};
   for(int i = 0; i < ArraySize(suffixes); ++i)
   {
      int n = StringLen(value);
      int s = StringLen(suffixes[i]);
      if(n > s && StringSubstr(value, n - s, s) == suffixes[i])
         return StringSubstr(value, 0, n - s);
   }
   return value;
}

string ReadAll(const string filename)
{
   int handle = FileOpen(filename, FILE_READ|FILE_TXT|FILE_ANSI);
   if(handle == INVALID_HANDLE)
      return "";
   string text = "";
   while(!FileIsEnding(handle))
      text += FileReadString(handle) + "\n";
   FileClose(handle);
   return text;
}

string LastCsvLine(const string text)
{
   string lines[];
   int n = StringSplit(text, '\n', lines);
   for(int i = n - 1; i >= 0; --i)
   {
      string line = lines[i];
      StringTrimLeft(line);
      StringTrimRight(line);
      if(line == "" || StringFind(line, "time,symbol") == 0)
         continue;
      return line;
   }
   return "";
}

void DrawSignal(const string signal, const double confidence, const double gate, const double price)
{
   string name = "FXJEFE_SIGNAL";
   ObjectDelete(0, name);
   ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, 12);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, 18);
   color clr = clrSilver;
   if(signal == "buy")
      clr = clrLime;
   else if(signal == "sell")
      clr = clrTomato;
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 12);
   ObjectSetString(0, name, OBJPROP_TEXT,
                   StringFormat("FXJEFE %s  conf=%.3f  gate=%.2f  px=%.5f",
                                signal, confidence, gate, price));

   string arrow = "FXJEFE_ARROW";
   ObjectDelete(0, arrow);
   if(signal == "buy" || signal == "sell")
   {
      datetime t = iTime(_Symbol, _Period, 0);
      double y = (signal == "buy") ? iLow(_Symbol, _Period, 0) : iHigh(_Symbol, _Period, 0);
      ObjectCreate(0, arrow, (signal == "buy") ? OBJ_ARROW_BUY : OBJ_ARROW_SELL, 0, t, y);
   }
   ChartRedraw(0);
}

void ApplyLastSignal()
{
   string csv = ReadAll(InpSignalFile);
   string line = LastCsvLine(csv);
   if(line == "")
      return;
   string cols[];
   int n = StringSplit(line, ',', cols);
   if(n < 8)
      return;
   string row_symbol = StripBrokerSuffix(cols[1]);
   string chart_symbol = StripBrokerSuffix(_Symbol);
   if(row_symbol != chart_symbol)
   {
      Print("FXJEFE Predict skip: signal symbol ", row_symbol, " != chart ", chart_symbol);
      return;
   }
   string signal = cols[4];
   StringToLower(signal);
   double confidence = StringToDouble(cols[5]);
   double price = StringToDouble(cols[7]);
   double gate = (n > 11) ? StringToDouble(cols[11]) : InpGate;
   if(gate < 0.77)
      gate = 0.77;
   if(confidence < gate)
      signal = "hold";
   string key = signal + DoubleToString(confidence, 4) + DoubleToString(price, 5);
   if(key == g_last_drawn)
      return;
   g_last_drawn = key;
   DrawSignal(signal, confidence, gate, price);
   Print("FXJEFE Predict chart signal=", signal, " confidence=", confidence, " gate=", gate);
}

int OnInit()
{
   EventSetTimer(MathMax(InpTimerSeconds, 5));
   ApplyLastSignal();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   ObjectDelete(0, "FXJEFE_SIGNAL");
   ObjectDelete(0, "FXJEFE_ARROW");
}

void OnTimer()
{
   ApplyLastSignal();
}

void OnTick()
{
   ApplyLastSignal();
}
