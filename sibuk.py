import os, time
print("PID saya:", os.getpid(), flush=True)
blok = []
mulai = time.time()
n = 0
while time.time() - mulai < 5:
    n += 1
print("Hitungan dalam 5 detik:", n)
for i in range(1, 41):
    blok.append(bytearray(10 * 1024 * 1024))
    print("memori terpakai:", i * 10, "MB", flush=True)
