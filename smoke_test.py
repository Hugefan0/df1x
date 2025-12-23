from df1x import Df1Client, SerialTransport, Df1Config

PORT = "/dev/cu.usbserial-BG00WBKR"   # prefer /dev/cu.* on macOS

cfg = Df1Config(
    src=0,
    dst=1,
    request_timeout=1.0,
    inter_frame_timeout=0.2,
    debug=True,
    hex_dump=True,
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

addr = "N7:10"

print(f"Reading {addr}...")
before = client.read(addr, count=1)
print("Before:", before)

# df1x might return an int or a list; normalize:
if isinstance(before, (list, tuple)):
    before_val = int(before[0])
else:
    before_val = int(before)

after_val = before_val + 1
print(f"Writing {addr} = {after_val} ...")
client.write(addr, after_val)

print(f"Re-reading {addr}...")
after = client.read(addr, count=1)
print("After:", after)

transport.close()