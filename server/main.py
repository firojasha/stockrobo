import logging
import os
import xmltodict
from datetime import datetime
from urllib.parse import quote_plus
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '.env'))
logging.basicConfig(level=logging.INFO)

app = FastAPI(title='Indian Stock Market AI Assistant')
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)

OLLAMA_URL = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'gpt-4o-mini')
NEWS_RSS_URL = os.getenv(
    'NEWS_RSS_URL',
    'https://news.google.com/rss/search?q=Nifty+OR+Sensex+OR+Bank+Nifty+stock+market+India&hl=en-IN&gl=IN&ceid=IN:en'
)

INDICES = [
    {'key': 'Nifty50', 'name': 'Nifty 50', 'symbol': '^NSEI', 'strike_interval': 100},
    {'key': 'BankNifty', 'name': 'Bank Nifty', 'symbol': '^NSEBANK', 'strike_interval': 100},
    {'key': 'Sensex', 'name': 'Sensex', 'symbol': '^BSESN', 'strike_interval': 100},
    {'key': 'FinNifty', 'name': 'Fin Nifty', 'symbol': '^NSEIFIN', 'strike_interval': 50},
]

FALLBACK_MARKET_DATA = [
    {
        'key': 'Nifty50',
        'name': 'Nifty 50',
        'symbol': '^NSEI',
        'price': 23350.67,
        'change': 45.21,
        'changePct': 0.19,
        'lastTradeTime': datetime.now().isoformat(),
    },
    {
        'key': 'BankNifty',
        'name': 'Bank Nifty',
        'symbol': '^NSEBANK',
        'price': 51500.12,
        'change': 188.45,
        'changePct': 0.37,
        'lastTradeTime': datetime.now().isoformat(),
    },
    {
        'key': 'Sensex',
        'name': 'Sensex',
        'symbol': '^BSESN',
        'price': 76500.89,
        'change': -95.7,
        'changePct': -0.12,
        'lastTradeTime': datetime.now().isoformat(),
    },
    {
        'key': 'FinNifty',
        'name': 'Fin Nifty',
        'symbol': '^NSEIFIN',
        'price': 24350.50,
        'change': 125.80,
        'changePct': 0.52,
        'lastTradeTime': datetime.now().isoformat(),
    },
]

FALLBACK_SIGNAL = (
    'AI signal unavailable because Ollama is not running locally. '
    'Please start Ollama and retry.'
)

logger = logging.getLogger('stock-market-ai')

def get_index_config(index_key):
    """Get configuration for a specific index."""
    return next((idx for idx in INDICES if idx['key'] == index_key), INDICES[0])

def calculate_option_strikes(price, recommendation, strike_interval=100):
    """Calculate nearby option strikes for intraday trading."""
    if not isinstance(price, (int, float)) or price <= 0:
        return {}
    
    # Round to nearest strike interval
    base_strike = int(round(price / strike_interval) * strike_interval)
    
    strikes = {
        'current_spot': price,
        'nearest_strike': base_strike,
    }
    
    if recommendation == 'BUY':
        # For BUY: recommend ATM CE and slightly OTM CE
        strikes['ce_buy'] = [base_strike, base_strike + strike_interval]
        strikes['pe_sell'] = [base_strike, base_strike - strike_interval]
    elif recommendation == 'SELL':
        # For SELL: recommend ATM PE and slightly OTM PE
        strikes['pe_buy'] = [base_strike, base_strike - strike_interval]
        strikes['ce_sell'] = [base_strike, base_strike + strike_interval]
    else:  # AVOID or neutral
        strikes['ce_atm'] = base_strike
        strikes['pe_atm'] = base_strike
    
    return strikes

