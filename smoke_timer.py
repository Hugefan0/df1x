from df1x import Df1Client, SerialTransport, Df1Config

PORT = "COM5"

cfg = Df1Config(src=0, dst=1, request_timeout=1.0, inter_frame_timeout=0.2, debug=True, hex_dump=True)
transport = SerialTransport(port=PORT, baudrate=9600, bytesize=8, parity="N", stopbits=1, config=cfg)
transport.connect()
client = Df1Client(transport=transport, config=cfg)


def safe_read(addr: str):
    try:
        return client.read(addr)
    except Exception as e:
        print(f"[READ FAIL] {addr}: {type(e).__name__}: {e}")
        return None

import time

def read_timer_raw(addr: str):
    t = safe_read(addr)
    if not t:
        print("read failed")
        return
    # your client.read() already returns dict; but we want raw words too.
    # If you have access to the internal _read_words call for debug, use it.
    print(t)

# Fast sample loop to catch TT/DN transitions
start = time.time()
while time.time() - start < 1.0:
    
    t = "T4:3"
    c = "C5:3"

    print("\n--- BEFORE ---")
    safe_read(t)
    safe_read(c)

    print("\n--- WRITE PRE/ACC ---")
    client.write(f"{t}.PRE", 321)
    client.write(f"{t}.ACC", 12)

    client.write(f"{c}.PRE", 9876)
    client.write(f"{c}.ACC", 34)

    print("\n--- AFTER ---")
    safe_read(t)
    safe_read(c)
    
    '''''''''
    c = safe_read("C5:1")
    c2 = safe_read("C5:2")
    c3 = safe_read("C5:3")
    t = safe_read("T4:1")
    t2 = safe_read("T4:2")
    
    if c:
        print(f"CU={c['CU']} CD={c['CD']} DN={c['DN']} PRE={c['PRE']} ACC={c['ACC']}")

    if c2:
        print(f"CU={c2['CU']} CD={c2['CD']} DN={c2['DN']} PRE={c2['PRE']} ACC={c2['ACC']}")
        
    if c3:
        print(f"CU={c3['CU']} CD={c3['CD']} DN={c3['DN']} PRE={c3['PRE']} ACC={c3['ACC']}")
        
    if t:
        print("ACC =", t["ACC"], "PRE =", t["PRE"], "EN =", t["EN"], "TT =", t["TT"], "DN =", t["DN"])
        
    if t2:
        print("ACC =", t2["ACC"], "PRE =", t2["PRE"], "EN =", t2["EN"], "TT =", t2["TT"], "DN =", t2["DN"])
        
        '''
    time.sleep(0.05)

'''''''''
try:
    for j in range(10):
        print(f"---------- Cycle {j} ----------")
        for i in range(0,2):
    
            print(f"--- Pass # {i} ---")

            n = safe_read(f"N7:{i}")
            print(f"N7:{i} =", n)
    
            t = safe_read(f"T4:{i}")
            print("T RAW =", t)
            if isinstance(t, dict) and all(k in t for k in ("ACC","PRE","EN","TT","DN")):
                print("ACC =", t["ACC"], "PRE =", t["PRE"], "EN =", t["EN"], "TT =", t["TT"], "DN =", t["DN"])
            else:
                print("T decode missing/failed")
    
            c = safe_read(f"C5:{i}")
            print("C RAW =", c)
            if isinstance(c, dict) and all(d in c for d in ("ACC","PRE","EN","TT","DN")):
                print("ACC =", c["ACC"], "PRE =", c["PRE"], "EN =", c["EN"], "TT =", c["TT"], "DN =", c["DN"])
            else:
                print("T decode missing/failed")

            b = safe_read(f"B3:0/{i}")
            print(f"B3:0/{i} =", b)

finally:
'''
transport.close()
