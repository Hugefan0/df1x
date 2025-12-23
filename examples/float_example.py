"""Floating-point file example using df1x."""

from df1x import Df1Config, SerialTransport, Df1Client


def main() -> None:
    cfg = Df1Config(src=1, dst=1, debug=True, hex_dump=True)
    transport = SerialTransport(port="/dev/tty.usbserial-BG00WBKR", config=cfg)
    transport.connect()

    client = Df1Client(transport=transport, config=cfg)

    print("Reading F8:0 and F8:1 ...")
    vals = client.read("F8:0", count=2)
    print("F8:0-1 =", vals)

    print("Writing F8:0 = 1.234, F8:1 = 5.678 ...")
    client.write("F8:0", [1.234, 5.678])
    print("F8:0-1 after write =", client.read("F8:0", count=2))

    transport.close()


if __name__ == "__main__":
    main()
