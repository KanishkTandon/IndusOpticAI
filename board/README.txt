Packet counter, RK3566 board
============================
Run (sample video):     ./py.sh rk_count.py
Run (camera):           ./py.sh rk_count.py --source rtsp://<camera>/stream
Light test:             ./py.sh rk_count.py --rs232-test --test-pause 2.5
All options:            ./py.sh rk_count.py --help
Manual I/O test:        .venv/bin/python usb_io_test.py

Lights (USB-RS232 adapter, plugged into the USB socket that works: bus 5)
  OK bag (30 packets)        -> pin 7 (RTS) -> green
  CHECK / short / over bag   -> pin 4 (DTR) -> red
  inputs: pin 1 (DCD), pin 6 (DSR); ground: pin 5

rk_count.py                 the app
packet_counter/             counting, model and RS232 code
models/rknn/                the model (YOLOX-Nano, 416x256, INT8)
site/                       Python packages the app uses (py.sh adds them)
sample/sample_h264.mp4      sample video
results/rk_bags.csv         log of every bag
usb_io_test.py, .venv/      manual DTR/RTS test with pyserial
archive/                    benchmarks, test scripts, other models, install wheels, test images
