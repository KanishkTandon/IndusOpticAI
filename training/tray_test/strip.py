import sys, av
from PIL import Image
p, out, t0, step, n = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5])
c = av.open(p); W, H = 648, 486
sheet = Image.new('RGB', (W * 2, H * ((n + 1) // 2)), 'white')
for k in range(n):
    t = t0 + k * step
    c.seek(int(t * 1e6))
    for fr in c.decode(video=0):
        if fr.time >= t - 0.03: break
    sheet.paste(fr.to_image().resize((W, H)), ((k % 2) * W, (k // 2) * H))
sheet.save(out, quality=80)
