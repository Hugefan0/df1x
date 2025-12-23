from df1x import Df1Client, SerialTransport, Df1Config, stress_test

PORT = "/dev/cu.usbserial-BG00WBKR"

cfg = Df1Config(src=0, dst=1, request_timeout=1.0, inter_frame_timeout=0.2, debug=True, hex_dump=True)
transport = SerialTransport(port=PORT, baudrate=9600, bytesize=8, parity="N", stopbits=1, config=cfg)
transport.connect()
client = Df1Client(transport=transport, config=cfg)