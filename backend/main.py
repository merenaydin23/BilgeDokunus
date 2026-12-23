"""Bilgeİmla API server supporting mock, local Ollama, and Hugging Face Transformers/LoRA."""

import os
import time
from collections import defaultdict, deque
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from guardrail import koruma_filtresi, metin_temizle, mock_duzelt

ENGINE: Literal["mock", "ollama", "transformers"] = os.getenv("BILGE_ENGINE", "mock").lower()  # type: ignore
BASE_MODEL_ID = os.getenv("BILGE_BASE_MODEL", "BILGEM-AI/Bilge-9B-base")
LORA_REPO_ID = os.getenv("BILGE_LORA_REPO", "")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "bilge-imla")
MAX_CHARS = int(os.getenv("BILGE_MAX_CHARS", "6000"))
RATE_LIMIT_PER_MIN = int(os.getenv("BILGE_RATE_LIMIT", "30"))

PROMPT_TEMPLATE = "### Girdi:\n{metin}\n### Düzeltilmiş:\n"

app = FastAPI(title="Bilgeİmla API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Simple in-memory sliding-window rate limiter per client IP.
_ip_hits: dict[str, deque[float]] = defaultdict(deque)
_hf_model = None
_hf_tokenizer = None


class DuzeltIstek(BaseModel):
    metin: str = Field(..., min_length=1, max_length=MAX_CHARS)


class DuzeltYanit(BaseModel):
    orijinal: str
    duzeltilmis: str
    degisti: bool
    guardrail_gecti: bool
    sure_ms: int
    motor: str


def _check_rate_limit(ip: str) -> None:
    now = time.time()
    q = _ip_hits[ip]
    while q and now - q[0] > 60.0:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail="Dakikalık istek sınırına ulaşıldı. Lütfen biraz bekleyin.",
        )
    q.append(now)


def _load_transformers():
    global _hf_model, _hf_tokenizer
    if _hf_model is not None:
        return _hf_model, _hf_tokenizer

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )
    _hf_tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL_ID)
    if _hf_tokenizer.pad_token is None:
        _hf_tokenizer.pad_token = _hf_tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL_ID,
        quantization_config=bnb_config,
        device_map="auto",
    )
    if LORA_REPO_ID:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, LORA_REPO_ID)

    model.eval()
    _hf_model = model
    return _hf_model, _hf_tokenizer


def _infer_transformers(metin: str) -> str:
    import torch

    model, tokenizer = _load_transformers()
    prompt = PROMPT_TEMPLATE.format(metin=metin)
    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    token_len = len(tokenizer.encode(metin, add_special_tokens=False))
    max_new = max(32, int(token_len * 1.35) + 20)

    with torch.inference_mode():
        outputs = model.generate(
            **inputs,
            max_new_tokens=max_new,
            do_sample=False,
            repetition_penalty=1.05,
            eos_token_id=tokenizer.eos_token_id,
            pad_token_id=tokenizer.pad_token_id,
        )

    new_tokens = outputs[0][inputs["input_ids"].shape[1]:]
    return tokenizer.decode(new_tokens, skip_special_tokens=True)


async def _infer_ollama(metin: str) -> str:
    prompt = PROMPT_TEMPLATE.format(metin=metin)
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0, "stop": ["###", "\nGirdi:"]},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(OLLAMA_URL, json=payload)
        resp.raise_for_status()
        return resp.json().get("response", "")


@app.get("/health")
def health():
    return {"status": "ok", "engine": ENGINE}


@app.post("/duzelt", response_model=DuzeltYanit)
async def duzelt(istek: DuzeltIstek, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(client_ip)

    started = time.perf_counter()
    temiz = metin_temizle(istek.metin)

    if ENGINE == "mock":
        ham = mock_duzelt(temiz)
    elif ENGINE == "ollama":
        ham = await _infer_ollama(temiz)
    elif ENGINE == "transformers":
        ham = _infer_transformers(temiz)
    else:
        raise HTTPException(status_code=500, detail=f"Geçersiz motor: {ENGINE}")

    sonuc, gecti = koruma_filtresi(temiz, ham)
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    return DuzeltYanit(
        orijinal=temiz,
        duzeltilmis=sonuc,
        degisti=(sonuc != temiz),
        guardrail_gecti=gecti,
        sure_ms=elapsed_ms,
        motor=ENGINE,
    )