def generate_pe_ce_recommendation(market, news, index_key):
    """Generate strong PE or CE ONLY recommendation based on global news analysis."""
    # Find the selected index
    index_data = next((item for item in market if item['key'] == index_key), None)
    if not index_data or index_data.get('price') is None:
        return None
    
    # Analyze market strength
    avg_change = sum(item.get('change', 0) for item in market) / len(market) if market else 0
    index_change = index_data.get('change', 0)
    index_change_pct = index_data.get('changePct', 0)
    
    # Extract key news indicators
    news_sentiment = 'neutral'
    bullish_keywords = ['gain', 'bull', 'rally', 'surge', 'jump', 'rise', 'up', 'growth', 'positive', 'strong']
    bearish_keywords = ['fall', 'bear', 'decline', 'drop', 'crash', 'down', 'loss', 'weak', 'negative', 'concern']
    
    if news:
        news_text = ' '.join([item.get('title', '').lower() for item in news[:5]])
        bullish_count = sum(1 for kw in bullish_keywords if kw in news_text)
        bearish_count = sum(1 for kw in bearish_keywords if kw in news_text)
        
        if bullish_count > bearish_count:
            news_sentiment = 'bullish'
        elif bearish_count > bullish_count:
            news_sentiment = 'bearish'
    
    # Determine PE or CE based on analysis
    # Strong bullish: Go for CE (Call options) - Expect upside
    # Strong bearish: Go for PE (Put options) - Expect downside
    
    is_bullish = (index_change_pct > 0.3 and avg_change > 0.2) or news_sentiment == 'bullish'
    is_bearish = (index_change_pct < -0.3 and avg_change < -0.2) or news_sentiment == 'bearish'
    
    if is_bullish:
        recommendation = 'BUY_CE'
        entry_logic = f"Market showing strong bullish momentum (+{index_change_pct}%). News sentiment: {news_sentiment}."
    elif is_bearish:
        recommendation = 'BUY_PE'
        entry_logic = f"Market showing strong bearish momentum ({index_change_pct}%). News sentiment: {news_sentiment}."
    else:
        # Slight bias - if slightly positive, go CE; if slightly negative, go PE
        if index_change_pct > 0:
            recommendation = 'BUY_CE'
            entry_logic = f"Slight bullish bias. News sentiment: {news_sentiment}."
        else:
            recommendation = 'BUY_PE'
            entry_logic = f"Slight bearish bias. News sentiment: {news_sentiment}."
    
    # Calculate strikes
    config = get_index_config(index_key)
    strike_interval = config.get('strike_interval', 100)
    base_strike = int(round(index_data['price'] / strike_interval) * strike_interval)
    
    # Generate entry and exit recommendations
    if 'CE' in recommendation:
        entry_strike = base_strike
        second_strike = base_strike + strike_interval
        profit_target = index_data['price'] * 0.01  # 1% target
        stop_loss = index_data['price'] * 0.005  # 0.5% stop
        entry_price_range = f"{index_data['price'] * 0.98:.2f} - {index_data['price']}"
        exit_range = f"{base_strike + (strike_interval * 0.5):.2f} - {base_strike + strike_interval}"
        strikes_to_trade = f"CE{entry_strike}, CE{second_strike}"
    else:  # PE
        entry_strike = base_strike
        second_strike = base_strike - strike_interval
        profit_target = index_data['price'] * 0.01  # 1% target
        stop_loss = index_data['price'] * 0.005  # 0.5% stop
        entry_price_range = f"{index_data['price']:.2f} - {index_data['price'] * 1.02}"
        exit_range = f"{base_strike - strike_interval:.2f} - {base_strike - (strike_interval * 0.5):.2f}"
        strikes_to_trade = f"PE{entry_strike}, PE{second_strike}"
    
    return {
        'index': index_data['name'],
        'recommendation': recommendation,
        'entry_logic': entry_logic,
        'current_price': index_data['price'],
        'strikes_to_trade': strikes_to_trade,
        'entry_price_range': entry_price_range,
        'profit_target': f"+{profit_target:.2f} points ({0.5}% gain)",
        'stop_loss': f"-{stop_loss:.2f} points ({-0.5}% loss)",
        'time_window': '9:30 AM - 3:00 PM IST',
        'exit_time': '2:45 PM IST (15 min before close)',
        'news_headline': news[0]['title'] if news else 'No news available',
    }

