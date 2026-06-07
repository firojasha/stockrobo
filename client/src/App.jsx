import { useEffect, useState } from 'react';

const API_BASE = '';

function formatChange(change) {
  if (change == null) return '-';
  return `${change >= 0 ? '+' : ''}${change}`;
}

async function parseJsonResponse(response) {
  const text = await response.text();
  if (!text) {
    throw new Error('Empty response from server');
  }

  try {
    return JSON.parse(text);
  } catch (err) {
    throw new Error(`Invalid JSON response from server: ${text.slice(0, 200)}`);
  }
}

function App() {
  const [market, setMarket] = useState([]);
  const [news, setNews] = useState([]);
  const [signal, setSignal] = useState('Waiting for signal...');
  const [status, setStatus] = useState('Loading market data...');
  const [loading, setLoading] = useState({ market: false, news: false, signal: false });
  const [error, setError] = useState(null);
  const [indices, setIndices] = useState([]);
  const [selectedIndex, setSelectedIndex] = useState('Nifty50');

  async function fetchIndices() {
    try {
      const response = await fetch(`${API_BASE}/api/indices`);
      const payload = await parseJsonResponse(response);
      if (!response.ok) throw new Error(payload.error || payload.detail || 'Failed to load indices');
      setIndices(payload.indices || []);
      if (payload.indices && payload.indices.length > 0) {
        setSelectedIndex(payload.indices[0].key);
      }
    } catch (err) {
      console.error('Failed to fetch indices:', err.message);
    }
  }

  async function fetchMarket() {
    setLoading((prev) => ({ ...prev, market: true }));
    setError(null);
    try {
      const response = await fetch(`${API_BASE}/api/market`);
      const payload = await parseJsonResponse(response);
      if (!response.ok) throw new Error(payload.error || payload.detail || 'Failed to load market data');
      setMarket(payload.market || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading((prev) => ({ ...prev, market: false }));
    }
  }

  async function fetchNews() {
    setLoading((prev) => ({ ...prev, news: true }));
    setError(null);
    try {
      const response = await fetch(`${API_BASE}/api/news`);
      const payload = await parseJsonResponse(response);
      if (!response.ok) throw new Error(payload.error || payload.detail || 'Failed to load news');
      setNews(payload.news || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading((prev) => ({ ...prev, news: false }));
    }
  }

  async function fetchSignal() {
    setLoading((prev) => ({ ...prev, signal: true }));
    setError(null);
    setStatus(`Generating enhanced signal for ${selectedIndex}...`);
    try {
      const response = await fetch(`${API_BASE}/api/signal?index=${selectedIndex}`);
      const payload = await parseJsonResponse(response);
      if (!response.ok) throw new Error(payload.error || payload.detail || 'Failed to get signal');
      setSignal(payload.signal || 'No signal returned');
      setMarket(payload.market || market);
      setNews(payload.news || news);
      setStatus(`Signal updated for ${selectedIndex}.`);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading((prev) => ({ ...prev, signal: false }));
    }
  }

  useEffect(() => {
    async function loadAll() {
      setStatus('Loading market and news...');
      await fetchIndices();
      await Promise.all([fetchMarket(), fetchNews()]);
      setStatus('Ready.');
    }
    loadAll();
  }, []);

  return (
    <div className="app-shell">
      <header className="hero">
        <div>
          <h1>Indian Market AI Assistant</h1>
          <p>Enhanced intraday PE/CE signals for Nifty50, Bank Nifty, Sensex, and Fin Nifty with news-aware recommendations.</p>
        </div>
        <div className="actions">
          <button onClick={fetchMarket} disabled={loading.market}>Refresh Market</button>
          <button onClick={fetchNews} disabled={loading.news}>Refresh News</button>
          <button onClick={fetchSignal} disabled={loading.signal}>Get AI Signal</button>
        </div>
      </header>

      <section className="status-bar">
        <span>{status}</span>
        {error && <span className="error">{error}</span>}
      </section>

      <section className="index-selector">
        <label htmlFor="index-select">Select Index for Signal:</label>
        <select
          id="index-select"
          value={selectedIndex}
          onChange={(e) => setSelectedIndex(e.target.value)}
          disabled={loading.signal || indices.length === 0}
        >
          {indices.map((idx) => (
            <option key={idx.key} value={idx.key}>
              {idx.name}
            </option>
          ))}
        </select>
      </section>

      <section className="grid-section">
        <article className="card market-card">
          <h2>Market Indices</h2>
          <div className="market-grid">
            {market.map((item) => (
              <div key={item.key} className="index-card">
                <strong>{item.name}</strong>
                <div className="price">{item.price ?? '-'}</div>
                <div className={`change ${item.change >= 0 ? 'positive' : 'negative'}`}>
                  {formatChange(item.change)} ({formatChange(item.changePct)}%)
                </div>
                <div className="small">{item.lastTradeTime ? new Date(item.lastTradeTime).toLocaleTimeString() : 'N/A'}</div>
              </div>
            ))}
          </div>
        </article>

        <article className="card signal-card">
          <h2>Enhanced AI Signal - {selectedIndex}</h2>
          <pre>{loading.signal ? 'Loading signal...' : signal}</pre>
          <p className="disclaimer">⚠️ Use this signal for informational purposes only. Not financial advice. Trade at your own risk.</p>
        </article>
      </section>

      <section className="news-section">
        <h2>Latest Headlines</h2>
        <div className="news-list">
          {news.map((item, index) => (
            <a key={index} href={item.link} target="_blank" rel="noreferrer" className="news-card">
              <strong>{item.title}</strong>
              <span>{item.source || item.pubDate}</span>
            </a>
          ))}
        </div>
      </section>
    </div>
  );
}

export default App;
