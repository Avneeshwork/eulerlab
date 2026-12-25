# Trading real money on NSE shares: getting ready, and when it goes wrong

## Before the first time

**Every broker needs a fixed internet address for orders** (exchange rules since 1 April 2026, research 310). A home connection usually has none. Ask your internet provider for a static IP, or run the workbench through a small server that has one. The same address can be registered at all three brokers. Reading the account works without it.

| | Dhan | Zerodha | Angel One |
|---|---|---|---|
| Register the address | web.dhan.co, Profile, Trading APIs. One change in 7 days | developers.kite.trade, Profile at the top right, IP Whitelist. One change a week | the SmartAPI dashboard, Add App, Primary Static IP. An app made before April 2026 may need a new one: put its key in `.env` |
| Each morning | A new token from web.dhan.co in `.env` (it lasts 24 hours) | Broker logins page, Log in to Kite | Nothing |
| To sell shares you hold | Turn on DDPI once, or approve with a CDSL code each day | the same | the same |

1. Do the table for one broker.
2. Run `make broker-check BROKER=dhan` (or `zerodha`, `angel`). It only reads, and must end in PASSED.
3. In market hours: Trade page, choose the broker, set your limits, type `REAL MONEY`.
4. **First trade: one share** of something cheap, with the broker's own app open beside it. Check that the price, the stop and the position are the same in both. Then close it.

Prices come from Angel One's feed whichever broker you trade at, so its login in `.env` is needed for all three.

## Symptom, and what to do

| The page or program says | Do this |
|---|---|
| Orders only from the registered address, or IP not allowed | Your internet address changed, or was never registered |
| Still needed: a login or token | The morning step in the table |
| … has NO STOP | The broker refused or cancelled the stop. Set it again, or close the position. It is not tried again by itself |
| Has not confirmed that the stop is off, so nothing was sold | Wait a moment and press Close again. If it stays, use the broker's app |
| May or may not be there | Do not send it again. It is being looked up; new orders wait until it is known |
| Needs your approval to sell shares you hold | DDPI, or today's CDSL code, in the broker's app |
| Is still not closed after 15 tries | The share may be locked at its price limit for the day. Look at the broker's app |
| Something looks wrong and you want out | `make broker-stop`, or `make broker-stop BROKER=zerodha`. It cancels orders and closes same-day trades. It never sells delivery shares |
| `NOT EMPTY` or `NOT LOOKED AT` | Close it in the broker's app now |

## What to know

- **The stop is held by the broker. The target is not**: the workbench watches for it, so it must be running with a connection.
- **Both end when the market closes.** For shares you keep, set them again the next day.
- Close same-day trades yourself before about 3:15 pm. After that the broker does it, and Dhan and Zerodha charge for it.
- Closed trades lists what filled while the workbench was running. The broker's own statement is the full record.