def format_enhanced_signal(pe_ce_data):
    """Format the PE/CE recommendation into readable signal text."""
    if not pe_ce_data:
        return "Unable to generate enhanced signal"
    
    recommendation_type = 'BUY CALLS (CE)' if 'CE' in pe_ce_data['recommendation'] else 'BUY PUTS (PE)'
    
    signal = (
        f"🎯 Enhanced Signal for {pe_ce_data['index']}\n"
        f"{'='*50}\n\n"
        f"Recommendation: {recommendation_type}\n"
        f"Rationale: {pe_ce_data['entry_logic']}\n\n"
        f"Suggested Strikes: {pe_ce_data['strikes_to_trade']}\n"
        f"Current Spot Price: {pe_ce_data['current_price']}\n\n"
        f"ENTRY STRATEGY:\n"
        f"  Entry Range: {pe_ce_data['entry_price_range']}\n"
        f"  Profit Target: {pe_ce_data['profit_target']}\n"
        f"  Stop Loss: {pe_ce_data['stop_loss']}\n\n"
        f"TIME MANAGEMENT:\n"
        f"  Trading Window: {pe_ce_data['time_window']}\n"
        f"  Exit Latest: {pe_ce_data['exit_time']}\n"
        f"  Do not hold overnight\n\n"
        f"Latest Market News: {pe_ce_data['news_headline']}\n\n"
        f"⚠️  DISCLAIMER: This is an informational signal only. Not financial advice. Trade at your own risk."
    )
    return signal

def generate_fallback_signal(market, news):
    avg_change = sum(item.get('change', 0) for item in market) / len(market) if market else 0
    best = max(market, key=lambda item: item.get('change', 0), default=None)
    worst = min(market, key=lambda item: item.get('change', 0), default=None)
    recommendation = 'AVOID'
    if avg_change > 0.5:
        recommendation = 'BUY'
    elif avg_change < -0.5:
        recommendation = 'SELL'

    market_summary = []
    if best:
        market_summary.append(f"strongest: {best['name']}")
    if worst:
        market_summary.append(f"weakest: {worst['name']}")

    if news:
        headline = news[0].get('title', '')
    else:
        headline = 'no headlines available'

    return (
        f"Fallback signal: {recommendation}. "
        f"{', '.join(market_summary)}. "
        f"Latest headline: {headline}. "
        "This is informational only."
    )

def enrich_signal_with_options(signal_text, market):
    """Add option strike recommendations to the signal text."""
    nifty = next((item for item in market if item['key'] == 'Nifty50'), None)
    if not nifty or nifty.get('price') is None:
        return signal_text
    
    # Determine recommendation from signal text
    recommendation = 'AVOID'
    if 'BUY' in signal_text.upper() and 'SELL' not in signal_text.upper():
        recommendation = 'BUY'
    elif 'SELL' in signal_text.upper():
        recommendation = 'SELL'
    
    strikes = calculate_option_strikes(nifty['price'], recommendation)
    if not strikes:
        return signal_text
    
    option_text = f"\n\nIntraday Options Strikes (Nifty {nifty['price']}):"
    
    if recommendation == 'BUY':
        if 'ce_buy' in strikes:
            ce_strikes = ', '.join([f"CE{s}" for s in strikes['ce_buy']])

def generate_fallback_signal(market, news):
    avg_change = sum(item.get('change', 0) for item in market) / len(market) if market else 0
    best = max(market, key=lambda item: item.get('change', 0), default=None)
    worst = min(market, key=lambda item: item.get('change', 0), default=None)
    recommendation = 'AVOID'
    if avg_change > 0.5:
        recommendation = 'BUY'
    elif avg_change < -0.5:
        recommendation = 'SELL'

    market_summary = []
    if best:
        market_summary.append(f"strongest: {best['name']}")
    if worst:
        market_summary.append(f"weakest: {worst['name']}")

    if news:
        headline = news[0].get('title', '')
    else:
        headline = 'no headlines available'

    return (
        f"Fallback signal: {recommendation}. "
        f"{', '.join(market_summary)}. "
        f"Latest headline: {headline}. "
        "This is informational only."
    )

