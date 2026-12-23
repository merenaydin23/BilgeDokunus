# Bilgeİmla

**Kelimelere, anlama ve doğal tona sıfır müdahale ile yalnızca Türkçe yazım, noktalama ve boşluk hatalarını düzelten, yerli dil modeli `Bilge-9B` destekli tarayıcı eklentisi.**

> *"İlk cümleyi siz kurun, tonunuzu siz belirleyin. Bırakın yapay zekâ sadece virgülünüzü koysun."*

---

## Neden Bilgeİmla?

Günlük hayatta e-posta, mesaj veya LinkedIn gönderisi yazarken basit bir `-de/-da`, kesme işareti ya da virgül hatası için:
- Yeni sekme açıp başka bir yapay zekâya metni kopyala-yapıştır yapmak zaman kaybettirir.
- Genel amaçlı sohbet botları *"sadece imlayı düzelt"* dense bile kelimeleri değiştirip yazının doğal tonunu bozar.
- Küresel yazım araçları Türkçenin sondan eklemeli yapısında yetersiz kalır.

**Bilgeİmla**, bulunduğu sayfadan ayrılmadan tek kısayolla (`Option + D` / `Alt + D`) veya sağ tıkla yalnızca imla, noktalama ve boşlukları düzeltir.

---

## Öne Çıkan Özellikler

- **Kelimeye Sıfır Müdahale + Koruma Filtresi (`guardrail.py`):** Model çıktısı ile orijinal metin arasında Unicode NFC normalizasyonu, yabancı alfabe engeli ve %85 karakter iskeleti benzerliği kontrolü yapılır.
- **Canlı Fark (Diff) Önizlemesi:** Değişen harf ve noktalamalar yeşil/kırmızı vurgulanır; `Enter` ile uygulanır, `Esc` ile iptal edilir.
- **Kişisel Kısayol & Sağ Tık Menüsü:** Ayar penceresinden istediğiniz tuş kombinasyonunu belirleyebilirsiniz.
- **Paragraf & Uzun Metin Desteği:** 6.000 karaktere kadar metinleri paragraf yapısını (`\n\n`) bozmadan paralel batch hâlinde işler.
- **Otomatik Sunucu Güncelleme (`config.json`):** Sunucu değiştiğinde eklenti `config.json` üzerinden kendini otomatik günceller.
- **Gizlilik Odaklı:** Arka planda klavye izlemesi yapılmaz; metin yalnızca kullanıcı tetiklediğinde işlenir ve kaydedilmez.

---

## Proje Mimarisi

```text
BilgeDokunuş/
├── backend/
│   ├── main.py              # FastAPI sunucusu (mock / ollama / transformers)
│   ├── guardrail.py         # Unicode NFC temizleyici + deterministik kelime koruma
│   ├── modal_app.py         # Modal.com Serverless GPU yayını (batched L4/A10G/T4)
│   ├── colab_serve.py       # Google Colab + Cloudflare Tunnel canlı test betiği
│   └── requirements.txt
├── extension/               # Chrome / Edge / Brave Manifest V3 eklentisi
│   ├── manifest.json
│   ├── background.js
│   ├── content.js
│   ├── popup.html / popup.js
│   ├── styles.css
│   └── icons/
├── notebook/
│   └── BilgeImla_FineTune.ipynb  # Bilge-9B-base QLoRA (Clean-to-Noisy v3) defteri
├── config.json              # Merkezi aktif/yedek API yönlendirme dosyası
└── BilgeImla_Sunum.pdf      # 10 sayfalık teknik proje sunumu
```

---

## Kurulum

### 1. Tarayıcı Eklentisi (Son Kullanıcılar İçin — 0 Kurulum)

1. Sağ üstteki **Releases** bölümünden `bilgeimla-extension.zip` dosyasını indirip bir klasöre çıkarın *(veya repoyu indirip `extension/` klasörünü kullanın)*.
2. Chrome veya Edge'de `chrome://extensions` (Edge için `edge://extensions`) adresini açın.
3. Sağ üstten **Geliştirici modu**nu açın.
4. **Paketlenmemiş öğe yükle** butonuna tıklayıp çıkardığınız klasörü seçin.
5. Herhangi bir metin kutusunda metni seçip **`Alt + D`** (`Mac: Option + D`) tuşuna basın veya **Sağ Tık → Bilgeİmla ile Düzelt** seçeneğini kullanın.

### 2. Kendi Bilgisayarında / Sunucunda Çalıştırma (Geliştiriciler İçin)

#### A) Lokal Test veya Kendi GPU'nla Çalıştırma
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Gerçek Bilge-9B + LoRA modeliyle (CUDA GPU):
export BILGE_ENGINE=transformers
export BILGE_LORA_REPO=EngineerEren/bilge-imla-9b-lora
uvicorn main:app --host 127.0.0.1 --port 8000

# Veya lokal test (mock) moduyla:
uvicorn main:app --host 127.0.0.1 --port 8000
```
Eklenti penceresinden **API Sunucu Adresi** kutusuna `http://127.0.0.1:8000` yazıp **Kaydet & Test Et** butonuna basın.

#### B) Modal.com Serverless GPU Yayını
```bash
pip install modal
modal setup
modal secret create huggingface-secret HF_TOKEN=hf_SENIN_TOKENIN
modal deploy backend/modal_app.py
```

---

## Model ve Eğitim Detayları

- **Taban Model:** [`BILGEM-AI/Bilge-9B-base`](https://huggingface.co/BILGEM-AI/Bilge-9B-base) (TÜBİTAK BİLGEM)
- **İnce Ayarlı Adaptör:** [`EngineerEren/bilge-imla-9b-lora`](https://huggingface.co/EngineerEren/bilge-imla-9b-lora)
- **Yöntem:** 4-bit NF4 QLoRA (Unsloth) + *Clean-to-Noisy* Türkçe imla veri seti (4.500 örnek, %25 dokunulmamış doğru cümle, `packing=False`, `train_on_responses_only`).

---

## Geliştirici

**Muhammed Eren Aydın**
- GitHub: [@merenaydin23](https://github.com/merenaydin23)
- Hugging Face: [@EngineerEren](https://huggingface.co/EngineerEren)
- Medium: [@muhammederenaydin7](https://medium.com/@muhammederenaydin7)
