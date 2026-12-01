"""
RC Timing heat board as a web page (for OBS Browser Source).

Reads the RC Timing heatboard serial stream and serves a live leaderboard at
    http://localhost:8000
The page has a transparent background so it overlays cleanly in OBS.

Message format (9600 8N1, ASCII, roughly once a second):
    [round:race:mins:secs:car1,carN,:laps1,lapsN,:improver1,improverN,:]

Usage:
    python heatboard_web.py --port COM6
    python heatboard_web.py --demo                 # fake data, no serial needed
    python heatboard_web.py --port COM6 --log      # also save raw messages to heatboard_log.txt
    python heatboard_web.py --port COM6 --host 0.0.0.0   # also visible to other devices

Page options (add to the URL):
    ?rows=6     set the number of driver columns (default adapts from 4 to 8)

Requires:  pip install pyserial   (not needed for --demo)
"""

import argparse
import json
import queue
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BAUD = 9600

# ------------------------------------------------------------------ state --
clients = []                 # one queue per connected browser
clients_lock = threading.Lock()
last_state = {"json": None}
LOG = {"on": False}


def log_raw(msg):
    """Print and save every raw message with a timestamp (use --log)."""
    line = time.strftime("%H:%M:%S ") + msg
    print(line)
    with open("heatboard_log.txt", "a") as f:
        f.write(line + "\n")


def broadcast(data):
    payload = json.dumps(data)
    last_state["json"] = payload
    with clients_lock:
        for q in clients:
            q.put(payload)


# ---------------------------------------------------------------- parsing --
def parse(msg):
    """Parse one '[...]' message into a dict. Returns None if malformed."""
    try:
        f = msg.strip("[]\r\n ").split(":")
        split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
        return {
            "round": int(f[0]),
            "race": int(f[1]),
            "mins": int(f[2]),
            "secs": int(f[3]),
            "cars": split(f[4]),
            "laps": split(f[5]),
            "improvers": split(f[6]) if len(f) > 6 else [],
        }
    except (ValueError, IndexError):
        return None


# ----------------------------------------------------------- data sources --
def serial_reader(port):
    import serial

    while True:
        try:
            with serial.Serial(port, BAUD, timeout=1) as ser:
                print("Reading", port)
                buf = ""
                while True:
                    buf += ser.read(ser.in_waiting or 1).decode("ascii", errors="ignore")
                    while "]" in buf:
                        start, end = buf.find("["), buf.find("]")
                        if start != -1 and end > start:
                            if LOG["on"]:
                                log_raw(buf[start:end + 1])
                            data = parse(buf[start:end + 1])
                            if data:
                                broadcast(data)
                        buf = buf[end + 1:]
                    if len(buf) > 500:
                        buf = ""
        except Exception as exc:
            print("Serial error (retrying in 2 s):", exc)
            time.sleep(2)


def demo_reader():
    cars = [6, 4, 10, 3, 12, 8, 1, 15]
    laps = [6, 6, 5, 5, 5, 4, 3, 3]
    improvers = []
    elapsed = 0
    while True:
        if random.random() < 0.3:
            i = random.randrange(len(cars) - 1)
            cars[i], cars[i + 1] = cars[i + 1], cars[i]
            improvers = [str(cars[i])]
        elapsed = (elapsed + 1) % 300
        broadcast({
            "round": 1, "race": 12,
            "mins": elapsed // 60, "secs": elapsed % 60,
            "cars": [str(c) for c in cars],
            "laps": [str(l) for l in laps],
            "improvers": improvers,
        })
        time.sleep(1)


