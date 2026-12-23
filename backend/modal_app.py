"""Modal.com Serverless GPU deployment for Bilgeİmla (BILGEM-AI/Bilge-9B-base + LoRA).

Deploy steps:
    1. pip install modal
    2. modal setup
    3. modal secret create huggingface-secret HF_TOKEN=hf_xxxxx
    4. modal deploy backend/modal_app.py
"""

import os
import re
import time
import unicodedata
from collections import defaultdict, deque
from difflib import SequenceMatcher

import modal

BASE_MODEL_ID = "BILGEM-AI/Bilge-9B-base"
LORA_REPO_ID = "EngineerEren/bilge-imla-9b-lora"
MAX_CHARS = 6000
RATE_LIMIT_PER_MIN = 30

app = modal.App("bilgeimla-api")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "torch>=2.4.0",
        "transformers>=5.0.0",
        "accelerate>=1.0.0",
        "bitsandbytes>=0.44.0",
        "peft>=0.13.0",
        "fastapi>=0.115.0",
        "pydantic>=2.9.0",
        "huggingface_hub>=0.26.0",
    )
)

hf_cache = modal.Volume.from_name("bilgeimla-hf-cache", create_if_missing=True)

TR_TO_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
FOREIGN_SCRIPT_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\u0400-\u04ff\u0600-\u06ff]")


def metin_temizle(metin: str) -> str:
    metin = unicodedata.normalize("NFC", metin)
    metin = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", metin)
    metin = metin.replace("\u00a0", " ").replace("i\u0307", "i")
    return metin.strip()


def metin_parcala(metin: str, max_len: int = 230) -> tuple[list[str], list[str]]:
    """Split multi-paragraph text into 1-2 sentence chunks while preserving exact line breaks."""
    satirlar = metin.split("\n")
    tum_parcalar: list[str] = []
    ayiricilar: list[str] = []  # " " within a paragraph, "\n" at line breaks

    for s_idx, satir in enumerate(satirlar):
        temiz_satir = satir.strip()
        if not temiz_satir:
            if ayiricilar:
                ayiricilar[-1] += "\n"
            else:
                tum_parcalar.append("")
                ayiricilar.append("\n")
            continue

        cumleler = re.split(r"(?<=[.?!])\s+", temiz_satir)
        parcalar: list[str] = []
        aktif = ""
        for c in cumleler:
            if not c:
                continue
            if not aktif:
                aktif = c
            elif len(aktif) + 1 + len(c) <= max_len:
                aktif = f"{aktif} {c}"
            else:
                parcalar.append(aktif)
                aktif = c
        if aktif:
            parcalar.append(aktif)

        for p_idx, p in enumerate(parcalar):
            tum_parcalar.append(p)
            if p_idx < len(parcalar) - 1:
                ayiricilar.append(" ")
            elif s_idx < len(satirlar) - 1:
                ayiricilar.append("\n")
            else:
                ayiricilar.append("")

    return tum_parcalar, ayiricilar


def _normalize_skeleton(text: str) -> str:
    s = unicodedata.normalize("NFC", text)
    s = s.replace("İ", "i").replace("I", "ı").lower().translate(TR_TO_ASCII)
    return re.sub(r"[^a-z0-9]", "", s)


def koruma_filtresi(orijinal: str, cikti: str) -> tuple[str, bool]:
    if not cikti:
        return orijinal, False
    for stop_token in ("###", "\nGirdi:", "\nHatalı:", "\nSoru:", "<|"):
        cikti = cikti.split(stop_token)[0]
    cikti = cikti.strip()
    if "\n" not in orijinal and "\n" in cikti:
        cikti = cikti.splitlines()[0].strip()
    if not cikti or "\ufffd" in cikti or FOREIGN_SCRIPT_RE.search(cikti):
        return orijinal, False
    if len(cikti) < len(orijinal) * 0.70 or len(cikti) > len(orijinal) * 1.40 + 15:
        return orijinal, False
    similarity = SequenceMatcher(
        None, _normalize_skeleton(orijinal), _normalize_skeleton(cikti)
    ).ratio()
    if similarity < 0.85:
        return orijinal, False
    return cikti, True


