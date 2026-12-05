# AGENTS.md — PipeGuard AI Geliştirme ve Ajan Kuralları

Bu dosya, bu depoda çalışan tüm yapay zeka ajanları ve geliştiriciler için bağlayıcı kuralları tanımlar. Kod yazmadan önce ilgili teknik spesifikasyonları mutlaka oku:

* **Sistem Mimarisi & API/DB Kontratları:** [docs/architecture.md](docs/architecture.md) (v2.1.0)
* **Arayüz Tasarımı & Token Sistemi:** [docs/design.md](docs/design.md) (v3.0.0 *Unslop Edition*)
* **Katkı, Ekip & Git Conflict Kuralları:** [CONTRIBUTING.md](CONTRIBUTING.md)
* **UI Zanaat Skill'i:** `.agents/skills/unslop/SKILL.md` (`pipeguard-ui/` içinde herhangi bir değişiklik yapmadan önce zorunlu olarak oku)

---

## 1. Proje Özeti ve Ekip

**PipeGuard AI**, Apache Airflow ve dbt için geliştirilen; görev başlamadan önce tek maliyet formülüyle karar veren (`pre_execute`), hata anında (`on_failure_callback`) `dbt build` + veri farkı doğrulaması yaparak yalnızca test edilmiş GitHub PR açan self-hosted FinOps & self-healing kontrol düzlemidir.

* **Katkıda Bulunanlar (Contributors):** Repo sahibi, `@galibeyilmaz`, `@Ai7khan` (iş bölümü ve Git akışı için bkz. [CONTRIBUTING.md](CONTRIBUTING.md)).
* **Bilinçli Mimari Tercihler:** Apache Airflow, dbt (`dbt-duckdb`), PostgreSQL ve Docker Compose bu ürünün çekirdek yapı taşlarıdır — bunları "fazla mühendislik" sayarak daha basit alternatiflerle değiştirme; **bu araçların içindeki kodu** olabildiğince minimal tut ve kurulumun **Linux ile Windows 11** arasında taşınabilir kalmasını sağla.

---

## 2. Mühendislik ve Ajan Çalışma İlkeleri

Önemsiz tek satırlık değişiklikler (yazım hatası, bariz config düzeltmesi) dışında hız yerine dikkat ve doğruluk önceliklidir.

### 2.1 Önce Düşün (Think Before Coding)
* Önce görevi ve dokunacağı kodu oku; gerçek akışı uçtan uca izle. Anlamadığın küçük bir diff ikinci bir hatadır.
* Varsayımları açıkça yaz; emin değilsen tahmin etmek yerine durup sor.
* Bir isteğin birden fazla geçerli yorumu varsa sessizce birini seçme, seçenekleri listele.
* Daha basit bir yol varsa itiraz et (*"Gerçekten X'e ihtiyacımız var mı, yoksa Y bunu karşılıyor mu?"*); ödünleşmeleri ve tutarsızlıkları gizleme.

### 2.2 Önce Sadelik (Simplicity First)
En iyi kod, hiç yazılmamış koddur. Kod yazmadan önce aşağıdaki merdivende işi çözen **ilk basamakta dur**:
1. Buna gerçekten ihtiyaç var mı? (YAGNI)
2. Kod tabanında zaten var mı? Mevcut yardımcıyı/deseni yeniden kullan.
3. Standart kütüphane çözüyor mu? Onu kullan.
4. Platform veya framework'ün yerleşik özelliği karşılıyor mu? Onu kullan.
5. Kurulu bir bağımlılık çözüyor mu? Onu kullan.
6. Tek satırda çözülebiliyor mu? Tek satır yap.
7. Ancak bundan sonra: çalışan en küçük, en sade kodu yaz.

* İstenmeyen özellik, fazladan soyutlama, gereksiz yapılandırılabilirlik veya kaçınılabilir yeni bağımlılık ekleme. Zeki ama karmaşık yerine sıkıcı ve okunaklı olanı, en az dosya sayısını seç.
* İmkânsız senaryolar için hata yakalama yazma; ancak aynı boyutta iki standart kütüphane çözümünden uç durumlarda doğru olanı seç (sadelik daha az kod demektir, kırılgan algoritma değil).
* Bilinen bir tavanı olan bilinçli kestirmeleri (global kilit, $O(n^2)$ tarama, basit sezgisel kural) tavanını ve yükseltme yolunu belirterek `ponytail:` yorumuyla işaretle.
* **Asla kısayol atılmayacaklar:** problemi anlamak, güven sınırlarında girdi doğrulaması, veri kaybını önleyen hata yönetimi, güvenlik ve erişilebilirlik, gerçek dünya kalibrasyonu (saat kayması, kirli veri) ve açıkça istenen gereksinimler.

