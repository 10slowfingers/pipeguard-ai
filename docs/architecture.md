# PipeGuard AI — Sistem Mimarisi Dokümantasyonu (`architecture.md`)

**Sürüm:** 2.1.0 (Mimari İnceleme Sonrası Sertleştirilmiş Spesifikasyon)  
**Kategori:** Scheduler-Level Agentic FinOps & Verified Self-Healing Data Infrastructure  
**Mimari Model:** Apache Airflow / dbt Ekosistemi İçin Pre-Flight Karar Kapısı, Tek Maliyet Formülü, Git-Native Deterministik Politika Motoru ve Test Edilmiş PR Onarım Hattı

---

## 1. Sistem Genel Bakışı ve Mimari Diyagram

PipeGuard AI, mevcut veri orkestrasyon sistemlerinin (**Apache Airflow** ve **dbt**) üzerine **sıfır sensörlü (zero-sensor) scheduler eklentisi** olarak konumlanan, açık çekirdekli ve kendi ortamında barındırılabilir (self-hosted) bir FinOps ve otonom onarım kontrol düzlemidir.

### 1.1 Rekabetçi Mimari Konumlandırma (7 Temel İlke)

Geleneksel veri gözlemlenebilirliği ve FinOps platformları (Unravel, Revefi, Acceldata, Datadog) ağırlıklı olarak **warehouse/cluster seviyesinde** durur, iş bittikten sonra telemetriyi inceler ve kurumsal satış modeliyle ilerler. PipeGuard AI mimarisini yedi somut ilke üzerine kurar:

1. **Scheduler Seviyesinde, İş Başlamadan Önce Karar (`pre_execute`):** Kararı warehouse için değil, görevin kendisi için bulut sunucusu açılmadan önce (~150–250 ms, `< 500 ms` bütçesiyle) verir.
2. **Fail-Open Güvencesi:** Karar servisine ulaşılamazsa veya zaman aşımı oluşursa görev varsayılan davranışla (`RUN_NOW`) çalışır; PipeGuard asla tek arıza noktası (SPOF) olmaz.
3. **Tek Maliyet Formülü:** Maliyet optimizasyonu ile SLA güvenilirliğini ayrı modüller olarak değil, her aday eylem $a$ için tek matematiksel formülde tartar:
   $$\text{maliyet}(a) = \text{compute}(a) + P(\text{SLA ihlali} \mid a) \times \text{beklenen gecikme (saat)} \times \text{saatlik ihlal maliyeti}$$
