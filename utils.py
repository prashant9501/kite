
import datetime

def is_market_open(start_time_str: str, end_time_str: str) -> bool:
    """
    Checks if the current time is within the specified trading hours.
    
    Args:
        start_time_str: Market start time in "HH:MM" format.
        end_time_str: Market end time in "HH:MM" format.
        
    Returns:
        True if the current time is within the trading window, False otherwise.
    """
    now = datetime.datetime.now().time()
    market_start = datetime.datetime.strptime(start_time_str, "%H:%M").time()
    market_end = datetime.datetime.strptime(end_time_str, "%H:%M").time()
    return market_start <= now <= market_end