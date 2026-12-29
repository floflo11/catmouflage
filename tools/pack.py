# room.glb and cat.bin -> gzip + base64 inside .json, so any static host serves them as plain text
import gzip, base64, json, os
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'public', 'assets')
for n in ('room.glb', 'cat.bin'):
    os.makedirs(os.path.join(d, '..', '..', 'tools', 'bin'), exist_ok=True)
    p = os.path.join(d, n); q = os.path.join(d, '..', '..', 'tools', 'bin', n)
    if os.path.exists(p): os.replace(p, q)  # raw exports stay out of the published folder
    if not os.path.exists(q): print(n, 'not rebuilt, keeping the packed copy'); continue
    b = open(q, 'rb').read(); s = base64.b64encode(gzip.compress(b, 9, mtime=0)).decode()
    json.dump(s, open(os.path.join(d, n.replace('.', '_') + '.json'), 'w')); print(n, len(b), '->', len(s))