# ------------------------------------------------------------------- page --
PAGE = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Heat Board v8 - end-of-race green</title>
<style>
  html, body { width: 100%; height: 100%; margin: 0; overflow: hidden; background: transparent;
               font-family: "Segoe UI", Helvetica, Arial, sans-serif; color: #fff; }

  /* Fixed 1920x1080 stage, scaled to fit whatever window/screen it is shown in. */
  #board { position: absolute; left: 50%; top: 50%; width: 1920px; height: 1080px;
           transform-origin: center center; transform: translate(-50%, -50%);
           display: flex; flex-direction: column;
           background: rgba(11, 15, 20, 0.92); transition: opacity .6s; }
  #board.stale { opacity: 0.35; }

  /* top bar: round/race left, highest lap count right */
  .top { flex: 0 0 150px; display: flex; justify-content: space-between; align-items: center;
         padding: 0 70px; background: rgba(27, 38, 50, 0.97); }
  .race { font-size: 88px; font-weight: 800; letter-spacing: 3px; }
  .laps { display: flex; align-items: baseline; gap: 30px; }
  .laps .label { font-size: 48px; font-weight: 700; color: #aebccc; }
  .laps .num { font-size: 120px; font-weight: 800; font-variant-numeric: tabular-nums; }

  /* middle: positions left to right */
  .mid { flex: 1; display: grid; padding: 0 10px; min-height: 0; }
  .card { display: flex; flex-direction: column; align-items: center; justify-content: center;
          min-width: 0; }
  .card .pos { font-size: 52px; font-weight: 700; color: #aebccc; line-height: 1.1; }
  .card .car { font-size: var(--car, 270px); font-weight: 800; line-height: 1.05; white-space: nowrap;
               letter-spacing: -0.015em; font-variant-numeric: tabular-nums; min-height: 1.05em; }
  .card.improver .pos, .card.improver .car { color: #8dffb0; }

  /* bottom: big race time */
  .bottom { flex: 0 0 540px; display: flex; justify-content: center; align-items: center;
            box-sizing: border-box; padding-bottom: 70px;
            font-size: 500px; line-height: 1; font-weight: 800; letter-spacing: 4px;
            -webkit-text-stroke: 10px #fff;
            font-variant-numeric: tabular-nums; background: rgba(27, 38, 50, 0.97); }
</style>
</head>
<body>
<div id="board" class="stale">
  <div class="top">
    <div class="race" id="race">ROUND -  RACE -</div>
    <div class="laps"><span class="label">LAPS</span><span class="num" id="laps">-</span></div>
  </div>
  <div class="mid" id="mid"></div>
  <div class="bottom" id="time">-:--</div>
</div>

<script>
  const params = new URLSearchParams(location.search);
  const rowsParam = params.get("rows");
  const ROWS = parseInt(rowsParam || "8", 10);
  const ADAPT_ROWS = rowsParam === null;
  const STALE_MS = 5000;
  let lastRx = 0;

  // Scale the 1920x1080 stage to fit the window (letterboxed if not 16:9).
  const board = document.getElementById("board");
  function fit() {
    const s = Math.min(innerWidth / 1920, innerHeight / 1080);
    board.style.transform = "translate(-50%, -50%) scale(" + s + ")";
  }
  addEventListener("resize", fit);
  fit();

  // In a normal browser (e.g. on the TV) use a solid background; in OBS keep it see-through.
  if (!window.obsstudio) document.body.style.background = "#0b0f14";

  const mid = document.getElementById("mid");
  const cards = [];
  let displayedRows = 0;
  function setRows(rows) {
    if (rows === displayedRows) return;
    mid.style.gridTemplateColumns = "repeat(" + rows + ", 1fr)";
    // Size the car numbers so two digits fit comfortably in each column.
    mid.style.setProperty("--car", Math.min(270, Math.floor(1900 / rows / 1.25)) + "px");
    while (cards.length < rows) {
      const c = document.createElement("div");
      c.className = "card";
      mid.appendChild(c);
      cards.push(c);
    }
    while (cards.length > rows) {
      mid.removeChild(cards.pop());
    }
    cards.forEach((c, i) => {
      c.innerHTML = '<div class="pos">' + (i + 1) + '</div><div class="car"></div>';
    });
    displayedRows = rows;
  }
  setRows(ROWS);

  // End-of-race detection: the clock counts down, so the race is over once it hits 0:00.
  // Stays "finished" until a different race starts or the clock jumps back up.
  let finished = false, lastKey = "", lastSecs = Infinity;

  function render(d) {
    const key = d.round + ":" + d.race;
    const secs = d.mins * 60 + d.secs;
    if (key !== lastKey || secs > lastSecs) finished = false;
    if (secs === 0) finished = true;
    lastKey = key;
    lastSecs = secs;

    document.getElementById("race").textContent = "ROUND " + d.round + "   RACE " + d.race;
    document.getElementById("time").textContent = d.mins + ":" + String(d.secs).padStart(2, "0");

    const lapNums = d.laps.map(Number).filter(n => !isNaN(n));
    document.getElementById("laps").textContent = lapNums.length ? Math.max(...lapNums) : "-";

    if (ADAPT_ROWS) setRows(Math.max(4, Math.min(8, d.cars.length)));
    cards.forEach((c, i) => {
      const car = i < d.cars.length ? d.cars[i] : "";
      c.querySelector(".car").textContent = car;
      c.classList.toggle("improver", finished && car !== "" && d.improvers.includes(car));
    });
  }

  function connect() {
    const es = new EventSource("/events");
    es.onmessage = (e) => {
      lastRx = Date.now();
      render(JSON.parse(e.data));
      board.classList.remove("stale");
    };
    es.onerror = () => { es.close(); setTimeout(connect, 2000); };
  }
  connect();

  setInterval(() => {
    if (Date.now() - lastRx > STALE_MS) board.classList.add("stale");
  }, 1000);
</script>
</body>
</html>
"""


# ----------------------------------------------------------------- server --
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/events":
            self.stream_events()
        else:
            self.send_error(404)

    def stream_events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        q = queue.Queue()
        with clients_lock:
            clients.append(q)
        try:
            if last_state["json"]:
                q.put(last_state["json"])
            while True:
                try:
                    payload = q.get(timeout=10)
                    self.wfile.write(("data: %s\n\n" % payload).encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            with clients_lock:
                if q in clients:
                    clients.remove(q)


class QuietServer(ThreadingHTTPServer):
    """Ignore browsers dropping connections (refreshes, OBS reconnects)."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, OSError)):
            return
        super().handle_error(request, client_address)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM6", help="serial port, e.g. COM6")
    ap.add_argument("--demo", action="store_true", help="fake data, no serial port")
    ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to allow other devices")
    ap.add_argument("--http-port", type=int, default=8000)
    ap.add_argument("--log", action="store_true",
                    help="print and save every raw message to heatboard_log.txt")
    args = ap.parse_args()
    LOG["on"] = args.log

    if args.demo:
        threading.Thread(target=demo_reader, daemon=True).start()
    else:
        threading.Thread(target=serial_reader, args=(args.port,), daemon=True).start()

    server = QuietServer((args.host, args.http_port), Handler)
    print("Heat board running at http://localhost:%d  (Ctrl+C to stop)" % args.http_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