4. **Kurallar Git'te Durur (Git-Native Governance):** İş önceliği ve ihlal maliyeti satıcı panelinde değil, ekibin `dbt` reposunda (`meta.pipeguard`) saklanır; etiketsiz modeller `manifest.json` lineage'ı üzerinden downstream'deki en yüksek seviyeyi devralır. Doğal dil kuralları `pipeguard_policy.yaml` için PR olarak derlenir ve **insan birleştirmeden devreye girmez**.
5. **Sadece Test Edilmiş PR — Asla Otomatik Merge Yok:** Hata (`on_failure_callback`) anında üretilen kod yaması izole sandbox'ta gerçek `dbt build --select <model>+` ve satır/veri farkı testinden geçmeden PR açılmaz; test başarısızsa olay gerekçesiyle insana devredilir (`ASK_HUMAN`). PipeGuard production dalına asla otomatik merge yapmaz.
6. **Değiştirilebilir Sağlayıcılar & Sıfır Kaynak Kod Sızıntısı:** Karar katmanı (`DecisionProvider`) **asla kaynak kod görmez** (yalnızca olay metadata'sı gider). Onarım katmanı (`RepairProvider`) OpenRouter (`meta/muse-spark-open`) ile yerel **Muse Glimmer (30B, Apache 2.0)** arasında tek ayarla değiştirilebilir.
7. **Açık Çekirdek & Self-Servis Kurulum:** Tek `docker compose up` komutuyla 10 dakikadan kısa sürede kendi VPC'nizde çalışır; 14 günlük salt-okunur **Gölge Mod (Shadow Mode)** ile canlıya geçmeden önce doğruluk ve simüle edilmiş tasarruf raporu üretir.

### 1.2 Sistem Topolojisi ve Servis İletişim Diyagramı

```mermaid
flowchart LR
    subgraph ProdOrchestrators["Canlı Veri Altyapısı (Airflow + dbt)"]
        AF_PRE["Airflow Eklentisi: pre_execute\n(İş Başlamadan Önce — Fail-Open)"]
        AF_FAIL["Airflow Eklentisi: on_failure_callback\n(Hata / Schema Drift Anında)"]
        DBT_REPO["dbt Repo (Git)\nmeta.pipeguard + manifest.json\n+ pipeguard_policy.yaml"]
    end

    subgraph DockerHost["Docker Compose Ortamı (pipeguard-net)"]
        SIM["dag-simulator\n(Python 3.12 + Asyncio)\nOpsiyonel Demo Profili (--profile demo)"]
        API["pipeguard-api\n(Python 3.12 + FastAPI)\nMaliyet Formülü, YAML Politika,\ndbt-duckdb Sandbox & PR Motoru\nPort: 8000"]
        DB[("db\n(PostgreSQL 16 Alpine)\ndecision_log, patches, policies,\nmetrics, integrations, audit\nPort: 5432")]
        UI["pipeguard-ui\n(React + Vite + TS + Tailwind)\nNginx Control Tower SPA\nPort: 3000"]
    end

    subgraph PluggableAI["Değiştirilebilir AI Sağlayıcıları & Git"]
        DEC["DecisionProvider\nVarsayılan: gemini-decision-1\n(Yalnızca Metadata / 0 Output Token)"]
        REP_CLOUD["RepairProvider (Bulut)\nOpenRouter: meta/muse-spark-open\n(1M Context / Diff & YAML Derleyici)"]
        REP_LOCAL["RepairProvider (Yerel)\nMuse Glimmer 30B (Apache 2.0)\n(Kod Dışarı Çıkmaz)"]
        GH["GitHub REST API\n(Yalnızca Test Edilmiş PR & YAML PR\nAsla Auto-Merge Yok)"]
    end

    AF_PRE -->|"POST /api/v1/webhooks/airflow\nSenkron Pre-Flight (<500ms)"| API
    AF_FAIL -->|"POST /api/v1/webhooks/airflow\n(Traceback + Dosya Bağlamı)"| API
    DBT_REPO -.->|"manifest.json & pipeguard_policy.yaml"| API
    SIM -.->|"Demo Trafiği (--profile demo)"| API
    API <-->|"Async SQL (asyncpg)"| DB
    API -->|"1. Katman: Yalnızca Metadata"| DEC
    DEC -->|"Paralel P(ihlal|a) + Risk + Güven"| API
    API -->|"2. Katman: REPAIR_CODE / YAML PR"| REP_CLOUD
    API -.->|"Yerel Mod Seçiliyse"| REP_LOCAL
    API -->|"dbt build + Veri Farkı Geçtiyse PR"| GH
    API <-->|"WebSocket /ws/stream"| UI
    UI -->|"REST /api/v1/*"| API
```

### 1.3 Servis Sorumluluk Matrisi

| Servis | Teknoloji Yığını | Sorumluluk Alanı | Ağ Erişimi |
| :--- | :--- | :--- | :--- |
| **`pipeguard-api`** | Python 3.12, FastAPI, Uvicorn, `google-genai`, `openai`, `dbt-core`, `dbt-duckdb`, `pyyaml`, SQLAlchemy 2.0 (`asyncpg`) | İki kancalı Airflow/dbt webhook alımı (`pre_execute` + `on_failure`), `manifest.json` lineage öncelik kalıtımı, `DecisionProvider` (yalnızca metadata), Tek Maliyet Formülü hesaplayıcısı, deterministik `pipeguard_policy.yaml` motoru, `RepairProvider` (OpenRouter / yerel Glimmer), gerçek `dbt build --select model+` + veri farkı sandbox doğrulayıcısı, GitHub PR / `.patch` ihracı, Gölge Mod raporu, REST & WebSocket sunucusu. | Dahili (`pipeguard-net`) + Harici HTTPS (Google API, OpenRouter/Yerel LLM, GitHub API) + Host Port `8000` |
| **`pipeguard-ui`** | React 18, Vite, TypeScript, Tailwind CSS, Lucide Icons, Nginx | Single-Pane Control Tower arayüzü, yan yana Maliyet Formülü karşılaştırması, `Shadow`/`Copilot`/`Autopilot` güven anahtarı, `CalibrationPopover`, GitHub-style Diff & `dbt build` veri farkı kanıt paneli, YAML Politika PR oluşturucu, sağlayıcı seçici (`Muse Spark` ↔ `Glimmer`) ve Gölge Mod / Denetim ekranları. | Dahili (`pipeguard-net`) + Host Port `3000` (`/api` ve `/ws` ters vekil) |
| **`dag-simulator`** | Python 3.12, `asyncio`, `httpx` | **Opsiyonel Demo Profili (`--profile demo`):** Demo ve değerlendirme sırasında gerçekçi Fraud (kritik) / Marketing (ertelenebilir) yükleri, etiketsiz model kalıtımı, cumartesi politika ihlali, geçen ve kalan şema/SQL hataları üretir (`source_mode: "demo"`). | Yalnızca dahili (`pipeguard-net`) |
| **`db`** | PostgreSQL 16 Alpine | `events`, `decisions` (`decision_log`), `code_patches`, `sla_policies`, `cost_metrics` ana tabloları ile `lineage_edges`, `integrations`, `audit_logs` ve `system_state` tablolarının kalıcı depolanması. | Dahili (`pipeguard-net`) + Opsiyonel Host Port `5432` |

---

## 2. İki Kancalı Karar, Maliyet Formülü ve Onarım Boru Hattı

PipeGuard AI, veri boru hattına **iki ayrı kanca** ile bağlanır:
1. **`pre_execute` (İş Başlamadan Önce):** Yalnızca olay metadata'sıyla çalışır (kaynak kod asla gönderilmez); ~150–250 ms içinde maliyet formülü ve deterministik YAML politikalarıyla zamanlama/compute kararını döner.
2. **`on_failure_callback` (Hata / Schema Drift Anında):** Görev başarısız olduğunda tetiklenir; 2. Katman (`RepairProvider`) ile yama üretir, sandbox'ta `dbt build --select <model>+` + veri farkı doğrulamasını çalıştırır ve yalnızca test geçerse GitHub PR açar.

### 2.1 Uçtan Uca Veri ve Kontrol Akışı (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    participant AF as Airflow Eklentisi (veya Demo)
    participant API as pipeguard-api
    participant GIT as dbt Repo (manifest.json + YAML)
    participant DEC as DecisionProvider (gemini-decision-1)
    participant REP as RepairProvider (Spark Open / Glimmer)
    participant DB as db (PostgreSQL)
    participant UI as pipeguard-ui

    rect rgb(20, 26, 36)
        Note over AF,UI: AKIŞ A — PRE-FLIGHT KARAR (pre_execute · Fail-Open < 500ms)
        AF->>API: POST /api/v1/webhooks/airflow (hook_phase="pre_execute", yalnızca metadata)
        API->>GIT: dbt meta.pipeguard + manifest.json downstream kalıtımı oku
        API->>DEC: Paralel noul P(ihlal|a) + sla_risk_score (0 output token, kaynak kod YOK)
        DEC-->>API: {P(ihlal|RUN_NOW), P(ihlal|DEFER), P(ihlal|DOWNGRADE), P(ihlal|SCALE_UP), confidence}
        API->>API: Maliyet Formülü: compute(a) + P(ihlal|a) * gecikme * breach_cost_per_hour
        API->>GIT: Deterministik pipeguard_policy.yaml değerlendir (Model önerir, kural geçersiz kılar)
        API->>API: Otonomi Modu & Güven Eşiği (>= 0.85) + SLA Sınır Kontrolü
        API->>DB: decision_log + cost_metrics kaydet
        API-->>AF: 200 OK senkron directives (RUN_NOW / DEFER / DOWNGRADE / SCALE_UP / ASK_HUMAN)
        API-->>UI: WS broadcast: decision.created + metrics.updated
    end

    rect rgb(36, 20, 26)
        Note over AF,UI: AKIŞ B — HATA & DOĞRULANMIŞ PR (on_failure_callback)
        AF->>API: POST /api/v1/webhooks/airflow (hook_phase="on_failure", traceback + kaynak dosya)
        API->>DEC: Olay metadata'sı ile is_code_error teyidi
        DEC-->>API: action = REPAIR_CODE
        API-->>UI: WS broadcast: patch.generating
        API->>REP: traceback + model SQL/Python + schema_diff (Bulut Spark Open veya Yerel Glimmer)
        REP-->>API: {root_cause, unified_diff, patched_code}
        API-->>UI: WS broadcast: patch.verifying
        API->>API: İzole /tmp/pipeguard-sandbox/{patch_id} kopyası -> "dbt build --select model+" + Satır/Veri Farkı
        alt Sandbox & Veri Farkı GEÇTİ
            API->>DB: code_patches (COPILOT: PR_READY / AUTOPILOT: PR_OPENED) — Auto-merge YOK
            API-->>UI: WS broadcast: patch.generated
        else Sandbox veya Veri Farkı BAŞARISIZ
            API->>DB: code_patches (status=ESCALATED_TO_HUMAN, pr_url=null) — PR AÇILMAZ
            API-->>UI: WS broadcast: patch.generated (İnsana Devredildi)
        end
    end
```

### 2.2 Tek Maliyet Formülü, `manifest.json` Kalıtımı ve Deterministik Politika Motoru

#### A. Tek Maliyet Formülü (İlke 3)
Her `pre_execute` çağrısında 4 aday eylem ($a \in \{\text{RUN\_NOW}, \text{DEFER}, \text{DOWNGRADE}, \text{SCALE\_UP}\}$) için beklenen toplam maliyet deterministik olarak hesaplanır:

$$\text{maliyet}(a) = \text{compute}(a) + P(\text{SLA ihlali} \mid a) \times \text{beklenen\_gecikme\_saat}(a) \times \text{breach\_cost\_per\_hour}$$

* `compute(a)`: Görünür fiyat tablosundan hesaplanır (`xs-2vcpu` → `xl-32vcpu`, on-demand veya spot saatlik tarife × `estimated_duration_sec(a)`).
* `P(SLA ihlali | a)`: `DecisionProvider` (`gemini-decision-1`) tarafından her aday eylem için paralel `noul` sorusundan dönen kalibre olasılıktır (`0.01–0.99`).
* `beklenen_gecikme_saat(a)`: Sabit tahmini sayı yerine görev telemetrisinden deterministik hesaplanır:
  `estimated_duration_sec(a) = avg_duration_sec * volume_multiplier / tier_speed_factor(a)`
  `beklenen_gecikme_saat(a) = clamp((estimated_duration_sec(a) + defer_sec(a) - deadline_sec) / 3600, min=0.25, max=4.0)`
* `breach_cost_per_hour`: Doğrudan ekibin dbt `schema.yml` dosyasındaki `meta.pipeguard` etiketinden okunur.
* **Konservatif Güven Hesabı:** `DecisionResult.confidence`, kazanan aday eylem ile temel `RUN_NOW` sorusunun kalibre güven skorlarının minimumudur (`min(winner.confidence, baseline.confidence)`); böylece iki olasılıktan biri belirsizse karar insan onayına düşer.
* Formül en düşük toplam maliyete sahip eylemi (`argmin`) aday karar olarak seçer ve tüm 4 eylemin ayrıntılı dökümünü `decision_log.cost_breakdown` içine kaydeder.

#### B. Git'te Öncelik ve `manifest.json` Lineage Kalıtımı (İlke 4)

```yaml
# dbt_project/models/schema.yml
models:
  - name: fraud_features
    meta:
      pipeguard:
        tier: critical
        sla: "06:00"
        breach_cost_per_hour: 5000
  - name: marketing_weekly
    meta:
      pipeguard:
        tier: deferrable
        window: "02:00-07:00"
        breach_cost_per_hour: 0
```

* **Kalıtım Kuralı (`manifest_lineage.py`):** Bir modelin (ör. `stg_transactions`) üzerinde `meta.pipeguard` etiketi yoksa, PipeGuard `manifest.json` içindeki `child_map` grafiğini yürüyerek aşağı akıştaki (downstream) tüm tüketicileri tarar ve **en yüksek öncelik seviyesini (`tier`) ile en yüksek `breach_cost_per_hour` değerini otomatik devralır** (`inherited_from: "fraud_features"`). `/workspace/dbt_project` salt-okunur (`:ro`) bağlı olduğundan, açılışta `manifest.json` yoksa `dbt parse --target-path /tmp/pipeguard-manifest --log-path /tmp/pipeguard-logs` çalıştırılır.

#### C. Deterministik YAML Politika Motoru — Modelden Sonra Çalışır (`yaml_policy_engine.py`)
Doğal dille girilen kurallar (*"Hafta sonları finans tabloları hariç sunucu büyütme"*) `RepairProvider` tarafından aşağıdaki `pipeguard_policy.yaml` formatına derlenir ve **Git PR olarak önerilir**. Kural insan tarafından birleştirilmeden (`MERGED`) yürürlüğe girmez.

```yaml
# policies/pipeguard_policy.yaml
version: 1
policies:
  - id: no_weekend_scale_up_non_finance
    description: "Hafta sonları finans tabloları hariç sunucu büyütme"
    when:
      days_of_week: ["SATURDAY", "SUNDAY"]
      exclude_domains: ["finance"]
      proposed_action: "SCALE_UP"
    then:
      override_action: "DEFER"
      reason: "Hafta sonu finans dışı SCALE_UP kuralı nedeniyle ertelendi"
```

* **Tek Doğruluk Kaynağı (Single Source of Truth — SSOT):** Aktif politika değerlendirmesi her zaman Git'ten gelen `policies/pipeguard_policy.yaml` dosyasından okunur (atomik yükleme + YAML şema doğrulaması); bu dosyanın SHA-256 özeti (`policy_version_sha`) her `decision_log` kaydına yazılır. PostgreSQL'deki `sla_policies` tablosu yalnızca öneri / PR yaşam döngüsünü (`PENDING_MERGE` → `MERGED`/`REJECTED`) izler; böylece Git ile veritabanı arasında split-brain oluşmaz. `GITHUB_TOKEN` tanımlıysa politika değişikliği gerçek GitHub PR'ı olarak açılır; yerel modda `/merge` atomik dosya değişimi (`tempfile` + `os.replace`) ile YAML'ı günceller.
* **Sert SLA Sınırı (G1.2):** `DEFER` kararı (modelden veya politikadan gelse dahi) görevin bitişini `sla` zamanının dışına taşıyacaksa politika motoru `DEFER`'i otomatik engeller ve `RUN_NOW` veya `ASK_HUMAN` olarak düzeltir.

#### D. Karar Eşiği (`confidence >= 0.85`) ve Otonomi Modu Yürütme Matrisi

| Otonomi Modu | `confidence` | Eylem (`action`) | `sla_risk_score` | Nihai Durum | Gerçekleşen Davranış |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`SHADOW`** | Herhangi | Herhangi | Herhangi | `SIMULATED` | 14 günlük salt-okunur gölge mod: hiçbir görevi ertelemez/ölçeklemez, PR açmaz; yalnızca `decision_log` ve simüle tasarruf raporunu kaydeder. |
| **`COPILOT`** | `< 0.85` | Herhangi | Herhangi | `PENDING_APPROVAL` (`ASK_HUMAN`) | Güven eşiği altı; insan onay kartına düşer. |
| **`COPILOT`** | `>= 0.85` | `RUN_NOW` | Herhangi | `AUTO_APPLIED` | Görev varsayılan kaynakla hemen çalışır. |
| **`COPILOT`** | `>= 0.85` | `DEFER` \| `DOWNGRADE` | `< 4.0` | `AUTO_APPLIED` | Düşük riskli işlerde SLA içinde kalarak otomatik erteler/küçültür. |
| **`COPILOT`** | `>= 0.85` | `DEFER` \| `DOWNGRADE` | `>= 4.0` | `PENDING_APPROVAL` | Yüksek risk eşiği; insan onayı bekler. |
| **`COPILOT`** | `>= 0.85` | `SCALE_UP` | Herhangi | `PENDING_APPROVAL` | Ek maliyetli kaynak büyütme; insan onayı bekler. |
| **`COPILOT`** | `>= 0.85` | `REPAIR_CODE` | Herhangi | `PR_READY` *(test geçtiyse)* / `ESCALATED_TO_HUMAN` *(kaldıysa)* | Sandbox `dbt build` + veri farkı geçerse onay sonrası PR açılır; kalırsa PR açılmaz. |
| **`AUTOPILOT`** | `< 0.85` | Herhangi | Herhangi | `PENDING_APPROVAL` (`ASK_HUMAN`) | `0.85` eşiği zorunlu güvenlik duvarıdır. |
| **`AUTOPILOT`** | `>= 0.85` | `RUN_NOW` \| `DEFER` \| `DOWNGRADE` \| `SCALE_UP` | Herhangi | `AUTO_APPLIED` | Deterministik YAML politikaları izin veriyorsa anında uygulanır. |
| **`AUTOPILOT`** | `>= 0.85` | `REPAIR_CODE` | Herhangi | `PR_OPENED` *(test geçtiyse)* / `ESCALATED_TO_HUMAN` *(kaldıysa)* | **Asla otomatik merge yapmaz (G5.4):** `dbt build` ve veri farkı geçerse test edilmiş GitHub PR'ı otomatik açar, birleştirmeyi insana bırakır. Test kalırsa PR açmaz. |

* **Fail-Open ve Senkron HITL Garantisi (G1.4):**
  * Airflow `pre_execute` hook'u için istemci zaman aşımı `450 ms`, `DecisionProvider` sunucu içi üst zaman aşımı `350 ms`'dir. Servis erişilemezse hook hatayı yutar ve `RUN_NOW` (`applied: false`) ile devam eder.
  * **Onay Bekleyen (`PENDING_APPROVAL`) ve `SHADOW` Durumlarında `directives` Kuralı:** `pre_execute` isteği insan tıklamasını senkron bekleyemez. Bu yüzden:
    * `SHADOW` modunda `directives` her zaman `{applied: false, execute_immediately: true, target_tier: current_tier, defer_seconds: 0}` (kesin no-op) döner.
    * `PENDING_APPROVAL` + yüksek risk (`sla_risk_score >= 7.5`) durumunda görev bekletilirse SLA ihlali oluşacağından `directives` güvenli varsayılanla `{applied: false, execute_immediately: true, target_tier: current_tier}` döner (onay kartı arayüzde kaydedilir).
    * `PENDING_APPROVAL` + düşük-orta risk (`sla_risk_score < 7.5`, SLA boşluğu var) durumunda `directives` `{applied: false, execute_immediately: false, defer_seconds: 300, approval_poll_url: "/api/v1/decisions/{id}"}` döner; Airflow worker slotu tutmadan bekler ve SLA yaklaşmadan onay gelmezse `RUN_NOW` ile fail-open çalışır.
* **İdempotency (Tekrar Olay Koruması) ve Kaynak İzolasyonu:**
  * Her olay `idempotency_key = "{dag_id}:{task_id}:{run_id}:{hook_phase}:{try_number}"` anahtarıyla tekilleştirilir. Airflow retry veya ağ tekrarında aynı anahtar gelirse yeni AI çağrısı yapılmaz, mevcut `DecisionResult` önbellekten döner (çift fatura hesabı ve çift PR önlenir).
  * Ağır `dbt build` sandbox süreçleri, `pre_execute` (< 500 ms) akışını CPU açısından boğmamak için `asyncio.Semaphore(2)` havuzunda, `60s` alt-süreç zaman aşımıyla ve **salt-okunur (`:ro`) bağlanan `/workspace/dbt_project` dizininin `/tmp/pipeguard-sandbox/<patch_id>/` altına alınan geçici kopyasında** izole DuckDB dosyasıyla yürütülür.

### 2.3 Değiştirilebilir Sağlayıcı Arayüzleri (`DecisionProvider` & `RepairProvider`)

#### Katman 1: `DecisionProvider` — Varsayılan `GeminiDecisionProvider` (`google-genai` SDK)

> **Gizlilik Kuralı (G6.4):** `DecisionProvider`'a **yalnızca olay metadata'sı** (DAG/task adı, satır hacmi, compute katmanı, lineage seviyesi, SLA) gönderilir; `source_code` ve SQL gövdesi asla bu katmana iletilmez. Ayrıca gereksiz soru yükünü önlemek için `pre_execute` aşamasında yalnızca 4 maliyet olasılığı + `sla_risk_score`, `on_failure` aşamasında yalnızca `is_code_error` sorulur.

```python
# pipeguard-api/app/providers/gemini_decision.py
import asyncio
from google import genai

class GeminiDecisionProvider(DecisionProvider):
    def __init__(self, api_key: str):
        self.client = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )

    async def evaluate_pre_flight(self, metadata_context_json: str) -> PreFlightProbs:
        # Tek ileri besleme (single forward pass) — ~150-250 ms, 0 output token ($0.10 / 1M input token)
        result = await asyncio.wait_for(
            asyncio.to_thread(
                self.client.decisions.create,
                model="gemini-decision-1",
                input=metadata_context_json,
                questions={
                    "breach_run_now": {
                        "type": "noul",
                        "instructions": "Görev mevcut kaynakla şimdi çalışırsa SLA ihlali olur mu?",
                    },
                    "breach_defer": {
                        "type": "noul",
                        "instructions": "Görev ucuz zaman penceresine ertelenirse SLA ihlali olur mu?",
                    },
                    "breach_downgrade": {
                        "type": "noul",
                        "instructions": "Görev bir alt compute katmanında çalışırsa SLA ihlali olur mu?",
                    },
                    "breach_scale_up": {
                        "type": "noul",
                        "instructions": "Görev bir üst compute katmanına çıkarılırsa yine de SLA ihlali olur mu?",
                    },
                    "sla_risk_score": {
                        "type": "score",
                        "instructions": "Bu olayın kritik SLA riskini 0-5 sıralı rubrik üzerinde derecelendir.",
                        "criteria": [
                            "0 - Sıfır risk: Önemsiz arka plan görevi.",
                            "1 - Çok düşük risk: Erteleme veya küçültme SLA'yı etkilemez.",
                            "2 - Düşük-orta risk: Copilot otomatik optimizasyon sınırında.",
                            "3 - Orta-yüksek risk: İç raporlama tabloları gecikebilir.",
                            "4 - Yüksek risk: Kritik iş birimi SLA ihlali olasılığı yüksek.",
                            "5 - Kritik risk: Canlı finans/fraud sisteminde acil SLA ihlali.",
                        ],
                    },
                },
            ),
            timeout=0.35,  # 350ms üst sınır -> Airflow 450ms bütçesi içinde fail-open garantisi
        )
        # Konservatif kalibrasyon: karar güveni = min(kazanan_eylem.confidence, breach_run_now.confidence)
        # on_failure aşaması için ayrı evaluate_failure() metodu yalnızca is_code_error (noul) sorar.
