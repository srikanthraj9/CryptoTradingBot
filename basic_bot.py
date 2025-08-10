import argparse
import logging
import os
import sys
import time
from typing import Optional

from binance import Client
from binance.exceptions import BinanceAPIException, BinanceOrderException
from dotenv import load_dotenv


load_dotenv()

LOGFILE = "bot.log"
logging.basicConfig(
    filename=LOGFILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger()
# also print to console
console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
logger.addHandler(console_handler)


class BasicBot:
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        if not api_key or not api_secret:
            raise ValueError("API key and secret must be provided")
        # instantiate client
        self.client = Client(api_key, api_secret, testnet=testnet)
        if testnet:
            # Ensure python-binance futures endpoint points to testnet
            # These attributes are required for some python-binance versions
            self.client.FUTURES_URL = "https://testnet.binancefuture.com/fapi/v1"
            self.client.FUTURES_DATA_URL = "https://testnet.binancefuture.com/fapi/v1"
        logger.info("Initialized BasicBot testnet=%s", testnet)

    def test_connection(self) -> bool:
        """Ping and fetch futures account to confirm API, IP and permissions."""
        logger.info("Testing connection to Binance Futures Testnet...")
        try:
            self.client.futures_ping()
        except Exception as e:
            logger.error("Ping failed: %s", e)
            print(f"❌ Ping failed: {e}")
            return False

        try:
            account = self.client.futures_account()
            # log a few useful fields if present
            logger.info("Fetched futures account: canTrade=%s", account.get("canTrade"))
            print("✅ Connection OK — futures account reachable.")
            return True
        except BinanceAPIException as e:
            logger.error("API error fetching futures account: %s", e)
            print(f"❌ API error: {e}")
            return False
        except Exception as e:
            logger.error("Error fetching futures account: %s", e)
            print(f"❌ Error fetching account: {e}")
            return False

    def place_market_order(self, symbol: str, side: str, quantity: float):
        logger.info("Placing MARKET order: %s %s qty=%s", side, symbol, quantity)
        try:
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side.upper(),
                type="MARKET",
                quantity=quantity,
            )
            logger.info("Market order response: %s", order)
            print("ORDER SUCCESS:", order)
            return order
        except (BinanceAPIException, BinanceOrderException) as e:
            logger.error("Market order error: %s", e)
            print("ORDER ERROR:", e)
            return {"error": str(e)}
        except Exception as e:
            logger.exception("Unexpected error placing market order")
            return {"error": str(e)}

    def place_limit_order(self, symbol: str, side: str, quantity: float, price: float):
        logger.info("Placing LIMIT order: %s %s qty=%s price=%s", side, symbol, quantity, price)
        try:
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side.upper(),
                type="LIMIT",
                timeInForce="GTC",
                quantity=quantity,
                price=str(price),  # API expects string for price
            )
            logger.info("Limit order response: %s", order)
            print("ORDER SUCCESS:", order)
            return order
        except (BinanceAPIException, BinanceOrderException) as e:
            logger.error("Limit order error: %s", e)
            print("ORDER ERROR:", e)
            return {"error": str(e)}
        except Exception as e:
            logger.exception("Unexpected error placing limit order")
            return {"error": str(e)}

    def get_mark_price(self, symbol: str) -> Optional[float]:
        try:
            data = self.client.futures_mark_price(symbol=symbol)
            # mark price key might be 'markPrice'
            mp = float(data.get("markPrice") or data.get("price"))
            logger.info("Fetched mark price for %s: %s", symbol, mp)
            return mp
        except Exception as e:
            logger.error("Error fetching mark price for %s: %s", symbol, e)
            return None

    def client_side_stop_limit(
        self,
        symbol: str,
        side: str,
        quantity: float,
        stop_price: float,
        limit_price: float,
        poll_interval: int = 5,
        timeout: int = 300,
    ):
 
        logger.info(
            "Starting client-side stop-limit: %s %s qty=%s stop=%s limit=%s",
            side, symbol, quantity, stop_price, limit_price,
        )
        start = time.time()
        direction = "SELL" if side.upper() == "SELL" else "BUY"
        print(f"Monitoring {symbol} mark price; will place {direction} limit order when stop hit.")
        try:
            while True:
                if (time.time() - start) > timeout:
                    logger.warning("Stop-limit monitor timed out after %s seconds", timeout)
                    print("⏱ Timeout: stop-limit monitor ended without triggering.")
                    return {"status": "timeout"}

                mp = self.get_mark_price(symbol)
                if mp is None:
                    print("⚠️ Could not fetch mark price; retrying...")
                    time.sleep(poll_interval)
                    continue

                print(f"Mark price: {mp} | stop: {stop_price} | limit: {limit_price}")
                # Trigger conditions:
                # For SELL stop-limit: trigger when price >= stop_price
                # For BUY stop-limit: trigger when price <= stop_price
                if direction == "SELL" and mp >= stop_price:
                    logger.info("Stop triggered for SELL at mark price %s", mp)
                    print("🔔 Stop triggered (SELL). Placing LIMIT SELL order.")
                    return self.place_limit_order(symbol, "SELL", quantity, limit_price)
                if direction == "BUY" and mp <= stop_price:
                    logger.info("Stop triggered for BUY at mark price %s", mp)
                    print("🔔 Stop triggered (BUY). Placing LIMIT BUY order.")
                    return self.place_limit_order(symbol, "BUY", quantity, limit_price)

                time.sleep(poll_interval)
        except KeyboardInterrupt:
            logger.info("Stop-limit monitoring interrupted by user.")
            print("Interrupted by user.")
            return {"status": "interrupted"}
        except Exception as e:
            logger.exception("Error in client-side stop-limit")
            return {"error": str(e)}


