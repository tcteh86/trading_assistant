import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import permutations
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SOL = "So11111111111111111111111111111111111111112"
DEX = {"Raydium": ["Raydium", "Raydium CLMM", "Raydium CPMM"],
       "Orca": ["Whirlpool"], "Meteora": ["Meteora", "Meteora DLMM"]}
ROUTES = list(permutations(DEX, 2))
SIZE, COST = 10_000_000, 20_000  # micro-USDC
DB = Path(__file__).with_name("observations.sqlite")
KEY = os.getenv("JUP_API_KEY")


def quote(src, dst, amount, venue):
    params = dict(inputMint=src, outputMint=dst, amount=amount, slippageBps=10,
                  onlyDirectRoutes="true", dexes=",".join(DEX[venue]))
    req = Request("https://api.jup.ag/swap/v1/quote?" + urlencode(params),
                  headers={"x-api-key": KEY})
    with urlopen(req, timeout=4) as response:
        data = json.load(response)
    plan = data["routePlan"]
    minimum = int(data["otherAmountThreshold"])
    if (data["inputMint"] != src or data["outputMint"] != dst
            or int(data["inAmount"]) != amount or not plan
            or any(p["swapInfo"]["label"] not in DEX[venue] for p in plan)
            or not 0 < minimum <= int(data["outAmount"])):
        raise ValueError("Invalid quote")
    return minimum, int(data["contextSlot"])


def scan(buy, sell):
    start = time.monotonic()
    sol, first = quote(USDC, SOL, SIZE, buy)
    proceeds, last = quote(SOL, USDC, sol, sell)
    if time.monotonic() - start > 4 or abs(last - first) > 8 or min(first,last) <= 0:
        raise ValueError("Quote timing")
    return proceeds - SIZE - COST, last


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS samples(
      id INTEGER PRIMARY KEY, ts INTEGER, route INTEGER, net INTEGER,
      slot INTEGER, error TEXT, streak INTEGER);
    CREATE INDEX IF NOT EXISTS by_route ON samples(route,id);
    CREATE INDEX IF NOT EXISTS by_time ON samples(ts);
    """)


def record(db, ts, route, net=None, slot=None, error=None):
    prev = db.execute("SELECT ts,slot,streak FROM samples WHERE route=? ORDER BY id DESC LIMIT 1",
                      (route,)).fetchone()
    streak = 0
    if net is not None and net > 0:
        streak = 1
        if prev and prev[2] and 0 < ts - prev[0] <= 60:
            if slot <= prev[1]:
                net, error, streak = None, "Repeated slot", 0
            else:
                streak += prev[2]
    with db:
        db.execute("INSERT INTO samples VALUES(NULL,?,?,?,?,?,?)",
                   (ts, route, net, slot, error, streak))


def collect():
    with sqlite3.connect(DB) as db:
        while True:
            for i, route in enumerate(ROUTES):
                try:
                    result = scan(*route)
                except Exception as exc:
                    record(db, int(time.time()), i, error=str(getattr(exc, "code", None) or type(exc).__name__))
                else:
                    record(db, int(time.time()), i, *result)
                time.sleep(4)


def report(db):
    today = datetime.now(timezone.utc).date().isoformat()
    days = db.execute("""SELECT date(ts,'unixepoch'), count(net), count(*),
        sum(streak=2), max(net), count(distinct case when net is not null then ts/3600 end)
        FROM samples GROUP BY 1 ORDER BY 1 DESC LIMIT 30""").fetchall()
    if not days or days[0][0] != today:
        days.insert(0, (today,0,0,0,None,0))
    routes = []
    for i, route in enumerate(ROUTES):
        row = db.execute("SELECT ts,net,error,streak FROM samples WHERE route=? ORDER BY id DESC LIMIT 1",
                         (i,)).fetchone()
        routes.append((*route, *(row or (None,None,None,0))))
    events = db.execute("SELECT ts,route,net FROM samples WHERE streak=2 ORDER BY id DESC LIMIT 100").fetchall()
    return dict(days=days, routes=routes, events=events, configured=bool(KEY))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api":
            with sqlite3.connect(DB) as db:
                body = json.dumps(report(db)).encode()
            mime = "application/json"
        elif self.path == "/":
            body = Path(__file__).with_name("index.html").read_bytes()
            mime = "text/html; charset=utf-8"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 3000), Handler)
    with sqlite3.connect(DB) as connection:
        init(connection)
    if KEY:
        threading.Thread(target=collect, daemon=True).start()
    server.serve_forever()
