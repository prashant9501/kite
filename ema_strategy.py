import pandas as pd
import ta
from datetime import datetime
import numpy as np 

def calculate_ema_indicators(data_df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Calculates EMA indicators."""
    short_period = config['ema']['short_period']
    long_period = config['ema']['long_period']
    data_df['ema_short'] = ta.trend.ema_indicator(data_df['close'], window=short_period)
    data_df['ema_long'] = ta.trend.ema_indicator(data_df['close'], window=long_period)
    return data_df

def calculate_rsi_indicator(data_df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Calculates the RSI indicator using Wilder's smoothing method."""
    rsi_period = config['rsi']['period']
    
    # Calculate RSI using Wilder's smoothing method
    delta = data_df['close'].diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/rsi_period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/rsi_period, adjust=False).mean()
    rs = gain / loss
    data_df['rsi'] = 100 - (100 / (1 + rs))
    
    return data_df

def prepare_intraday_data(full_df: pd.DataFrame) -> pd.DataFrame:
    """Filters the full historical data to include only today's candles.
    If today's data is empty, returns the last available trading day's data.
    All numeric data is rounded to 2 decimal places.
    """
    if full_df.empty:
        return pd.DataFrame()

    # Work on a copy to avoid SettingWithCopyWarning
    df = full_df.copy()

    # Convert 'date' column only if it's not already datetime
    if not pd.api.types.is_datetime64_any_dtype(df['date']):
        df['date'] = pd.to_datetime(df['date'])

    today_str = datetime.now().strftime('%Y-%m-%d')
    todays_data = df[df['date'].dt.date >= pd.to_datetime(today_str).date()].copy()
    
    # If today's data is empty, return the last available trading day's data
    if todays_data.empty and not full_df.empty:
        # Get the last available date in the dataset
        last_available_date = full_df['date'].max().strftime('%Y-%m-%d')
        todays_data = full_df[full_df['date'] >= last_available_date].copy()
    
    # Round all numeric columns to 2 decimal places, except datetime columns
    if not todays_data.empty:
        numeric_columns = todays_data.select_dtypes(include=[np.number]).columns
        todays_data[numeric_columns] = todays_data[numeric_columns].round(2)
    
    return todays_data

def check_ema_status(data_df: pd.DataFrame) -> bool:
    """
    Checks if the short EMA is above the long EMA on the last closed candle.
    Returns True for Bullish (✅), False for Bearish (❌).
    """
    if len(data_df) < 2 or 'ema_short' not in data_df.columns or 'ema_long' not in data_df.columns:
        return False
    last_closed_candle = data_df.iloc[-2]
    return last_closed_candle['ema_short'] > last_closed_candle['ema_long']

# def check_dual_ema_entry_signal(trading_df: pd.DataFrame, trend_df: pd.DataFrame) -> str:
#     """
#     Generates a BUY signal if EMAs on BOTH timeframes are in a bullish state.
#     """
#     is_trading_bullish = check_ema_status(trading_df)
#     is_trend_bullish = check_ema_status(trend_df)

#     if is_trading_bullish and is_trend_bullish:
#         return "BUY"
    
#     return "HOLD"

def check_buy_conditions(trading_df: pd.DataFrame, trend_df: pd.DataFrame, config: dict) -> str:
    """
    Consolidated function to check all BUY conditions.
    Generates a BUY signal if EMAs on BOTH timeframes are in a bullish state 
    AND the price slope of last N candles is positive (N from config).
    """
    is_trading_bullish = check_ema_status(trading_df)
    is_trend_bullish = check_ema_status(trend_df)
    slope_period = config['slope']['period']
    is_slope_positive = check_price_slope_positive(trading_df, slope_period)

    if is_trading_bullish and is_slope_positive: # and is_trend_bullish :
        return "BUY"
    
    return "HOLD"

