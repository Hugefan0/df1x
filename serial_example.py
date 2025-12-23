from df1x import Df1Config, SerialTransport, Df1Client
import serial
import time
from df1x import cross_platform_test

def main() -> None:
    cfg = Df1Config(
        src=0,
        dst=1,
        debug=True,
        hex_dump=True,
        request_timeout=2.0,
    )

    transport = SerialTransport(
        port="/dev/tty.usbserial-BG00WBKR",
        baudrate=9600,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        config=cfg,
    )

    transport.connect()
    client = Df1Client(transport=transport, config=cfg)
    for i in range(2000):
        print(f"\n--- ITERATION {i} ---")
        
        #print("Reading N7:1 before ...")
        before = client.read("N7:1")
        print("N7:1 before", "=", before)

        new_value = 1000 + i # pick something obviously different
        #print(f"Writing N7:1 = {new_value} ...")
        client.write("N7:1", new_value)

        #print("Reading N7:1 after ...")
        after = client.read("N7:1")
        print("N7:1 after",  "=", after)
        
        if after != new_value:
            raise RuntimeError(
                f"Mismatch at iter {i}: wrote {new_value}, read back {after}"
        )
        time.sleep(0.05)

    transport.close()

if __name__ == "__main__":
    main()