def enrich_signal_with_options(signal_text, market):
    """Add option strike recommendations to the signal text."""
    nifty = next((item for item in market if item['key'] == 'Nifty50'), None)
    if not nifty or nifty.get('price') is None:
        return signal_text
    
    # Determine recommendation from signal text
    recommendation = 'AVOID'
    if 'BUY' in signal_text.upper() and 'SELL' not in signal_text.upper():
        recommendation = 'BUY'
    elif 'SELL' in signal_text.upper():
        recommendation = 'SELL'
    
    strikes = calculate_option_strikes(nifty['price'], recommendation)
    if not strikes:
        return signal_text
    
    option_text = f"\n\nIntraday Options Strikes (Nifty {nifty['price']}):"
    
    if recommendation == 'BUY':
        if 'ce_buy' in strikes:
            ce_strikes = ', '.join([f"CE{s}" for s in strikes['ce_buy']])
            option_text += f"\nBUY Calls: {ce_strikes}"
        if 'pe_sell' in strikes:
            pe_strikes = ', '.join([f"PE{s}" for s in strikes['pe_sell']])
            option_text += f"\nSELL Puts: {pe_strikes}"
    elif recommendation == 'SELL':
        if 'pe_buy' in strikes:
            pe_strikes = ', '.join([f"PE{s}" for s in strikes['pe_buy']])
            option_text += f"\nBUY Puts: {pe_strikes}"
        if 'ce_sell' in strikes:
            ce_strikes = ', '.join([f"CE{s}" for s in strikes['ce_sell']])
            option_text += f"\nSELL Calls: {ce_strikes}"
    
    return signal_text + option_text

async def fetch_market_data():
    symbols = ','.join(item['symbol'] for item in INDICES)
    url = f'https://query1.finance.yahoo.com/v7/finance/quote?symbols={quote_plus(symbols)}'
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, headers={'User-Agent': 'Mozilla/5.0'})
            if response.status_code != 200:
                logger.warning('Market API returned %s: %s', response.status_code, response.text)
                return FALLBACK_MARKET_DATA
            payload = response.json()
    except Exception as exc:
        logger.warning('Market data fetch failed: %s', exc)
        return FALLBACK_MARKET_DATA

    quotes = payload.get('quoteResponse', {}).get('result', [])
    data = []
    for item in INDICES:
        quote = next((q for q in quotes if q.get('symbol') == item['symbol']), {})
        price = quote.get('regularMarketPrice')
        change = quote.get('regularMarketChange', 0)
        change_pct = quote.get('regularMarketChangePercent', 0)
        last_trade_time = quote.get('regularMarketTime')
        data.append(
            {
                'key': item['key'],
                'name': item['name'],
                'symbol': item['symbol'],
                'price': round(price, 2) if isinstance(price, (float, int)) else None,
                'change': round(change, 2) if isinstance(change, (float, int)) else 0,
                'changePct': round(change_pct, 2) if isinstance(change_pct, (float, int)) else 0,
                'lastTradeTime': datetime.fromtimestamp(last_trade_time).isoformat() if isinstance(last_trade_time, (int, float)) else None,
            }
        )
    return data

async def fetch_news_feed():
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(NEWS_RSS_URL, headers={'User-Agent': 'Mozilla/5.0'})
        if response.status_code != 200:
            logger.warning('News feed returned %s: %s', response.status_code, response.text)
            return []

        try:
            feed = xmltodict.parse(response.text)
        except Exception as exc:
            logger.warning('Failed to parse news feed: %s', exc)
            return []

    items = feed.get('rss', {}).get('channel', {}).get('item', [])
    if isinstance(items, dict):
        items = [items]

    return [
        {
            'title': item.get('title', ''),
            'link': item.get('link', ''),
            'pubDate': item.get('pubDate', ''),
            'description': item.get('description', '').replace('<br />', ' '),
            'source': item.get('source', {}).get('#text', '') if isinstance(item.get('source'), dict) else item.get('source', ''),
        }
        for item in items[:8]
    ]

