"""Tray line frames: cut the conveyor strip (y0:y1, full width), rotate 90 deg clockwise
(travel right->left becomes bottom->top, packets lie sideways like the bag dataset), scale, save JPEG."""
import sys, os, av, cv2
out, every, y0, y1, scale = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
os.makedirs(out, exist_ok=True)
for vi, p in enumerate(sys.argv[6:]):
    tag = p.replace('\\', '/').rsplit('_', 1)[-1][:-4]  # e.g. 142121
    c = av.open(p); c.streams.video[0].thread_type = "AUTO"
    n = saved = 0
    for fr in c.decode(video=0):
        if n % every == 0:
            img = fr.to_ndarray(format="bgr24")[y0:y1]
            img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
            img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            cv2.imwrite(f"{out}/t{tag}_{n:05d}.jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            saved += 1
        n += 1
    print(tag, n, "frames,", saved, "saved", img.shape, flush=True)