```

#### Katman 2: `RepairProvider` — OpenRouter (`meta/muse-spark-open`) ve Yerel `Muse Glimmer` (Apache 2.0)

İki sağlayıcı da OpenAI-uyumlu `AsyncOpenAI` istemcisi üzerinden çalışır; kullanıcı arayüzden veya API'den anlık geçiş yapabilir. Yerel `Muse Glimmer` seçildiğinde **hiçbir kaynak kod dış ağa çıkmaz**.

```python
# pipeguard-api/app/providers/repair_providers.py
from openai import AsyncOpenAI

class OpenAICompatibleRepairProvider(RepairProvider):
    """Hem OpenRouter (meta/muse-spark-open) hem yerel Muse Glimmer (Apache 2.0) için ortak adaptör."""
    def __init__(self, base_url: str, api_key: str, model_name: str, provider_id: str):
        self.provider_id = provider_id
        self.model_name = model_name
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key)

    async def generate_patch(self, repair_context_json: str) -> RawPatchOutput:
        completion = await self.client.chat.completions.create(
            model=self.model_name,
            temperature=0.1,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": REPAIR_SYSTEM_PROMPT},
                {"role": "user", "content": repair_context_json},
            ],
            timeout=60.0,
        )
        return RawPatchOutput.model_validate_json(completion.choices[0].message.content)
```

---

## 3. Veri Şemaları ve API Kontratları

### 3.1 Gelen Pipeline Olayı (`PipelineEvent`)

#### JSON Schema (Draft 2020-12)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://pipeguard.ai/schemas/pipeline-event.json",
  "title": "PipelineEvent",
  "type": "object",
  "required": [
    "event_id",
    "timestamp",
    "hook_phase",
    "orchestrator",
    "dag_id",
    "task_id",
    "run_id",
    "event_type",
    "environment",
    "compute",
    "telemetry",
    "sla"
  ],
  "properties": {
    "event_id": { "type": "string", "format": "uuid" },
    "timestamp": { "type": "string", "format": "date-time" },
    "hook_phase": {
      "type": "string",
      "enum": ["pre_execute", "on_failure"],
      "description": "pre_execute: iş başlamadan önce maliyet kararı; on_failure: arıza sonrası onarım."
    },
    "orchestrator": { "type": "string", "enum": ["airflow", "dbt", "spark"] },
    "dag_id": { "type": "string", "minLength": 1, "maxLength": 128 },
    "task_id": { "type": "string", "minLength": 1, "maxLength": 128 },
    "dbt_model": { "type": ["string", "null"], "examples": ["fct_revenue", "fraud_features", "marketing_weekly"] },
    "run_id": { "type": "string", "minLength": 1, "maxLength": 128 },
    "try_number": { "type": "integer", "minimum": 1, "default": 1 },
    "idempotency_key": { "type": "string", "maxLength": 160, "description": "dag_id:task_id:run_id:hook_phase:try_number — tekrar olay koruması." },
    "event_type": {
      "type": "string",
      "enum": ["TASK_QUEUED", "VOLUME_SPIKE", "OOM_ERROR", "SCHEMA_DRIFT", "SQL_ERROR", "OVERPROVISIONED_RUN"]
    },
    "environment": { "type": "string", "enum": ["production", "staging"] },
    "source_mode": { "type": "string", "enum": ["live", "demo"], "default": "live" },
    "domain": { "type": "string", "examples": ["finance", "fraud", "marketing", "core_etl"] },
    "compute": {
      "type": "object",
      "required": ["current_tier", "estimated_run_cost_usd", "avg_duration_sec"],
      "properties": {
        "current_tier": { "type": "string", "enum": ["xs-2vcpu", "sm-4vcpu", "md-8vcpu", "lg-16vcpu", "xl-32vcpu"] },
        "estimated_run_cost_usd": { "type": "number", "minimum": 0 },
        "avg_duration_sec": { "type": "integer", "minimum": 1 },
        "cpu_utilization_pct": { "type": "number", "minimum": 0, "maximum": 100 },
        "memory_utilization_pct": { "type": "number", "minimum": 0, "maximum": 100 }
      }
    },
    "telemetry": {
      "type": "object",
      "required": ["row_count", "baseline_row_count", "volume_multiplier"],
      "properties": {
        "row_count": { "type": "integer", "minimum": 0 },
        "baseline_row_count": { "type": "integer", "minimum": 1 },
        "volume_multiplier": { "type": "number", "minimum": 0 },
        "queue_delay_sec": { "type": "integer", "minimum": 0 }
      }
    },
    "sla": {
      "type": "object",
      "required": ["deadline_minutes", "business_criticality"],
      "properties": {
        "deadline_minutes": { "type": "integer", "minimum": 1 },
        "sla_clock_utc": { "type": ["string", "null"], "examples": ["06:00"] },
        "business_criticality": { "type": "string", "enum": ["deferrable", "low", "medium", "high", "critical"] },
        "breach_cost_per_hour": { "type": "number", "minimum": 0 },
        "inherited_from": { "type": ["string", "null"], "description": "Etiketsiz modelin manifest.json üzerinden devraldığı downstream model adı." },
        "downstream_consumers": { "type": "array", "items": { "type": "string" } }
      }
    },
    "error_context": {
      "type": ["object", "null"],
      "description": "Yalnızca hook_phase='on_failure' iken bulunur; DecisionProvider'a asla gönderilmez.",
      "properties": {
        "error_class": { "type": "string" },
        "traceback": { "type": "string" },
        "file_path": { "type": "string" },
        "language": { "type": "string", "enum": ["sql", "python"] },
        "source_code": { "type": "string" },
        "schema_diff": {
          "type": ["object", "null"],
          "properties": {
            "table_name": { "type": "string" },
            "removed_columns": { "type": "array", "items": { "type": "string" } },
            "added_columns": { "type": "array", "items": { "type": "string" } },
            "renamed_columns": { "type": "object", "additionalProperties": { "type": "string" } }
          }
        }
      }
    }
  }
}
```

#### Örnek Yük (`pre_execute` — Yüksek Hacimli `fraud_features` Olayı)

```json
{
  "event_id": "9f3c2d84-6a1e-4b22-9f0c-12a8f7c31102",
  "timestamp": "2026-12-05T05:15:10Z",
  "hook_phase": "pre_execute",
  "orchestrator": "airflow",
  "dag_id": "risk_hourly_scoring",
  "task_id": "dbt_run_fraud_features",
  "dbt_model": "fraud_features",
  "run_id": "scheduled__2026-12-05T05:00:00+00:00",
  "try_number": 1,
  "idempotency_key": "risk_hourly_scoring:dbt_run_fraud_features:scheduled__2026-12-05T05:00:00+00:00:pre_execute:1",
  "event_type": "VOLUME_SPIKE",
  "environment": "production",
  "source_mode": "live",
  "domain": "fraud",
  "compute": {
    "current_tier": "md-8vcpu",
    "estimated_run_cost_usd": 12.00,
    "avg_duration_sec": 900,
    "cpu_utilization_pct": 88.5,
    "memory_utilization_pct": 79.2
  },
  "telemetry": {
    "row_count": 18400000,
    "baseline_row_count": 4800000,
    "volume_multiplier": 3.83,
    "queue_delay_sec": 35
  },
  "sla": {
    "deadline_minutes": 45,
    "sla_clock_utc": "06:00",
    "business_criticality": "critical",
    "breach_cost_per_hour": 5000,
    "inherited_from": null,
    "downstream_consumers": ["realtime_fraud_api", "risk_ops_dashboard"]
  },
  "error_context": null
}
```