def positive_float(val: str) -> float:
    try:
        v = float(val)
    except Exception:
        raise argparse.ArgumentTypeError("Must be a number")
    if v <= 0:
        raise argparse.ArgumentTypeError("Must be positive")
    return v


def parse_args():
    parser = argparse.ArgumentParser(description="Simplified Binance Futures Testnet Trading Bot")
    parser.add_argument("--api-key", required=False, help="Binance Testnet API Key (or set BINANCE_API_KEY in .env)")
    parser.add_argument("--api-secret", required=False, help="Binance Testnet API Secret (or set BINANCE_API_SECRET in .env)")
    sub = parser.add_subparsers(dest="command", required=True)

    # market
    m = sub.add_parser("market", help="Place a market order")
    m.add_argument("--symbol", required=True, help="Trading pair, e.g. BTCUSDT")
    m.add_argument("--side", required=True, choices=["BUY", "SELL"], help="BUY or SELL")
    m.add_argument("--quantity", required=True, type=positive_float)

    # limit
    l = sub.add_parser("limit", help="Place a limit order")
    l.add_argument("--symbol", required=True)
    l.add_argument("--side", required=True, choices=["BUY", "SELL"])
    l.add_argument("--quantity", required=True, type=positive_float)
    l.add_argument("--price", required=True, type=positive_float)

    # stop-limit (client-side)
    s = sub.add_parser("stop-limit", help="Client-side Stop-Limit (monitor and place limit when stop reached)")
    s.add_argument("--symbol", required=True)
    s.add_argument("--side", required=True, choices=["BUY", "SELL"])
    s.add_argument("--quantity", required=True, type=positive_float)
    s.add_argument("--stop-price", required=True, type=positive_float)
    s.add_argument("--limit-price", required=True, type=positive_float)
    s.add_argument("--poll-interval", required=False, type=int, default=5, help="Seconds between price checks")
    s.add_argument("--timeout", required=False, type=int, default=300, help="Max seconds to wait before giving up")

    return parser.parse_args()


def main():
    args = parse_args()

    api_key = args.api_key or os.getenv("BINANCE_API_KEY")
    api_secret = args.api_secret or os.getenv("BINANCE_API_SECRET")

    if not api_key or not api_secret:
        print("API key/secret not provided via CLI or .env (BINANCE_API_KEY, BINANCE_API_SECRET).")
        sys.exit(1)

    bot = BasicBot(api_key, api_secret, testnet=True)

    if not bot.test_connection():
        print("🚨 Connection test failed — check API key (use Testnet keys), IP whitelist, and permissions (Enable Futures & Reading).")
        sys.exit(2)

    if args.command == "market":
        resp = bot.place_market_order(args.symbol, args.side, args.quantity)
    elif args.command == "limit":
        resp = bot.place_limit_order(args.symbol, args.side, args.quantity, args.price)
    elif args.command == "stop-limit":
        resp = bot.client_side_stop_limit(
            symbol=args.symbol,
            side=args.side,
            quantity=args.quantity,
            stop_price=args.stop_price,
            limit_price=args.limit_price,
            poll_interval=args.poll_interval,
            timeout=args.timeout,
        )
    else:
        print("Unknown command")
        resp = None

    print("\nORDER RESPONSE:")
    print(resp)


if __name__ == "__main__":
    main()