def build_ollama_prompt(market, news):
    market_summary = '\n'.join(
        f"{item['name']}: {item['price'] if item['price'] is not None else 'N/A'} (change: {item['change']:+}, {item['changePct']:+}%)"
        for item in market
    )
    news_summary = '\n'.join(f"{idx + 1}. {item['title']} {item['link']}" for idx, item in enumerate(news))
    return (
        'You are an AI trading assistant for the Indian stock market. '
        'Use the following intraday index data and latest headlines to recommend whether an active intraday trader should BUY, SELL, or AVOID the market.\n\n'
        f'Market data:\n{market_summary}\n\n'
        f'Latest headlines:\n{news_summary}\n\n'
        'Provide a concise response with:\n'
        '- overall market direction\n'
        '- recommendation (BUY, SELL, or AVOID)\n'
        '- the strongest or weakest index\n'
        '- the most important news signal\n'
        '- a short explanation for the signal\n\n'
        'Do not give legal or financial advice. Keep the answer brief and actionable.'
    )

async def query_ollama(prompt):
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.post(
                f'{OLLAMA_URL}/v1/completions',
                json={
                    'model': OLLAMA_MODEL,
                    'prompt': prompt,
                    'max_tokens': 320,
                    'temperature': 0.65,
                },
                headers={'Content-Type': 'application/json'},
            )
        except httpx.RequestError as exc:
            logger.warning('Ollama request failed: %s', exc)
            raise HTTPException(status_code=502, detail=f'Ollama request failed: {exc}')

    if response.status_code != 200:
        logger.warning('Ollama returned status %s: %s', response.status_code, response.text)
        raise HTTPException(status_code=502, detail=f'Ollama request failed: {response.status_code} {response.text}')

    try:
        body = response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail='Ollama returned invalid JSON')
    choice = body.get('choices', [{}])[0]
    return choice.get('message', {}).get('content') or choice.get('text') or ''

@app.get('/api/market')
async def api_market():
    try:
        market = await fetch_market_data()
        return {'market': market}
    except Exception as exc:
        logger.exception('api_market failed')
        raise HTTPException(status_code=502, detail=f'Market data fetch failed: {exc}')

@app.get('/api/news')
async def api_news():
    return {'news': await fetch_news_feed()}

@app.get('/api/signal')
async def api_signal(index: str = 'Nifty50'):
    """Generate enhanced PE/CE trading signal for selected index."""
    try:
        market = await fetch_market_data()
        news = await fetch_news_feed()
        
        # Validate index
        valid_indices = [idx['key'] for idx in INDICES]
        if index not in valid_indices:
            index = 'Nifty50'
        
        # Generate enhanced PE/CE recommendation
        pe_ce_data = generate_pe_ce_recommendation(market, news, index)
        
        if pe_ce_data:
            signal = format_enhanced_signal(pe_ce_data)
            return {
                'signal': signal,
                'market': market,
                'news': news,
                'selectedIndex': index,
                'signalSource': 'enhanced_analysis',
                'pe_ce_recommendation': pe_ce_data['recommendation'],
            }
        else:
            # Fallback if enhanced signal fails
            fallback_signal = generate_fallback_signal(market, news)
            return {
                'signal': fallback_signal,
                'market': market,
                'news': news,
                'selectedIndex': index,
                'signalSource': 'fallback',
                'error': 'Enhanced analysis failed',
            }
    except Exception as exc:
        logger.exception('api_signal failed')
        return {
            'signal': 'Error generating signal',
            'error': str(exc),
            'signalSource': 'error',
        }

@app.get('/api/health')
async def api_health():
    return {'status': 'ok'}

@app.get('/api/indices')
async def api_indices():
    """Get list of available indices for signal generation."""
    return {
        'indices': [
            {'key': idx['key'], 'name': idx['name']}
            for idx in INDICES
        ]
    }

@app.get('/api/debug')
async def api_debug():
    return {
        'message': 'debug endpoint',
        'ollama_url': OLLAMA_URL,
        'ollama_model': OLLAMA_MODEL,
        'news_rss_url': NEWS_RSS_URL,
    }

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.exception('Unhandled exception occurred: %s', exc)
    return JSONResponse(status_code=500, content={'detail': 'Internal server error'})