---

### 3.2 Karar Çıktısı ve Tek Maliyet Formülü Dökümü (`DecisionResult` / `decision_log`)

#### JSON Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://pipeguard.ai/schemas/decision-result.json",
  "title": "DecisionResult",
  "type": "object",
  "required": [
    "decision_id",
    "event_id",
    "decision_provider",
    "action",
    "sla_risk_score",
    "confidence",
    "latency_ms",
    "output_tokens",
    "autonomy_mode",
    "execution_status",
    "cost_breakdown",
    "directives",
    "estimated_cost_delta_usd",
    "created_at"
  ],
  "properties": {
    "decision_id": { "type": "string", "format": "uuid" },
    "event_id": { "type": "string", "format": "uuid" },
    "decision_provider": { "type": "string", "examples": ["gemini-decision-1", "muse-ember", "local:muse-glimmer"] },
    "action": {
      "type": "string",
      "enum": ["RUN_NOW", "DEFER", "DOWNGRADE", "SCALE_UP", "REPAIR_CODE", "ASK_HUMAN"]
    },
    "sla_risk_score": { "type": "number", "minimum": 0.0, "maximum": 10.0 },
    "confidence": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "latency_ms": { "type": "number", "minimum": 0 },
    "output_tokens": { "type": "integer", "minimum": 0 },
    "autonomy_mode": { "type": "string", "enum": ["SHADOW", "COPILOT", "AUTOPILOT"] },
    "execution_status": {
      "type": "string",
      "enum": ["AUTO_APPLIED", "PENDING_APPROVAL", "APPROVED", "REJECTED", "SIMULATED"]
    },
    "cost_breakdown": {
      "type": "array",
      "description": "Her aday eylem için maliyet(a) = compute(a) + P(ihlal|a) * gecikme * breach_cost_per_hour hesabı.",
      "items": {
        "type": "object",
        "required": ["action", "compute_usd", "breach_probability", "expected_delay_hours", "expected_breach_cost_usd", "total_expected_cost_usd", "selected"],
        "properties": {
          "action": { "type": "string", "enum": ["RUN_NOW", "DEFER", "DOWNGRADE", "SCALE_UP"] },
          "target_tier": { "type": "string" },
          "compute_usd": { "type": "number" },
          "breach_probability": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
          "expected_delay_hours": { "type": "number", "minimum": 0.0 },
          "expected_breach_cost_usd": { "type": "number", "minimum": 0.0 },
          "total_expected_cost_usd": { "type": "number", "minimum": 0.0 },
          "selected": { "type": "boolean" },
          "blocked_by_policy": { "type": ["string", "null"] }
        }
      }
    },
    "policy_override": {
      "type": ["object", "null"],
      "properties": {
        "policy_id": { "type": "string" },
        "original_action": { "type": "string" },
        "enforced_action": { "type": "string" },
        "reason": { "type": "string" }
      }
    },
    "directives": {
      "type": "object",
      "required": ["applied", "execute_immediately", "target_tier", "defer_seconds"],
      "properties": {
        "applied": { "type": "boolean", "description": "SHADOW veya PENDING_APPROVAL durumunda false; karar canlı uygulanmadı." },
        "execute_immediately": { "type": "boolean" },
        "target_tier": { "type": "string" },
        "defer_seconds": { "type": "integer", "minimum": 0 },
        "approval_poll_url": { "type": ["string", "null"] }
      }
    },
    "policy_version_sha": { "type": "string", "description": "Karar anında yürürlükte olan pipeguard_policy.yaml dosyasının SHA-256 özeti." },
    "estimated_cost_delta_usd": { "type": "number" },
    "rationale_factors": { "type": "array", "items": { "type": "string" } },
    "created_at": { "type": "string", "format": "date-time" }
  }
}
```

#### Örnek Çıktı (`fraud_features` — Formül `SCALE_UP` Seçiyor)

```json
{
  "decision_id": "4c81e29a-5b11-4090-a6f1-7f4e9d332018",
  "event_id": "9f3c2d84-6a1e-4b22-9f0c-12a8f7c31102",
  "decision_provider": "gemini-decision-1",
  "action": "SCALE_UP",
  "sla_risk_score": 8.9,
  "confidence": 0.94,
  "latency_ms": 184.2,
  "output_tokens": 0,
  "autonomy_mode": "COPILOT",
  "execution_status": "PENDING_APPROVAL",
  "cost_breakdown": [
    {
      "action": "RUN_NOW",
      "target_tier": "md-8vcpu",
      "compute_usd": 12.00,
      "breach_probability": 0.62,
      "expected_delay_hours": 0.5,
      "expected_breach_cost_usd": 1550.00,
      "total_expected_cost_usd": 1562.00,
      "selected": false,
      "blocked_by_policy": null
    },
    {
      "action": "DEFER",
      "target_tier": "md-8vcpu",
      "compute_usd": 7.20,
      "breach_probability": 0.98,
      "expected_delay_hours": 1.0,
      "expected_breach_cost_usd": 4900.00,
      "total_expected_cost_usd": 4907.20,
      "selected": false,
      "blocked_by_policy": "sla_deadline_guard"
    },
    {
      "action": "DOWNGRADE",
      "target_tier": "sm-4vcpu",
      "compute_usd": 6.00,
      "breach_probability": 0.89,
      "expected_delay_hours": 0.75,
      "expected_breach_cost_usd": 3337.50,
      "total_expected_cost_usd": 3343.50,
      "selected": false,
      "blocked_by_policy": null
    },
    {
      "action": "SCALE_UP",
      "target_tier": "lg-16vcpu",
      "compute_usd": 24.00,
      "breach_probability": 0.04,
      "expected_delay_hours": 0.25,
      "expected_breach_cost_usd": 50.00,
      "total_expected_cost_usd": 74.00,
      "selected": true,
      "blocked_by_policy": null
    }
  ],
  "policy_override": null,
  "policy_version_sha": "sha256:8f41c09e2a7b4d31e5f9",
  "directives": {
    "applied": false,
    "execute_immediately": true,
    "target_tier": "md-8vcpu",
    "defer_seconds": 0,
    "approval_poll_url": null
  },
  "estimated_cost_delta_usd": -12.00,
  "rationale_factors": [
    "formula_winner:SCALE_UP ($74.00 vs RUN_NOW $1,562.00)",
    "dbt_meta:tier=critical,breach_cost=$5000/hr",
    "volume_multiplier:3.83x",
    "copilot_pending_approval_critical_fail_safe:run_current_tier"
  ],
  "created_at": "2026-12-05T05:15:10.189Z"
}
```

---

### 3.3 Test Edilmiş Kod Yaması (`CodeRepairPatch` — `dbt build` + Veri Farkı)

#### JSON Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://pipeguard.ai/schemas/code-repair-patch.json",
  "title": "CodeRepairPatch",
  "type": "object",
  "required": [
    "patch_id",
    "decision_id",
    "event_id",
    "repair_provider",
    "file_path",
    "language",
    "root_cause",
    "summary",
    "unified_diff",
    "patched_code",
    "safety_checks",
    "sandbox_verification",
    "status",
    "generation_latency_ms",
    "created_at"
  ],
  "properties": {
    "patch_id": { "type": "string", "format": "uuid" },
    "decision_id": { "type": "string", "format": "uuid" },
    "event_id": { "type": "string", "format": "uuid" },
    "repair_provider": {
      "type": "string",
      "examples": ["openrouter:meta/muse-spark-open", "local:muse-glimmer"]
    },
    "file_path": { "type": "string" },
    "language": { "type": "string", "enum": ["sql", "python"] },
    "root_cause": { "type": "string" },
    "summary": { "type": "string" },
    "unified_diff": { "type": "string" },
    "patched_code": { "type": "string" },
    "safety_checks": {
      "type": "object",
      "required": ["syntax_valid", "non_destructive", "eligible_for_pr"],
      "properties": {
        "syntax_valid": { "type": "boolean" },
        "non_destructive": { "type": "boolean" },
        "eligible_for_pr": { "type": "boolean", "description": "Yalnızca syntax_valid && non_destructive && sandbox_verification.passed ise true." },
        "warnings": { "type": "array", "items": { "type": "string" } }
      }
    },
    "sandbox_verification": {
      "type": "object",
      "required": ["engine", "command", "passed", "execution_ms", "row_count_before", "row_count_after", "row_diff_pct"],
      "properties": {
        "engine": { "type": "string", "enum": ["dbt-duckdb", "python-subprocess"] },
        "command": { "type": "string", "examples": ["dbt build --select fct_revenue+"] },
        "passed": { "type": "boolean" },
        "execution_ms": { "type": "number", "minimum": 0 },
        "dbt_models_passed": { "type": "integer", "minimum": 0 },
        "dbt_tests_passed": { "type": "integer", "minimum": 0 },
        "row_count_before": { "type": "integer", "minimum": 0 },
        "row_count_after": { "type": "integer", "minimum": 0 },
        "row_diff_pct": { "type": "number" },
        "output_columns": { "type": "array", "items": { "type": "string" } },
        "stdout_summary": { "type": "string" },
        "error_message": { "type": ["string", "null"] }
      }
    },
    "pr_branch": { "type": ["string", "null"] },
    "pr_url": { "type": ["string", "null"] },
    "status": {
      "type": "string",
      "enum": ["GENERATING", "VERIFYING", "PR_READY", "PR_OPENED", "ESCALATED_TO_HUMAN", "REJECTED", "SIMULATED", "FAILED"],
      "description": "PipeGuard asla auto-merge yapmaz; test geçerse PR_READY/PR_OPENED, geçmezse ESCALATED_TO_HUMAN."
    },
    "generation_latency_ms": { "type": "number", "minimum": 0 },
    "created_at": { "type": "string", "format": "date-time" }
  }
}
```

#### Örnek Yama Çıktısı (Başarılı `dbt build` + Veri Farkı Kanıtı)

