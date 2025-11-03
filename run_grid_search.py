"""
Simplified Grid Search Script
==============================
Run this script to perform grid search backtesting without using Jupyter.

Usage:
    python run_grid_search.py
"""

import pandas as pd
from datetime import datetime
from backtesting_new import backtesting_new

def main():
    print("=" * 80)
    print("EMA STRATEGY GRID SEARCH BACKTESTING")
    print("=" * 80)
    
    # Define parameters
    metric_names = ["symbol", "trade_interval", "trend_interval", "ema_short", "ema_long", "slope_period",
                    "PnL_Rupees", "Total_Trades", "Win_Rate", "Avg_Win", "Avg_Loss", "Risk_Reward_Ratio"]
    
    symbols = ["NIFTY25N0426100CE", "NIFTY25N0425900PE"]
    trade_intervals = ["minute", "3minute", "5minute"]
    trend_intervals = ["3minute", "5minute"]
    ema_values = [(7, 21), (9, 26), (15, 30), (21, 55)]
    slope_periods = [5, 10, 15, 20]
    trading_days = ["2025-10-27", "2025-10-28", "2025-10-29"]
    
    # Calculate total
    total_iterations = (
        len(trading_days) * len(symbols) * len(trade_intervals) * 
        len(trend_intervals) * len(ema_values) * len(slope_periods)
    )
    
    print(f"\nTotal combinations to test: {total_iterations:,}")
    print(f"Estimated time: ~{total_iterations * 2 / 60:.1f} minutes\n")
    
    input("Press Enter to start grid search...")
    
    # Run grid search
    backtesting_results = []
    start_time = datetime.now()
    counter = 0
    
    for trading_day in trading_days:
        print(f"\n{'='*80}")
        print(f"Processing {trading_day}")
        print(f"{'='*80}")
        
        for symbol in symbols:
            symbol_type = "CALL" if "CE" in symbol else "PUT"
            print(f"\n  {symbol_type} Options...")
            
            for trade_interval in trade_intervals:
                for trend_interval in trend_intervals:
                    for ema_short, ema_long in ema_values:
                        for slope_period in slope_periods:
                            counter += 1
                            
                            if counter % 10 == 0:
                                elapsed = (datetime.now() - start_time).total_seconds()
                                rate = counter / elapsed if elapsed > 0 else 0
                                remaining = (total_iterations - counter) / rate if rate > 0 else 0
                                print(f"    Progress: {counter}/{total_iterations} "
                                      f"({counter/total_iterations*100:.1f}%) | "
                                      f"ETA: {remaining/60:.1f} min", end='\r')
                            
                            try:
                                metrics = backtesting_new(
                                    trading_day, symbol, trade_interval, trend_interval,
                                    ema_short, ema_long, slope_period, verbose=False
                                )
                                backtesting_results.append([trading_day] + metrics)
                            except Exception as e:
                                print(f"\n    Error: {e}")
                                backtesting_results.append([
                                    trading_day, symbol, trade_interval, trend_interval,
                                    ema_short, ema_long, slope_period, 0.0, 0, 0.0, 0.0, 0.0, 0.0
                                ])
    
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    
    print(f"\n\n{'='*80}")
    print("GRID SEARCH COMPLETE!")
    print(f"{'='*80}")
    print(f"Total time: {duration/60:.1f} minutes")
    print(f"Average time per backtest: {duration/total_iterations:.2f} seconds\n")
    
    # Create DataFrame
    full_metric_names = ["trading_day"] + metric_names
    backtesting_results_df = pd.DataFrame(backtesting_results, columns=full_metric_names)
    
    # Save results
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'backtest_results_{timestamp}.csv'
    backtesting_results_df.to_csv(filename, index=False)
    
    print(f"✅ Results saved to: {filename}\n")
    
    # Quick summary
    print("=" * 80)
    print("QUICK SUMMARY")
    print("=" * 80)
    print(f"\nTotal PnL: ₹{backtesting_results_df['PnL_Rupees'].sum():,.2f}")
    print(f"Average PnL: ₹{backtesting_results_df['PnL_Rupees'].mean():,.2f}")
    print(f"Profitable configs: {len(backtesting_results_df[backtesting_results_df['PnL_Rupees'] > 0])} "
          f"({len(backtesting_results_df[backtesting_results_df['PnL_Rupees'] > 0])/len(backtesting_results_df)*100:.1f}%)")
    
    # Best config
    print("\n" + "=" * 80)
    print("BEST CONFIGURATION")
    print("=" * 80)
    best = backtesting_results_df.loc[backtesting_results_df['PnL_Rupees'].idxmax()]
    print(f"\nDate: {best['trading_day']}")
    print(f"Symbol: {best['symbol']}")
    print(f"Timeframe: {best['trade_interval']}/{best['trend_interval']}")
    print(f"EMA: {best['ema_short']}/{best['ema_long']}")
    print(f"Slope: {best['slope_period']}")
    print(f"PnL: ₹{best['PnL_Rupees']:,.2f}")
    print(f"Trades: {best['Total_Trades']:.0f} | Win Rate: {best['Win_Rate']:.1f}% | R/R: {best['Risk_Reward_Ratio']:.2f}")
    
    # Top 10
    print("\n" + "=" * 80)
    print("TOP 10 CONFIGURATIONS")
    print("=" * 80)
    top_10 = backtesting_results_df.nlargest(10, 'PnL_Rupees')
    for idx, (i, row) in enumerate(top_10.iterrows(), 1):
        print(f"\n{idx}. {row['trading_day']} | {row['symbol'][-2:]} | "
              f"{row['trade_interval']}/{row['trend_interval']} | "
              f"EMA {row['ema_short']}/{row['ema_long']} | Slope {row['slope_period']}")
        print(f"   PnL: ₹{row['PnL_Rupees']:,.2f} | Trades: {row['Total_Trades']:.0f} | "
              f"Win Rate: {row['Win_Rate']:.1f}% | R/R: {row['Risk_Reward_Ratio']:.2f}")
    
    print("\n" + "=" * 80)
    print(f"Results saved to: {filename}")
    print("Load this CSV file for detailed analysis!")
    print("=" * 80)

if __name__ == "__main__":
    main()