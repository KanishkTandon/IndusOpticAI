"""Group boxes from packet boxes: split along the travel axis (y) wherever empty belt > gap; group box = tight box around its packets."""
import numpy as np

def group_boxes(packets, gap, pad=4, W=None, H=None):
    if len(packets) == 0:
        return []
    b = np.asarray(packets, float)[:, :4]
    order = np.argsort(b[:, 1])
    groups, cur, bottom = [], [order[0]], b[order[0], 3]
    for i in order[1:]:
        if b[i, 1] - bottom > gap:
            groups.append(cur); cur, bottom = [i], b[i, 3]
        else:
            cur.append(i); bottom = max(bottom, b[i, 3])
    groups.append(cur)
    out = []
    for g in groups:
        gb = b[g]
        x1, y1, x2, y2 = gb[:, 0].min() - pad, gb[:, 1].min() - pad, gb[:, 2].max() + pad, gb[:, 3].max() + pad
        if W: x1, x2 = max(0, x1), min(W, x2)
        if H: y1, y2 = max(0, y1), min(H, y2)
        out.append(([round(float(v), 1) for v in (x1, y1, x2, y2)], len(g)))
    return out
