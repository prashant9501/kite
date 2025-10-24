import yaml
import time
import datetime
import pandas as pd
from kite_functions import KiteHandler
import ema_strategy
import utils

def place_chunked_sell_order(kite_handler, symbol, exchange, total_qty, product, tag, max_qty_per_order):
    """
    Places SELL orders in chunks if total quantity exceeds exchange limits.
    
    Args:
        kite_handler: KiteHandler instance
        symbol: Trading symbol
        exchange: Exchange (NFO)
        total_qty: Total quantity to sell
        product: Product type (MIS/NFIX)
        tag: Order tag
        max_qty_per_order: Maximum quantity allowed per order
        
    Returns:
        tuple: (success: bool, avg_price: float, total_filled_qty: int)
    """
    if total_qty <= 0:
        print(f"  ⚠️  Invalid quantity: {total_qty}")
        return False, 0.0, 0
    
    remaining_qty = total_qty
    total_filled_qty = 0
    total_amount = 0.0
    chunk_count = 0
    
    print(f"  📦 Splitting exit order: {total_qty} qty into chunks of max {max_qty_per_order}")
    
    while remaining_qty > 0:
        chunk_count += 1
        chunk_qty = min(remaining_qty, max_qty_per_order)
        
        print(f"  🔹 Chunk {chunk_count}: Placing SELL order for {chunk_qty} qty (Remaining: {remaining_qty})")
        
        chunk_price = kite_handler.place_market_order(
            symbol, 
            exchange, 
            kite_handler.kite.TRANSACTION_TYPE_SELL, 
            chunk_qty, 
            product, 
            f"{tag}_CHUNK{chunk_count}"
        )
        
        if chunk_price and chunk_price > 0:
            # Chunk succeeded
            print(f"  ✅ Chunk {chunk_count} executed at {chunk_price}")
            total_filled_qty += chunk_qty
            total_amount += (chunk_price * chunk_qty)
            remaining_qty -= chunk_qty
            
            # Sleep between chunks (except after last chunk)
            if remaining_qty > 0:
                print(f"  ⏳ Sleeping 5 seconds before next chunk...")
                time.sleep(5)
        else:
            # Chunk failed
            print(f"  ❌ Chunk {chunk_count} FAILED!")
            print(f"  ⚠️  Partial exit: {total_filled_qty}/{total_qty} filled")
            
            if total_filled_qty > 0:
                # Some chunks succeeded
                avg_price = total_amount / total_filled_qty
                return False, avg_price, total_filled_qty  # Partial success
            else:
                # All chunks failed
                return False, 0.0, 0
    
    # All chunks succeeded
    avg_price = total_amount / total_filled_qty if total_filled_qty > 0 else 0.0
    print(f"  ✅ All {chunk_count} chunks executed. Total: {total_filled_qty} @ avg {avg_price:.2f}")
    return True, avg_price, total_filled_qty

