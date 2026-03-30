import yfinance as yf
import pandas as pd
import sqlite3
import numpy as np
import os
from sqlalchemy import create_engine

# List of Indian stocks. INFY and TCS are explicitly mentioned in the assignment.
TICKERS = ["INFY.NS", "TCS.NS", "RELIANCE.NS", "HDFCBANK.NS"]

def fetch_and_process_data(ticker):
    print(f"Fetching data for {ticker}...")
    # Fetch 3 years to ensure we have enough data for a 52-week rolling window (approx 252 trading days)
    data = yf.download(ticker, period="3y", progress=False)
    
    if data.empty:
      print(f"Skipping {ticker} - no data found")
      return None

    # yfinance output structure can sometimes be multi-index columns in recent versions
    if isinstance(data.columns, pd.MultiIndex):
        # Flatten multi-index by just keeping the metric name (e.g. 'Close')
        data.columns = [col[0] for col in data.columns]
        
    # Reset index to make 'Date' a proper column instead of an index
    data = data.reset_index()
    
    # 1. Clean and organize: Handle missing values inside the existing rows
    data = data.ffill().dropna()
    
    # We only care about main price action and volume
    data = data[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
    data.rename(columns={
        'Date': 'date', 
        'Open': 'open_price', 
        'High': 'high_price', 
        'Low': 'low_price', 
        'Close': 'close_price', 
        'Volume': 'volume'
    }, inplace=True)
    
    # Convert 'close_price' and 'open_price' forcing floats to avoid type issues doing math
    for col in ['open_price', 'high_price', 'low_price', 'close_price']:
        data[col] = pd.to_numeric(data[col], errors='coerce')
    
    # 2. Add calculated metrics
    # Daily Return = (CLOSE - OPEN) / OPEN
    data['daily_return'] = (data['close_price'] - data['open_price']) / data['open_price']
    
    # 7-day Moving Average (using close price)
    data['moving_average_7d'] = data['close_price'].rolling(window=7).mean()
    
    # 52-week High/Low (Assuming ~252 trading days in a year)
    data['high_52week'] = data['high_price'].rolling(window=252).max()
    data['low_52week'] = data['low_price'].rolling(window=252).min()
    
    # Custom metric: Volatility Score (30-day standard deviation of daily returns) * 100 for scaling it nicely
    data['volatility_score'] = data['daily_return'].rolling(window=30).std() * 100

    # Drop the rows that have NaNs due to the rolling 252-day window calculation, 
    # ensuring the final DB only has days with 100% complete metrics.
    clean_data = data.dropna().copy()
    
    # Add a symbol column to identify the stock in the central DB
    clean_data['symbol'] = ticker.replace('.NS', '') # e.g. INFY.NS becomes INFY
    
    return clean_data

def build_database():
    all_dataframes = []
    
    for t in TICKERS:
        df = fetch_and_process_data(t)
        if df is not None and not df.empty:
            all_dataframes.append(df)
            
    if not all_dataframes:
        print("Error: No data fetched across all tickers. Database will not be created.")
        return

    # Combine all individual stock tables into one master dataframe
    master_df = pd.concat(all_dataframes, ignore_index=True)
    
    # Ensure date is string formatted so SQL handles it exactly as we want for API output (YYYY-MM-DD)
    master_df['date'] = pd.to_datetime(master_df['date']).dt.strftime('%Y-%m-%d')
    
    # Setup database connection
    db_path = 'sqlite:///app.db'
    print(f"Connecting to database at {db_path}...")
    engine = create_engine(db_path)
    
    # Write to SQL (replace table if it already exists so we can run this script many times safely)
    master_df.to_sql('stock_data', con=engine, if_exists='replace', index=False)
    print(f"Success! Inserted {len(master_df)} rows into 'stock_data' table in app.db.")
    
    # Create an index on the date and symbol for faster lookups when querying the API
    # Since SQLAlchemy engine operations differ across versions, using pure sqlite3 for this is reliable
    with sqlite3.connect('app.db') as conn:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_symbol_date ON stock_data(symbol, date)")
        
    print("Database indices verified.")

if __name__ == "__main__":
    print("Starting Part 1 - Data Collection and Prep Pipeline...")
    build_database()
