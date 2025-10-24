# Gemini EMA Crossover Trading Strategy

## 📊 Strategy Overview

This is a dual-timeframe algorithmic trading system for Options (CE/PE) that uses EMA crossovers, RSI momentum, and price slope analysis to generate buy/sell signals. The system operates on **closed candle data only** for consistent and disciplined trading decisions.

### Key Features
- **Dual Timeframe Analysis**: 1-minute (trading) + 3-minute (trend) candles
- **Multi-Condition Entry**: EMA crossover + Price slope confirmation
- **Comprehensive Exit Management**: 6 different exit conditions
- **Risk Management**: Stop Loss, Profit Target, Trailing Stop Loss
- **Closed Candle Logic**: All decisions based on confirmed price action only

---

## 🎯 Entry Strategy

### Entry Conditions (ALL must be met):
1. **Trading Timeframe EMA Status**: Short EMA > Long EMA (Bullish crossover)
2. **Price Slope Confirmation**: Positive slope over N candles (configurable)
3. **No Blackout Period**: Symbol not in re-entry waiting period

### Entry Logic:
```python
def check_buy_conditions(trading_df, trend_df, config):
    is_trading_bullish = check_ema_status(trading_df)      # Uses iloc[-2] 
    is_slope_positive = check_price_slope_positive(trading_df, slope_period)  # Uses iloc[:-1]
    
    if is_trading_bullish and is_slope_positive:
        return "BUY"
    return "HOLD"
```

### Entry Parameters:
- **EMA Periods**: Short (15), Long (30)
- **Slope Period**: 15 candles
- **Timeframes**: 1-minute candles for entry signals

---

## 🚨 Exit Strategy

The system uses **6 different exit conditions** that can trigger individually or simultaneously:

### 1. **Profit Target (PT)**
- **Trigger**: Last closed candle's close price reaches profit target %
- **Logic**: `(last_close / entry_price - 1) * 100 >= profit_target_pct`
- **Default**: 20% profit target

### 2. **Stop Loss (SL)**
- **Trigger**: Last closed candle's close price hits stop loss %
- **Logic**: `last_close <= entry_price * (1 - stop_loss_pct / 100)`
- **Default**: 15% stop loss

### 3. **Trailing Stop Loss (TSL)**
- **Activation**: When highest closed candle high reaches activation %
- **Trigger**: Last closed candle's close falls below trailing %
- **Logic**: `last_close <= highest_price * (1 - trail_pct / 100)`
- **Defaults**: 15% activation, 12% trail

### 4. **RSI Momentum Exit (RSI)**
- **Condition**: RSI momentum loss after overbought condition
- **Logic**: RSI > 72 (monitoring) → RSI decline (exit)
- **Uses**: 3-minute candle RSI data

### 5. **EMA Bearish Exit (EMA)**
- **Trigger**: Trading timeframe EMA turns bearish
- **Logic**: Short EMA < Long EMA on last closed candle
- **Timeframe**: 1-minute candles

### 6. **Consecutive EMA Exit (CEMA)**
- **Trigger**: N consecutive closed candles below specified EMA
- **Logic**: Configurable EMA type (short/long) and candle count
- **Defaults**: 2 consecutive candles below long EMA
- **Timeframe**: 3-minute candles

---

## ⚙️ Technical Indicators

### EMA (Exponential Moving Average)
- **Short Period**: 15
- **Long Period**: 30
- **Usage**: Trend identification and crossover signals
- **Calculation**: Uses `ta.trend.ema_indicator()`

### RSI (Relative Strength Index)
- **Period**: 14
- **Overbought Level**: 72
- **Method**: Wilder's smoothing method
- **Usage**: Momentum exit signals

### Price Slope
- **Period**: 15 candles (configurable)
- **Method**: Linear regression slope using `np.polyfit()`
- **Usage**: Trend strength confirmation

---

## 🏗️ System Architecture

### Fast Loop (15 seconds)
- **Purpose**: Status display only
- **Data**: Live prices for display
- **Decisions**: **NONE** - Pure display only

### Slow Loop (60 seconds)
- **Purpose**: All trading decisions
- **Data**: Closed candle data only
- **Decisions**: Entry signals, Exit signals, Risk management

### Data Flow:
```
Historical Data → EMA/RSI Calculation → Closed Candle Analysis → Trading Decisions
```

---

## 📋 Closed Candle Audit Results

### ✅ **All Functions Use Closed Candle Data:**

| **Function** | **Data Source** | **Status** |
|-------------|----------------|------------|
| `check_ema_status()` | `iloc[-2]` | ✅ Last closed candle |
| `check_rsi_momentum_exit()` | `iloc[-2], iloc[-3]` | ✅ Closed candles |
| `check_consecutive_closes_below_ema_exit()` | `iloc[-2:]` | ✅ Closed candles |
| `check_price_slope_positive()` | `iloc[:-1]` | ✅ Excludes current candle |
| **Entry Logic** | All closed candle functions | ✅ Confirmed signals |
| **Exit Logic** | `iloc[-2]` close/high | ✅ Closed candle prices |
| **Price Tracking** | `iloc[-2]` high | ✅ Closed candle highs |
| **TSL Activation** | Closed candle data | ✅ Confirmed price levels |