```json
{
  "patch_id": "c71e80b1-2c44-4d09-b88f-92831a5e1099",
  "decision_id": "8e10a44b-1f22-4a91-bc11-2a90f8c11204",
  "event_id": "7b2e19c4-41d0-4812-8b9a-09a1e6c24001",
  "repair_provider": "openrouter:meta/muse-spark-open",
  "file_path": "models/marts/fct_revenue.sql",
  "language": "sql",
  "root_cause": "Upstream 'stg_orders' tablosunda 'gross_amt_usd' kolonu şema değişikliği ile 'gross_amount_usd' olarak yeniden adlandırılmıştır.",
  "summary": "fct_revenue.sql içinde o.gross_amt_usd referansını o.gross_amount_usd ile günceller.",
  "unified_diff": "--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n@@ -1,7 +1,7 @@\n SELECT\n   o.order_date,\n   o.region_id,\n-  SUM(o.gross_amt_usd) AS total_revenue\n+  SUM(o.gross_amount_usd) AS total_revenue\n FROM {{ ref('stg_orders') }} o\n WHERE o.status = 'COMPLETED'\n GROUP BY 1, 2",
  "patched_code": "SELECT\n  o.order_date,\n  o.region_id,\n  SUM(o.gross_amount_usd) AS total_revenue\nFROM {{ ref('stg_orders') }} o\nWHERE o.status = 'COMPLETED'\nGROUP BY 1, 2",
  "safety_checks": {
    "syntax_valid": true,
    "non_destructive": true,
    "eligible_for_pr": true,
    "warnings": []
  },
  "sandbox_verification": {
    "engine": "dbt-duckdb",
    "command": "dbt build --select fct_revenue+",
    "passed": true,
    "execution_ms": 612.4,
    "dbt_models_passed": 3,
    "dbt_tests_passed": 4,
    "row_count_before": 4820,
    "row_count_after": 4820,
    "row_diff_pct": 0.0,
    "output_columns": ["order_date", "region_id", "total_revenue"],
    "stdout_summary": "Completed successfully: 3 models, 4 tests passed, 0 errors. Row diff 0.0%.",
    "error_message": null
  },
  "pr_branch": "pipeguard/fix-fct-revenue-c71e80",
  "pr_url": null,
  "status": "PR_READY",
  "generation_latency_ms": 1420.6,
  "created_at": "2026-12-05T22:41:11.598Z"
}
```

---

### 3.4 Git-Native Politika Önerisi (`PolicyProposal` — YAML PR)

Doğal dil kuralı doğrudan DB'ye yazılmaz; `pipeguard_policy.yaml` için unified diff ve PR olarak üretilir, insan birleştirdikten (`MERGED`) sonra deterministik politika motorunda aktifleşir:

```json
{
  "policy_id": "7a12bc90-1102-49ef-8812-001928374655",
  "natural_language_rule": "Hafta sonları finans tabloları hariç sunucu büyütme",
  "yaml_content": "- id: no_weekend_scale_up_non_finance\n  when:\n    days_of_week: [SATURDAY, SUNDAY]\n    exclude_domains: [finance]\n    proposed_action: SCALE_UP\n  then:\n    override_action: DEFER\n",
  "yaml_diff": "--- a/policies/pipeguard_policy.yaml\n+++ b/policies/pipeguard_policy.yaml\n@@ -2,3 +2,10 @@\n policies:\n+  - id: no_weekend_scale_up_non_finance\n+    when:\n+      days_of_week: [SATURDAY, SUNDAY]\n+      exclude_domains: [finance]\n+      proposed_action: SCALE_UP\n+    then:\n+      override_action: DEFER",
  "compiled_rule": {
    "id": "no_weekend_scale_up_non_finance",
    "when": {
      "days_of_week": ["SATURDAY", "SUNDAY"],
      "exclude_domains": ["finance"],
      "proposed_action": "SCALE_UP"
    },
    "then": {
      "override_action": "DEFER"
    }
  },
  "git_status": "PENDING_MERGE",
  "is_active": false,
  "created_at": "2026-12-05T22:30:00Z"
}
```

---

### 3.5 FastAPI REST Uç Noktaları ve İki Kapsamlı Kimlik Doğrulama

Tüm REST uç noktaları `/api/v1` ön ekiyle sunulur. Yetkilendirme iki ayrı güvenlik kapsamına ayrılır:
1. **Veri Alım Kapsamı (Machine-to-Machine — `/api/v1/events`, `/api/v1/webhooks/*`):** `X-PipeGuard-Key` (`PIPEGUARD_INGEST_KEY`) + opsiyonel `X-PipeGuard-Signature` (`HMAC-SHA256`) ile doğrulanır; bu anahtar yalnızca olay gönderebilir, otonomi modunu veya politikaları değiştiremez.
2. **Yönetim & Kontrol Düzlemi Kapsamı (`/api/v1/autonomy`, `/providers`, `/policies/*`, `/patches/*`, `/ws/stream`):** `Authorization: Bearer <PIPEGUARD_ADMIN_TOKEN>` ile korunur. Kendi sunucusunda barındırılan (self-hosted) Docker kurulumunda `pipeguard-ui` Nginx ters vekili aynı-köken oturum/proxy başlığını sunucu tarafında ekler; gizli anahtarlar tarayıcı JavaScript paketine gömülmez.

| Metot & Yol | Amaç | İstek Gövdesi (Request) | Başarılı Yanıt (Response) |
| :--- | :--- | :--- | :--- |
| `GET /health` | Servis, DB, `manifest.json` ve sağlayıcı sağlığı | — | `200 OK`: `{"status":"ok","db":"connected","autonomy_mode":"COPILOT","repair_provider":"openrouter:meta/muse-spark-open"}` |
| `POST /api/v1/events` | Kanonik `PipelineEvent` alımı (`pre_execute` / `on_failure`) ve senkron `directives` | `PipelineEvent` JSON | `201 Created`: `{"event": PipelineEvent, "decision": DecisionResult}` |
| `POST /api/v1/webhooks/{source}` | Yerel adaptörlü canlı entegrasyon (`airflow` \| `dbt` \| `spark`) | Ham orkestratör webhook JSON | `200 OK`: `{"decision": DecisionResult, "directives": {...}}` |
| `GET /api/v1/events` | `decision_log` kayıtlarını listele (`?limit=50&action=&status=&source_mode=`) | — | `200 OK`: `{"items": [EventWithDecision], "total": int}` |
| `GET /api/v1/providers` | Aktif `DecisionProvider` ve `RepairProvider` seçeneklerini listeler | — | `200 OK`: `{"decision_provider":"gemini-decision-1","repair_provider":"openrouter:meta/muse-spark-open","available_repair_providers":[...]}` |
| `PUT /api/v1/providers` | Onarım modelini bulut (`meta/muse-spark-open`) ↔ yerel (`muse-glimmer`, Apache 2.0) arasında anlık değiştirir | `{"repair_provider": "local:muse-glimmer"}` | `200 OK`: Güncel sağlayıcı yapılandırması + WS `provider.changed` |
| `GET /api/v1/integrations` | Bağlı Airflow, dbt (`manifest.json`), Spark ve GitHub durumunu listeler | — | `200 OK`: `{"items": [IntegrationStatus]}` |
| `POST /api/v1/integrations` | Yeni orkestratör veya GitHub repo bağlantısı kaydeder | `{"provider":"airflow"\|"dbt"\|"spark"\|"github","name":"...","config":{...}}` | `201 Created`: `IntegrationStatus` |
| `GET /api/v1/autonomy` | Aktif otonomi modunu ve güven eşiğini (`0.85`) döner | — | `200 OK`: `{"mode":"COPILOT","confidence_threshold":0.85,"updated_at":"..."}` |
| `PUT /api/v1/autonomy` | Otonomi modunu veya güven eşiğini değiştirir, `audit_logs`'a yazar | `{"mode": "SHADOW" \| "COPILOT" \| "AUTOPILOT", "confidence_threshold": 0.85}` | `200 OK`: Güncel otonomi durumu |
| `POST /api/v1/calibration/simulate` | Geçmiş kararlar üzerinde güven eşiğinin counterfactual etkisini hesaplar | `{"confidence_threshold": 0.80}` | `200 OK`: `{"threshold":0.80,"evaluated_decisions":120,"auto_applied_count":98,"pending_approval_count":22,"delta_auto_saved_usd":340.50,"delta_manual_reviews":-9}` |
| `POST /api/v1/decisions/{decision_id}/approve` | `PENDING_APPROVAL` durumundaki zamanlama/compute kararını onaylar | `{"reviewer_note": "optional"}` | `200 OK`: Güncellenmiş `DecisionResult` |
| `POST /api/v1/decisions/{decision_id}/reject` | Bekleyen kararı reddeder (`RUN_NOW` varsayılanına döner) | `{"reason": "optional"}` | `200 OK`: Güncellenmiş `DecisionResult` |
| `GET /api/v1/patches` | Kod yamalarını listeler (`?status=PR_READY`) | — | `200 OK`: `{"items": [CodeRepairPatch]}` |
| `GET /api/v1/patches/{patch_id}` | Tekil yamanın diff, `dbt build` + veri farkı kanıtı ve PR bilgisini döner | — | `200 OK`: `CodeRepairPatch` |
| `GET /api/v1/patches/{patch_id}/download` | Testten geçen yamayı standart `.patch` dosyası (`text/x-diff`) olarak indirir | — | `200 OK`: Unified diff çıktısı |
| `POST /api/v1/patches/{patch_id}/open-pr` | Yalnızca `eligible_for_pr == true` olan yama için test edilmiş GitHub PR açar (asla merge etmez) | `{"pr_title": "optional"}` | `200 OK`: Güncellenmiş `CodeRepairPatch` (`status: "PR_OPENED"`, `pr_url`) |
| `POST /api/v1/patches/{patch_id}/reject` | Kod yamasını reddeder ve `audit_logs`'a yazar | `{"reason": "optional"}` | `200 OK`: Güncellenmiş `CodeRepairPatch` (`status: "REJECTED"`) |
| `GET /api/v1/policies` | `pipeguard_policy.yaml` içindeki aktif kuralları ve bekleyen YAML PR'larını listeler | — | `200 OK`: `{"items": [PolicyProposal]}` |
| `POST /api/v1/policies/preview` | Doğal dil kuralını YAML'a derler ve son 50 olayda What-If etki önizlemesi döner | `{"natural_language_rule": "...", "lookback_events": 50}` | `200 OK`: `{"yaml_diff":"...","compiled_rule":{...},"impact_preview":{...}}` |
| `POST /api/v1/policies` | Doğal dil kuralından `PENDING_MERGE` durumunda YAML Politika PR'ı oluşturur | `{"natural_language_rule": "..."}` | `201 Created`: `PolicyProposal` (`git_status: "PENDING_MERGE"`) |
| `POST /api/v1/policies/{policy_id}/merge` | YAML Politika PR'ını birleştirir, `pipeguard_policy.yaml` dosyasına yazar ve kuralı devreye alır | — | `200 OK`: `PolicyProposal` (`git_status: "MERGED"`, `is_active: true`) |
| `DELETE /api/v1/policies/{policy_id}` | Politikayı kaldırır / devre dışı bırakır | — | `204 No Content` |
| `GET /api/v1/metrics/summary` | KPI şeridi, Agent ROI ve karar doğruluğu metriklerini döner | — | `200 OK`: `MetricsSummary` |
| `GET /api/v1/shadow-report` | Gölge Mod (7/14 gün) salt-okunur tekrar raporu: ne yapardık, simüle tasarruf, test edilen PR'lar | — | `200 OK`: `ShadowModeReport` |
| `GET /api/v1/metrics/export` | FinOps & denetim raporunu dışa aktarır (`?format=csv\|json`) | — | `200 OK`: `text/csv` veya `application/json` |
| `GET /api/v1/lineage/{dag_id}` | `manifest.json` tabanlı upstream/downstream grafiği ve öncelik kalıtım zincirini döner | — | `200 OK`: `{"dag_id":"...","nodes":[...],"edges":[...]}` |
| `GET /api/v1/audit-logs` | Değiştirilemez denetim günlüğünü döner (`?limit=100`) | — | `200 OK`: `{"items": [AuditLogEntry]}` |

---

### 3.6 WebSocket Gerçek Zamanlı Olay Protokolü (`WS /ws/stream`)

```json
{
  "type": "decision.created",
  "sequence": 142,
  "timestamp": "2026-12-05T05:15:10.195Z",
  "payload": {}
}
```

