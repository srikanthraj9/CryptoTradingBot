# Simplified Binance Futures Testnet Trading Bot

This project is a single-file Python bot that places market and limit orders on Binance USDT-M Futures Testnet.
It also includes an optional client-side Stop-Limit monitor.

## Requirements
- Python 3.8+
- pip install python-binance python-dotenv

## Setup
1. Register and activate a Binance Futures **Testnet** account:
   - https://testnet.binancefuture.com
2. Create API credentials in the Testnet dashboard (API Management).
   - Enable: "Enable Reading" and "Enable Futures"
   - Do NOT enable Withdrawals or unnecessary permissions.
   - If you enable IP whitelist, add the public IP you're running this script from.
3. Save keys in environment variables or a `.env` file:
