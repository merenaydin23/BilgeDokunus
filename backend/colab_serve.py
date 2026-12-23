"""Colab/GPU inference server script with Cloudflare Tunnel support (0 TL demo/testing).

Run inside Google Colab after training (or loading from Hugging Face):
    python colab_serve.py --lora KULLANICI_ADIN/bilge-imla-9b-lora
"""

import argparse
import os
import subprocess
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lora", default="", help="Hugging Face LoRA repo (e.g. user/bilge-imla-9b-lora)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    os.environ["BILGE_ENGINE"] = "transformers"
    os.environ["BILGE_LORA_REPO"] = args.lora

    print(f"Bilgeİmla API başlatılıyor (LoRA: {args.lora or 'yok'})...")
    server = subprocess.Popen(
        ["uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(args.port)],
    )
    time.sleep(3)

    # Start Cloudflare Quick Tunnel if cloudflared is installed
    try:
        tunnel = subprocess.Popen(
            ["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{args.port}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for line in tunnel.stdout:
            print(line, end="")
            if "trycloudflare.com" in line:
                print("\n>>> EKLENTİYE YAPIŞTIRACAĞIN ADRES YUKARIDAKİ https://....trycloudflare.com LİNKİ <<<\n")
    except FileNotFoundError:
        print("cloudflared bulunamadı. Kurmak için: !wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared")
        server.wait()


if __name__ == "__main__":
    main()