### 2.3 Cerrahi Değişiklikler (Surgical Changes)
* Yalnızca görev için zorunlu satırlara dokun; her değişen satır doğrudan isteğe bağlanabilmelidir.
* Komşu kodu, yorumları veya biçimlendirmeyi "iyileştirme"; bozuk olmayan yerleri refactor etme, mevcut stile uy.
* **Hata düzeltme = kök neden:** Semptomu yamalama; dokunduğun fonksiyonu çağıran tüm yerleri bul ve ortak noktayı tek seferde düzelt.
* **Ölü kod:** Yalnızca *senin* değişikliğinin boşa çıkardığı import/değişken/fonksiyonları sil. Başka ölü kod görürsen sorulmadan silme, yalnızca belirt.

### 2.4 Hedef Odaklı Yürütme (Goal-Driven Execution)
* Görevleri doğrulanabilir hedeflere çevir (*"doğrulama ekle"* → geçersiz girdiler için kontrol yaz ve geçir; *"hatayı düzelt"* → hatayı yeniden üreten testi yaz ve geçir).
* Çok adımlı işlerde başlamadan önce kısa doğrulama planı çıkar:
  ```text
  1. [Adım] -> doğrula: [kontrol]
  2. [Adım] -> doğrula: [kontrol]
  ```

---

## 3. Zorunlu Araç Zinciri (Toolchain)

Geliştirme ortamında kurulu resmi araçlar dışına çıkma:

| Alan | Zorunlu Araç | Kullanılacak Komutlar | Yasaklı Alternatif |
| :--- | :--- | :--- | :--- |
| **Python (API, Simulator, dbt, Airflow)** | **`uv`** | `uv sync`, `uv add <pkg>`, `uv run pytest`, `uv run uvicorn`, `uv run dbt` | `pip`, `pip3`, global `python`, `poetry` |
| **Frontend (React, Vite, TS, Tailwind)** | **`pnpm`** & **`pnx`** | `pnpm install`, `pnpm dev`, `pnpm test`, `pnpm build`, `pnx <tool>` | `npm`, `npx`, `yarn`, `bun` |
| **API Sözleşme Testleri (`bruno/`)** | **`bru`** (Bruno CLI) | `bru run bruno --env local` | Elle yalnızca `curl` ile geçiştirme |
| **Konteyner & Yerel Yığın** | **`docker`** | `docker compose up --build`, `docker compose --profile demo up --build` | Host üzerinde kontrolsüz DB kurulumu |
| **GitHub PR & Repo İşlemleri** | **`gh`** (GitHub CLI) | `gh pr create`, `gh pr view`, `gh pr checks`, `gh pr merge --squash` | — |

---

## 4. Geliştirme Metodolojisi: Katı ve Minimal TDD

Tüm özellikler ve hata düzeltmeleri varsayılan olarak **Red → Green → Refactor** döngüsüyle geliştirilir:

1. **Red:** Üretim kodunu yazmadan **önce** başarısız olan testi yaz ve başarısız olduğunu gör.
2. **Green:** Testi geçecek en küçük ve temiz kodu yaz, geçtiğini gör.
3. **Refactor:** Testler yeşilken sadeleştir; kıdemli bir mühendis "gereksiz karmaşık" derse basitleştir.

* **Minimal Test Kuralı:** Testler de sade olmalıdır — iç implementasyon detaylarını değil **davranışı** test et. Spekülatif fixture, gereksiz mock veya soyut test yardımcıları yazma. Önemsiz tek satırlık değişiklikler ve saf config düzenlemeleri için yapay test zorlama. (Test çatısı — ör. `pytest`, `vitest` — izin verilen bağımlılıktır.)

### Zorunlu Test Kapıları (Commit & PR Öncesi)

