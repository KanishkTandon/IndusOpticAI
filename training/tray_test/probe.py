import sys, av
for p in sys.argv[2:]:
    c = av.open(p); v = c.streams.video[0]
    dur = float(c.duration / 1e6) if c.duration else float(v.duration * v.time_base)
    print(p.rsplit('/',1)[-1], f"{v.codec_context.name} {v.width}x{v.height} {float(v.average_rate):.2f}fps {dur/60:.1f} min frames~{v.frames}")
    # grab frames at 10%, 50%, 90%
    for k, f in enumerate((0.1, 0.5, 0.9)):
        c.seek(int(dur * f * 1e6))
        fr = next(c.decode(video=0))
        fr.to_image().save(f"{sys.argv[1]}/{p.rsplit('/',1)[-1][:-4]}_{k}.jpg", quality=80)
    c.close()
