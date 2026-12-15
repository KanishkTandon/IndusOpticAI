#!/usr/bin/env python3


import serial
import time
import threading
from datetime import datetime


# ==========================================
# CONFIGURATION
# ==========================================


SERIAL_PORT = "/dev/ttyUSB0"
BAUD_RATE = 9600
POLL_INTERVAL = 0.005  # 5 milliseconds


stop_event = threading.Event()
serial_lock = threading.Lock()




def log(message):
    timestamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S.%f"
    )[:-3]


    print(f"\n[{timestamp}] {message}", flush=True)




# ==========================================
# DIGITAL INPUT MONITORING
# ==========================================


def monitor_inputs(port):


    previous_di1 = None
    previous_di2 = None


    try:
        while not stop_event.is_set():


            with serial_lock:
                di1 = port.cd
                di2 = port.dsr


            if di1 != previous_di1:


                log(
                    f"DI1 - Pin 1 (DCD): "
                    f"{'ASSERTED' if di1 else 'DEASSERTED'}"
                )


                previous_di1 = di1


            if di2 != previous_di2:


                log(
                    f"DI2 - Pin 6 (DSR): "
                    f"{'ASSERTED' if di2 else 'DEASSERTED'}"
                )


                previous_di2 = di2


            stop_event.wait(POLL_INTERVAL)


    except (serial.SerialException, OSError) as e:
        log(f"Input monitoring error: {e}")
        stop_event.set()




# ==========================================
# DIGITAL OUTPUT CONTROL
# ==========================================


def set_output(port, channel, state):


    with serial_lock:


        if channel == 1:
            port.dtr = state


        elif channel == 2:
            port.rts = state


        else:
            raise ValueError("Invalid output channel")


    log(f"DO{channel} set to {int(state)}")




def show_status(port):


    with serial_lock:
        di1 = port.cd
        di2 = port.dsr
        do1 = port.dtr
        do2 = port.rts


    print("\n========== I/O STATUS ==========")
    print(f"DI1 | Pin 1 | DCD | {int(di1)}")
    print(f"DI2 | Pin 6 | DSR | {int(di2)}")
    print(f"DO1 | Pin 4 | DTR | {int(do1)}")
    print(f"DO2 | Pin 7 | RTS | {int(do2)}")
    print("================================")




def show_menu():


    print("""
========== USB DIGITAL I/O ==========


1  - Set DO1 (DTR) True
2  - Set DO1 (DTR) False


3  - Set DO2 (RTS) True
4  - Set DO2 (RTS) False


5  - Set both outputs True
6  - Set both outputs False


7  - Show current I/O status


h  - Show menu
q  - Quit


Digital inputs are monitored continuously.


=====================================
""")




# ==========================================
# MAIN PROGRAM
# ==========================================


def main():


    port = None
    monitor_thread = None


    try:


        port = serial.Serial(
            port=None,
            baudrate=BAUD_RATE,
            timeout=0,
            rtscts=False,
            dsrdtr=False,
            xonxoff=False
        )


        # Request initial output states
        # before opening the serial port.
        port.dtr = False
        port.rts = False


        port.port = SERIAL_PORT
        port.open()


        log(f"Connected to {SERIAL_PORT}")


        monitor_thread = threading.Thread(
            target=monitor_inputs,
            args=(port,),
            daemon=True
        )


        monitor_thread.start()


        show_menu()


        while not stop_event.is_set():


            command = input("\nCommand > ").strip().lower()


            if stop_event.is_set():
                break


            if command == "1":
                set_output(port, 1, True)


            elif command == "2":
                set_output(port, 1, False)


            elif command == "3":
                set_output(port, 2, True)


            elif command == "4":
                set_output(port, 2, False)


            elif command == "5":
                set_output(port, 1, True)
                set_output(port, 2, True)


            elif command == "6":
                set_output(port, 1, False)
                set_output(port, 2, False)


            elif command == "7":
                show_status(port)


            elif command == "h":
                show_menu()


            elif command == "q":
                break


            else:
                print("Invalid command. Enter h for help.")


    except (KeyboardInterrupt, EOFError):
        log("Stopping application")


    except (serial.SerialException, OSError) as e:
        log(f"Serial port error: {e}")


    finally:


        stop_event.set()


        if monitor_thread is not None:
            monitor_thread.join(timeout=2)


        if port is not None and port.is_open:


            try:
                port.dtr = False
                port.rts = False


            except (serial.SerialException, OSError):
                pass


            finally:
                port.close()


        log("Serial port closed")




if __name__ == "__main__":
    main()
