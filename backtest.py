import yaml
import time
import datetime
import pandas as pd
import numpy as np
import argparse
from kite_functions import KiteHandler  # Uses your existing KiteHandler for data
import ema_strategy                 # Uses your existing strategy logic

def get_latest_available_date(kite_handler, token, interval):
    """
    Fetches 10 days of data and returns the date of the most recent candle.
    """
    print("Getting latest available trading day...")
    try:
        to_date = datetime.datetime.now()
        from_date = to_date - datetime.timedelta(days=10)
        data = kite_handler.kite.historical_data(token, from_date, to_date, interval)
        if not data:
            print("❌ No data found in last 10 days.")
            return None
        
        df = pd.DataFrame(data)
        df['date'] = pd.to_datetime(df['date'])
        latest_date = df['date'].max().strftime('%Y-%m-%d')
        print(f"✅ Latest data found for: {latest_date}")
        return latest_date
    except Exception as e:
        print(f"❌ Error fetching latest date: {e}")
        return None

def run_backtest(config, symbol_to_backtest, backtest_date_str):
    """
    Runs a candle-by-candle simulation for a specific symbol on a specific date.
    """
    print(f"\n--- 🚀 Starting Backtest ---")
    print(f"Symbol:   {symbol_to_backtest}")
    print(f"Date:     {backtest_date_str}")
    
    # 1. Unpack Config
    trading_parameters = config['trading_parameters']
    timeframes = config['timeframes']
    strategy_parameters = config['strategy_parameters']
    exit_strategy = config['exit_strategy']
    trailing_SL_config = exit_strategy['trailing_stop_loss']
    re_entry_strategy_config = config['re_entry_strategy']
    
    start_time_str = trading_parameters['start_time']
    end_time_str = trading_parameters['end_time']
    trade_qty = trading_parameters['quantity']
    profit_target_pct = exit_strategy.get('profit_target_pct', 0.0)

    # 2. Initialize Kite and State
    try:
        kite_handler = KiteHandler()
    except Exception:
        print("❌ Failed to initialize KiteHandler. Check kite.pkl.")
        return

    # Use the *exact same* state dictionary as run_trading.py
    state = {
        "in_position": False, "current_qty": 0, "entry_price": 0.0,
        "highest_price_since_entry": 0.0, "tsl_activated": False,
        "rsi_overbought_monitoring": False,
        "blackout_until": 0
    }
    
    trades = []
    current_trade = {}

    # 3. Fetch and Prepare Data
    print("Fetching historical data for backtest (10-day warmup)...")
    try:
        token = kite_handler.get_instrument_token(symbol_to_backtest, trading_parameters['exchange'])
        backtest_date = datetime.datetime.strptime(backtest_date_str, '%Y-%m-%d')
        
        # Fetch 30 days of data for EMA/RSI warmup
        from_date = backtest_date - datetime.timedelta(days=10)
        to_date = backtest_date.replace(hour=23, minute=59)

        # Fetch data for *both* timeframes
        full_trading_df = pd.DataFrame(kite_handler.get_historical_data_for_backtest(token, from_date, to_date, timeframes['trading_candle']))
        full_trend_df = pd.DataFrame(kite_handler.get_historical_data_for_backtest(token, from_date, to_date, timeframes['trend_candle']))
        
        if full_trading_df.empty or full_trend_df.empty:
            print("❌ No historical data found for the selected period.")
            return
        
        # Convert date columns
        full_trading_df['date'] = pd.to_datetime(full_trading_df['date'])
        full_trend_df['date'] = pd.to_datetime(full_trend_df['date'])
        
        # Calculate indicators on the *entire* dataset
        full_trading_df = ema_strategy.calculate_ema_indicators(full_trading_df, strategy_parameters)
        full_trend_df = ema_strategy.calculate_ema_indicators(full_trend_df, strategy_parameters)
        full_trend_df = ema_strategy.calculate_rsi_indicator(full_trend_df, strategy_parameters)
        
        # Isolate the data for the *day* we want to backtest
        backtest_day_trading_df = full_trading_df[full_trading_df['date'].dt.date == backtest_date.date()].reset_index(drop=True)
        
        if backtest_day_trading_df.empty:
            print(f"❌ No trading data found for {backtest_date_str}. It might be a holiday.")
            return
        
        print(f"✅ Data processed. Found {len(backtest_day_trading_df)} candles for {backtest_date_str}.")

    except Exception as e:
        print(f"❌ Error during data fetching/preparation: {e}")
        return

    # 4. Run Simulation Loop (Candle by Candle)
    print(f"Simulating trades from {start_time_str} to {end_time_str}...")
    
    # We iterate from candle 1 onwards
    # Logic is: Check signals on candle [i-1], execute at open of candle [i]
    for i in range(1, len(backtest_day_trading_df)):
        
        # This is the *current* candle, where we execute
        current_candle = backtest_day_trading_df.iloc[i]
        current_time = current_candle['date']
        current_time_str = current_time.strftime('%H:%M')
        execution_price_open = current_candle['open'] # Execute at open of current candle
        
        # *** DATA SLICING FIX ***
        # Pass data *up to and including* the current candle.
        # Your strategy functions (using iloc[-2]) will correctly look at the *previous*
        # (i.e., last closed) candle to make a decision.
        history_trade_df = full_trading_df[full_trading_df['date'] <= current_time]
        history_trend_df = full_trend_df[full_trend_df['date'] <= current_time]

        # --- Market Time Check ---
        # 1. Check for market close first
        if current_time_str > end_time_str:
            if state["in_position"]:
                print(f"  🚨 {current_time_str} - MARKET CLOSE: Force exiting position.")
                current_trade['exit_time'] = current_time
                current_trade['exit_price'] = execution_price_open # Exit at open of next bar
                current_trade['exit_reason'] = "MARKET_CLOSE"
                trades.append(current_trade)
                state["in_position"] = False
                current_trade = {}
            break # Stop trading for the day

        # 2. Check if before market start
        if current_time_str < start_time_str:
            continue
            
        # --- Re-use ema_strategy.py logic ---
        # This mimics the `prepare_intraday_data` call from the slow loop
        intraday_trading_df = ema_strategy.prepare_intraday_data(history_trade_df)
        intraday_trend_df = ema_strategy.prepare_intraday_data(history_trend_df)
        
        if len(intraday_trading_df) < 2 or len(intraday_trend_df) < 2:
            # Not enough data yet to calculate signals (e.g., first candle)
            continue

        # Get all signals based on *closed candle data*
        # (The strategy functions are looking at iloc[-2] of the dataframes)
        is_trading_bullish = ema_strategy.check_ema_status(intraday_trading_df)
        entry_signal = ema_strategy.check_buy_conditions(intraday_trading_df, intraday_trend_df, strategy_parameters)
        rsi_exit_signal, new_monitoring_status = ema_strategy.check_rsi_momentum_exit(intraday_trend_df, strategy_parameters, state["rsi_overbought_monitoring"])
        state["rsi_overbought_monitoring"] = new_monitoring_status
        candles_close_below_ema = ema_strategy.check_consecutive_closes_below_ema_exit(
            intraday_trend_df, 
            strategy_parameters['consecutive_ema_exit']['num_candles'],
            strategy_parameters['consecutive_ema_exit']['ema_type']
        )
        slope_positive = ema_strategy.check_price_slope_positive(intraday_trading_df, strategy_parameters['slope']['period'])

        # --- Decision Logic ---
        
        if not state["in_position"]:
            # --- ENTRY LOGIC ---
            is_in_blackout = current_time.timestamp() < state["blackout_until"]
            
            if entry_signal == "BUY" and not is_in_blackout:
                state["in_position"] = True
                state["current_qty"] = trade_qty
                state["entry_price"] = execution_price_open
                state["highest_price_since_entry"] = execution_price_open
                state["tsl_activated"] = False
                
                current_trade = {
                    'symbol': symbol_to_backtest,
                    'entry_time': current_time,
                    'entry_price': execution_price_open,
                    'quantity': trade_qty
                }
                print(f"  📈 {current_time_str} - BUY Entry at {execution_price_open:.2f}")

        else:
            # --- EXIT LOGIC ---
            
            # *** PROFIT TARGET (PT) CHECK ***
            # This is an intra-candle check, as requested.
            pt_price = state["entry_price"] * (1 + profit_target_pct / 100)
            current_candle_high = current_candle['high']
            
            if profit_target_pct > 0 and current_candle_high >= pt_price:
                # PT hit. Exit at PT price.
                print(f"  🎯 {current_time_str} - SELL Exit at {pt_price:.2f} (Reason: PT_HIT)")
                
                current_trade['exit_time'] = current_time
                current_trade['exit_price'] = pt_price # Exit at the target price
                current_trade['exit_reason'] = "PT"
                trades.append(current_trade)
                
                # Reset state
                state["in_position"] = False
                current_trade = {}
                
                # Set re-entry blackout
                if re_entry_strategy_config['enabled']:
                    blackout_seconds = re_entry_strategy_config['re_entry_wait_minutes'] * 60
                    state['blackout_until'] = current_time.timestamp() + blackout_seconds
                
                continue # Skip indicator checks for this candle

            # --- INDICATOR-BASED EXIT LOGIC ---
            # This logic runs only if PT was not hit
            
            # We must pass the *current* state to the exit checker
            should_exit, exit_tag, updated_state = ema_strategy.check_indicator_exits(
                intraday_trading_df, # Data up to *current* 10:00 (uses iloc[-2])
                intraday_trend_df,   # Data up to *current* 10:00 (uses iloc[-2])
                exit_strategy,
                trailing_SL_config,
                strategy_parameters,
                state,               # Current state
                rsi_exit_signal,
                is_trading_bullish,
                candles_close_below_ema,
                slope_positive
            )
            
            # Update TSL state *even if not exiting*
            # Note: check_indicator_exits updates highest_price using iloc[-2]['high']
            # For a more accurate backtest, we should update it with the *actual* high
            # of the *previous* candle.
            
            prev_candle_high = backtest_day_trading_df.iloc[i-1]['high']
            state["highest_price_since_entry"] = max(state["highest_price_since_entry"], prev_candle_high)

            # Re-check TSL activation with updated high
            if not state["tsl_activated"] and state["highest_price_since_entry"] > 0:
                profit_pct = (state["highest_price_since_entry"] / state["entry_price"] - 1) * 100
                if profit_pct >= trailing_SL_config['activation_pct']:
                    state["tsl_activated"] = True
            
            # Now, re-run the exit check with the *correct* TSL state
            should_exit, exit_tag, _ = ema_strategy.check_indicator_exits(
                intraday_trading_df, intraday_trend_df, exit_strategy,
                trailing_SL_config, strategy_parameters, state, rsi_exit_signal,
                is_trading_bullish, candles_close_below_ema, slope_positive
            )

            if should_exit:
                print(f"  📉 {current_time_str} - SELL Exit at {execution_price_open:.2f} (Reason: {exit_tag})")
                
                current_trade['exit_time'] = current_time
                current_trade['exit_price'] = execution_price_open # Exit at open
                current_trade['exit_reason'] = exit_tag
                trades.append(current_trade)
                
                # Reset state
                state["in_position"] = False
                state["current_qty"] = 0
                state["entry_price"] = 0.0
                state["highest_price_since_entry"] = 0.0
                state["tsl_activated"] = False
                current_trade = {}
                
                # Set re-entry blackout
                if re_entry_strategy_config['enabled']:
                    blackout_seconds = re_entry_strategy_config['re_entry_wait_minutes'] * 60
                    state['blackout_until'] = current_time.timestamp() + blackout_seconds
                    
    print("--- Simulation Complete ---")
    return trades, trade_qty


