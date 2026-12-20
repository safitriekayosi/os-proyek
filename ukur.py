#!/usr/bin/env python3
"""Alat ukur untuk Unit 12 sampai 14.

Mengirim pertanyaan yang sama ke Ollama, lalu mencatat kecepatan model dan
perilaku OS di dalam container ke berkas CSV. Hanya memakai pustaka standar.

Contoh:
    python3 ukur.py --label dasar
    python3 ukur.py --label thread-2 --threads 2
    python3 ukur.py --label muat --muat-ulang
"""
import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
import urllib.error
import urllib.request

PROMPT = "Jelaskan dengan singkat apa itu sistem operasi."

# Dibaca di dalam container. Jalur cgroup berbeda antara versi 1 dan versi 2.
SKRIP_OS = r"""
if [ -f /sys/fs/cgroup/memory.stat ]; then
  S=/sys/fs/cgroup/memory.stat
  U=$(cat /sys/fs/cgroup/memory.current)
  P=pgfault; M=pgmajfault
else
  S=/sys/fs/cgroup/memory/memory.stat
  U=$(cat /sys/fs/cgroup/memory/memory.usage_in_bytes)
  P=total_pgfault; M=total_pgmajfault
fi
echo "mem $U"
awk -v p="$P" -v m="$M" '$1==p{print "pgfault",$2} $1==m{print "pgmajfault",$2}' "$S"
cat /proc/[0-9]*/task/[0-9]*/status 2>/dev/null |
  awk '/ctxt_switches/{n+=$2} END{print "ctxsw",n}'
"""

KOLOM = ["label", "ulangan", "threads", "muat_detik", "token", "token_per_detik",
         "pgfault", "pgmajfault", "context_switch", "memori_mb"]


def baca_os(container):
    """Mengembalikan angka memori, page fault, dan context switch container."""
    hasil = subprocess.run(["docker", "exec", container, "sh", "-c", SKRIP_OS],
                           capture_output=True, text=True)
    if hasil.returncode != 0:
        sys.exit("Gagal membaca container: " + hasil.stderr.strip())
    return {k: int(v) for k, v in
            (baris.split() for baris in hasil.stdout.splitlines())}


def minta(url, isi, batas_waktu):
    permintaan = urllib.request.Request(
        url + "/api/generate", data=json.dumps(isi).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(permintaan, timeout=batas_waktu) as jawaban:
            return json.load(jawaban)
    except urllib.error.HTTPError as galat:
        sys.exit("Ollama menolak: " + galat.read().decode(errors="replace"))
    except OSError as galat:
        if "timed out" in str(galat):
            sys.exit("Melewati batas waktu %d detik. Catat ini sebagai hasil." % batas_waktu)
        sys.exit("Tidak bisa menghubungi Ollama: %s" % galat)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--label", required=True, help="nama percobaan")
    p.add_argument("--threads", type=int, help="jumlah thread model")
    p.add_argument("--ulang", type=int, default=3)
    p.add_argument("--token", type=int, default=80,
                   help="panjang jawaban yang diminta")
    p.add_argument("--muat-ulang", action="store_true",
                   help="keluarkan model dari memori sebelum tiap ulangan")
    p.add_argument("--model", default="qwen2.5:0.5b")
    p.add_argument("--container", default="so-ollama")
    p.add_argument("--url", default="http://127.0.0.1:11434")
    p.add_argument("--keluaran", default="hasil.csv")
    p.add_argument("--batas-waktu", type=int, default=180,
                   help="detik menunggu satu jawaban")
    a = p.parse_args()

    opsi = {"num_predict": a.token, "temperature": 0, "seed": 1}
    if a.threads:
        opsi["num_thread"] = a.threads
    isi = {"model": a.model, "prompt": PROMPT, "stream": False,
           "options": opsi, "keep_alive": "10m"}

    if not a.muat_ulang:
        minta(a.url, isi, a.batas_waktu)  # pemanasan, tidak dicatat

    baris = []
    for ke in range(1, a.ulang + 1):
        if a.muat_ulang:
            minta(a.url, {"model": a.model, "keep_alive": 0}, a.batas_waktu)
        sebelum = baca_os(a.container)
        r = minta(a.url, isi, a.batas_waktu)
        sesudah = baca_os(a.container)
        b = {
            "label": a.label,
            "ulangan": ke,
            "threads": a.threads or "otomatis",
            "muat_detik": round(r.get("load_duration", 0) / 1e9, 2),
            "token": r["eval_count"],
            "token_per_detik": round(r["eval_count"] / (r["eval_duration"] / 1e9), 1),
            "pgfault": sesudah["pgfault"] - sebelum["pgfault"],
            "pgmajfault": sesudah["pgmajfault"] - sebelum["pgmajfault"],
            "context_switch": sesudah["ctxsw"] - sebelum["ctxsw"],
            "memori_mb": round(sesudah["mem"] / 2**20),
        }
        baris.append(b)
        print("  ".join("%s=%s" % (k, b[k]) for k in KOLOM))

    baru = not os.path.exists(a.keluaran)
    with open(a.keluaran, "a", newline="") as berkas:
        tulis = csv.DictWriter(berkas, fieldnames=KOLOM)
        if baru:
            tulis.writeheader()
        tulis.writerows(baris)

    print("NILAI TENGAH  " + "  ".join(
        "%s=%g" % (k, statistics.median(b[k] for b in baris))
        for k in KOLOM[3:]))


if __name__ == "__main__":
    main()
