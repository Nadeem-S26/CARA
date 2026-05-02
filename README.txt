╔══════════════════════════════════════════════════════════════════╗
║  CARA — Congestion-Aware Routing Algorithm                       ║
║  Interactive DAA Lab Simulator                                   ║
╠══════════════════════════════════════════════════════════════════╣
║  QUICK START                                                     ║
╠══════════════════════════════════════════════════════════════════╣

Option A: Single-file (easiest)
  python3 cara_app.py
  → Open http://localhost:5050

Option B: Separate files
  pip install flask networkx
  python3 app.py          (in /cara/ folder)
  → Open http://localhost:5050

╠══════════════════════════════════════════════════════════════════╣
║  FEATURES                                                        ║
╠══════════════════════════════════════════════════════════════════╣

Algorithms:
  • CARA  — Dynamic cost: w + αL + βD
  • OSPF  — Static Dijkstra shortest path

Topologies:
  • GRID 4×4  — 16 nodes, 24 edges
  • RING       — 8 nodes with chords
  • STAR       — hub + 8 spokes + ring
  • RANDOM     — 14 nodes, 22 edges

Controls:
  • α (alpha) — how much load affects routing
  • β (beta)  — how much delay affects routing
  • Packet speed, auto-traffic interval
  • Inject traffic manually or automatically

Visualization:
  • Edge color: green→yellow→red (utilization)
  • Blue dots = CARA packets
  • Orange dots = OSPF packets
  • Edge labels: static_weight | dynamic_cost
  • Hover edges/nodes for live stats
  • Click two nodes to manually route a packet

Metrics:
  • Average link load
  • Load variance σ (lower = better balance)
  • Average end-to-end delay
  • Live sparkline charts
  • Packet delivery count

╠══════════════════════════════════════════════════════════════════╣
║  CARA ALGORITHM                                                  ║
╠══════════════════════════════════════════════════════════════════╣

Dynamic cost function:  Cost = w + α·L + β·D

  w = static base weight (distance/bandwidth)
  L = current load on edge (# active packets)
  D = queuing delay (utilization² × 5)
  α = load sensitivity parameter
  β = delay sensitivity parameter

Complexity: O(k · E log V)
  k = number of update cycles
  E = edges, V = vertices

vs OSPF: O(E log V) — but ignores congestion

