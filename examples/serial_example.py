"""Basic DF1X serial example.

Adjust the serial port, src, and dst for your setup.
"""

from df1x import Df1Config, SerialTransport, Df1Client


def main() -> None:
    cfg = Df1Config(src=1, dst=1, debug=True, hex_dump=True)
    transport = SerialTransport(port="/dev/tty.usbserial-BG00WBKR", config=cfg)
    transport.connect()

    client = Df1Client(transport=transport, config=cfg)

    print("Reading N7:0 ...")
    value = client.read("N7:0")
    print("N7:0 =", value)

    print("Writing N7:0 = 123 ...")
    client.write("N7:0", 123)
    print("N7:0 after write =", client.read("N7:0"))

    transport.close()


if __name__ == "__main__":
    main()