* **Backend Birim & Entegrasyon (`pipeguard-api/`, `integrations/`):**
  ```bash
  cd pipeguard-api && uv run pytest -v
  ```
  *Deterministik test kapsamı zorunlu çekirdek modüller:*
  * `cost_formula.py` (4 eylemli maliyet hesabı, `expected_delay_hours`, konservatif `confidence`)
  * `manifest_lineage.py` (etiketsiz modelin `manifest.json` üzerinden downstream öncelik kalıtımı)
  * `yaml_policy_engine.py` (deterministik kural override'ı ve sert SLA sınırı)
  * `policy_gate.py` (`SHADOW` / `COPILOT` / `AUTOPILOT` matrisi, `PENDING_APPROVAL` fail-safe `directives`)
  * `events.py` (`idempotency_key` tekrar olay koruması, fail-open `< 350ms` timeout)
  * `dbt_sandbox.py` (geçen `dbt build` → `PR_READY`; kalan `dbt build` → `ESCALATED_TO_HUMAN`, PR açılmaz)
* **API Sözleşme Testleri (Bruno CLI):**
  ```bash
  bru run bruno --env local
  ```
* **Frontend Birim & Tip Kontrolü (`pipeguard-ui/`):**
  ```bash
  cd pipeguard-ui && pnpm test && pnpm tsc --noEmit
  ```
* **Docker Yapılandırma Doğrulaması:**
  ```bash
  docker compose config --quiet
  ```

---

## 5. Mimari ve Tasarım Kırmızı Çizgileri (Asla İhlal Etme)

### Mimari Değişmezler ([docs/architecture.md](docs/architecture.md))
1. **Katman 1'e Asla Kaynak Kod Gitmez:** `DecisionProvider`'a (`gemini-decision-1`) yalnızca olay metadata'sı gönderilir; `source_code` ve SQL gövdesi kesinlikle iletilmez.
2. **Asla Otomatik Merge Yok:** PipeGuard `AUTOPILOT` modunda dahi production dalına merge yapmaz; yalnızca `dbt build --select <model>+` ve veri farkı testinden geçen yamalar için PR açar. Test başarısızsa PR açılmaz (`ESCALATED_TO_HUMAN`).
3. **Fail-Open Zorunluluğu:** `pre_execute` kancası `< 450 ms` istemci / `< 350 ms` sunucu zaman aşımıyla çalışır; servis erişilemezse görev `RUN_NOW` ile devam eder.
4. **Salt-Okunur Repo & İzole Sandbox:** `/workspace/dbt_project` konteynere `:ro` bağlanır. Her `dbt build` yalnızca `/tmp/pipeguard-sandbox/<patch_id>/` kopyasında ve `MAX_CONCURRENT_SANDBOX_RUNS=2` semaforu altında çalışır.
5. **Tek Doğruluk Kaynağı (SSOT):** Aktif politikalar yalnızca `policies/pipeguard_policy.yaml` dosyasından okunur; her karar kaydına `policy_version_sha` yazılır.
6. **İki Kapsamlı Güvenlik:** Veri alımı `PIPEGUARD_INGEST_KEY`, yönetim/UI/WS `PIPEGUARD_ADMIN_TOKEN` ile korunur. Hiçbir gizli anahtar `.env` dışına veya tarayıcı JS paketine yazılmaz.

### Tasarım Değişmezleri ([docs/design.md](docs/design.md) & `unslop`)
1. `pipeguard-ui/` koduna dokunmadan önce `.agents/skills/unslop/SKILL.md` kurallarını uygula.
2. **Sıfır AI Slop:** Yanıp sönen (`pulsing`) nokta, neon gökkuşağı rozet, bağıran `ALL CAPS` başlık, dekoratif gradyan/glow ve emoji etiketi (`🔒`, `⛔`, `🔌`) kesinlikle yasaktır.
3. Yalnızca 1 nötr koyu skala (`#0A0A0B` / `#111113` / `#17171A`) ve 3 kontrollü sinyal rengi (`#10B981`, `#E5A00D`, `#E5484D`) kullanılır; rutin eylemler (`Scale up`, `Defer`, `Downgrade`, `Run now`) nötr ikon + tipografi ile gösterilir.

---

## 6. Git Commit ve Branch Özeti

* **Commit Standardı (Conventional Commits):** `<type>(<scope>): <kısa emir kipi açıklama>`
  * `type`: `feat`, `fix`, `test`, `refactor`, `docs`, `chore`, `ci`, `perf`
  * `scope`: `api`, `ui`, `providers`, `sandbox`, `policy`, `dbt`, `airflow`, `simulator`, `bruno`, `db`, `docker`, `docs`
  * Örnek: `test(policy): add weekend non-finance scale-up override specs`
* **Atomic Commit Zorunluluğu:** Her commit tek bir mantıksal değişikliği (tek modül/özellik/test adımı) içerir; birden fazla bağımsız servisi veya katmanı tek büyük commit içinde birleştirme.
* **`main` Dalı Korumalıdır:** Doğrudan `main` üzerine commit/push yapma. Kısa ömürlü feature dalları aç (`<type>/<kullanici>/<ozet>`), PR öncesi `git rebase origin/main` yap ve tüm testleri çalıştır.
* **Conflict Kuralları:** Kilit dosyalarını (`uv.lock`, `pnpm-lock.yaml`) asla elle çözme, ilgili araçla yeniden üret. Tam conflict prosedürü için [CONTRIBUTING.md](CONTRIBUTING.md) dosyasını takip et.
