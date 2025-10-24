import pickle
import datetime
import pandas as pd
from kiteconnect import KiteConnect

class KiteHandler:
    """
    A wrapper for all Kite Connect API interactions.
    """
    def __init__(self, pkl_path: str = 'kite.pkl'):
        """
        Initializes the KiteHandler by loading the authenticated session.
        """
        try:
            with open(pkl_path, 'rb') as f:
                self.kite: KiteConnect = pickle.load(f)
            print("✅ Kite session loaded successfully.")
        except Exception as e:
            print(f"❌ Error loading kite.pkl: {e}")
            raise

    def get_ltp(self, instruments: list) -> dict:
        """ Fetches the Last Traded Price for a list of instruments. """
        try:
            return self.kite.ltp(instruments)
        except Exception as e:
            print(f"❌ Could not fetch LTP: {e}")
            return {}

    def get_instrument_token(self, symbol: str, exchange: str) -> int:
        """ Fetches the instrument token for a given trading symbol. """
        instrument = f"{exchange}:{symbol}"
        return self.kite.quote(instrument)[instrument]['instrument_token']

    def get_historical_data(self, instrument_token: int, interval: str, days_ago: int = 10) -> list:
        """ Fetches historical data for a given instrument token. """
        to_date = datetime.datetime.now()
        from_date = to_date - datetime.timedelta(days=days_ago)
        return self.kite.historical_data(instrument_token, from_date, to_date, interval)

    def get_historical_data_for_backtest(self, instrument_token: int, from_date: datetime, to_date: datetime, interval: str) -> list:
        """ Fetches historical data for a given instrument token for backtesting. """
        return self.kite.historical_data(instrument_token, from_date, to_date, interval)

    def place_market_order(self, symbol: str, exchange: str, transaction_type: str, quantity: int, product: str, tag: str = "AlgoTrading"):
        """ Places a market order and returns the actual executed price or None if failed. """
        # Ensure the tag does not exceed the maximum allowed length (e.g., 20 characters for Kite)
        truncated_tag = tag[:19] if tag else None

        try:
            order_id = self.kite.place_order(
                tradingsymbol=symbol,
                exchange=exchange,
                transaction_type=transaction_type,
                quantity=quantity,
                variety=self.kite.VARIETY_REGULAR,
                order_type=self.kite.ORDER_TYPE_MARKET,
                product=product,
                validity=self.kite.VALIDITY_DAY,
                tag=truncated_tag  # Use the truncated tag
            )
            print(f"  ✅ Order placed successfully. ID: {order_id}")
            
            # Wait for order completion
            import time
            time.sleep(4)
            
            # Fetch the actual executed price
            try:
                orders_df = pd.DataFrame(self.kite.orders())
                symbol_orders_df = orders_df[
                    (orders_df["tradingsymbol"] == symbol) & 
                    (orders_df["order_id"] == order_id)
                ]
                
                if not symbol_orders_df.empty:
                    order_status = symbol_orders_df["status"].values[-1]
                    if order_status == "COMPLETE":  #check if the last order was successfully commleted (means executed)
                        traded_price = float(symbol_orders_df["average_price"].values[0])
                        print(f"  ✅ Order completed at price: {traded_price}")
                        return traded_price
                    else: #check if the last order was actually rejected by the system
                        status_message = symbol_orders_df["status_message"].values[0] if "status_message" in symbol_orders_df.columns else "Unknown error"
                        print(f"  ❌ Order REJECTED. Status: {order_status}. Message: {status_message}")
                        
                        # CRITICAL DEBUG: Log full order details for rejected orders
                        print(f"  📋 Order Details:")
                        print(f"     - Symbol: {symbol}")
                        print(f"     - Transaction: {symbol_orders_df['transaction_type'].values[0]}")
                        print(f"     - Quantity: {symbol_orders_df['quantity'].values[0]}")
                        print(f"     - Product: {symbol_orders_df['product'].values[0]}")
                        print(f"     - Order Type: {symbol_orders_df['order_type'].values[0]}")
                        
                        return None
                else:
                    print(f"  ❌ Could not find order details for order_id: {order_id}")
                    return None
                    
            except Exception as fetch_error:
                print(f"  ❌ ERROR fetching order status for {symbol}: {fetch_error}")
                return None
                
        except Exception as e:
            print(f"  ❌ ERROR placing order for {symbol}: {e}")
            return None

    def get_net_positions(self) -> list:
        """ Fetches the net positions from the account. """
        try:
            return self.kite.positions()['net']
        except Exception as e:
            print(f"❌ Could not fetch positions: {e}")
            return []

    def get_last_buy_order_price(self, symbol: str) -> float:
        """
        Fetches the average price of the last completed BUY order for a given symbol.
        """
        try:
            orders_df = pd.DataFrame(self.kite.orders())
            if orders_df.empty:
                return 0.0
            
            symbol_orders = orders_df[
                (orders_df["tradingsymbol"] == symbol) &
                (orders_df["status"] == "COMPLETE") &
                (orders_df["transaction_type"] == "BUY")
            ]
            
            if not symbol_orders.empty:
                last_order = symbol_orders.iloc[-1]
                return float(last_order["average_price"])
            else:
                return 0.0
        except Exception as e:
            print(f"❌ Could not fetch last buy order price for {symbol}: {e}")
            return 0.0
    
    def cancel_all_orders_for_symbol(self, symbol: str) -> int:
        """
        Cancels all open/pending orders for a given symbol.
        
        Args:
            symbol: Trading symbol to cancel orders for
            
        Returns:
            int: Number of orders cancelled
        """
        try:
            orders_df = pd.DataFrame(self.kite.orders())
            if orders_df.empty:
                return 0
            
            # Find all open/pending orders for this symbol
            open_orders = orders_df[
                (orders_df["tradingsymbol"] == symbol) &
                (orders_df["status"].isin(["OPEN", "TRIGGER PENDING", "PENDING"]))
            ]
            
            cancelled_count = 0
            for _, order in open_orders.iterrows():
                try:
                    order_id = order["order_id"]
                    variety = order["variety"]
                    self.kite.cancel_order(variety=variety, order_id=order_id)
                    print(f"  🗑️  Cancelled order: {order_id} ({order['transaction_type']} {order['quantity']} @ {order['order_type']})")
                    cancelled_count += 1
                except Exception as cancel_error:
                    print(f"  ⚠️  Could not cancel order {order_id}: {cancel_error}")
            
            return cancelled_count
        except Exception as e:
            print(f"❌ Error checking/cancelling orders for {symbol}: {e}")
            return 0
    
    def get_available_margin(self) -> float:
        """
        Fetches the available live balance (margin) from the equity segment.
        
        Returns:
            float: Available margin in INR, or 0.0 if error
        """
        try:
            margin = self.kite.margins()
            available_margin = margin['equity']['available']['live_balance']
            return float(available_margin)
        except Exception as e:
            print(f"❌ Could not fetch available margin: {e}")
            return 0.0
    
    def calculate_affordable_quantity(self, ltp: float, available_margin: float, lot_size: int = 75, max_order_quantity: int = 1500, margin_buffer_pct: float = 5.0) -> int:
        """
        Calculates the maximum affordable quantity based on available margin and LTP.
        
        Args:
            ltp: Last traded price of the symbol
            available_margin: Available margin in INR
            lot_size: Lot size for the symbol (default: 75 for Nifty options)
            max_order_quantity: Maximum allowed quantity per order (from config)
            margin_buffer_pct: Buffer percentage to keep (default: 5%)
            
        Returns:
            int: Affordable quantity in multiples of lot_size, capped at max_order_quantity, or 0 if insufficient
        """
        try:
            if ltp <= 0 or available_margin <= 0:
                return 0
            
            # Apply margin buffer (keep 5% as safety)
            usable_margin = available_margin * (1 - margin_buffer_pct / 100)
            
            # For options buying, margin requirement is approximately:
            # Full premium cost + overhead (broker's margin requirement varies)
            # Conservative estimate: LTP * quantity (full premium cost)
            # This ensures we don't over-calculate affordable quantity
            estimated_margin_per_share = ltp
            
            # Calculate max shares affordable
            max_shares = int(usable_margin / estimated_margin_per_share)
            
            # Round down to nearest lot size multiple
            affordable_lots = max_shares // lot_size
            affordable_qty = affordable_lots * lot_size
            
            # CRITICAL: Cap at max_order_quantity to avoid exchange freeze limit
            if affordable_qty > max_order_quantity:
                affordable_qty = max_order_quantity
            
            return affordable_qty
        except Exception as e:
            print(f"❌ Error calculating affordable quantity: {e}")
            return 0

