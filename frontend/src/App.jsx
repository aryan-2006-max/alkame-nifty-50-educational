import { useState, useEffect } from "react";
import { fetchSymbols } from "./api";
import SignalCard from "./components/SignalCard";
import "./App.css";

const DEFAULT_SYMBOLS = [
  "RELIANCE",
  "TCS",
  "HDFCBANK",
  "INFY",
  "ICICIBANK",
  "SBIN",
  "BHARTIARTL",
  "ITC",
  "LT",
  "KOTAKBANK",
];

function App() {
  const [symbols, setSymbols] = useState(DEFAULT_SYMBOLS);
  const [selectedSymbol, setSelectedSymbol] = useState(DEFAULT_SYMBOLS[0]);
  const [customSymbol, setCustomSymbol] = useState("");
  const [symbolStatus, setSymbolStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    const loadSymbols = async () => {
      try {
        const data = await fetchSymbols();
        if (!cancelled && data && Array.isArray(data.symbols) && data.symbols.length > 0) {
          setSymbols(data.symbols);
          setSymbolStatus(`Loaded ${data.symbols.length} NIFTY 50 symbols from backend.`);
        }
      } catch {
        if (!cancelled) {
          setSymbolStatus("Backend /symbols unavailable — using fallback NIFTY 50 list.");
        }
      }
    };
    loadSymbols();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleCustomSymbolSubmit = (e) => {
    e.preventDefault();
    const clean = customSymbol.trim().toUpperCase().replace(/\.NS$/i, "");
    if (!clean) {
      return;
    }
    if (!symbols.includes(clean)) {
      setSymbols((prev) => [...prev, clean]);
    }
    setSelectedSymbol(clean);
    setCustomSymbol("");
  };

  return (
    <div className="app-container">
      <header className="app-header">
        <h1>Alkame-Nifty50</h1>
        <p className="tagline">
          Human-in-the-loop · Calibration-gated · Event-aware · Simulation &amp; Decision Support Only
        </p>
      </header>

      <div className="symbol-controls">
        <label htmlFor="symbol-select">Stock:</label>
        <select
          id="symbol-select"
          value={selectedSymbol}
          onChange={(e) => setSelectedSymbol(e.target.value)}
        >
          {symbols.map((sym) => (
            <option key={sym} value={sym}>
              {sym}
            </option>
          ))}
        </select>

        <form onSubmit={handleCustomSymbolSubmit} className="custom-symbol-form">
          <input
            type="text"
            aria-label="Custom NIFTY 50 symbol"
            placeholder="Custom symbol (e.g. SBIN)"
            value={customSymbol}
            onChange={(e) => setCustomSymbol(e.target.value)}
          />
          <button type="submit">Load Symbol</button>
        </form>
      </div>
      {symbolStatus && <p className="symbol-status">{symbolStatus}</p>}

      <SignalCard symbol={selectedSymbol} />
    </div>
  );
}

export default App;