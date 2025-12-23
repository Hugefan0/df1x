"""Timer and counter example using df1x."""

from df1x import Df1Config, SerialTransport, Df1Client


def main() -> None:
    cfg = Df1Config(src=1, dst=1, debug=True, hex_dump=True)
    transport = SerialTransport(port="/dev/tty.usbserial-BG00WBKR", config=cfg)
    transport.connect()

    client = Df1Client(transport=transport, config=cfg)

    print("Reading T4:0 ...")
    t40 = client.read("T4:0")
    print("T4:0 =", t40)

    print("Reading T4:0.ACC only ...")
    acc = client.read("T4:0.ACC")
    print("T4:0.ACC =", acc)

    print("Setting T4:0.PRE to 2500 ...")
    client.write("T4:0.PRE", 2500)
    print("T4:0 after PRE write =", client.read("T4:0"))

    transport.close()


if __name__ == "__main__":
    main()