def print_results(trades, trade_qty, config):
    """
    Calculates and prints performance metrics from the list of trades.
    """
    strategy_params = config.get('strategy_parameters', {})

    print("\n--- ⚙️ Strategy Parameters ---")
    print(f"EMA Short/Long:     {strategy_params.get('ema', {}).get('short_period')}/{strategy_params.get('ema', {}).get('long_period')}")
    print(f"RSI Period/Level:   {strategy_params.get('rsi', {}).get('period')}/{strategy_params.get('rsi', {}).get('overbought_level')}")
    print(f"Slope Period:       {strategy_params.get('slope', {}).get('period')}")
    print(f"Consecutive EMA Exit: {strategy_params.get('consecutive_ema_exit', {}).get('num_candles')} candles below {strategy_params.get('consecutive_ema_exit', {}).get('ema_type')}")
    print("-" * 28)

    if not trades:
        print("\n--- 📊 Backtest Results ---")
        print("No trades were executed.")
        print("----------------------------")
        return

    df = pd.DataFrame(trades)
    df['pnl_points'] = df['exit_price'] - df['entry_price']
    df['pnl_rupees'] = df['pnl_points'] * trade_qty
    df['result'] = np.where(df['pnl_points'] > 0, 'WIN', 'LOSS')

    total_trades = len(df)
    wins = len(df[df['result'] == 'WIN'])
    losses = total_trades - wins
    win_rate = (wins / total_trades) * 100 if total_trades > 0 else 0

    total_pnl_points = df['pnl_points'].sum()
    total_pnl_rupees = df['pnl_rupees'].sum()
    
    avg_win_points = df[df['result'] == 'WIN']['pnl_points'].mean() if wins > 0 else 0
    avg_loss_points = df[df['result'] == 'LOSS']['pnl_points'].mean() if losses > 0 else 0
    
    # Handle division by zero if there are no losses
    risk_reward = abs(avg_win_points / avg_loss_points) if avg_loss_points != 0 else np.inf
    
    print("\n--- 📊 Backtest Results ---")
    print(f"Total PnL (Points): {total_pnl_points:,.2f}")
    print(f"Total PnL (Rupees): ₹{total_pnl_rupees:,.2f} (Qty: {trade_qty})")
    print("-" * 28)
    print(f"Total Trades:       {total_trades}")
    print(f"Win Rate:           {win_rate:.2f}% ({wins} W / {losses} L)")
    print(f"Avg Win (Points):   {avg_win_points:.2f}")
    print(f"Avg Loss (Points):  {avg_loss_points:.2f}")
    print(f"Risk/Reward Ratio:  {risk_reward:.2f}")
    print("-" * 28)
    
    # Print individual trades
    print("Trades Log:")
    # Create a copy for display formatting
    display_df = df.copy()
    display_df['entry_time'] = display_df['entry_time'].dt.strftime('%H:%M:%S')
    display_df['exit_time'] = display_df['exit_time'].dt.strftime('%H:%M:%S')

    with pd.option_context('display.max_rows', None, 'display.width', 1000):
        print(display_df[['entry_time', 'entry_price', 'exit_time', 'exit_price', 'pnl_points', 'exit_reason']])
    
    print("----------------------------\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EMA Strategy Backtester")
    parser.add_argument(
        '--symbol', 
        type=str, 
        choices=['call', 'put'], 
        required=True, 
        help="Which symbol to backtest: 'call' or 'put' (from config)"
    )
    parser.add_argument(
        '--date', 
        type=str, 
        help="Date to backtest (YYYY-MM-DD). If not provided, runs on latest available data."
    )
    
    args = parser.parse_args()

    # 1. Load Configuration
    try:
        with open('strategy_config.yaml', 'r') as file:
            config = yaml.safe_load(file)
    except FileNotFoundError:
        print("❌ Error: strategy_config.yaml not found.")
        exit()
    except Exception as e:
        print(f"❌ Error loading config: {e}")
        exit()

    # 2. Determine Symbol
    symbol_key = 'call_symbol' if args.symbol == 'call' else 'put_symbol'
    symbol_to_backtest = config['symbols'][symbol_key]

    # 3. Determine Date
    backtest_date_str = args.date
    if not backtest_date_str:
        print("ℹ️  No date provided. Finding latest available date...")
        try:
            temp_kite = KiteHandler()
            temp_token = temp_kite.get_instrument_token(symbol_to_backtest, config['trading_parameters']['exchange'])
            backtest_date_str = get_latest_available_date(temp_kite, temp_token, config['timeframes']['trading_candle'])
            if not backtest_date_str:
                print("❌ Could not determine latest date. Exiting.")
                exit()
        except Exception as e:
            print(f"❌ Error initializing Kite to find latest date: {e}")
            exit()
    
    # 4. Run Backtest
    trades, trade_qty = run_backtest(config, symbol_to_backtest, backtest_date_str)
    
    # 5. Print Results
    print_results(trades, trade_qty, config)