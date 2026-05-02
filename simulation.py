"""
CARA — Congestion-Aware Routing Algorithm
Core simulation engine
"""

import heapq
import random
import math
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Edge:
    src: int
    dst: int
    weight: float
    load: float = 0.0
    delay: float = 0.0
    capacity: float = 10.0

    def dynamic_cost(self, alpha: float, beta: float) -> float:
        return self.weight + alpha * self.load + beta * self.delay

    def utilization(self) -> float:
        return min(self.load / self.capacity, 1.0)


@dataclass
class Packet:
    id: int
    src: int
    dst: int
    path: list
    progress: float = 0.0          # 0.0–1.0 along current edge
    edge_index: int = 0            # which edge in path we're on
    delivered: bool = False
    dropped: bool = False
    total_delay: float = 0.0
    algorithm: str = "base"

    def current_edge(self):
        if self.edge_index < len(self.path) - 1:
            return (self.path[self.edge_index], self.path[self.edge_index + 1])
        return None


class Network:
    def __init__(self):
        self.nodes: dict[int, dict] = {}       # id -> {x, y, label}
        self.edges: dict[tuple, Edge] = {}     # (src, dst) -> Edge (undirected stored both ways)
        self.packets: list[Packet] = []
        self.delivered_packets: list[Packet] = []
        self.packet_counter = 0
        self.tick = 0

        # CARA params
        self.alpha = 1.5
        self.beta = 1.0

        # Metrics history
        self.metrics_history = []

    # ── Graph construction ──────────────────────────────────────────

    def add_node(self, node_id: int, x: float, y: float, label: str = ""):
        self.nodes[node_id] = {"x": x, "y": y, "label": label or str(node_id)}

    def add_edge(self, src: int, dst: int, weight: float, capacity: float = 10.0):
        e = Edge(src, dst, weight, capacity=capacity)
        self.edges[(src, dst)] = e
        self.edges[(dst, src)] = Edge(dst, src, weight, capacity=capacity)

    def remove_edge(self, src: int, dst: int):
        self.edges.pop((src, dst), None)
        self.edges.pop((dst, src), None)

    def neighbors(self, node: int):
        return [dst for (s, dst) in self.edges if s == node]

    # ── Routing algorithms ──────────────────────────────────────────

    def dijkstra_static(self, src: int, dst: int) -> Optional[list]:
        """OSPF-like: static weights only."""
        return self._dijkstra(src, dst, use_dynamic=False)

    def dijkstra_cara(self, src: int, dst: int) -> Optional[list]:
        """CARA: dynamic cost = w + αL + βD."""
        return self._dijkstra(src, dst, use_dynamic=True)

    def _dijkstra(self, src: int, dst: int, use_dynamic: bool) -> Optional[list]:
        dist = {n: math.inf for n in self.nodes}
        prev = {n: None for n in self.nodes}
        dist[src] = 0
        pq = [(0, src)]

        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]:
                continue
            if u == dst:
                break
            for v in self.neighbors(u):
                edge = self.edges.get((u, v))
                if edge is None:
                    continue
                cost = edge.dynamic_cost(self.alpha, self.beta) if use_dynamic else edge.weight
                nd = dist[u] + cost
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))

        if dist[dst] == math.inf:
            return None
        path = []
        cur = dst
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return path

    # ── Traffic generation ──────────────────────────────────────────

    def inject_packet(self, src: int, dst: int, algorithm: str = "cara") -> Optional[Packet]:
        if src == dst or src not in self.nodes or dst not in self.nodes:
            return None
        if algorithm == "base":
            path = self.dijkstra_static(src, dst)
        else:
            path = self.dijkstra_cara(src, dst)

        if not path:
            return None

        p = Packet(
            id=self.packet_counter,
            src=src,
            dst=dst,
            path=path,
            algorithm=algorithm
        )
        self.packet_counter += 1
        self.packets.append(p)
        self._apply_load(path, +1)
        return p

    def inject_random_traffic(self, count: int = 5, algorithm: str = "cara"):
        node_ids = list(self.nodes.keys())
        if len(node_ids) < 2:
            return
        for _ in range(count):
            s, d = random.sample(node_ids, 2)
            self.inject_packet(s, d, algorithm)

    # ── Simulation step ─────────────────────────────────────────────

    def step(self, speed: float = 0.05):
        """Advance simulation by one tick."""
        self.tick += 1
        to_remove = []

        for p in self.packets:
            if p.delivered or p.dropped:
                to_remove.append(p)
                continue

            edge_key = p.current_edge()
            if edge_key is None:
                p.delivered = True
                to_remove.append(p)
                self.delivered_packets.append(p)
                continue

            edge = self.edges.get(edge_key)
            move_speed = speed
            if edge:
                # Congestion slows movement
                util = edge.utilization()
                move_speed = speed * max(0.1, 1 - 0.7 * util)
                p.total_delay += (1 - move_speed / speed) * 0.1

            p.progress += move_speed

            if p.progress >= 1.0:
                p.progress = 0.0
                p.edge_index += 1
                if p.edge_index >= len(p.path) - 1:
                    p.delivered = True
                    to_remove.append(p)
                    self.delivered_packets.append(p)
                    self._apply_load(p.path, -1)

        # Remove finished
        for p in to_remove:
            if p in self.packets:
                self.packets.remove(p)

        # Update congestion with natural decay
        self._decay_loads()
        self._update_delays()
        self._record_metrics()

    def _apply_load(self, path: list, delta: int):
        for i in range(len(path) - 1):
            e1 = self.edges.get((path[i], path[i+1]))
            e2 = self.edges.get((path[i+1], path[i]))
            if e1: e1.load = max(0, e1.load + delta)
            if e2: e2.load = max(0, e2.load + delta)

    def _decay_loads(self):
        for e in self.edges.values():
            e.load = max(0, e.load * 0.99)

    def _update_delays(self):
        for e in self.edges.values():
            util = e.utilization()
            # Queuing delay model: increases sharply at high utilization
            e.delay = util ** 2 * 5.0

    def _record_metrics(self):
        loads = [e.load for e in self.edges.values() if e.src < e.dst]
        if not loads:
            return
        avg_load = sum(loads) / len(loads)
        load_var = (sum((l - avg_load)**2 for l in loads) / len(loads)) ** 0.5
        active = len(self.packets)
        delivered = len(self.delivered_packets)
        avg_delay = (
            sum(p.total_delay for p in self.delivered_packets[-20:]) /
            max(1, len(self.delivered_packets[-20:]))
        )
        self.metrics_history.append({
            "tick": self.tick,
            "avg_load": round(avg_load, 3),
            "load_variance": round(load_var, 3),
            "active_packets": active,
            "delivered": delivered,
            "avg_delay": round(avg_delay, 3)
        })
        if len(self.metrics_history) > 100:
            self.metrics_history.pop(0)

    # ── Serialization ───────────────────────────────────────────────

    def to_dict(self):
        edges_out = []
        seen = set()
        for (s, d), e in self.edges.items():
            key = (min(s, d), max(s, d))
            if key not in seen:
                seen.add(key)
                edges_out.append({
                    "src": s, "dst": d,
                    "weight": e.weight,
                    "load": round(e.load, 2),
                    "delay": round(e.delay, 3),
                    "utilization": round(e.utilization(), 3),
                    "capacity": e.capacity,
                    "dynamic_cost": round(e.dynamic_cost(self.alpha, self.beta), 3)
                })

        packets_out = []
        for p in self.packets:
            ce = p.current_edge()
            packets_out.append({
                "id": p.id,
                "src": p.src,
                "dst": p.dst,
                "path": p.path,
                "progress": round(p.progress, 3),
                "edge_index": p.edge_index,
                "current_edge": list(ce) if ce else None,
                "algorithm": p.algorithm,
                "total_delay": round(p.total_delay, 3)
            })

        return {
            "nodes": [{"id": k, **v} for k, v in self.nodes.items()],
            "edges": edges_out,
            "packets": packets_out,
            "tick": self.tick,
            "delivered": len(self.delivered_packets),
            "alpha": self.alpha,
            "beta": self.beta,
            "metrics_history": self.metrics_history[-50:]
        }