| `type` | Tetikleyici | `payload` İçeriği |
| :--- | :--- | :--- |
| `event.ingested` | Yeni `PipelineEvent` geldiğinde | `PipelineEvent` |
| `decision.created` | Maliyet formülü + deterministik YAML politika motoru karar ürettiğinde | `{"event": PipelineEvent, "decision": DecisionResult}` |
| `decision.updated` | Bekleyen karar onaylandığında veya reddedildiğinde | `DecisionResult` |
| `patch.generating` | `on_failure` için `RepairProvider` çalışmaya başladığında | `{"decision_id": "uuid", "event_id": "uuid", "repair_provider": "..."}` |
| `patch.verifying` | Sandbox `dbt build --select model+` ve veri farkı testi başladığında | `{"decision_id": "uuid", "event_id": "uuid", "command": "dbt build --select fct_revenue+"}` |
| `patch.generated` | Test geçti (`PR_READY`/`PR_OPENED`) veya kaldı (`ESCALATED_TO_HUMAN`) | `CodeRepairPatch` |
| `patch.updated` | Test edilmiş PR açıldığında veya yama reddedildiğinde | `CodeRepairPatch` |
| `autonomy.changed` | Otonomi modu veya güven eşiği değiştiğinde | `{"mode": "...", "confidence_threshold": 0.85, "updated_at": "..."}` |
| `provider.changed` | Onarım sağlayıcısı bulut ↔ yerel Glimmer arasında değiştirildiğinde | `{"repair_provider": "local:muse-glimmer", "local_only_code": true}` |
| `policy.proposed` | Yeni YAML Politika PR'ı oluşturulduğunda (`PENDING_MERGE`) | `PolicyProposal` |
| `policy.merged` | YAML Politika PR'ı birleştirilip deterministik motorda aktifleştiğinde | `PolicyProposal` |
| `metrics.updated` | KPI, Agent ROI ve bekleyen onay sayıları güncellendiğinde | `{"saved_compute_usd": 1482.60, "simulated_saved_usd": 640.20, "total_ai_cost_usd": 0.0042, "zero_output_token_ratio_pct": 94.8, "sla_breaches_prevented": 19, "verified_prs_opened": 7, "escalated_to_human_count": 2, "avg_decision_latency_ms": 184.2, "pending_approvals_count": 3}` |
| `heartbeat` | Her 20 saniyede bir bağlantı canlılık kontrolü | `{"active_connections": 2}` |

---

## 4. Veritabanı Tasarımı (`PostgreSQL 16`)

### 4.1 Varlık-İlişki Diyagramı (ER Diagram)

```mermaid
erDiagram
    events ||--|| decisions : "logs_decision"
    decisions ||--o| code_patches : "spawns_if_repair"
    decisions ||--|| cost_metrics : "records_roi"
    events }o--o{ lineage_edges : "inherits_tier"
    sla_policies ||--o{ decisions : "overrides_deterministically"

    events {
        uuid id PK
        varchar idempotency_key UK
        timestamptz occurred_at
        varchar hook_phase
        varchar orchestrator
        varchar dag_id
        varchar task_id
        varchar dbt_model
        varchar run_id
        int try_number
        varchar event_type
        varchar source_mode
        varchar domain
        varchar inherited_from
        varchar current_tier
        numeric estimated_run_cost_usd
        jsonb payload_json
    }

    decisions {
        uuid id PK
        uuid event_id FK
        varchar decision_provider
        varchar action
        real sla_risk_score
        real confidence
        real latency_ms
        int output_tokens
        varchar autonomy_mode
        varchar execution_status
        varchar policy_version_sha
        jsonb cost_breakdown
        jsonb policy_override
        jsonb directives
        jsonb rationale_factors
        timestamptz created_at
        timestamptz resolved_at
    }

    code_patches {
        uuid id PK
        uuid decision_id FK
        uuid event_id FK
        varchar repair_provider
        varchar file_path
        varchar language
        text root_cause
        text summary
        text unified_diff
        text patched_code
        jsonb safety_checks
        jsonb sandbox_verification
        varchar pr_branch
        varchar pr_url
        varchar status
        real generation_latency_ms
        timestamptz created_at
    }

    sla_policies {
        uuid id PK
        text natural_language_rule
        text yaml_content
        text yaml_diff
        jsonb compiled_rule
        varchar git_status
        boolean is_active
        int priority
        timestamptz created_at
    }

    cost_metrics {
        uuid id PK
        uuid decision_id FK
        varchar action
        varchar autonomy_mode
        boolean is_simulated
        numeric baseline_cost_usd
        numeric optimized_cost_usd
        numeric saved_usd
        numeric ai_inference_cost_usd
        int input_tokens
        int output_tokens
        boolean sla_breach_prevented
        boolean verified_pr_created
        timestamptz recorded_at
    }

    lineage_edges {
        serial id PK
        varchar dag_id
        varchar source_node
        varchar target_node
        varchar node_type
        varchar criticality
        numeric breach_cost_per_hour
    }

    integrations {
        uuid id PK
        varchar provider
        varchar name
        varchar status
        jsonb config_json
        timestamptz last_event_at
    }

    audit_logs {
        uuid id PK
        varchar actor
        varchar action_type
        varchar entity_type
        varchar entity_id
        jsonb before_state
        jsonb after_state
        timestamptz created_at
    }

    system_state {
        varchar key PK
        jsonb value
        timestamptz updated_at
    }
```

### 4.2 Üretime Hazır PostgreSQL DDL Şeması (`db/init.sql`)

```sql
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. EVENTS: Airflow pre_execute / on_failure veya demo profilinden gelen olaylar
CREATE TABLE events (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key         VARCHAR(160) NOT NULL UNIQUE,
    occurred_at             TIMESTAMPTZ NOT NULL,
    hook_phase              VARCHAR(16) NOT NULL CHECK (hook_phase IN ('pre_execute', 'on_failure')),
    orchestrator            VARCHAR(16) NOT NULL CHECK (orchestrator IN ('airflow', 'dbt', 'spark')),
    dag_id                  VARCHAR(128) NOT NULL,
    task_id                 VARCHAR(128) NOT NULL,
    dbt_model               VARCHAR(128),
    run_id                  VARCHAR(128) NOT NULL,
    try_number              INTEGER NOT NULL DEFAULT 1 CHECK (try_number >= 1),
    event_type              VARCHAR(32) NOT NULL CHECK (
                                event_type IN (
                                    'TASK_QUEUED', 'VOLUME_SPIKE', 'OOM_ERROR',
                                    'SCHEMA_DRIFT', 'SQL_ERROR', 'OVERPROVISIONED_RUN'
                                )
                            ),
    environment             VARCHAR(16) NOT NULL DEFAULT 'production',
    source_mode             VARCHAR(16) NOT NULL DEFAULT 'live' CHECK (source_mode IN ('live', 'demo')),
    domain                  VARCHAR(64) NOT NULL DEFAULT 'core_etl',
    inherited_from          VARCHAR(128),
    current_tier            VARCHAR(16) NOT NULL,
    estimated_run_cost_usd  NUMERIC(10, 4) NOT NULL CHECK (estimated_run_cost_usd >= 0),
    payload_json            JSONB NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_events_occurred_at ON events (occurred_at DESC);
CREATE INDEX idx_events_dag_task ON events (dag_id, task_id);

-- 2. DECISIONS (decision_log): Maliyet formülü, politika sürüm izi ve yürütme kaydı
CREATE TABLE decisions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id                UUID NOT NULL UNIQUE REFERENCES events(id) ON DELETE CASCADE,
    decision_provider       VARCHAR(64) NOT NULL DEFAULT 'gemini-decision-1',
    action                  VARCHAR(16) NOT NULL CHECK (
                                action IN ('RUN_NOW', 'DEFER', 'DOWNGRADE', 'SCALE_UP', 'REPAIR_CODE', 'ASK_HUMAN')
                            ),
    sla_risk_score          REAL NOT NULL CHECK (sla_risk_score >= 0.0 AND sla_risk_score <= 10.0),
    confidence              REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    latency_ms              REAL NOT NULL CHECK (latency_ms >= 0.0),
    output_tokens           INTEGER NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    autonomy_mode           VARCHAR(16) NOT NULL CHECK (autonomy_mode IN ('SHADOW', 'COPILOT', 'AUTOPILOT')),
    execution_status        VARCHAR(24) NOT NULL CHECK (
                                execution_status IN (
                                    'AUTO_APPLIED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SIMULATED'
                                )
                            ),
    policy_version_sha      VARCHAR(72) NOT NULL,
    cost_breakdown          JSONB NOT NULL DEFAULT '[]'::jsonb,
    policy_override         JSONB,
    directives              JSONB NOT NULL,
    rationale_factors       JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at             TIMESTAMPTZ
);

CREATE INDEX idx_decisions_created_at ON decisions (created_at DESC);
CREATE INDEX idx_decisions_status ON decisions (execution_status);

-- 3. CODE_PATCHES: RepairProvider yamaları, dbt build + veri farkı kanıtı ve PR kaydı (Auto-merge YOK)
CREATE TABLE code_patches (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id             UUID NOT NULL UNIQUE REFERENCES decisions(id) ON DELETE CASCADE,
    event_id                UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    repair_provider         VARCHAR(64) NOT NULL DEFAULT 'openrouter:meta/muse-spark-open',
    file_path               VARCHAR(256) NOT NULL,
    language                VARCHAR(16) NOT NULL CHECK (language IN ('sql', 'python')),
    root_cause              TEXT NOT NULL,
    summary                 TEXT NOT NULL,
    unified_diff            TEXT NOT NULL,
    patched_code            TEXT NOT NULL,
    safety_checks           JSONB NOT NULL,
    sandbox_verification    JSONB NOT NULL,
    pr_branch               VARCHAR(128),
    pr_url                  VARCHAR(256),
    status                  VARCHAR(24) NOT NULL CHECK (
                                status IN (
                                    'GENERATING', 'VERIFYING', 'PR_READY', 'PR_OPENED',
                                    'ESCALATED_TO_HUMAN', 'REJECTED', 'SIMULATED', 'FAILED'
                                )
                            ),
    generation_latency_ms   REAL NOT NULL CHECK (generation_latency_ms >= 0.0),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_code_patches_status ON code_patches (status);
CREATE INDEX idx_code_patches_created_at ON code_patches (created_at DESC);

-- 4. SLA_POLICIES: Git-native pipeguard_policy.yaml kuralları ve YAML PR durumu
CREATE TABLE sla_policies (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    natural_language_rule   TEXT NOT NULL,
    yaml_content            TEXT NOT NULL,
    yaml_diff               TEXT,
    compiled_rule           JSONB NOT NULL,
    git_status              VARCHAR(24) NOT NULL DEFAULT 'PENDING_MERGE' CHECK (
                                git_status IN ('PENDING_MERGE', 'MERGED', 'REJECTED')
                            ),
    is_active               BOOLEAN NOT NULL DEFAULT FALSE,
    priority                INTEGER NOT NULL DEFAULT 100,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. COST_METRICS: Simüle/gerçekleşmiş tasarruf ve olay başı AI çıkarım maliyeti
CREATE TABLE cost_metrics (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id             UUID NOT NULL UNIQUE REFERENCES decisions(id) ON DELETE CASCADE,
    action                  VARCHAR(16) NOT NULL,
    autonomy_mode           VARCHAR(16) NOT NULL,
    is_simulated            BOOLEAN NOT NULL DEFAULT FALSE,
    baseline_cost_usd       NUMERIC(10, 4) NOT NULL,
    optimized_cost_usd      NUMERIC(10, 4) NOT NULL,
    saved_usd               NUMERIC(10, 4) NOT NULL,
    ai_inference_cost_usd   NUMERIC(10, 6) NOT NULL DEFAULT 0.000000,
    input_tokens            INTEGER NOT NULL DEFAULT 0,
    output_tokens           INTEGER NOT NULL DEFAULT 0,
    sla_breach_prevented    BOOLEAN NOT NULL DEFAULT FALSE,
    verified_pr_created     BOOLEAN NOT NULL DEFAULT FALSE,
    recorded_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_cost_metrics_recorded_at ON cost_metrics (recorded_at DESC);

-- 6. LINEAGE_EDGES: manifest.json veri soyu ve breach_cost kalıtım grafiği
CREATE TABLE lineage_edges (
    id                      SERIAL PRIMARY KEY,
    dag_id                  VARCHAR(128) NOT NULL,
    source_node             VARCHAR(128) NOT NULL,
    target_node             VARCHAR(128) NOT NULL,
    node_type               VARCHAR(32) NOT NULL CHECK (node_type IN ('source', 'staging', 'mart', 'dashboard', 'export')),
    criticality             VARCHAR(16) NOT NULL CHECK (criticality IN ('deferrable', 'low', 'medium', 'high', 'critical')),
    breach_cost_per_hour    NUMERIC(10, 2) NOT NULL DEFAULT 0.00
);

CREATE INDEX idx_lineage_dag_id ON lineage_edges (dag_id);

-- 7. INTEGRATIONS: Bağlı Airflow, dbt, Spark ve GitHub kaynakları
CREATE TABLE integrations (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider                VARCHAR(32) NOT NULL CHECK (provider IN ('airflow', 'dbt', 'spark', 'github')),
    name                    VARCHAR(128) NOT NULL,
    status                  VARCHAR(24) NOT NULL DEFAULT 'CONNECTED' CHECK (status IN ('CONNECTED', 'DEGRADED', 'DISCONNECTED')),
    config_json             JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_event_at           TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. AUDIT_LOGS: Değiştirilemez yönetişim, sağlayıcı değişimi, politika birleştirme ve onay günlüğü
CREATE TABLE audit_logs (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor                   VARCHAR(128) NOT NULL DEFAULT 'operator',
    action_type             VARCHAR(48) NOT NULL,
    entity_type             VARCHAR(32) NOT NULL,
    entity_id               VARCHAR(64) NOT NULL,
    before_state            JSONB,
    after_state             JSONB,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_created_at ON audit_logs (created_at DESC);

-- 9. SYSTEM_STATE: Kalıcı otonomi modu, güven eşiği ve aktif model sağlayıcıları
CREATE TABLE system_state (
    key                     VARCHAR(64) PRIMARY KEY,
    value                   JSONB NOT NULL,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO system_state (key, value) VALUES
    ('autonomy_mode', '{"mode": "COPILOT", "confidence_threshold": 0.85}'::jsonb),
    ('providers', '{"decision_provider": "gemini-decision-1", "repair_provider": "openrouter:meta/muse-spark-open"}'::jsonb)
ON CONFLICT (key) DO NOTHING;
```

