from df1x import Df1Client, SerialTransport, Df1Config

PORT = "/dev/cu.usbserial-BG00WBKR"
ADDR = "N7:10"

cfg = Df1Config(
    src=0,
    dst=1,
    request_timeout=1.0,
    inter_frame_timeout=0.2,
    debug=False,
    hex_dump=False,
)

transport = SerialTransport(
    port=PORT,
    baudrate=9600,
    bytesize=8,
    parity="N",
    stopbits=1,
    config=cfg,
)

transport.connect()
client = Df1Client(transport=transport, config=cfg)

def as_int(v):
    if isinstance(v, (list, tuple)):
        return int(v[0])
    return int(v)

start = as_int(client.read(ADDR, count=1))
print("Start:", start)

for i in range(1, 101):
    cur = as_int(client.read(ADDR, count=1))
    new = cur + 1
    client.write(ADDR, new)
    ver = as_int(client.read(ADDR, count=1))

    if ver != new:
        raise RuntimeError(f"Mismatch at iter {i}: wrote {new}, read back {ver}")

    if i % 10 == 0:
        print(f"{i}: {ver}")

transport.close()
print("Done OK.")