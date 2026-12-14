# Drift — Solana quote scanner

Python 3.12, standard library only. Run `python3 -m unittest -v`, then
`python3 scanner.py` and open port 3000 on a trusted network. The dashboard
has no authentication. Set JUP_API_KEY through cloud secrets for api.jup.ag
before startup. Without a key the dashboard can inspect local history.

One process rotates through six USDC/SOL round trips. Each uses two Jupiter
Swap v1 ExactIn quotes on distinct DEX families. See DEX in scanner.py for
the allowed labels. We wait four seconds between routes. Each route is
sampled roughly twice a minute, so short opportunities can be missed.

Both legs use minimum outputs with 10 bps slippage each. The second uses
the first minimum as input. Net is the final minimum minus 10 USDC and
an assumed 0.02 USDC network/priority cost. Pool fees and price impact
are embedded. No wallet, transaction simulation, signing or execution.
Quotes cannot prove simultaneous fills or actual costs, including failed
transactions, tips and account creation.

Keep the process running on an awake host. observations.sqlite retains
attempts locally (ts in UTC seconds, route index in ROUTES order, net
in micro-USDC). Back it up before replacing the machine. Count a signal
on streak=2 and assign it to that UTC day. Gaps over 60 seconds, errors
and nonpositive scans end streaks, so outages can split an episode.
Overlapping routes can reflect the same price move. Check coverage and
valid attempts before comparing days. Hours sampled means hours with
at least one valid observation, not continuous coverage. The UI shows
up to 30 recorded days plus today and the latest 100 signals.