---

## 5. Klasör Yapısı ve Docker Compose Topolojisi

### 5.1 Monorepo Dizin Ağacı

```text
pipeguard-ai/
├── docker-compose.yml                  # Product-First çekirdek + opsiyonel --profile demo
├── .env.example                        # API anahtarları, yerel Glimmer & GitHub ayarları
├── .gitattributes                      # Cross-platform LF satır sonu (* text=auto eol=lf)
├── docs/
│   ├── architecture.md                 # Sistem mimarisi, maliyet formülü, sağlayıcılar ve DB DDL
│   └── design.md                       # Control Tower tasarım sistemi, renkler ve UI bileşenleri
├── policies/
│   └── pipeguard_policy.yaml           # Git-native deterministik kurallar (PR ile birleştirilir)
├── dbt_project/                        # Gerçek dbt-duckdb projesi (sandbox build + manifest.json)
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── models/
│   │   ├── schema.yml                  # meta.pipeguard (fraud_features, marketing_weekly, fct_revenue)
│   │   ├── staging/stg_orders.sql      # Etiketsiz model — manifest.json ile downstream'den kalıtım alır
│   │   └── marts/
│   │       ├── fraud_features.sql      # tier: critical, breach_cost_per_hour: 5000
│   │       ├── marketing_weekly.sql    # tier: deferrable, breach_cost_per_hour: 0
│   │       └── fct_revenue.sql         # Şema değişikliği onarım & dbt build doğrulama hedefi
│   └── target/manifest.json            # Lineage ve öncelik kalıtımı kaynağı
├── integrations/
│   └── pipeguard_airflow/              # pip install pipeguard-airflow çekirdek eklenti paketi
│       ├── __init__.py
│       └── plugin.py                   # Fail-open pre_execute (<450ms) + on_failure_callback
├── db/
│   └── init.sql                        # PostgreSQL 16 başlangıç şeması
├── pipeguard-api/
│   ├── Dockerfile                      # Python 3.12-slim + dbt-duckdb
│   ├── requirements.txt                # fastapi, uvicorn, google-genai, openai, dbt-core, dbt-duckdb, pyyaml, sqlalchemy, asyncpg
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── database.py
│       ├── providers/
│       │   ├── base.py                 # DecisionProvider & RepairProvider soyut arayüzleri
│       │   ├── gemini_decision.py      # Varsayılan Karar Sağlayıcısı (yalnızca metadata, 0 output token)
│       │   ├── json_decision_fallback.py # Muse Ember / yerel Glimmer JSON yedek karar sağlayıcısı
│       │   └── repair_providers.py     # OpenRouter (meta/muse-spark-open) & Yerel Muse Glimmer (Apache 2.0)
│       ├── models/                     # ORM tabloları
│       ├── schemas/                    # Pydantic v2 API & WS şemaları
│       ├── services/
│       │   ├── manifest_lineage.py     # dbt manifest.json ayrıştırıcı ve öncelik/breach_cost kalıtımı
│       │   ├── cost_formula.py         # compute(a) + P(ihlal|a) * gecikme * breach_cost_per_hour motoru
│       │   ├── yaml_policy_engine.py   # Deterministik pipeguard_policy.yaml motoru + SLA sınırı
│       │   ├── policy_compiler.py      # Doğal dil -> YAML PR derleyici & What-If önizleme
│       │   ├── policy_gate.py          # Güven eşiği (0.85) + Shadow/Copilot/Autopilot matrisi
│       │   ├── dbt_sandbox.py          # İzole dalda gerçek "dbt build --select model+" + satır/veri farkı
│       │   ├── git_pr_service.py       # GitHub REST API PR oluşturucu (Auto-merge YOK) + .patch indirimi
│       │   ├── calibration_sim.py      # Güven eşiği counterfactual simülatörü
│       │   ├── shadow_report.py        # 7/14 günlük Gölge Mod tekrar raporu üreteci
│       │   ├── audit_logger.py         # Değiştirilemez denetim günlüğü kaydedicisi
│       │   └── ws_manager.py           # WebSocket yayın yöneticisi
│       └── routers/
│           ├── events.py               # /api/v1/events & /api/v1/webhooks/{airflow|dbt|spark}
│           ├── providers.py            # /api/v1/providers (Bulut <-> Yerel Glimmer geçişi)
│           ├── integrations.py         # /api/v1/integrations
│           ├── decisions.py            # /api/v1/decisions
│           ├── patches.py              # /api/v1/patches & /open-pr & /download
│           ├── policies.py             # /api/v1/policies & /preview & /merge
│           ├── autonomy.py             # /api/v1/autonomy & /api/v1/calibration/simulate
│           ├── metrics.py              # /api/v1/metrics, /shadow-report, /export & /lineage
│           ├── audit.py                # /api/v1/audit-logs
│           └── stream.py               # /ws/stream
├── dag-simulator/                      # Opsiyonel demo profili (--profile demo)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── simulator/
│       ├── main.py
│       └── scenarios.py                # Fraud vs Marketing, kalıtım, cumartesi politikası, geçen & kalan yama
└── pipeguard-ui/
    ├── Dockerfile                      # Multi-stage: Node 20 -> Nginx Alpine
    ├── nginx.conf                      # SPA + /api ve /ws -> pipeguard-api:8000 proxy
    ├── package.json
    ├── tailwind.config.ts
    └── src/
        ├── App.tsx
        ├── types/
        ├── hooks/
        └── components/
            ├── SideRail.tsx              # 48px navigasyon: Akış | Gölge & Denetim | Bağlantılar & Modeller
            ├── TopBar.tsx                # 52px sade üst bar: PipeGuard | Trust Dial | Bağlı durum | + Kural
            ├── TelemetryStrip.tsx        # 44px kutusuz satır içi telemetri (Tasarruf/AI maliyet, SLA, PR, ms)
            ├── DecisionLedger.tsx        # 4 sütunlu 44px karar defteri, filtreler ve Empty State
            ├── EventInspector.tsx        # Bağlamsal sağ denetçi (pre_execute / on_failure yönlendirici)
            ├── CostFormulaInspector.tsx  # 4 eylemli maliyet denklemi tablosu + 0.85 eşik çizgisi
            ├── RepairDiffInspector.tsx   # dbt build + satır farkı kanıtı, Unified Diff, PR açma / ESCALATED kilidi
            ├── LineageBreadcrumb.tsx     # manifest.json yatay veri soyu ve kalıtım zinciri
            ├── IntegrationsView.tsx      # Airflow/dbt kurulum, güven eşiği kalibrasyonu, Muse Spark <-> Glimmer
            ├── ShadowAuditView.tsx       # 7/14 günlük Gölge Mod raporu, CSV ihracat ve audit_logs
            └── PolicyDrawer.tsx          # Doğal dil -> YAML diff PR önizleme + What-If + Birleştir
```

### 5.2 Docker Compose Topolojisi (`docker-compose.yml`)

* **Gerçek Ürün Modu:** `docker compose up --build` (3 çekirdek servis: `db`, `pipeguard-api`, `pipeguard-ui`).
* **Demo / Değerlendirme Modu:** `docker compose --profile demo up --build` (4. servis `dag-simulator` etkinleşir).