# ── Preset topologies ────────────────────────────────────────────────

def build_preset(name: str) -> Network:
    net = Network()
    if name == "grid":
        _build_grid(net, 4, 4)
    elif name == "ring":
        _build_ring(net, 8)
    elif name == "star":
        _build_star(net, 8)
    elif name == "random":
        _build_random(net, 12, 20)
    else:
        _build_grid(net, 4, 4)
    return net


def _build_grid(net: Network, rows: int, cols: int):
    iid = 0
    for r in range(rows):
        for c in range(cols):
            net.add_node(iid, x=120 + c * 140, y=80 + r * 120)
            iid += 1
    for r in range(rows):
        for c in range(cols):
            n = r * cols + c
            if c + 1 < cols:
                w = random.uniform(1, 5)
                net.add_edge(n, n + 1, round(w, 1))
            if r + 1 < rows:
                w = random.uniform(1, 5)
                net.add_edge(n, n + cols, round(w, 1))


def _build_ring(net: Network, n: int):
    cx, cy, r = 400, 300, 220
    for i in range(n):
        angle = 2 * math.pi * i / n
        net.add_node(i, x=cx + r * math.cos(angle), y=cy + r * math.sin(angle))
    for i in range(n):
        net.add_edge(i, (i + 1) % n, round(random.uniform(1, 4), 1))
    # add chords
    for i in range(0, n, n // 3):
        j = (i + n // 2) % n
        net.add_edge(i, j, round(random.uniform(2, 6), 1))


def _build_star(net: Network, spokes: int):
    net.add_node(0, x=400, y=300)
    r = 220
    for i in range(1, spokes + 1):
        angle = 2 * math.pi * (i - 1) / spokes
        net.add_node(i, x=400 + r * math.cos(angle), y=300 + r * math.sin(angle))
        net.add_edge(0, i, round(random.uniform(1, 4), 1))
        # ring around spokes
        net.add_edge(i, (i % spokes) + 1, round(random.uniform(2, 6), 1))


def _build_random(net: Network, n: int, edges: int):
    for i in range(n):
        net.add_node(i, x=random.uniform(80, 720), y=random.uniform(60, 540))
    added = set()
    # ensure connectivity: chain
    ids = list(range(n))
    random.shuffle(ids)
    for i in range(len(ids) - 1):
        a, b = ids[i], ids[i + 1]
        key = (min(a, b), max(a, b))
        if key not in added:
            net.add_edge(a, b, round(random.uniform(1, 6), 1))
            added.add(key)
    # extra edges
    attempts = 0
    while len(added) < edges and attempts < 1000:
        a, b = random.sample(list(net.nodes.keys()), 2)
        key = (min(a, b), max(a, b))
        if key not in added:
            net.add_edge(a, b, round(random.uniform(1, 6), 1))
            added.add(key)
        attempts += 1
