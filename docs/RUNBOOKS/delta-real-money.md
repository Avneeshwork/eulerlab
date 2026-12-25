# Trading real money on Delta: getting ready, and when it goes wrong

## Before the first time

1. **Two keys for the real account**, made at Delta. Allow trading, never withdrawals. Add this Mac's internet address to each ([api.ipify.org](https://api.ipify.org) shows it, with any VPN off).
2. Put them in `.env`: `Delta_Exchange_Key` and `Delta_Exchange_Secret` for trading, `Delta_Stop_Key` and `Delta_Stop_Secret` for the emergency stop.
3. Nothing to set for margin: switching real money on puts your Delta account on isolated margin, so one position cannot use up the whole wallet.
4. Run `make delta-demo-check`. It uses the demo account and pretend money, and must end in PASSED.
5. Trade page, Real money, set your limits, type `REAL MONEY`.

## Symptom, and what to do

| The page or program says | Do this |
|---|---|
| Add … to the key's allowed addresses | Your internet address changed. Add the new one at Delta, to every key |
| Delta does not know this key | The key in `.env` is not one of your Delta Exchange India account: it was deleted, or made on the demo or global site. Check too that no name is in `.env` twice; the last one counts |
| Delta did not answer | Look at Delta's app. Stops already placed are held by Delta and still work |
| May or may not be there | Do not send it again. It is being looked up; new orders wait until it is known |
| Delta does not hold a stop for this kind of order | The order was cancelled. Send it without the stop, and set the stop once it fills |
| The order filled WITHOUT its stop | Set the stop on the position now, or close it |
| Your Delta account was changed to cross margin | It was changed at Delta. Send the order again: the account is set back to isolated first |
| The kill switch is on | `docs/RUNBOOKS/kill-switch-tripped.md`. Closing still works |
| Something looks wrong and you want out | `make delta-stop`. It cancels every order and closes every position in the account |
| `NOT EMPTY` or `NOT STOPPED` | Close everything in Delta's app now |

## Prevention

Set a stop on each trade. If the Mac sleeps or loses its connection, only what Delta holds protects you.