def run():
    # 1. Load Configuration
    with open('strategy_config.yaml', 'r') as file:
        config = yaml.safe_load(file)

    # Unpack config sections
    trading_parameters = config['trading_parameters']
    timeframes = config['timeframes']
    update_intervals = config['update_intervals']
    strategy_parameters = config['strategy_parameters']
    symbols = config['symbols']
    exit_strategy = config['exit_strategy']
    trailing_SL_config = exit_strategy['trailing_stop_loss']
    re_entry_strategy_config = config['re_entry_strategy']

    symbols_to_trade = [symbols['call_symbol'], symbols['put_symbol']]
    instruments_to_track = [f"{trading_parameters['exchange']}:{s}" for s in symbols_to_trade]

    # 2. Initialize Kite Handler
    try:
        kite_handler = KiteHandler()
    except Exception:
        return

    # 3. State Management for MULTIPLE SYMBOLS
    trade_states = {}
    for symbol in symbols_to_trade:
        trade_states[symbol] = {
            "in_position": False, "current_qty": 0, "entry_price": 0.0,
            "highest_price_since_entry": 0.0, "tsl_activated": False,
            "rsi_overbought_monitoring": False,
            "ema_status_icon": "⏳", "ema_status_icon_trend": "⏳",
            "last_rsi_value": 0.0,
            "last_ema_short": 0.0, "last_ema_long": 0.0,
            "last_ema_short_trend": 0.0, "last_ema_long_trend": 0.0,
            "slope_icon": "⏳",
            "blackout_until": 0
        }

    # Startup Analysis
    print("\n🚀 Trading Bot Initializing...")
    print("--- Running Startup Analysis ---")
    initial_positions = kite_handler.get_net_positions()
    for pos in initial_positions:
        if pos['tradingsymbol'] in trade_states and pos['quantity'] != 0:
            symbol = pos['tradingsymbol']
            state = trade_states[symbol]
            entry_price = kite_handler.get_last_buy_order_price(symbol)
            if entry_price > 0:
                state['in_position'] = True
                state['current_qty'] = pos['quantity']
                state['entry_price'] = entry_price
                state['highest_price_since_entry'] = entry_price
                print(f"🟢 Detected existing position for {symbol} ({state['current_qty']} qty). Entry Price: {state['entry_price']}.")
    for symbol in symbols_to_trade:
        state = trade_states[symbol]
        print(f"  Analyzing initial state for {symbol}...")
        token = kite_handler.get_instrument_token(symbol, trading_parameters['exchange'])
        full_trading_df = pd.DataFrame(kite_handler.get_historical_data(token, timeframes['trading_candle']))
        full_trend_df = pd.DataFrame(kite_handler.get_historical_data(token, timeframes['trend_candle']))
        full_trading_df = ema_strategy.calculate_ema_indicators(full_trading_df, strategy_parameters)
        full_trend_df = ema_strategy.calculate_ema_indicators(full_trend_df, strategy_parameters)
        full_trend_df = ema_strategy.calculate_rsi_indicator(full_trend_df, strategy_parameters)
        intraday_trading_df = ema_strategy.prepare_intraday_data(full_trading_df)
        intraday_trend_df = ema_strategy.prepare_intraday_data(full_trend_df)
        state["ema_status_icon"] = "✅" if ema_strategy.check_ema_status(intraday_trading_df) else "❌"
        state["ema_status_icon_trend"] = "✅" if ema_strategy.check_ema_status(intraday_trend_df) else "❌"
        slope_value_startup = ema_strategy.get_price_slope(intraday_trading_df, strategy_parameters['slope']['period'])
        slope_positive_startup = ema_strategy.check_price_slope_positive(intraday_trading_df, strategy_parameters['slope']['period'])
        state["slope_value"] = slope_value_startup
        state["slope_icon"] = "✅" if slope_positive_startup else "❌"
        
        if len(intraday_trading_df) >= 2:
            last_candle_ema = intraday_trading_df.iloc[-2]
            state["last_ema_short"] = last_candle_ema['ema_short']
            state["last_ema_long"] = last_candle_ema['ema_long']
        if len(intraday_trend_df) >= 2:
            last_candle_ema_trend = intraday_trend_df.iloc[-2]
            state["last_ema_short_trend"] = last_candle_ema_trend['ema_short']
            state["last_ema_long_trend"] = last_candle_ema_trend['ema_long']
            state["last_rsi_value"] = intraday_trend_df.iloc[-2]['rsi']
    print("--- Startup Analysis Complete. Starting Main Loop ---")
    last_slow_loop_time = time.time()

    market_was_open = False

    # 5. MAIN TRADING LOOP
    while True:
        try:
            # current_time = time.time()
            # if not utils.is_market_open(trading_parameters['start_time'], trading_parameters['end_time']):
            #     print(f"\n📅 Market is closed at {time.strftime('%H:%M:%S')}. Trading session ended.")
            #     print("🛑 Bot shutting down automatically...")
            #     break
            current_time = time.time()
            current_time_str = time.strftime('%H:%M')
            end_time = trading_parameters['end_time']
            
            # Check if market has closed (past end time)
            if current_time_str > end_time:
                print(f"\n📅 Trading session ended. Current time: {current_time_str} (End: {end_time})")
                print("🔄 Checking for open positions before shutdown...")
                
                # Close all open positions before shutdown
                live_positions = kite_handler.get_net_positions()
                for symbol in symbols_to_trade:
                    state = trade_states[symbol]
                    current_qty = next((p['quantity'] for p in live_positions if p['tradingsymbol'] == symbol), 0)
                    
                    if current_qty > 0:
                        print(f"🚨 MARKET CLOSE - Exiting position: {symbol} ({current_qty} qty)")
                        
                        # Cancel any existing orders for this symbol first
                        print(f"🔍 Checking for existing orders for {symbol}...")
                        cancelled_count = kite_handler.cancel_all_orders_for_symbol(symbol)
                        if cancelled_count > 0:
                            print(f"✅ Cancelled {cancelled_count} existing order(s) for {symbol}")
                            time.sleep(2)  # Wait for cancellation to settle
                        
                        # Use chunked order placement to handle exchange limits
                        max_qty_per_order = trading_parameters.get('max_order_quantity', 1350)
                        success, exit_price, filled_qty = place_chunked_sell_order(
                            kite_handler,
                            symbol,
                            trading_parameters['exchange'],
                            current_qty,
                            trading_parameters['product'],
                            "MARKET_CLOSE",
                            max_qty_per_order
                        )
                        
                        if success and exit_price > 0:
                            # FULL SUCCESS - All chunks executed
                            print(f"✅ Position closed for {symbol} at avg price: {exit_price}")
                            
                            # Update state after successful exit
                            state["in_position"] = False
                            state["current_qty"] = 0
                            state["entry_price"] = 0.0
                            state["highest_price_since_entry"] = 0.0
                            state["tsl_activated"] = False
                        
                        elif not success and filled_qty > 0:
                            # PARTIAL SUCCESS at market close
                            print(f"⚠️  PARTIAL MARKET CLOSE EXIT for {symbol}!")
                            print(f"📊 Filled: {filled_qty}/{current_qty} @ avg {exit_price:.2f}")
                            print(f"🔴 Remaining {current_qty - filled_qty} qty may still be OPEN!")
                            print(f"🔴 MANUAL INTERVENTION REQUIRED - Check broker immediately!")
                            
                            # Update state with remaining qty
                            state["current_qty"] = current_qty - filled_qty
                        
                        else:
                            # FULL FAILURE at market close
                            print(f"❌ MARKET CLOSE EXIT FAILED for {symbol}!")
                            print(f"⚠️  CRITICAL: Position ({current_qty} qty) may still be OPEN!")
                            print(f"🔴 MANUAL INTERVENTION REQUIRED - Check broker and close position manually!")
                    else:
                        print(f"✓ No open position for {symbol}")
                
                print("🛑 Bot shutting down automatically...")
                break

            if not utils.is_market_open(trading_parameters['start_time'], trading_parameters['end_time']):
                print(f"\rMarket not yet open. Waiting... Current time: {current_time_str}", end="")
                time.sleep(60)
                continue


            # --- FAST LOOP ---
            ltp_data = kite_handler.get_ltp(instruments_to_track)
            live_positions = kite_handler.get_net_positions()

            print(f"\n--- Fast Loop @ {time.strftime('%H:%M:%S')} ---")
            for symbol in symbols_to_trade:
                state = trade_states[symbol]
                instrument = f"{trading_parameters['exchange']}:{symbol}"
                ltp = ltp_data.get(instrument, {}).get('last_price', 0.0)

                state["current_qty"] = next((p['quantity'] for p in live_positions if p['tradingsymbol'] == symbol), 0)
                state["in_position"] = state["current_qty"] > 0
                
                if not state["in_position"] and state["entry_price"] > 0:
                    print(f"\n  Position for {symbol} exited. Initiating re-entry logic.")
                    state['entry_price'] = 0.0
                    state['highest_price_since_entry'] = 0.0
                    state['tsl_activated'] = False
                    if re_entry_strategy_config['enabled']:
                        blackout_seconds = re_entry_strategy_config['re_entry_wait_minutes'] * 60
                        state['blackout_until'] = time.time() + blackout_seconds
                
                if state["in_position"] and state["entry_price"] == 0.0:
                    print(f"  🔍 Position detected for {symbol} but entry price unknown. Recovering...")
                    entry_price = kite_handler.get_last_buy_order_price(symbol)
                    if entry_price > 0:
                        state["entry_price"] = entry_price
                        state["highest_price_since_entry"] = entry_price
                        print(f"  ✅ Entry price recovered: {entry_price}")
                    else:
                        print(f"  ❌ CRITICAL: Could not recover entry price for {symbol}. Position exists but entry price unknown!")
                        print(f"  ⚠️  Manual intervention required. Check order history for {symbol}.")

                if state['in_position']:
                    pos_status = f"HELD ({state['current_qty']} @ {state['entry_price']:.2f})"
                elif time.time() < state['blackout_until']:
                    remaining_time = int(state['blackout_until'] - time.time())
                    pos_status = f"WAITING ({remaining_time}s left) "
                else:
                    pos_status = "NONE                  "
                
                trade_candle_alias = timeframes['trading_candle'].replace('minute', 'min')
                trend_candle_alias = timeframes['trend_candle'].replace('minute', 'min')
                
                trade_ema_str = f"{state['last_ema_short']:.2f} _ {state['last_ema_long']:.2f} ({state['ema_status_icon']})"
                trend_ema_str = f"{state['last_ema_short_trend']:.2f} _ {state['last_ema_long_trend']:.2f} ({state['ema_status_icon_trend']})"
                
                status_msg = (
                    f"  - {symbol:<15} | "
                    f"LTP: {ltp:<8.2f} | "
                    f"Pos: {pos_status:<10} | "
                    f"EMA({trade_candle_alias}): {trade_ema_str:<15} | "
                    f"EMA({trend_candle_alias}): {trend_ema_str:<15} | "
                    f"RSI({trend_candle_alias}): {state['last_rsi_value']:.2f} | "
                    f"Slope: {state.get('slope_value', 0.0):.4f} {state['slope_icon']}"
                )
                print(status_msg)

                # Fast Loop now only displays status - NO TRADING DECISIONS BASED ON LIVE PRICES
                # All exit conditions moved to Slow Loop using closed candle data only


            # --- SLOW LOOP ---
            if current_time - last_slow_loop_time >= update_intervals['slow_loop_seconds']:
                print(f"--- Slow Loop @ {time.strftime('%H:%M:%S')}: Analyzing candle data ---")
                last_slow_loop_time = current_time

                for symbol in symbols_to_trade:
                    state = trade_states[symbol]
                    print(f"  Analyzing {symbol}...")
                    
                    token = kite_handler.get_instrument_token(symbol, trading_parameters['exchange'])
                    full_trading_df = pd.DataFrame(kite_handler.get_historical_data(token, timeframes['trading_candle']))
                    full_trend_df = pd.DataFrame(kite_handler.get_historical_data(token, timeframes['trend_candle']))
                    
                    full_trading_df = ema_strategy.calculate_ema_indicators(full_trading_df, strategy_parameters)
                    full_trend_df = ema_strategy.calculate_ema_indicators(full_trend_df, strategy_parameters)
                    full_trend_df = ema_strategy.calculate_rsi_indicator(full_trend_df, strategy_parameters)
                    
                    intraday_trading_df = ema_strategy.prepare_intraday_data(full_trading_df)
                    intraday_trend_df = ema_strategy.prepare_intraday_data(full_trend_df)
                    
                    is_trading_bullish = ema_strategy.check_ema_status(intraday_trading_df)
                    state["ema_status_icon"] = "✅" if is_trading_bullish else "❌"
                    state["ema_status_icon_trend"] = "✅" if ema_strategy.check_ema_status(intraday_trend_df) else "❌"
                    if len(intraday_trading_df) >= 2:
                        last_candle_ema = intraday_trading_df.iloc[-2]
                        state["last_ema_short"] = last_candle_ema['ema_short']
                        state["last_ema_long"] = last_candle_ema['ema_long']
                    if len(intraday_trend_df) >= 2:
                        last_candle_ema_trend = intraday_trend_df.iloc[-2]
                        state["last_ema_short_trend"] = last_candle_ema_trend['ema_short']
                        state["last_ema_long_trend"] = last_candle_ema_trend['ema_long']
                        state["last_rsi_value"] = intraday_trend_df.iloc[-2]['rsi']
                    
                    entry_signal = ema_strategy.check_buy_conditions(intraday_trading_df, intraday_trend_df, strategy_parameters)
                    rsi_exit_signal, new_monitoring_status = ema_strategy.check_rsi_momentum_exit(intraday_trend_df, strategy_parameters, state["rsi_overbought_monitoring"])
                    state["rsi_overbought_monitoring"] = new_monitoring_status

                    # Calculate slope status and value for display
                    slope_value = ema_strategy.get_price_slope(intraday_trading_df, strategy_parameters['slope']['period'])
                    slope_positive = ema_strategy.check_price_slope_positive(intraday_trading_df, strategy_parameters['slope']['period'])
                    slope_icon = "✅" if slope_positive else "❌"
                    state["slope_value"] = slope_value
                    state["slope_icon"] = slope_icon
                    
                    candles_close_below_ema = ema_strategy.check_consecutive_closes_below_ema_exit(
                        intraday_trend_df, 
                        strategy_parameters['consecutive_ema_exit']['num_candles'],
                        strategy_parameters['consecutive_ema_exit']['ema_type']
                    )
                    
                    ema_exit_signal = "SELL" if not is_trading_bullish else "HOLD"

                    # print(f"    Signals -> Entry: {entry_signal} | EMA Exit: {ema_exit_signal} | RSI Exit: {rsi_exit_signal} | RSI Monitoring: {state['rsi_overbought_monitoring']}")
                    # print(f"    Signals -> Entry: {entry_signal} | EMA Exit: {ema_exit_signal} | RSI Exit: {rsi_exit_signal} | Consecutive EMA Exit: {candles_close_below_ema} | RSI Monitoring: {state['rsi_overbought_monitoring']}")
                    print(f"    Signals -> Entry: {entry_signal} | EMA Exit: {ema_exit_signal} | RSI Exit: {rsi_exit_signal} | Consecutive EMA Exit: {candles_close_below_ema} | Slope Positive: {slope_positive} | RSI Monitoring: {state['rsi_overbought_monitoring']}")

                    if not state["in_position"] and time.time() > state["blackout_until"] and entry_signal == "BUY":
                        # STEP 1: Fetch current LTP and available margin BEFORE placing any order
                        instrument = f"{trading_parameters['exchange']}:{symbol}"
                        current_ltp = ltp_data.get(instrument, {}).get('last_price', 0.0)
                        available_margin = kite_handler.get_available_margin()
                        
                        if current_ltp <= 0 or available_margin <= 0:
                            print(f"    ❌ Cannot place order - Invalid LTP ({current_ltp}) or margin ({available_margin:.2f})")
                            continue
                        
                        # STEP 2: Determine order quantity based on margin availability
                        desired_qty = trading_parameters['quantity']
                        max_order_qty = trading_parameters.get('max_order_quantity', desired_qty)
                        lot_size = trading_parameters.get('lot_size', 75)
                        
                        # Estimate required margin (LTP * quantity + 5% buffer)
                        estimated_required_margin = current_ltp * desired_qty * 1.05
                        
                        # Determine final order quantity
                        if available_margin >= estimated_required_margin:
                            # Sufficient margin for desired quantity
                            final_qty = desired_qty
                            print(f"    Action: Placing BUY order for {final_qty} qty of {symbol} (sufficient margin).")
                        else:
                            # Insufficient margin - calculate affordable quantity
                            print(f"    💰 Insufficient margin for {desired_qty} qty. Calculating affordable quantity...")
                            print(f"       LTP: {current_ltp:.2f}, Available Margin: ₹{available_margin:.2f}, Estimated Required: ₹{estimated_required_margin:.2f}")
                            
                            affordable_qty = kite_handler.calculate_affordable_quantity(
                                current_ltp, 
                                available_margin, 
                                lot_size,
                                max_order_qty
                            )
                            
                            if affordable_qty == 0:
                                print(f"    ❌ Insufficient margin for even 1 lot. Skipping entry.")
                                continue
                            
                            final_qty = affordable_qty
                            print(f"    Action: Placing BUY order for {final_qty} qty of {symbol} (affordable quantity).")
                        
                        # STEP 3: Place order with final determined quantity
                        actual_entry_price = kite_handler.place_market_order(
                            symbol, 
                            trading_parameters['exchange'], 
                            kite_handler.kite.TRANSACTION_TYPE_BUY, 
                            final_qty, 
                            trading_parameters['product'], 
                            "BUY_ENTRY"
                        )
                        
                        # STEP 4: Update state if order successful
                        if actual_entry_price and actual_entry_price > 0:
                            print(f"    ✅ Entry Confirmed for {symbol} at actual price: {actual_entry_price} ({final_qty} qty)")
                            state["entry_price"] = actual_entry_price
                            state["highest_price_since_entry"] = actual_entry_price
                            state["in_position"] = True  # Explicitly set position flag
                        else:
                            print(f"    ❌ Order FAILED for {symbol}. Skipping entry.")
                            # DO NOT UPDATE STATE if order failed - let recovery handle it
                    
                    elif state["in_position"]:
                        # SAFETY CHECK: Validate entry price before any exit calculations
                        if state["entry_price"] <= 0:
                            print(f"    ⚠️  Invalid entry price ({state['entry_price']}) for {symbol}. Skipping exit checks.")
                            continue
                        
                        # CALL CONSOLIDATED EXIT LOGIC FROM ema_strategy.py
                        should_exit, exit_tag, updated_state = ema_strategy.check_indicator_exits(
                            intraday_trading_df,
                            intraday_trend_df,
                            exit_strategy,
                            trailing_SL_config,
                            strategy_parameters,
                            state,
                            rsi_exit_signal,
                            is_trading_bullish,
                            candles_close_below_ema,
                            slope_positive  # Pass slope status for exit check
                        )
                        
                        # Update state with TSL and highest price from strategy calculation
                        tsl_activated_new, highest_price_new = updated_state
                        if tsl_activated_new and not state.get("tsl_activated", False):
                            print(f"    *** TSL Activated for {symbol} at {trailing_SL_config['activation_pct']}% profit (High: {highest_price_new:.2f}). ***")
                        state["tsl_activated"] = tsl_activated_new
                        state["highest_price_since_entry"] = highest_price_new
                        
                        if should_exit:
                            # Get last closed candle price for logging
                            last_close_price = intraday_trading_df.iloc[-2]['close'] if len(intraday_trading_df) >= 2 else 0.0
                            print(f"    🚨 EXIT (Slow Loop): {exit_tag} triggered for {symbol}. Last Close: {last_close_price:.2f}. Placing SELL order.")
                            
                            # STEP 1: Cancel any existing orders for this symbol
                            print(f"    🔍 Checking for existing orders for {symbol}...")
                            cancelled_count = kite_handler.cancel_all_orders_for_symbol(symbol)
                            if cancelled_count > 0:
                                print(f"    ✅ Cancelled {cancelled_count} existing order(s) for {symbol}")
                                # Wait 2 seconds for cancellation to process
                                print(f"    ⏳ Waiting 2 seconds for cancellation to settle...")
                                time.sleep(2)
                            
                            # STEP 2: Verify current position before placing exit order
                            live_positions_check = kite_handler.get_net_positions()
                            actual_qty = next((p['quantity'] for p in live_positions_check if p['tradingsymbol'] == symbol), 0)
                            if actual_qty != state["current_qty"]:
                                print(f"    ⚠️  WARNING: Position mismatch detected!")
                                print(f"    📊 Bot thinks: {state['current_qty']} qty | Broker shows: {actual_qty} qty")
                                print(f"    🔄 Using broker's actual quantity for exit order.")
                                state["current_qty"] = actual_qty
                            
                            if actual_qty == 0:
                                print(f"    ❌ ERROR: Broker shows NO POSITION but bot thinks position exists. Skipping exit.")
                                print(f"    🔄 Resetting state...")
                                state["in_position"] = False
                                state["current_qty"] = 0
                                state["entry_price"] = 0.0
                                continue
                            
                            # Use chunked order placement to handle exchange limits
                            max_qty_per_order = trading_parameters.get('max_order_quantity', 1350)
                            success, exit_price, filled_qty = place_chunked_sell_order(
                                kite_handler,
                                symbol,
                                trading_parameters['exchange'],
                                state["current_qty"],
                                trading_parameters['product'],
                                exit_tag,
                                max_qty_per_order
                            )
                            
                            if success and exit_price > 0:
                                # FULL SUCCESS - All chunks executed
                                print(f"    ✅ Exit Confirmed for {symbol} at avg price: {exit_price}")
                                
                                # Update state after successful exit
                                state["in_position"] = False
                                state["current_qty"] = 0
                                state["entry_price"] = 0.0
                                state["highest_price_since_entry"] = 0.0
                                state["tsl_activated"] = False
                                
                                # Set blackout period for re-entry
                                if re_entry_strategy_config['enabled']:
                                    blackout_seconds = re_entry_strategy_config['re_entry_wait_minutes'] * 60
                                    state['blackout_until'] = time.time() + blackout_seconds
                                    print(f"    ⏰ Re-entry blackout set for {re_entry_strategy_config['re_entry_wait_minutes']} minutes.")
                            
                            elif not success and filled_qty > 0:
                                # PARTIAL SUCCESS - Some chunks executed, some failed
                                print(f"    ⚠️  PARTIAL EXIT for {symbol}!")
                                print(f"    📊 Filled: {filled_qty}/{state['current_qty']} @ avg {exit_price:.2f}")
                                print(f"    🔄 Remaining position will be retried in next Slow Loop (60s).")
                                
                                # Update state with remaining quantity
                                state["current_qty"] = state["current_qty"] - filled_qty
                                # Keep in_position = True so it retries
                            
                            else:
                                # FULL FAILURE - No chunks executed
                                print(f"    ❌ EXIT ORDER FAILED for {symbol}!")
                                print(f"    ⚠️  CRITICAL: Position still OPEN. Will retry exit in next Slow Loop (60s).")
                                print(f"    📊 Exit trigger: {exit_tag} | Target price: {last_close_price:.2f}")
                                # DO NOT UPDATE STATE - position remains open for retry
                
                print("--- Slow Loop Finished ---")

            time.sleep(update_intervals['fast_loop_seconds'])

        except KeyboardInterrupt:
            print("\n🛑 Bot stopped manually.")
            break
        except Exception as e:
            import traceback
            print(f"\n❌ CRITICAL ERROR: {e}")
            print("=" * 60)
            print("Full Traceback:")
            print(traceback.format_exc())
            print("=" * 60)
            print("⚠️  Bot will continue in 15 seconds. Check error above.")
            time.sleep(update_intervals['fast_loop_seconds'])

if __name__ == "__main__":
    run()