```yaml
services:
  db:
    image: postgres:16-alpine
    container_name: pipeguard-db
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-pipeguard}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-pipeguard_secret}
      POSTGRES_DB: ${POSTGRES_DB:-pipeguard}
    ports:
      - "${POSTGRES_PORT:-5432}:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./db/init.sql:/docker-entrypoint-initdb.d/01_init.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-pipeguard} -d ${POSTGRES_DB:-pipeguard}"]
      interval: 5s
      timeout: 3s
      retries: 10
    networks:
      - pipeguard-net

  pipeguard-api:
    build:
      context: ./pipeguard-api
      dockerfile: Dockerfile
    container_name: pipeguard-api
    restart: unless-stopped
    depends_on:
      db:
        condition: service_healthy
    volumes:
      - ./dbt_project:/workspace/dbt_project:ro
      - ./policies:/workspace/policies
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER:-pipeguard}:${POSTGRES_PASSWORD:-pipeguard_secret}@db:5432/${POSTGRES_DB:-pipeguard}
      GEMINI_API_KEY: ${GEMINI_API_KEY}
      OPENROUTER_API_KEY: ${OPENROUTER_API_KEY}
      OPENROUTER_BASE_URL: https://openrouter.ai/api/v1
      DECISION_MODEL: gemini-decision-1
      REPAIR_MODEL: meta/muse-spark-open
      LOCAL_REPAIR_BASE_URL: ${LOCAL_REPAIR_BASE_URL:-http://host.docker.internal:11434/v1}
      LOCAL_REPAIR_MODEL: ${LOCAL_REPAIR_MODEL:-muse-glimmer}
      LOCAL_REPAIR_API_KEY: ${LOCAL_REPAIR_API_KEY:-local-no-key}
      PIPEGUARD_INGEST_KEY: ${PIPEGUARD_INGEST_KEY:?Set PIPEGUARD_INGEST_KEY in .env}
      PIPEGUARD_ADMIN_TOKEN: ${PIPEGUARD_ADMIN_TOKEN:?Set PIPEGUARD_ADMIN_TOKEN in .env}
      GITHUB_TOKEN: ${GITHUB_TOKEN:-}
      GITHUB_REPO: ${GITHUB_REPO:-}
      DBT_PROJECT_DIR: /workspace/dbt_project
      SANDBOX_TMP_DIR: /tmp/pipeguard-sandbox
      MAX_CONCURRENT_SANDBOX_RUNS: ${MAX_CONCURRENT_SANDBOX_RUNS:-2}
      POLICY_YAML_PATH: /workspace/policies/pipeguard_policy.yaml
      CONFIDENCE_THRESHOLD: ${CONFIDENCE_THRESHOLD:-0.85}
      INITIAL_AUTONOMY_MODE: ${INITIAL_AUTONOMY_MODE:-COPILOT}
    extra_hosts:
      - "host.docker.internal:host-gateway"
    ports:
      - "${API_PORT:-8000}:8000"
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - pipeguard-net

  dag-simulator:
    profiles: ["demo"]
    build:
      context: ./dag-simulator
      dockerfile: Dockerfile
    container_name: pipeguard-simulator
    restart: unless-stopped
    depends_on:
      pipeguard-api:
        condition: service_healthy
    environment:
      PIPEGUARD_API_URL: http://pipeguard-api:8000/api/v1/events
      PIPEGUARD_INGEST_KEY: ${PIPEGUARD_INGEST_KEY:?Set PIPEGUARD_INGEST_KEY in .env}
      SIMULATOR_INTERVAL_SEC: ${SIMULATOR_INTERVAL_SEC:-3.5}
      REPAIR_EVENT_RATIO: ${REPAIR_EVENT_RATIO:-0.05}
    networks:
      - pipeguard-net

  pipeguard-ui:
    build:
      context: ./pipeguard-ui
      dockerfile: Dockerfile
    container_name: pipeguard-ui
    restart: unless-stopped
    depends_on:
      pipeguard-api:
        condition: service_healthy
    environment:
      PIPEGUARD_ADMIN_TOKEN: ${PIPEGUARD_ADMIN_TOKEN:?Set PIPEGUARD_ADMIN_TOKEN in .env}
    ports:
      - "${UI_PORT:-3000}:80"
    networks:
      - pipeguard-net

volumes:
  pgdata:

networks:
  pipeguard-net:
    driver: bridge
```

### 5.3 Ortam Değişkenleri Referansı (`.env.example`)

| Değişken | Zorunlu | Varsayılan | Kullanıldığı Servis | Açıklama |
| :--- | :---: | :--- | :--- | :--- |
| `GEMINI_API_KEY` | Evet | — | `pipeguard-api` | Google Decisions API (`gemini-decision-1`) erişim anahtarı (yalnızca metadata gider). |
| `OPENROUTER_API_KEY` | Bulut modda Evet | — | `pipeguard-api` | OpenRouter API (`meta/muse-spark-open`) erişim anahtarı. |
| `LOCAL_REPAIR_BASE_URL` | Hayır | `http://host.docker.internal:11434/v1` | `pipeguard-api` | Yerel OpenAI-uyumlu **Muse Glimmer (Apache 2.0)** uç noktası (Ollama / vLLM / LM Studio). |
| `LOCAL_REPAIR_MODEL` | Hayır | `muse-glimmer` | `pipeguard-api` | Yerel onarım modeli adı; aktifken kod dışarı çıkmaz. |
| `PIPEGUARD_INGEST_KEY` | Evet | — | `pipeguard-api`, `dag-simulator` | Yalnızca olay alımı (`/events`, `/webhooks/*`) için `X-PipeGuard-Key` anahtarı (yönetim yetkisi yoktur). |
| `PIPEGUARD_ADMIN_TOKEN` | Evet | — | `pipeguard-api`, `pipeguard-ui` | Otonomi, sağlayıcı, politika ve PR uç noktaları için yönetim anahtarı (Nginx proxy tarafında enjekte edilir, istemci koduna gömülmez). |
| `MAX_CONCURRENT_SANDBOX_RUNS` | Hayır | `2` | `pipeguard-api` | Aynı anda çalışan izole `dbt build` sandbox sayısı üst sınırı (pre-flight gecikmesini korur). |
| `GITHUB_TOKEN` | Hayır | *(boş)* | `pipeguard-api` | Tanımlanırsa testten geçen yamalar ve YAML politikaları için gerçek GitHub PR açar (asla merge etmez). |
| `GITHUB_REPO` | Hayır | *(boş)* | `pipeguard-api` | Hedef GitHub deposu (`org/data-pipelines`). |
| `POSTGRES_USER` / `PASSWORD` / `DB` | Hayır | `pipeguard` | `db`, `pipeguard-api` | PostgreSQL bağlantı bilgileri. |
| `CONFIDENCE_THRESHOLD` | Hayır | `0.85` | `pipeguard-api` | Otonom zamanlama/compute kararları için alt güven sınırı. |
| `INITIAL_AUTONOMY_MODE` | Hayır | `COPILOT` | `pipeguard-api` | İlk kurulum otonomi modu (`SHADOW` \| `COPILOT` \| `AUTOPILOT`). |
| `SIMULATOR_INTERVAL_SEC` | Hayır | `3.5` | `dag-simulator` | `--profile demo` çalışırken olay üretim aralığı (saniye). |
| `REPAIR_EVENT_RATIO` | Hayır | `0.05` | `dag-simulator` | Demo trafiğindeki kod hatası olay oranı (~%5). |
| `RELATE_STORE_PATH` | Hayır | `/workspace/relate_store` | `pipeguard-api` | Gömülü Neo4j **Relate** (`relate-db`) kalıcı graf dizini (WAL destekli). |

---

## 6. Sürüm 3.0 Eki — Neo4j Relate Gömülü Graf ve Bağlı Bağlam Mimarisi (`Context, Connected`)

PipeGuard AI v3.0, **Neo4j Relate** (`relate-db`, Python içi gömülü Rust Cypher graf motoru) entegrasyonu ile düz olay işleyiciden **graf hafızalı (graph-native) otonom ajan kontrol düzlemine** yükseltilir.

### 6.1 Neden Harici Graf Sunucusu Değil, Gömülü `Relate`?
* `pre_execute` kancası `< 450 ms` uçtan uca bütçeyle çalışır. Harici bir graf sunucusuna ağ isteği atmak yerine **`relate-db` doğrudan `pipeguard-api` Python süreci içinde (in-process)** çalışır ve çok adımlı Cypher sorgularını **`~0.6–1.5 ms`** içinde tamamlar.
* Tek bir kalıcı dizinde (`./relate_store/`) WAL güvenliğiyle saklanır; ek konteyner gerektirmez ve hem geliştiriciler hem jüri tarafından doğrudan Cypher ile incelenebilir.
* `relate-db` PEP-249 DB-API 2.0 uyumludur (`threadsafety=1`, `paramstyle="named"`). FastAPI eşzamanlı isteklerinde tek bağlantı `threading.Lock` ile korunur (`app/services/relate_graph.py`).

### 6.2 Relate Property-Graph Şeması

```mermaid
flowchart LR
    M1["(:Model)\nstg_orders / stg_diamonds"] -->|"[:FEEDS]"| M2["(:Model)\nfraud_features / fct_diamond_valuation"]
    P["(:Policy)\nno_weekend_scale_up"] -->|"[:GOVERNS]"| M2
    I["(:Incident)\non_failure / pre_execute"] -->|"[:TARGETS]"| M2
    I -->|"[:PRODUCED]"| D["(:Decision)\nSCALE_UP / REPAIR_CODE"]
    D -->|"[:SPAWNED]"| PA["(:Patch)\nPR_READY / REJECTED"]
    PA -->|"[:MODIFIES]"| M2
    F["(:Feedback)\nverdict=REJECTED\nreason='Kolonu silme'"] -->|"[:REVIEWED]"| PA
```

* **Düğümler (Nodes):**
  * `(:Model {name, node_type, tier, breach_cost_per_hour, domain, sla})` — açılışta `dbt` `manifest.json` içinden `MERGE` ile senkronize edilir.
  * `(:Policy {id, description, override_action, active})` — `policies/pipeguard_policy.yaml` üzerinden senkronize edilir.
  * `(:Incident {event_id, dag_id, task_id, event_type, hook_phase, error_class, occurred_at})`
  * `(:Decision {decision_id, action, execution_status, confidence, sla_risk_score, cost_delta_usd, created_at})`
  * `(:Patch {patch_id, file_path, repair_provider, status, root_cause, summary, dropped_columns, sandbox_passed, created_at})`
  * `(:Feedback {id, verdict, reason, actor, created_at})` — operatörün `Onayla` / `Reddet` kararları ve gerekçesi.

### 6.3 Dört Bağlı Bağlam Yeteneği
1. **Çok Adımlı Etki Yarıçapı (`pre_execute` Blast Radius):** `MATCH path = (m:Model {name: $model})-[:FEEDS*1..6]->(d:Model)` Cypher sorgusuyla tüm downstream zinciri, toplam saatlik risk maruziyeti (`total_blast_radius_usd_per_hr`) ve bu model/upstream'deki son arıza sayısı `< 2 ms` içinde hesaplanır.
2. **Epizodik Graf Hafızalı Onarım (`on_failure` Memory Loop):** `RepairProvider` çağrılmadan önce Relate üzerinden hem hedef modelin hem de komşu modellerin geçmiş **`REJECTED` yamaları (operatör red gerekçeleriyle birlikte)** ve geçmiş başarılı onarımları Cypher ile çekilir (`graph_memory`) ve `repair_ctx` içine eklenir. Böylece ajan, operatörün daha önce reddettiği bir hatayı (ör. *"kolon silme, dashboard bozulur"*) ikinci kez tekrarlamaz.
3. **Operatör Geri Bildirim Kenarı:** `POST /api/v1/patches/{patch_id}/reject` ve `/decisions/{id}/reject` çağrılarındaki `reason` alanı Relate'te `(:Feedback)-[:REVIEWED]->(:Patch)` kenarı olarak kalıcılaştırılır.
4. **Relate Graf API Uç Noktaları (`/api/v1/graph/*`):**
   * `GET /api/v1/graph/overview`: Canlı düğüm/ilişki sayıları, tüm topoloji (`nodes`, `edges`), Cypher çalışma süresi (`execute_ms`) ve `relate_store` yolu.
   * `GET /api/v1/graph/context/{model_name}`: Seçili model için Blast Radius, bağlı YAML politikaları, geçmiş olay/yama/red hafızası ve çalıştırılan Cypher özeti.
   * `POST /api/v1/graph/ask`: Hazır sorgu şablonları veya doğal dil ile Relate üzerinde salt-okunur Cypher sorgulama.
