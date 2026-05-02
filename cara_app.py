#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║  CARA — Congestion-Aware Routing Algorithm                       ║
║  Interactive Network Simulation                                   ║
║                                                                  ║
║  Run: python3 cara_app.py                                        ║
║  Then open: http://localhost:5050                                ║
╚══════════════════════════════════════════════════════════════════╝
"""

# ── Inline dependencies check ────────────────────────────────────────
import sys, os, subprocess

def check_deps():
    missing = []
    for pkg in ['flask', 'networkx']:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)
    if missing:
        print(f"Installing missing packages: {', '.join(missing)}")
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--break-system-packages', '-q'] + missing)

check_deps()

# ── Simulation engine ────────────────────────────────────────────────
import heapq, random, math, json, threading, time
from dataclasses import dataclass
from typing import Optional

@dataclass
class Edge:
    src: int
    dst: int
    weight: float
    load: float = 0.0
    delay: float = 0.0
    capacity: float = 10.0

    def dynamic_cost(self, alpha, beta):
        return self.weight + alpha * self.load + beta * self.delay

    def utilization(self):
        return min(self.load / self.capacity, 1.0)

@dataclass
class Packet:
    id: int
    src: int
    dst: int
    path: list
    progress: float = 0.0
    edge_index: int = 0
    delivered: bool = False
    total_delay: float = 0.0
    algorithm: str = "cara"

    def current_edge(self):
        if self.edge_index < len(self.path) - 1:
            return (self.path[self.edge_index], self.path[self.edge_index + 1])
        return None

class Network:
    def __init__(self):
        self.nodes = {}
        self.edges = {}
        self.packets = []
        self.delivered_packets = []
        self.packet_counter = 0
        self.tick = 0
        self.alpha = 1.5
        self.beta = 1.0
        self.metrics_history = []

    def add_node(self, node_id, x, y, label=""):
        self.nodes[node_id] = {"x": x, "y": y, "label": label or str(node_id)}

    def add_edge(self, src, dst, weight, capacity=10.0):
        self.edges[(src, dst)] = Edge(src, dst, weight, capacity=capacity)
        self.edges[(dst, src)] = Edge(dst, src, weight, capacity=capacity)

    def neighbors(self, node):
        return [dst for (s, dst) in self.edges if s == node]

    def _dijkstra(self, src, dst, dynamic=False):
        dist = {n: math.inf for n in self.nodes}
        prev = {n: None for n in self.nodes}
        dist[src] = 0
        pq = [(0, src)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]: continue
            if u == dst: break
            for v in self.neighbors(u):
                e = self.edges.get((u, v))
                if not e: continue
                cost = e.dynamic_cost(self.alpha, self.beta) if dynamic else e.weight
                nd = dist[u] + cost
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))
        if dist[dst] == math.inf: return None
        path, cur = [], dst
        while cur is not None:
            path.append(cur); cur = prev[cur]
        path.reverse()
        return path

    def dijkstra_static(self, src, dst): return self._dijkstra(src, dst, False)
    def dijkstra_cara(self, src, dst):   return self._dijkstra(src, dst, True)

    def inject_packet(self, src, dst, algorithm="cara"):
        if src == dst or src not in self.nodes or dst not in self.nodes: return None
        path = self.dijkstra_cara(src, dst) if algorithm == "cara" else self.dijkstra_static(src, dst)
        if not path: return None
        p = Packet(id=self.packet_counter, src=src, dst=dst, path=path, algorithm=algorithm)
        self.packet_counter += 1
        self.packets.append(p)
        self._apply_load(path, +1)
        return p

    def inject_random_traffic(self, count=5, algorithm="cara"):
        node_ids = list(self.nodes.keys())
        if len(node_ids) < 2: return
        for _ in range(count):
            s, d = random.sample(node_ids, 2)
            self.inject_packet(s, d, algorithm)

    def step(self, speed=0.05):
        self.tick += 1
        to_remove = []
        for p in self.packets:
            if p.delivered:
                to_remove.append(p); continue
            edge_key = p.current_edge()
            if edge_key is None:
                p.delivered = True; to_remove.append(p)
                self.delivered_packets.append(p); continue
            edge = self.edges.get(edge_key)
            move = speed
            if edge:
                util = edge.utilization()
                move = speed * max(0.1, 1 - 0.7 * util)
                p.total_delay += (1 - move / speed) * 0.1
            p.progress += move
            if p.progress >= 1.0:
                p.progress = 0.0
                p.edge_index += 1
                if p.edge_index >= len(p.path) - 1:
                    p.delivered = True
                    to_remove.append(p)
                    self.delivered_packets.append(p)
                    self._apply_load(p.path, -1)
        for p in to_remove:
            if p in self.packets: self.packets.remove(p)
        self._decay_loads()
        self._update_delays()
        self._record_metrics()

    def _apply_load(self, path, delta):
        for i in range(len(path) - 1):
            for key in [(path[i], path[i+1]), (path[i+1], path[i])]:
                e = self.edges.get(key)
                if e: e.load = max(0, e.load + delta)

    def _decay_loads(self):
        for e in self.edges.values(): e.load = max(0, e.load * 0.99)

    def _update_delays(self):
        for e in self.edges.values(): e.delay = e.utilization() ** 2 * 5.0

    def _record_metrics(self):
        loads = [e.load for e in self.edges.values() if e.src < e.dst]
        if not loads: return
        avg = sum(loads) / len(loads)
        var = (sum((l - avg)**2 for l in loads) / len(loads)) ** 0.5
        avg_delay = sum(p.total_delay for p in self.delivered_packets[-20:]) / max(1, len(self.delivered_packets[-20:]))
        self.metrics_history.append({
            "tick": self.tick,
            "avg_load": round(avg, 3),
            "load_variance": round(var, 3),
            "active_packets": len(self.packets),
            "delivered": len(self.delivered_packets),
            "avg_delay": round(avg_delay, 3)
        })
        if len(self.metrics_history) > 100: self.metrics_history.pop(0)

    def to_dict(self):
        edges_out, seen = [], set()
        for (s, d), e in self.edges.items():
            key = (min(s,d), max(s,d))
            if key not in seen:
                seen.add(key)
                edges_out.append({"src":s,"dst":d,"weight":e.weight,
                    "load":round(e.load,2),"delay":round(e.delay,3),
                    "utilization":round(e.utilization(),3),"capacity":e.capacity,
                    "dynamic_cost":round(e.dynamic_cost(self.alpha,self.beta),3)})
        packets_out = []
        for p in self.packets:
            ce = p.current_edge()
            packets_out.append({"id":p.id,"src":p.src,"dst":p.dst,"path":p.path,
                "progress":round(p.progress,3),"edge_index":p.edge_index,
                "current_edge":list(ce) if ce else None,
                "algorithm":p.algorithm,"total_delay":round(p.total_delay,3)})
        return {"nodes":[{"id":k,**v} for k,v in self.nodes.items()],
                "edges":edges_out,"packets":packets_out,"tick":self.tick,
                "delivered":len(self.delivered_packets),
                "alpha":self.alpha,"beta":self.beta,
                "metrics_history":self.metrics_history[-50:]}

# ── Topology presets ────────────────────────────────────────────────
def build_preset(name):
    net = Network()
    random.seed(42)
    if name == "grid":   _build_grid(net, 4, 4)
    elif name == "ring": _build_ring(net, 8)
    elif name == "star": _build_star(net, 8)
    else:                _build_random(net, 14, 22)
    return net

def _build_grid(net, rows, cols):
    iid = 0
    for r in range(rows):
        for c in range(cols):
            net.add_node(iid, x=100+c*180, y=80+r*140); iid += 1
    for r in range(rows):
        for c in range(cols):
            n = r*cols+c
            if c+1 < cols: net.add_edge(n, n+1, round(random.uniform(1,5),1))
            if r+1 < rows: net.add_edge(n, n+cols, round(random.uniform(1,5),1))

def _build_ring(net, n):
    cx,cy,r = 400,300,220
    for i in range(n):
        a = 2*math.pi*i/n
        net.add_node(i, x=cx+r*math.cos(a), y=cy+r*math.sin(a))
    for i in range(n):
        net.add_edge(i, (i+1)%n, round(random.uniform(1,4),1))
    for i in range(0, n, n//3):
        net.add_edge(i, (i+n//2)%n, round(random.uniform(2,6),1))

def _build_star(net, spokes):
    net.add_node(0, x=400, y=300)
    for i in range(1, spokes+1):
        a = 2*math.pi*(i-1)/spokes
        net.add_node(i, x=400+220*math.cos(a), y=300+220*math.sin(a))
        net.add_edge(0, i, round(random.uniform(1,4),1))
        net.add_edge(i, (i%spokes)+1, round(random.uniform(2,6),1))

def _build_random(net, n, edges):
    for i in range(n):
        net.add_node(i, x=random.uniform(80,720), y=random.uniform(60,540))
    added = set()
    ids = list(range(n)); random.shuffle(ids)
    for i in range(len(ids)-1):
        a,b = ids[i],ids[i+1]
        k = (min(a,b),max(a,b))
        if k not in added: net.add_edge(a,b,round(random.uniform(1,6),1)); added.add(k)
    att = 0
    while len(added) < edges and att < 1000:
        a,b = random.sample(list(net.nodes.keys()),2)
        k = (min(a,b),max(a,b))
        if k not in added: net.add_edge(a,b,round(random.uniform(1,6),1)); added.add(k)
        att += 1

# ── Flask app ────────────────────────────────────────────────────────
from flask import Flask, jsonify, request, Response

app = Flask(__name__)
net = build_preset("grid")
sim_lock = threading.Lock()
sim_running = False
sim_speed = 0.05
sim_algorithm = "cara"
auto_traffic = True
auto_interval = 40
tick_count = [0]

def sim_loop():
    global sim_running
    while sim_running:
        with sim_lock:
            tick_count[0] += 1
            if auto_traffic and tick_count[0] % auto_interval == 0:
                net.inject_random_traffic(count=random.randint(1,3), algorithm=sim_algorithm)
            net.step(speed=sim_speed)
        time.sleep(0.05)

@app.route("/")
def index():
    return Response(HTML_PAGE, mimetype="text/html")

@app.route("/api/state")
def get_state():
    with sim_lock:
        return jsonify(net.to_dict())

@app.route("/api/start", methods=["POST"])
def start():
    global sim_running
    if not sim_running:
        sim_running = True
        threading.Thread(target=sim_loop, daemon=True).start()
    return jsonify({"status": "running"})

@app.route("/api/stop", methods=["POST"])
def stop():
    global sim_running
    sim_running = False
    return jsonify({"status": "stopped"})

@app.route("/api/reset", methods=["POST"])
def reset():
    global net, sim_running
    topo = request.json.get("topology", "grid")
    was = sim_running; sim_running = False; time.sleep(0.12)
    with sim_lock: net = build_preset(topo)
    if was:
        sim_running = True
        threading.Thread(target=sim_loop, daemon=True).start()
    return jsonify({"status": "reset", "topology": topo})

@app.route("/api/inject", methods=["POST"])
def inject():
    data = request.json or {}
    count = data.get("count", 5)
    algo  = data.get("algorithm", sim_algorithm)
    with sim_lock: net.inject_random_traffic(count=count, algorithm=algo)
    return jsonify({"status": "injected", "count": count})

@app.route("/api/inject_pair", methods=["POST"])
def inject_pair():
    data = request.json or {}
    src, dst = data.get("src"), data.get("dst")
    algo = data.get("algorithm", sim_algorithm)
    if src is None or dst is None:
        return jsonify({"error": "need src and dst"}), 400
    with sim_lock:
        p = net.inject_packet(int(src), int(dst), algo)
    if p: return jsonify({"status": "ok", "path": p.path})
    return jsonify({"error": "no path"}), 400

@app.route("/api/params", methods=["POST"])
def set_params():
    global sim_speed, sim_algorithm, auto_traffic, auto_interval
    data = request.json or {}
    with sim_lock:
        if "alpha" in data:         net.alpha = float(data["alpha"])
        if "beta" in data:          net.beta  = float(data["beta"])
        if "speed" in data:         sim_speed = float(data["speed"])
        if "algorithm" in data:     sim_algorithm = data["algorithm"]
        if "auto_traffic" in data:  auto_traffic = bool(data["auto_traffic"])
        if "auto_interval" in data: auto_interval = max(5, int(data["auto_interval"]))
    return jsonify({"status": "ok"})

# ── Embedded HTML ─────────────────────────────────────────────────────
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>CARA — Congestion-Aware Routing Algorithm</title>
<link href="https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Rajdhani:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{
  --bg:#080c14;--panel:#0d1525;--border:#1a2f4e;
  --accent:#00d4ff;--accent2:#ff6b2b;--accent3:#39ff14;
  --low:#39ff14;--mid:#ffcc00;--high:#ff3333;
  --text:#c8dff0;--muted:#4a6a8a;--cara:#00d4ff;--base:#ff6b2b;
}
*{box-sizing:border-box;margin:0;padding:0;}
body{
  background:var(--bg);color:var(--text);
  font-family:'Rajdhani',sans-serif;font-size:14px;
  height:100vh;overflow:hidden;display:flex;flex-direction:column;
}
body::after{
  content:'';position:fixed;inset:0;pointer-events:none;z-index:1000;
  background:repeating-linear-gradient(0deg,transparent,transparent 2px,rgba(0,212,255,.012) 2px,rgba(0,212,255,.012) 4px);
}
header{
  display:flex;align-items:center;justify-content:space-between;
  padding:8px 20px;background:var(--panel);border-bottom:1px solid var(--border);flex-shrink:0;
}
.logo{display:flex;align-items:center;gap:12px;}
.logo-icon{width:36px;height:36px;}
.logo-icon svg{width:100%;height:100%;}
h1{
  font-family:'Share Tech Mono',monospace;font-size:20px;
  color:var(--accent);letter-spacing:3px;text-shadow:0 0 20px rgba(0,212,255,.5);
}
h1 span{color:var(--muted);font-size:11px;display:block;letter-spacing:1px;margin-top:-2px;}
.header-stats{display:flex;gap:20px;align-items:center;}
.hstat{text-align:center;font-family:'Share Tech Mono',monospace;}
.hstat-val{font-size:20px;color:var(--accent);text-shadow:0 0 10px rgba(0,212,255,.4);display:block;}
.hstat-label{font-size:9px;color:var(--muted);letter-spacing:1px;}
.status-dot{width:8px;height:8px;border-radius:50%;background:var(--muted);display:inline-block;margin-right:6px;transition:background .3s;}
.status-dot.running{background:var(--accent3);box-shadow:0 0 8px var(--accent3);}
.main{display:flex;flex:1;overflow:hidden;}

/* Sidebar */
.sidebar{
  width:230px;background:var(--panel);border-right:1px solid var(--border);
  display:flex;flex-direction:column;flex-shrink:0;overflow-y:auto;
}
.sidebar::-webkit-scrollbar{width:3px;}
.sidebar::-webkit-scrollbar-thumb{background:var(--border);}
.section{padding:10px 12px;border-bottom:1px solid var(--border);}
.section-title{
  font-family:'Share Tech Mono',monospace;font-size:10px;color:var(--accent);
  letter-spacing:2px;margin-bottom:8px;display:flex;align-items:center;gap:6px;
}
.section-title::before{content:'';width:3px;height:12px;background:var(--accent);box-shadow:0 0 6px var(--accent);flex-shrink:0;}
.btn{
  background:transparent;border:1px solid var(--border);color:var(--text);
  padding:6px 10px;font-family:'Rajdhani',sans-serif;font-weight:600;font-size:13px;
  cursor:pointer;width:100%;margin-bottom:4px;text-align:left;transition:all .2s;
  letter-spacing:.5px;position:relative;overflow:hidden;
}
.btn::before{content:'';position:absolute;left:0;top:0;bottom:0;width:2px;background:var(--accent);opacity:0;transition:opacity .2s;}
.btn:hover{background:rgba(0,212,255,.05);border-color:var(--accent);color:var(--accent);}
.btn:hover::before{opacity:1;}
.btn.active{background:rgba(0,212,255,.1);border-color:var(--accent);color:var(--accent);}
.btn.active::before{opacity:1;}
.btn.danger{border-color:#ff3333;color:#ff6666;}
.btn.danger:hover{background:rgba(255,51,51,.1);color:#ff3333;}
.btn.success{border-color:var(--accent3);color:var(--accent3);}
.topo-grid{display:grid;grid-template-columns:1fr 1fr;gap:4px;}
.topo-btn{font-size:11px;text-align:center;padding:5px 4px;}
label{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;font-size:12px;color:var(--muted);}
label span{font-family:'Share Tech Mono',monospace;color:var(--accent);font-size:11px;}
input[type=range]{width:100%;appearance:none;height:3px;background:var(--border);outline:none;margin:2px 0 7px;cursor:pointer;}
input[type=range]::-webkit-slider-thumb{appearance:none;width:11px;height:11px;border-radius:50%;background:var(--accent);box-shadow:0 0 6px var(--accent);}
.algo-toggle{display:flex;gap:4px;}
.algo-btn{flex:1;font-size:11px;text-align:center;padding:6px 4px;font-weight:700;letter-spacing:1px;}
.algo-btn.cara-btn{border-color:var(--cara);color:var(--cara);}
.algo-btn.cara-btn.active{background:rgba(0,212,255,.15);}
.algo-btn.base-btn{border-color:var(--base);color:var(--base);}
.algo-btn.base-btn.active{background:rgba(255,107,43,.15);}
.toggle-row{display:flex;justify-content:space-between;align-items:center;margin-top:5px;}
.toggle{width:34px;height:17px;background:var(--border);border-radius:9px;position:relative;cursor:pointer;transition:background .2s;}
.toggle.on{background:var(--accent);}
.toggle::after{content:'';position:absolute;top:2.5px;left:2.5px;width:12px;height:12px;border-radius:50%;background:#fff;transition:transform .2s;}
.toggle.on::after{transform:translateX(17px);}

/* Canvas */
.canvas-wrap{
  flex:1;position:relative;overflow:hidden;
  background:radial-gradient(ellipse 60% 50% at 50% 50%,rgba(0,40,65,.3) 0%,transparent 70%),var(--bg);
}
canvas{position:absolute;inset:0;width:100%;height:100%;}
.canvas-overlay{position:absolute;top:10px;left:10px;pointer-events:none;font-family:'Share Tech Mono',monospace;font-size:10px;color:var(--muted);}
.canvas-overlay div{margin-bottom:2px;}
.tooltip{
  position:fixed;background:rgba(10,18,32,.96);border:1px solid var(--accent);
  padding:8px 12px;font-family:'Share Tech Mono',monospace;font-size:11px;
  pointer-events:none;display:none;box-shadow:0 0 20px rgba(0,212,255,.2);z-index:999;
  max-width:200px;
}
.tooltip.visible{display:block;}
.tooltip-title{color:var(--accent);margin-bottom:4px;font-size:10px;letter-spacing:1px;}
.tooltip-row{color:var(--text);margin:1px 0;font-size:10px;}
.tooltip-row span{color:var(--accent3);}

/* Metrics panel */
.metrics-panel{
  width:250px;background:var(--panel);border-left:1px solid var(--border);
  display:flex;flex-direction:column;flex-shrink:0;overflow-y:auto;
}
.metrics-panel::-webkit-scrollbar{width:3px;}
.metrics-panel::-webkit-scrollbar-thumb{background:var(--border);}
.metric-card{padding:9px 12px;border-bottom:1px solid var(--border);}
.metric-label{font-size:9px;color:var(--muted);letter-spacing:1px;margin-bottom:2px;}
.metric-val{font-family:'Share Tech Mono',monospace;font-size:22px;color:var(--accent);text-shadow:0 0 10px rgba(0,212,255,.3);}
.metric-val.warn{color:var(--mid);}
.metric-val.danger{color:var(--high);}
.mini-chart{width:100%;height:55px;position:relative;}
.mini-chart canvas{position:relative;width:100%;height:100%;}
.legend{display:flex;gap:12px;padding:8px 12px;border-bottom:1px solid var(--border);}
.legend-item{display:flex;align-items:center;gap:5px;font-size:11px;color:var(--muted);}
.legend-dot{width:8px;height:8px;border-radius:50%;flex-shrink:0;}
.path-info{padding:9px 12px;border-bottom:1px solid var(--border);font-family:'Share Tech Mono',monospace;font-size:11px;}
.path-info-title{color:var(--accent);margin-bottom:5px;font-size:9px;letter-spacing:1px;}
.path-nodes{display:flex;flex-wrap:wrap;gap:3px;margin-bottom:5px;}
.path-node{background:rgba(0,212,255,.1);border:1px solid rgba(0,212,255,.3);color:var(--accent);padding:2px 5px;font-size:10px;}
.path-node.arrow{background:none;border:none;color:var(--muted);}
.comparison-section{padding:9px 12px;border-bottom:1px solid var(--border);}
.comp-row{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;font-size:11px;}
.comp-label{color:var(--muted);font-size:10px;}
.comp-bar{height:4px;border-radius:2px;flex:1;margin:0 8px;}
</style>
</head>
<body>
<header>
  <div class="logo">
    <div class="logo-icon">
      <svg viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg">
        <circle cx="18" cy="18" r="17" stroke="#00d4ff" stroke-width="1.5" stroke-dasharray="4 2"/>
        <circle cx="18" cy="18" r="4" fill="#00d4ff" opacity=".8"/>
        <line x1="18" y1="5" x2="18" y2="14" stroke="#00d4ff" stroke-width="1.5"/>
        <line x1="18" y1="22" x2="18" y2="31" stroke="#00d4ff" stroke-width="1.5"/>
        <line x1="5" y1="18" x2="14" y2="18" stroke="#00d4ff" stroke-width="1.5"/>
        <line x1="22" y1="18" x2="31" y2="18" stroke="#00d4ff" stroke-width="1.5"/>
        <line x1="9.1" y1="9.1" x2="15.2" y2="15.2" stroke="#00d4ff" stroke-width="1"/>
        <line x1="20.8" y1="20.8" x2="26.9" y2="26.9" stroke="#00d4ff" stroke-width="1"/>
      </svg>
    </div>
    <div>
      <h1>CARA<span>Congestion-Aware Routing Algorithm — DAA Lab Simulator</span></h1>
    </div>
  </div>
  <div class="header-stats">
    <div class="hstat"><span class="hstat-val" id="hstat-tick">0</span><span class="hstat-label">TICK</span></div>
    <div class="hstat"><span class="hstat-val" id="hstat-active">0</span><span class="hstat-label">ACTIVE</span></div>
    <div class="hstat"><span class="hstat-val" id="hstat-delivered">0</span><span class="hstat-label">DELIVERED</span></div>
    <div class="hstat"><span class="hstat-val" id="hstat-delay">0.000</span><span class="hstat-label">AVG DELAY</span></div>
    <div style="display:flex;align-items:center;gap:8px;font-family:'Share Tech Mono',monospace;font-size:11px;">
      <span class="status-dot" id="status-dot"></span>
      <span id="status-text" style="color:var(--muted);">IDLE</span>
    </div>
  </div>
</header>

<div class="main">
  <!-- SIDEBAR -->
  <div class="sidebar">
    <div class="section">
      <div class="section-title">SIMULATION</div>
      <button class="btn success" onclick="startSim()">▶ START</button>
      <button class="btn danger" onclick="stopSim()">■ STOP</button>
      <button class="btn" onclick="injectTraffic(5)">⚡ INJECT × 5</button>
      <button class="btn" onclick="injectTraffic(20)">⚡⚡ INJECT × 20</button>
    </div>
    <div class="section">
      <div class="section-title">TOPOLOGY</div>
      <div class="topo-grid">
        <button class="btn topo-btn" onclick="resetTopo('grid')">GRID 4×4</button>
        <button class="btn topo-btn" onclick="resetTopo('ring')">RING</button>
        <button class="btn topo-btn" onclick="resetTopo('star')">STAR</button>
        <button class="btn topo-btn" onclick="resetTopo('random')">RANDOM</button>
      </div>
    </div>
    <div class="section">
      <div class="section-title">ALGORITHM</div>
      <div class="algo-toggle">
        <button class="btn algo-btn cara-btn active" id="algo-cara" onclick="setAlgo('cara')">CARA</button>
        <button class="btn algo-btn base-btn" id="algo-base" onclick="setAlgo('base')">OSPF</button>
      </div>
      <div style="margin-top:7px;font-size:11px;color:var(--muted);line-height:1.6;" id="algo-desc">
        Dynamic cost: <span style="color:var(--accent);font-family:'Share Tech Mono',monospace;">w + αL + βD</span><br/>Adapts to live congestion.
      </div>
    </div>
    <div class="section">
      <div class="section-title">CARA PARAMS</div>
      <label>Alpha (α) — load weight <span id="lbl-alpha">1.5</span></label>
      <input type="range" min="0" max="5" step="0.1" value="1.5" oninput="setParam('alpha',this.value,'lbl-alpha')"/>
      <label>Beta (β) — delay weight <span id="lbl-beta">1.0</span></label>
      <input type="range" min="0" max="5" step="0.1" value="1.0" oninput="setParam('beta',this.value,'lbl-beta')"/>
    </div>
    <div class="section">
      <div class="section-title">SPEED &amp; TRAFFIC</div>
      <label>Packet Speed <span id="lbl-speed">0.05</span></label>
      <input type="range" min="0.01" max="0.2" step="0.01" value="0.05" oninput="setParam('speed',this.value,'lbl-speed')"/>
      <label>Auto-Inject Every <span id="lbl-interval">40</span> ticks</label>
      <input type="range" min="5" max="120" step="5" value="40" oninput="setAutoInterval(this.value)"/>
      <div class="toggle-row">
        <span style="font-size:12px;color:var(--muted);">Auto Traffic</span>
        <div class="toggle on" id="toggle-auto" onclick="toggleAuto()"></div>
      </div>
    </div>
    <div class="section">
      <div class="section-title">CONGESTION SCALE</div>
      <div style="height:8px;border-radius:2px;background:linear-gradient(to right,var(--low),var(--mid),var(--high));margin-bottom:5px;"></div>
      <div style="display:flex;justify-content:space-between;font-size:10px;color:var(--muted);font-family:'Share Tech Mono',monospace;">
        <span>LOW (0%)</span><span>MED (50%)</span><span>HIGH (100%)</span>
      </div>
    </div>
    <div class="section">
      <div class="section-title">HOW TO USE</div>
      <div style="font-size:11px;color:var(--muted);line-height:1.8;">
        • <b style="color:var(--text)">Click node</b> → select source<br/>
        • <b style="color:var(--text)">Click 2nd node</b> → inject packet<br/>
        • <b style="color:var(--text)">Hover edge/node</b> → live stats<br/>
        • <b style="color:var(--text)">Edge label</b>: weight|dyn-cost
      </div>
    </div>
  </div>

  <!-- CANVAS -->
  <div class="canvas-wrap" id="canvas-wrap">
    <canvas id="main-canvas"></canvas>
    <div class="canvas-overlay">
      <div id="overlay-algo" style="color:var(--accent);font-size:11px;letter-spacing:1px;">MODE: CARA</div>
      <div id="overlay-nodes" style="margin-top:3px;">NODES: —</div>
      <div id="overlay-edges">EDGES: —</div>
    </div>
    <div class="tooltip" id="tooltip">
      <div class="tooltip-title" id="tt-title"></div>
      <div class="tooltip-row" id="tt-row1"></div>
      <div class="tooltip-row" id="tt-row2"></div>
      <div class="tooltip-row" id="tt-row3"></div>
    </div>
  </div>

  <!-- METRICS PANEL -->
  <div class="metrics-panel">
    <div class="section"><div class="section-title">LIVE METRICS</div></div>
    <div class="metric-card"><div class="metric-label">AVERAGE LINK LOAD</div><div class="metric-val" id="m-avg-load">0.000</div></div>
    <div class="metric-card"><div class="metric-label">LOAD VARIANCE σ (balance)</div><div class="metric-val" id="m-load-var">0.000</div></div>
    <div class="metric-card"><div class="metric-label">AVG END-TO-END DELAY</div><div class="metric-val" id="m-delay">0.000</div></div>
    <div class="metric-card"><div class="metric-label">DELIVERED PACKETS</div><div class="metric-val" id="m-delivered" style="color:var(--accent3)">0</div></div>
    <div class="metric-card"><div class="metric-label">ACTIVE PACKETS IN FLIGHT</div><div class="metric-val" id="m-active">0</div></div>
    <div class="section"><div class="section-title">LOAD HISTORY</div><div class="mini-chart"><canvas id="chart-load"></canvas></div></div>
    <div class="section"><div class="section-title">DELAY HISTORY</div><div class="mini-chart"><canvas id="chart-delay"></canvas></div></div>
    <div class="section"><div class="section-title">VARIANCE HISTORY</div><div class="mini-chart"><canvas id="chart-var"></canvas></div></div>
    <div class="path-info" id="path-info-panel">
      <div class="path-info-title">SELECTED PATH</div>
      <div id="path-nodes-display" style="color:var(--muted);font-size:10px;">Click two nodes to route a packet</div>
    </div>
    <div class="legend">
      <div class="legend-item"><div class="legend-dot" style="background:var(--cara)"></div>CARA packets</div>
      <div class="legend-item"><div class="legend-dot" style="background:var(--base)"></div>OSPF packets</div>
    </div>
    <div class="section" style="font-size:10px;color:var(--muted);line-height:1.7;">
      <div class="section-title">ALGORITHM INFO</div>
      <b style="color:var(--text)">CARA cost:</b> w + αL + βD<br/>
      w = static weight<br/>
      L = current load on edge<br/>
      D = queue delay (util²×5)<br/>
      <b style="color:var(--text)">OSPF:</b> static w only<br/>
      <b style="color:var(--text)">Complexity:</b> O(k·E log V)
    </div>
  </div>
</div>

<script>
let state=null,selectedNode=null,currentAlgo='cara',autoOn=true;
const canvas=document.getElementById('main-canvas');
const ctx=canvas.getContext('2d');
const wrap=document.getElementById('canvas-wrap');

function resizeCanvas(){canvas.width=wrap.clientWidth;canvas.height=wrap.clientHeight;}
resizeCanvas();
window.addEventListener('resize',()=>{resizeCanvas();if(state)draw(state);});

// Polling at 20fps
setInterval(async()=>{
  try{
    const r=await fetch('/api/state');
    state=await r.json();
    draw(state);
    updateMetrics(state);
  }catch(e){}
},50);

async function startSim(){
  await fetch('/api/start',{method:'POST'});
  document.getElementById('status-dot').classList.add('running');
  document.getElementById('status-text').textContent='RUNNING';
}
async function stopSim(){
  await fetch('/api/stop',{method:'POST'});
  document.getElementById('status-dot').classList.remove('running');
  document.getElementById('status-text').textContent='STOPPED';
}
async function injectTraffic(n){
  await fetch('/api/inject',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({count:n,algorithm:currentAlgo})});
}
async function resetTopo(name){
  selectedNode=null;
  await fetch('/api/reset',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({topology:name})});
}
function setAlgo(algo){
  currentAlgo=algo;
  document.getElementById('algo-cara').classList.toggle('active',algo==='cara');
  document.getElementById('algo-base').classList.toggle('active',algo==='base');
  document.getElementById('overlay-algo').textContent='MODE: '+algo.toUpperCase();
  document.getElementById('overlay-algo').style.color=algo==='cara'?'var(--cara)':'var(--base)';
  const desc=algo==='cara'
    ?'Dynamic cost: <span style="color:var(--accent);font-family:\'Share Tech Mono\',monospace;">w + αL + βD</span><br/>Adapts to live congestion.'
    :'Static Dijkstra (OSPF-like).<br/>Ignores live congestion.';
  document.getElementById('algo-desc').innerHTML=desc;
  fetch('/api/params',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({algorithm:algo})});
}
function setParam(key,val,lid){
  const v=parseFloat(val);
  document.getElementById(lid).textContent=v.toFixed(key==='speed'?2:1);
  fetch('/api/params',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({[key]:v})});
}
function setAutoInterval(val){
  document.getElementById('lbl-interval').textContent=val;
  fetch('/api/params',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({auto_interval:parseInt(val)})});
}
function toggleAuto(){
  autoOn=!autoOn;
  document.getElementById('toggle-auto').classList.toggle('on',autoOn);
  fetch('/api/params',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({auto_traffic:autoOn})});
}

// ── Drawing ────────────────────────────────────────────────────────
function utilColor(u){
  const r=u<.5?Math.round(u*2*255):255;
  const g=u<.5?220:Math.round((1-(u-.5)*2)*180);
  return `rgb(${r},${g},20)`;
}

function npos(n){
  return{x:n.x*canvas.width/800,y:n.y*canvas.height/600};
}

function draw(s){
  const W=canvas.width,H=canvas.height;
  ctx.clearRect(0,0,W,H);
  // Grid
  ctx.strokeStyle='rgba(26,47,78,0.35)';ctx.lineWidth=1;
  for(let x=0;x<W;x+=40){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,H);ctx.stroke();}
  for(let y=0;y<H;y+=40){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(W,y);ctx.stroke();}
  if(!s)return;
  const nm={};for(const n of s.nodes)nm[n.id]=n;

  // Edges
  for(const e of s.edges){
    const a=nm[e.src],b=nm[e.dst];if(!a||!b)continue;
    const pa=npos(a),pb=npos(b);
    const col=utilColor(e.utilization);
    if(e.utilization>.4){
      ctx.beginPath();ctx.moveTo(pa.x,pa.y);ctx.lineTo(pb.x,pb.y);
      ctx.strokeStyle=`rgba(${col.slice(4,-1)},0.12)`;ctx.lineWidth=9;ctx.stroke();
    }
    ctx.beginPath();ctx.moveTo(pa.x,pa.y);ctx.lineTo(pb.x,pb.y);
    ctx.strokeStyle=col;ctx.lineWidth=1.5+e.utilization*3;ctx.stroke();
    // Label: static weight | dynamic cost
    const mx=(pa.x+pb.x)/2,my=(pa.y+pb.y)/2;
    ctx.fillStyle='rgba(74,106,138,0.85)';
    ctx.font='9px "Share Tech Mono"';ctx.textAlign='center';
    ctx.fillText(`${e.weight}|${e.dynamic_cost}`,mx,my-5);
  }

  // Packets
  for(const p of s.packets){
    if(!p.current_edge)continue;
    const a=nm[p.current_edge[0]],b=nm[p.current_edge[1]];
    if(!a||!b)continue;
    const pa=npos(a),pb=npos(b),t=p.progress;
    const px=pa.x+(pb.x-pa.x)*t,py=pa.y+(pb.y-pa.y)*t;
    const col=p.algorithm==='cara'?'#00d4ff':'#ff6b2b';
    const gcol=p.algorithm==='cara'?'rgba(0,212,255,0.35)':'rgba(255,107,43,0.35)';
    ctx.beginPath();ctx.arc(px,py,7,0,Math.PI*2);ctx.fillStyle=gcol;ctx.fill();
    ctx.beginPath();ctx.arc(px,py,3.5,0,Math.PI*2);ctx.fillStyle=col;ctx.fill();
  }

  // Nodes
  for(const n of s.nodes){
    const p=npos(n);const sel=selectedNode===n.id;
    ctx.beginPath();ctx.arc(p.x,p.y,16,0,Math.PI*2);
    ctx.strokeStyle=sel?'rgba(255,255,255,0.6)':'rgba(0,212,255,0.3)';ctx.lineWidth=sel?2:1;ctx.stroke();
    ctx.beginPath();ctx.arc(p.x,p.y,12,0,Math.PI*2);
    ctx.fillStyle=sel?'rgba(255,255,255,0.12)':'rgba(0,40,70,0.92)';ctx.fill();
    ctx.strokeStyle=sel?'#ffffff':'#00d4ff';ctx.lineWidth=sel?2:1.5;ctx.stroke();
    ctx.fillStyle=sel?'#ffffff':'#00d4ff';
    ctx.font='bold 10px "Share Tech Mono"';ctx.textAlign='center';ctx.textBaseline='middle';
    ctx.fillText(n.label,p.x,p.y);
  }
  document.getElementById('overlay-nodes').textContent=`NODES: ${s.nodes.length}`;
  document.getElementById('overlay-edges').textContent=`EDGES: ${s.edges.length}`;
}

// ── Metrics ──────────────────────────────────────────────────────
const cd={load:[],delay:[],variance:[]};
function updateMetrics(s){
  if(!s)return;
  const mh=s.metrics_history,latest=mh.length?mh[mh.length-1]:null;
  document.getElementById('hstat-tick').textContent=s.tick;
  document.getElementById('hstat-active').textContent=s.packets.length;
  document.getElementById('hstat-delivered').textContent=s.delivered;
  document.getElementById('m-active').textContent=s.packets.length;
  document.getElementById('m-delivered').textContent=s.delivered;
  if(latest){
    document.getElementById('hstat-delay').textContent=latest.avg_delay.toFixed(3);
    document.getElementById('m-avg-load').textContent=latest.avg_load.toFixed(3);
    document.getElementById('m-delay').textContent=latest.avg_delay.toFixed(3);
    const lv=latest.load_variance;
    document.getElementById('m-load-var').textContent=lv.toFixed(3);
    document.getElementById('m-load-var').className='metric-val'+(lv>3?' danger':lv>1.5?' warn':'');
    cd.load.push(latest.avg_load);cd.delay.push(latest.avg_delay);cd.variance.push(lv);
    if(cd.load.length>50)cd.load.shift();
    if(cd.delay.length>50)cd.delay.shift();
    if(cd.variance.length>50)cd.variance.shift();
    drawChart('chart-load',cd.load,'#00d4ff');
    drawChart('chart-delay',cd.delay,'#ffcc00');
    drawChart('chart-var',cd.variance,'#ff6b2b');
  }
}

function drawChart(id,data,color){
  const c=document.getElementById(id);
  if(!c)return;
  const par=c.parentElement;
  c.width=par.clientWidth;c.height=par.clientHeight;
  const cx=c.getContext('2d'),W=c.width,H=c.height;
  cx.clearRect(0,0,W,H);
  if(data.length<2)return;
  const mx=Math.max(...data,.001);
  const grad=cx.createLinearGradient(0,0,0,H);
  grad.addColorStop(0,color+'55');grad.addColorStop(1,color+'00');
  cx.beginPath();cx.moveTo(0,H);
  for(let i=0;i<data.length;i++){
    const x=(i/(data.length-1))*W,y=H-(data[i]/mx)*H*.88;
    cx.lineTo(x,y);
  }
  cx.lineTo(W,H);cx.closePath();cx.fillStyle=grad;cx.fill();
  cx.beginPath();
  for(let i=0;i<data.length;i++){
    const x=(i/(data.length-1))*W,y=H-(data[i]/mx)*H*.88;
    i===0?cx.moveTo(x,y):cx.lineTo(x,y);
  }
  cx.strokeStyle=color;cx.lineWidth=1.5;cx.stroke();
  cx.fillStyle=color;cx.font='9px "Share Tech Mono"';cx.textAlign='right';
  cx.fillText(data[data.length-1].toFixed(3),W-2,10);
}

// ── Mouse ──────────────────────────────────────────────────────────
const tooltip=document.getElementById('tooltip');
function getNodeAt(mx,my){
  if(!state)return null;
  for(const n of state.nodes){
    const p=npos(n),dx=p.x-mx,dy=p.y-my;
    if(Math.sqrt(dx*dx+dy*dy)<18)return n;
  }return null;
}
function getEdgeAt(mx,my){
  if(!state)return null;
  const nm={};for(const n of state.nodes)nm[n.id]=n;
  for(const e of state.edges){
    const a=nm[e.src],b=nm[e.dst];if(!a||!b)continue;
    const pa=npos(a),pb=npos(b);
    const len2=(pb.x-pa.x)**2+(pb.y-pa.y)**2;if(!len2)continue;
    let t=((mx-pa.x)*(pb.x-pa.x)+(my-pa.y)*(pb.y-pa.y))/len2;
    t=Math.max(0,Math.min(1,t));
    const nx=pa.x+t*(pb.x-pa.x),ny=pa.y+t*(pb.y-pa.y);
    if(Math.sqrt((mx-nx)**2+(my-ny)**2)<9)return e;
  }return null;
}
canvas.addEventListener('mousemove',e=>{
  const r=canvas.getBoundingClientRect();
  const mx=e.clientX-r.left,my=e.clientY-r.top;
  const node=getNodeAt(mx,my);
  if(node){
    tooltip.className='tooltip visible';
    tooltip.style.left=(e.clientX+14)+'px';tooltip.style.top=(e.clientY-20)+'px';
    document.getElementById('tt-title').textContent=`NODE ${node.id}`;
    document.getElementById('tt-row1').innerHTML=`ID: <span>${node.id}</span> | LABEL: <span>${node.label}</span>`;
    document.getElementById('tt-row2').innerHTML=`COORD: <span>(${Math.round(node.x)}, ${Math.round(node.y)})</span>`;
    document.getElementById('tt-row3').textContent='';
    return;
  }
  const edge=getEdgeAt(mx,my);
  if(edge){
    tooltip.className='tooltip visible';
    tooltip.style.left=(e.clientX+14)+'px';tooltip.style.top=(e.clientY-20)+'px';
    document.getElementById('tt-title').textContent=`LINK ${edge.src} ↔ ${edge.dst}`;
    document.getElementById('tt-row1').innerHTML=`WEIGHT: <span>${edge.weight}</span>  DYN-COST: <span>${edge.dynamic_cost}</span>`;
    document.getElementById('tt-row2').innerHTML=`LOAD: <span>${edge.load}</span>  DELAY: <span>${edge.delay}</span>`;
    document.getElementById('tt-row3').innerHTML=`UTILIZATION: <span>${(edge.utilization*100).toFixed(1)}%</span>  CAP: <span>${edge.capacity}</span>`;
    return;
  }
  tooltip.className='tooltip';
});
canvas.addEventListener('mouseleave',()=>tooltip.className='tooltip');
canvas.addEventListener('click',async e=>{
  const r=canvas.getBoundingClientRect();
  const node=getNodeAt(e.clientX-r.left,e.clientY-r.top);
  if(!node){selectedNode=null;updatePathDisplay(null);return;}
  if(selectedNode===null||selectedNode===node.id){
    selectedNode=node.id;updatePathDisplay(null);return;
  }
  const src=selectedNode,dst=node.id;selectedNode=null;
  const resp=await fetch('/api/inject_pair',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({src,dst,algorithm:currentAlgo})});
  const d=await resp.json();
  updatePathDisplay(d.path||null,src,dst,d.error);
});

function updatePathDisplay(path,src,dst,err){
  const el=document.getElementById('path-nodes-display');
  if(err){
    el.innerHTML=`<span style="color:var(--high)">No path found</span>`;return;
  }
  if(!path&&selectedNode!==null){
    el.innerHTML=`<span style="color:var(--accent)">Node ${selectedNode} selected — click destination</span>`;return;
  }
  if(!path){
    el.innerHTML='<span style="color:var(--muted)">Click two nodes to route a packet</span>';return;
  }
  let html='<div class="path-nodes">';
  for(let i=0;i<path.length;i++){
    html+=`<span class="path-node">${path[i]}</span>`;
    if(i<path.length-1)html+=`<span class="path-node arrow">→</span>`;
  }
  html+=`</div><span style="color:var(--muted);font-size:10px;">${path.length-1} hops | algo: ${currentAlgo.toUpperCase()}</span>`;
  el.innerHTML=html;
}

// Auto-start
startSim();
</script>
</body>
</html>"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    print(f"""
╔══════════════════════════════════════════════════════════════════╗
║  CARA — Congestion-Aware Routing Algorithm                       ║
╠══════════════════════════════════════════════════════════════════╣
║  Starting simulation server...                                   ║
║  Open your browser at: http://localhost:{port}                     ║
║  Press Ctrl+C to stop                                           ║
╚══════════════════════════════════════════════════════════════════╝
""")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
