# ADR-262 — The operator sets the limits on hand-placed orders, on the page

**Context.** Paper orders began with ₹10,000 a day and ₹5,00,000 in one symbol, chosen by us (ADR-249). Operator, 2026-12-25: "don't set maximum loss give option to set i will and change when needed".
**Options.** (a) Keep starting values in the config file; (b) no limit until the operator fills one in on the Trade page.
**Choice.** (b), for loss in a day, one order, one symbol and new orders in a day. Leverage follows Delta (ADR-261). Real crypto orders, when built, get the same settings of their own.
**Why.** They are the operator's to choose, and to change during the day.
**Cost if wrong.** On paper, a silly result. With real money, a large loss: so the page says "No loss limit set" in the warning colour while that box is empty.

A changed loss limit takes effect at once, also on a day the old one had stopped. Closing always works. The kill switch and its own limits (`config/killswitch.yaml`) are unchanged.
