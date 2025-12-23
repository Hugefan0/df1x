# df1x

Advanced DF1 / PCCC client for Allen-Bradley SLC / MicroLogix over serial.

## Layout

- `df1x/` – library package
- `examples/` – usage examples

## Quick start

```bash
pip install pyserial
```

```python
from df1x import Df1Config, SerialTransport, Df1Client

cfg = Df1Config(src=1, dst=1, debug=True, hex_dump=True)
transport = SerialTransport(port="/dev/tty.usbserial-BG00WBKR", config=cfg)
transport.connect()

client = Df1Client(transport=transport, config=cfg)
print("N7:0 =", client.read("N7:0"))
client.write("N7:0", 123)
transport.close()
```
