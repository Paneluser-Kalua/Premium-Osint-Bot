# Kalua Lookup Telegram Bot [ INFO Lookup · OSINT Panel ]

Complete Telegram lookup bot with custom animated emoji support (`emoji.py`), force-join verification (`@KaluaApiStore`), 5 free signup credits, 1 credit per lookup, live progress frames, automatic UPI QR generator (`9060793014@ibl` / `Satyam Sahni`), screenshot + UTR payment flow, full admin commands, and Render Web Service keep-alive port server.

## Admin Commands
- `/stats` — System metrics
- `/addcredit <user_id> <credits>` — Add credits
- `/removecredit <user_id> <credits>` — Deduct credits
- `/setcredit <user_id> <credits>` — Set exact balance
- `/userinfo <user_id>` — View user profile
- `/orders` — View pending orders
- `/broadcast <message>` — Broadcast message to all users

## Deploy on Render (Web Service)
- Build Command: `pip install -r requirements.txt`
- Start Command: `python bot.py`