def check_rsi_momentum_exit(data_df: pd.DataFrame, config: dict, is_monitoring: bool) -> (str, bool):
    """Checks for an RSI exit based on momentum loss after being overbought."""
    if len(data_df) < 3 or 'rsi' not in data_df.columns:
        return "HOLD", False

    overbought_level = config['rsi']['overbought_level']
    last_rsi = data_df.iloc[-2]['rsi']
    prev_rsi = data_df.iloc[-3]['rsi']
    
    signal = "HOLD"
    new_monitoring_status = is_monitoring

    if is_monitoring:
        if last_rsi < prev_rsi:
            signal = "SELL"
            new_monitoring_status = False
    
    if last_rsi > overbought_level:
        new_monitoring_status = True
    elif is_monitoring and last_rsi < overbought_level:
        new_monitoring_status = False
        
    return signal, new_monitoring_status


def check_consecutive_closes_below_ema_exit(data_df: pd.DataFrame, num_candles: int = 2, ema_type: str = "ema_long") -> str:
    """
    Checks if the specified number of consecutive candles closed below the specified EMA.
    Returns 'SELL' if exit condition is met, otherwise 'HOLD'.
    
    Args:
        data_df: DataFrame with OHLC and EMA data
        num_candles: Number of consecutive candles to check
        ema_type: Type of EMA to use ('ema_long' or 'ema_short'), default is 'ema_long'
    """
    if len(data_df) < num_candles + 1 or ema_type not in data_df.columns:
        return "HOLD"
    
    # Check the last 'num_candles' closed candles (excluding current candle)
    consecutive_closes_below = 0
    for i in range(2, num_candles + 2):  # Start from -2 (last closed candle)
        if data_df.iloc[-i]['close'] < data_df.iloc[-i][ema_type]:
            consecutive_closes_below += 1
        else:
            break
    
    return "SELL" if consecutive_closes_below >= num_candles else "HOLD"

def get_price_slope(data_df: pd.DataFrame, num_candles: int = 15) -> float:
    """
    Calculates the slope of the last 'num_candles' closing prices using pandas rolling window.
    Returns the slope value (can be positive, negative, or zero).
    Returns 0.0 if insufficient data.
    """
    if len(data_df) < num_candles + 1:
        return 0.0
    
    # Calculate slope of last N closed candles (excluding current candle)
    closed_candles = data_df['close'].iloc[:-1]  # Exclude current candle
    if len(closed_candles) < num_candles:
        return 0.0
    
    # Calculate slope using rolling window
    slope = closed_candles.rolling(window=num_candles).apply(
        lambda x: np.polyfit(range(len(x)), x, 1)[0]
    ).iloc[-1]
    
    return slope

def check_price_slope_positive(data_df: pd.DataFrame, num_candles: int = 15) -> bool:
    """
    Checks if the slope of the last 'num_candles' closing prices is positive using pandas rolling window.
    Returns True if slope > 0, False otherwise.
    """
    slope = get_price_slope(data_df, num_candles)
    return slope > 0

def check_price_exits(ltp: float, state: dict, exit_strategy_config: dict) -> tuple[bool, str]:
    """
    Fast loop exit check - PRICE-BASED exits only (time-sensitive).
    Called every 15 seconds to catch immediate exit opportunities.
    
    Args:
        ltp: Last Traded Price (live price)
        state: Current position state dict
        exit_strategy_config: Exit strategy config (profit_target_pct)
    
    Returns:
        tuple: (should_exit: bool, exit_tag: str or None)
    
    Exit conditions checked:
    - Profit Target (PT) - Immediate exit when target hit
    """
    # Validation
    if not state["in_position"] or state["entry_price"] <= 0 or ltp <= 0:
        return False, None
    
    # Profit Target Check (using LTP for immediate exit)
    profit_pct = (ltp / state["entry_price"] - 1) * 100
    if profit_pct >= exit_strategy_config['profit_target_pct']:
        return True, "PT"
    
    return False, None

def check_indicator_exits(trading_df: pd.DataFrame, trend_df: pd.DataFrame, exit_strategy_config: dict,
                            trailing_sl_config: dict, strategy_parameters: dict,
                            state: dict, rsi_exit_signal: str, is_trading_bullish: bool,
                            candles_close_below_ema: str, slope_positive: bool) -> tuple[bool, str, list]:
    """
    Slow loop exit check - INDICATOR-BASED exits only (candle-based).
    Called every 60 seconds using closed candle data.
    
    Args:
        trading_df: Trading timeframe dataframe with OHLC data
        trend_df: Trend timeframe dataframe (not currently used but kept for future)
        exit_strategy_config: Exit strategy config (stop_loss_pct)
        trailing_sl_config: TSL config (activation_pct, trail_pct)
        strategy_parameters: Strategy parameters (for consecutive_ema_exit)
        state: Current position state dict
        rsi_exit_signal: Pre-calculated RSI exit signal ("SELL" or "HOLD")
        is_trading_bullish: Pre-calculated EMA bullish status (True/False)
        candles_close_below_ema: Pre-calculated consecutive EMA exit signal
        slope_positive: Pre-calculated price slope status (True if positive slope)
    
    Returns:
        tuple: (should_exit: bool, exit_tag: str or None, updated_state_values: list)
               updated_state_values = [tsl_activated, highest_price_since_entry]
        
    Exit conditions checked (using CLOSED CANDLE data):
    - Stop Loss (SL) - Avoids noise from tick-by-tick fluctuations
    - Trailing Stop Loss (TSL) - Protects profits during pullbacks
    - RSI Momentum Exit (RSI) - Exits after momentum loss
    - EMA Bearish Exit (EMA) - Exits when trend reverses
    - Consecutive EMA Exit (CEMA) - Exits on sustained weakness
    - Negative Slope Exit (SLOPE) - Exits on price momentum reversal
    
    Note: Profit Target (PT) is checked separately in fast loop for immediate exit.
    """
    # Validation
    if not state["in_position"] or state["entry_price"] <= 0:
        return False, None, [state.get("tsl_activated", False), state.get("highest_price_since_entry", 0.0)]
    
    # Get last closed candle data
    last_close_price = 0.0
    last_high_price = 0.0
    if len(trading_df) >= 2:
        last_candle = trading_df.iloc[-2]
        last_close_price = last_candle['close']
        last_high_price = last_candle['high']
    
    if last_close_price <= 0:
        return False, None, [state.get("tsl_activated", False), state.get("highest_price_since_entry", 0.0)]
    
    # Update highest price using CLOSED candle high
    highest_price = state.get("highest_price_since_entry", state["entry_price"])
    if last_high_price > 0:
        highest_price = max(highest_price, last_high_price)
    
    # Check TSL activation using CLOSED candle data
    tsl_activated = state.get("tsl_activated", False)
    if not tsl_activated and highest_price > 0:
        profit_pct = (highest_price / state["entry_price"] - 1) * 100
        if profit_pct >= trailing_sl_config['activation_pct']:
            tsl_activated = True
    
    # Build exit tags list
    exit_tags = []
    
    # 1. Stop Loss Check (using last closed candle's close price)
    sl_price = state["entry_price"] * (1 - exit_strategy_config['stop_loss_pct'] / 100)
    if last_close_price <= sl_price:
        exit_tags.append("SL")
    
    # 3. Trailing Stop Loss Check (using last closed candle's close price)
    if tsl_activated:
        tsl_price = highest_price * (1 - trailing_sl_config['trail_pct'] / 100)
        if last_close_price <= tsl_price:
            exit_tags.append("TSL")
    
    # 3. Indicator-based exits
    if rsi_exit_signal == "SELL":
        exit_tags.append("RSI_DEC")
    
    if not is_trading_bullish:
        exit_tags.append("EMA_CO")
    
    # if candles_close_below_ema == "SELL":
    #     exit_tags.append("Cons_EMA")
    
    # 4. Negative Slope Exit (price momentum reversal)
    if not slope_positive:
        exit_tags.append("SLOPE_NEG")
    
    # Consolidate results
    if exit_tags:
        combined_tag = "_".join(exit_tags)
        return True, combined_tag, [tsl_activated, highest_price]
    
    return False, None, [tsl_activated, highest_price]