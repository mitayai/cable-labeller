# SPDX-License-Identifier: GPL-3.0-only
import json, sys, time
f = lambda t: time.strftime('%H:%M:%S', time.localtime(t))
last, runs = {}, []
for line in open(sys.argv[1]):
    r = json.loads(line)
    s = bytes.fromhex(r['hex']).decode('ascii', 'replace'); c = r['char']
    if c in last and last[c][4] == s and r['t'] - last[c][2] < 3:
        last[c][2] = r['t']; last[c][3] += 1
    else:
        last[c] = [c, r['t'], r['t'], 1, s]; runs.append(last[c])
for c, a, b, n, s in sorted(runs, key=lambda x: (x[1], x[0])):
    print(f"{f(a)}-{f(b)} x{n:<3} {c} {s}")