@app.cls(
    image=image,
    gpu=["L4", "A10G", "T4"],
    scaledown_window=120,
    volumes={"/root/.cache/huggingface": hf_cache},
    secrets=[modal.Secret.from_name("huggingface-secret")],
)
class BilgeModel:
    @modal.enter()
    def load(self):
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        token = os.environ.get("HF_TOKEN")
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        self.tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL_ID, token=token)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        base = AutoModelForCausalLM.from_pretrained(
            BASE_MODEL_ID,
            quantization_config=bnb_config,
            device_map="auto",
            token=token,
        )
        self.model = PeftModel.from_pretrained(base, LORA_REPO_ID, token=token)
        self.model.eval()

    @modal.method()
    def generate_many(self, parcalar: list[str]) -> list[str]:
        import torch

        sonuclar: list[str] = []
        self.tokenizer.padding_side = "left"
        batch_size = 8

        for start in range(0, len(parcalar), batch_size):
            batch = parcalar[start : start + batch_size]
            prompts = [f"### Girdi:\n{m}\n### Düzeltilmiş:\n" for m in batch]
            inputs = self.tokenizer(
                prompts, return_tensors="pt", padding=True
            ).to(self.model.device)
            prompt_len = inputs["input_ids"].shape[1]
            max_content_tok = max(
                len(self.tokenizer.encode(m, add_special_tokens=False)) for m in batch
            )
            max_new = max(32, int(max_content_tok * 1.35) + 20)

            with torch.inference_mode():
                outputs = self.model.generate(
                    **inputs,
                    max_new_tokens=max_new,
                    do_sample=False,
                    repetition_penalty=1.05,
                    eos_token_id=self.tokenizer.eos_token_id,
                    pad_token_id=self.tokenizer.pad_token_id,
                )

            for row in outputs:
                new_tokens = row[prompt_len:]
                sonuclar.append(self.tokenizer.decode(new_tokens, skip_special_tokens=True))
        return sonuclar


@app.function(image=modal.Image.debian_slim(python_version="3.11").pip_install("fastapi>=0.115.0", "pydantic>=2.9.0"))
@modal.asgi_app()
def web_app():
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel, Field

    api = FastAPI(title="Bilgeİmla Serverless API")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    ip_hits: dict[str, deque[float]] = defaultdict(deque)
    bilge = BilgeModel()

    class DuzeltIstek(BaseModel):
        metin: str = Field(..., min_length=1, max_length=MAX_CHARS)

    @api.get("/health")
    def health():
        return {"status": "ok", "engine": "bilge-9b-lora-modal"}

    @api.post("/duzelt")
    def duzelt(istek: DuzeltIstek, request: Request):
        ip = request.client.host if request.client else "unknown"
        now = time.time()
        q = ip_hits[ip]
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= RATE_LIMIT_PER_MIN:
            raise HTTPException(status_code=429, detail="Dakikalık istek sınırına ulaşıldı.")
        q.append(now)

        started = time.perf_counter()
        temiz = metin_temizle(istek.metin)
        parcalar, ayiricilar = metin_parcala(temiz)

        bos_olmayan_indeksler = [i for i, p in enumerate(parcalar) if p]
        gonderilecek = [parcalar[i] for i in bos_olmayan_indeksler]
        ham_yanitlar = bilge.generate_many.remote(gonderilecek) if gonderilecek else []

        duzeltilmis_parcalar = list(parcalar)
        tum_gecti = True
        for idx, ham_p in zip(bos_olmayan_indeksler, ham_yanitlar):
            s_p, gecti_p = koruma_filtresi(parcalar[idx], ham_p)
            duzeltilmis_parcalar[idx] = s_p
            if not gecti_p:
                tum_gecti = False

        sonuc = "".join(
            p + sep for p, sep in zip(duzeltilmis_parcalar, ayiricilar)
        ).strip()
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        return {
            "orijinal": temiz,
            "duzeltilmis": sonuc,
            "degisti": (sonuc != temiz),
            "guardrail_gecti": tum_gecti,
            "sure_ms": elapsed_ms,
            "motor": "bilge-9b-lora",
        }

    return api
