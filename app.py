import sqlite3
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import os
import numpy as np
from sklearn.linear_model import LinearRegression
from datetime import datetime, timedelta

app = FastAPI(
    title="Jarnox Stock Data Intelligence API",
    description="A simple REST API for accessing stock historical data, metrics, and comparisons.",
    version="1.0.0"
)

# Enable CORS so our frontend visualization dashboard can fetch data easily
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure static directory exists
os.makedirs("static", exist_ok=True)

# Mount the static directory to serve frontend assets
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", summary="Serve Dashboard", include_in_schema=False)
def serve_dashboard():
    """Serves the main visualization dashboard."""
    if not os.path.exists("static/index.html"):
        return {"error": "Dashboard not built yet."}
    return FileResponse("static/index.html")

DB_PATH = 'app.db'

def get_db_connection():
    """Helper method to get a database connection that returns rows as dicts."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.get("/companies", summary="List All Companies")
def get_companies():
    """Returns a list of all available companies in the database."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT symbol FROM stock_data ORDER BY symbol ASC")
        rows = cursor.fetchall()
        return {"companies": [row["symbol"] for row in rows]}

@app.get("/data/{symbol}", summary="Get Historical Stock Data")
def get_stock_data(symbol: str, days: int = 30):
    """Returns historical stock data for a given symbol up to the specified number of days."""
    limit = min(days, 365) # Max 1 year for safety
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Query the latest records, then wrap it to order them chronologically
        cursor.execute(f'''
            SELECT * FROM (
                SELECT * FROM stock_data 
                WHERE symbol = ? 
                ORDER BY date DESC 
                LIMIT {limit}
            ) 
            ORDER BY date ASC
        ''', (symbol.upper(),))
        rows = cursor.fetchall()
        
        if not rows:
            raise HTTPException(status_code=404, detail=f"Symbol '{symbol}' not found or no data available.")
            
        return {"symbol": symbol.upper(), "data": [dict(row) for row in rows]}

@app.get("/summary/{symbol}", summary="Get 52-Week Summary")
def get_stock_summary(symbol: str):
    """Returns the 52-week high, low, and average close for a given symbol."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Determine 52-week high, low, and average close based on the last 252 trading days metrics
        cursor.execute('''
            SELECT 
                MAX(high_price) as high_52week, 
                MIN(low_price) as low_52week, 
                AVG(close_price) as avg_close
            FROM (
                SELECT high_price, low_price, close_price 
                FROM stock_data 
                WHERE symbol = ? 
                ORDER BY date DESC 
                LIMIT 252
            )
        ''', (symbol.upper(),))
        row = cursor.fetchone()
        
        if not row or row["avg_close"] is None:
            raise HTTPException(status_code=404, detail=f"Symbol '{symbol}' not found or insufficient data.")
            
        return {
            "symbol": symbol.upper(),
            "52_week_high": round(row["high_52week"], 2),
            "52_week_low": round(row["low_52week"], 2),
            "average_close": round(row["avg_close"], 2)
        }

@app.get("/compare", summary="Compare Two Stocks' Performance")
def compare_stocks(symbol1: str, symbol2: str):
    """(Bonus) Compare two stocks' performance using the last 30 days of data."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        def get_stock_metrics(sym):
            cursor.execute('''
                SELECT date, close_price 
                FROM stock_data 
                WHERE symbol = ? 
                ORDER BY date DESC 
                LIMIT 30
            ''', (sym.upper(),))
            rows = cursor.fetchall()
            if not rows:
                return None
            
            # Reverse to get chronological order (oldest to newest among the last 30 days)
            rows.reverse()
            
            start_price = rows[0]["close_price"]
            end_price = rows[-1]["close_price"]
            performance_pct = ((end_price - start_price) / start_price) * 100
            
            return {
                "symbol": sym.upper(),
                "start_date": rows[0]["date"],
                "end_date": rows[-1]["date"],
                "start_price": round(start_price, 2),
                "end_price": round(end_price, 2),
                "performance_percent": round(performance_pct, 2)
            }
            
        data1 = get_stock_metrics(symbol1)
        data2 = get_stock_metrics(symbol2)
        
        if not data1 or not data2:
            raise HTTPException(status_code=404, detail="One or both symbols not found in the database. Are you sure they exist?")
            
        winner = data1["symbol"] if data1["performance_percent"] > data2["performance_percent"] else data2["symbol"]
        if data1["performance_percent"] == data2["performance_percent"]:
            winner = "Tie"
            
        return {
            "comparison": [data1, data2],
            "winner": winner
        }

@app.get("/predict/{symbol}", summary="Predict Next 7 Days (Bonus ML)")
def predict_stock(symbol: str):
    """Uses a simple Linear Regression model trained on the last 60 days to predict the next 7 days of closing prices."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Get the last 60 days to train the model
        cursor.execute('''
            SELECT date, close_price 
            FROM stock_data 
            WHERE symbol = ? 
            ORDER BY date DESC 
            LIMIT 60
        ''', (symbol.upper(),))
        rows = cursor.fetchall()
        
        if len(rows) < 10:
            raise HTTPException(status_code=400, detail="Not enough data to train prediction model")
            
        # Reverse to chronological order for training
        rows.reverse()
        
        prices = [row["close_price"] for row in rows]
        dates = [row["date"] for row in rows]
        
        # Prepare training data: X is the day index (0, 1, 2...)
        X = np.array(range(len(prices))).reshape(-1, 1)
        y = np.array(prices)
        
        # Train simple linear regression
        model = LinearRegression()
        model.fit(X, y)
        
        # Predict the next 7 days
        last_date = datetime.strptime(dates[-1], "%Y-%m-%d")
        future_X = np.array(range(len(prices), len(prices) + 7)).reshape(-1, 1)
        predictions = model.predict(future_X)
        
        pred_data = []
        for i, pred in enumerate(predictions):
            next_date = last_date + timedelta(days=i+1)
            # Skip weekends simplified
            while next_date.weekday() >= 5: 
                next_date += timedelta(days=1)
                
            pred_data.append({
                "date": next_date.strftime("%Y-%m-%d"),
                "predicted_close": round(pred, 2)
            })
            
            # Update last_date for the next iteration to correctly jump weekends
            last_date = next_date
            
        return {"symbol": symbol.upper(), "predictions": pred_data}