### 🎯 **System Consistency:**
- **100% Closed Candle Logic**: No live price-based decisions
- **No Whipsaws**: Confirmed price action only
- **Disciplined Trading**: All exits based on completed candles
- **Audit Trail**: Every decision traceable to specific closed candles

---

## 📊 Configuration Parameters

### Strategy Parameters (`strategy_config.yaml`):
```yaml
# EMA Settings
ema:
  short_period: 15
  long_period: 30

# RSI Settings  
rsi:
  period: 14
  overbought_level: 72

# Slope Analysis
slope:
  period: 15

# Consecutive EMA Exit
consecutive_ema_exit:
  num_candles: 2
  ema_type: "ema_long"  # or "ema_short"

# Risk Management
exit_strategy:
  profit_target_pct: 20.0
  stop_loss_pct: 15.0
  trailing_stop_loss:
    activation_pct: 15.0
    trail_pct: 12.0

# Timeframes
timeframes:
  trading_candle: "minute"
  trend_candle: "3minute"

# Update Intervals
update_intervals:
  fast_loop_seconds: 15
  slow_loop_seconds: 60
```

---

## 🏷️ Order Tags

### Entry Tags:
- **BUY_ENTRY**: All buy orders

### Exit Tags (can be combined):
- **PT**: Profit Target hit
- **SL**: Stop Loss triggered  
- **TSL**: Trailing Stop Loss hit
- **RSI**: RSI momentum exit
- **EMA**: EMA bearish crossover
- **CEMA**: Consecutive EMA exit

### Combined Examples:
- `SL_RSI`: Stop Loss + RSI exit
- `PT_TSL`: Profit Target + Trailing Stop Loss
- `EMA_CEMA`: EMA bearish + Consecutive EMA exit

---

## 🚀 Usage Instructions

### 1. **Setup Configuration**
- Edit `strategy_config.yaml` with your parameters
- Set trading symbols (CE/PE contracts)
- Configure risk management percentages

### 2. **Run the System**
```bash
python run_trading.py
```

### 3. **Monitor Output**
- Fast Loop: Status updates every 15 seconds
- Slow Loop: Trading decisions every 60 seconds
- Order confirmations with execution prices

### 4. **Risk Management**
- System automatically manages all exit conditions
- No manual intervention required during trading hours
- All orders tagged for audit trail

---

## 🛡️ Risk Management Features

### Position Sizing:
- Fixed quantity per trade (configurable)
- Single position per symbol at a time

### Exit Priorities:
1. **Price-based exits**: PT, SL, TSL (immediate)
2. **Signal-based exits**: RSI, EMA, CEMA (confirmed)
3. **Multiple conditions**: System handles simultaneous triggers

### Re-entry Logic:
- 15-minute blackout period after exit
- Prevents immediate re-entry on false signals

### Error Handling:
- Order failure fallbacks
- Price confirmation checks
- Comprehensive logging

---

## 📈 Performance Tracking

### Order Execution:
- Real-time price confirmation
- Execution price vs. expected price tracking
- Order status monitoring

### Exit Analysis:
- Tagged exits for performance analysis
- Multiple exit condition tracking
- Risk-reward ratio monitoring

---

## 🔧 Development Notes

### Code Structure:
- `run_trading.py`: Main trading loop
- `ema_strategy.py`: Strategy logic and indicators
- `kite_functions.py`: Broker API wrapper
- `strategy_config.yaml`: Configuration parameters

### Key Principles:
1. **Closed Candle Only**: All decisions on confirmed data
2. **Modular Design**: Separate functions for each condition
3. **Configurable Parameters**: Easy strategy tuning
4. **Comprehensive Logging**: Full audit trail
5. **Error Resilience**: Graceful failure handling

---

## ⚠️ Important Notes

### Data Integrity:
- **NEVER** uses live/current candle data for decisions
- All functions validated for closed candle usage
- System designed for consistency over speed

### Trading Hours:
- Operates during market hours only
- Automatic position tracking on startup
- Handles market data gaps gracefully

### Risk Disclaimer:
- **This is an algorithmic trading system**
- **Past performance does not guarantee future results**
- **Use proper risk management and position sizing**
- **Test thoroughly before live trading**

---

### Version History

### Current Version: 2.1
- ✅ Complete closed candle logic implementation
- ✅ Consolidated entry/exit condition functions
- ✅ Order tagging system
- ✅ Comprehensive risk management
- ✅ Multi-timeframe analysis
- ✅ Configurable parameters
- ✅ **CRITICAL FIX**: Re-entry cooldown period bug resolved

### Previous Versions:
- v2.0: Closed candle system with all trading logic
- v1.5: Added RSI and slope conditions  
- v1.0: Basic EMA crossover system

### Latest Bug Fix (v2.1):
**Issue**: System was not respecting 15-minute cooldown period after exits
**Cause**: Missing state management after SELL orders in Slow Loop
**Fix**: Added proper state reset and blackout period setting after exits

---

*Last Updated: October 2025*
*System Status: Production Ready with Closed Candle Logic*
