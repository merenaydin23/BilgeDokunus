# Bilgeİmla

**Kelimelere, anlama ve doğal tona sıfır müdahale ile yalnızca Türkçe yazım, noktalama ve boşluk hatalarını düzelten Bilge-9B destekli tarayıcı eklentisi.**

---

## Proje Yapısı

```text
BilgeDokunuş/
├── backend/
│   ├── main.py              # FastAPI sunucusu (mock / ollama / transformers)
│   ├── guardrail.py         # Unicode NFC temizleyici + kelime koruma filtresi
│   ├── modal_app.py         # Modal.com Serverless GPU yayını (aylık $30 ücretsiz)
│   ├── colab_serve.py       # Colab + Cloudflare Tunnel canlı test betiği
│   └── requirements.txt
├── extension/               # Chrome / Edge / Brave Manifest V3 eklentisi
│   ├── manifest.json
│   ├── background.js
│   ├── content.js
│   ├── popup.html / popup.js
│   └── styles.css
├── notebook/
│   └── BilgeImla_FineTune.ipynb  # Google Colab T4 QLoRA eğitim defteri
└── BilgeImla_Sunum.pdf
```

---

## 1. Hızlı Test (Lokal Bilgisayarda, GPU Olmadan)

Eklenti arayüzünü ve LinkedIn/Gmail/WhatsApp Web entegrasyonunu kendi bilgisayarında hemen test etmek için:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

Ardından Chrome'da:
1. Adres çubuğuna `chrome://extensions` yaz.
2. Sağ üstten **Geliştirici modu**nu aç.
3. **Paketlenmemiş öğe yükle** butonuna tıkla ve `BilgeDokunuş/extension` klasörünü seç.
4. Herhangi bir metin kutusunda metni seçip `Alt + D` (veya sağ tık → **Bilgeİmla ile Düzelt**) tuşuna bas.

---

## 2. Gerçek Bilge-9B Modeliyle Çalıştırma

### A) Colab'da Fine-Tune Etme
1. `notebook/BilgeImla_FineTune.ipynb` dosyasını Google Colab'a yükle (T4 GPU seç).
2. Hücreleri sırayla çalıştırarak `veriseti.jsonl` üret, `BILGEM-AI/Bilge-9B-base` üzerinde QLoRA eğitimi yap ve LoRA adaptörünü Hugging Face hesabına yükle.

### B) Sunucuyu Gerçek Model ile Başlatma
- **Transformers + LoRA (GPU sunucu / Colab):**
  ```bash
  export BILGE_ENGINE=transformers
  export BILGE_LORA_REPO=EngineerEren/bilge-imla-9b-lora
  uvicorn main:app --host 0.0.0.0 --port 8000
  ```
- **Ollama (Lokal Mac / PC):**
  ```bash
  export BILGE_ENGINE=ollama
  export OLLAMA_MODEL=bilge-imla
  uvicorn main:app --host 127.0.0.1 --port 8000
  ```

- **Modal.com Serverless GPU (Önerilen — Aylık \$30 Ücretsiz Kredi):**
  ```bash
  pip install modal
  modal setup
  modal secret create huggingface-secret HF_TOKEN=hf_SENIN_TOKENIN
  modal deploy backend/modal_app.py
  ```
  Çıktıdaki `https://...modal.run` adresini eklentideki **API Sunucu Adresi** kutusuna yapıştır.

Eklenti ikonuna tıklayıp **API Sunucu Adresi** alanından kendi lokal veya bulut sunucu adresini kaydedebilirsin.
