# PipeGuard AI — Ürün Tasarımı ve Arayüz Sistemi (`design.md`)

**Sürüm:** 3.0.0 (*Unslop Edition* — Sade, Sessiz Krom, Yüksek Zanaat)  
**Tasarım Disiplini:** [`heydamir/unslop`](https://github.com/heydamir/unslop) 9 aşamalı redline metodolojisi — *Quiet Chrome, Rich Content, One Bright Element, Name-Swap Test*  
**Hedef Yığın:** React (Vite) + TypeScript + Tailwind CSS + Lucide Icons

---

## 1. Tasarım Yönü ve Anti-Slop İlkeleri

PipeGuard AI bir "dashboard şablonu" değil, veri mühendislerinin günde onlarca kez bakacağı **hassas bir karar ve kod denetim aracıdır** (Linear'ın liste sükûneti, Stripe'ın sayısal netliği ve GitHub'ın diff ciddiyeti).

### 1.1 Temel Tasarım Kuralları (`unslop` Denetimi)

1. **Sessiz Krom, Zengin İçerik (Quiet Chrome, Rich Content):** Üst bar, sol şerit, filtreler ve kenarlıklar tamamen nötr koyu tonlarda sessiz kalır. Görsel yoğunluk yalnızca PipeGuard'ı PipeGuard yapan **iki imza içerik anında** toplanır:
   * **İmza An 1 — Maliyet Denklemi Denetçisi:** `compute(a) + P(ihlal|a) × gecikme × ihlal maliyeti` hesabının 4 eylem için orantılı karşılaştırması.
   * **İmza An 2 — Doğrulanmış PR Denetçisi:** Gerçek `dbt build --select <model>+` + satır farkı kanıtı ve tek odak aksiyonlu GitHub-kalitesinde unified diff.
2. **İsim Değiştirme Testi (Name-Swap Test):** Kutu içinde 4 renkli KPI kartı + neon etiketli olay akışı herhangi bir izleme aracına ait olabilir. PipeGuard bu kalıbı terk eder: kutusuz tek satırlık telemetri şeridi, 4 sütunlu ultra-sade karar defteri ve bağlamsal sağ denetçi kullanır.
3. **Ekranda Tek Parlak Odak (One Bright Element):** Bir anda ekranda yalnızca tek birincil aksiyon öne çıkar (ör. doğrulamadan geçmiş yama açıkken `[Test edilmiş PR aç]`). Aynı ekranda birbiriyle yarışan çok renkli butonlar ve rozetler bulunmaz.

### 1.2 Kesin Yasaklar (AI Slop Kırmızı Çizgileri)

Geliştirme sırasında aşağıdaki kalıpların hiçbiri kullanılmaz:
* **Sıfır yanıp sönen (pulsing) nokta veya nefes alan animasyon** — canlı bağlantı sade sabit `6px` nokta ile gösterilir.
* **Sıfır gökkuşağı rozet/hap (badge soup)** — rutin zamanlama aksiyonları (`Run now`, `Defer`, `Downgrade`, `Scale up`) neon renkli kutulara sarılmaz; sade ikon + tipografi ile yazılır.
* **Sıfır bağıran büyük harf başlık (`ALL CAPS` + geniş letter-spacing)** — tüm arayüz metinleri sakin tümce düzenindedir (*"Kurtarılan bütçe"*, *"Karar hızı"*).
* **Sıfır dekoratif gradyan, neon parlama (glow) veya ağır `box-shadow`** — hiyerarşi yalnızca yüzey tonu ve `1px` saç çizgisi kenarlıklarla kurulur.
* **Sıfır emoji etiketi (`🔒`, `⛔`, `🔌`)** — tüm arayüzde yalnızca `1.5px` çizgi kalınlıklı Lucide ikonları kullanılır.

---

## 2. Dokuz Aşamalı Tasarım Sistemi (`unslop` Redline Sırası)

### Pass 1 — Boşluk ve Ritim (Spacing)

Tüm arayüz sıkı bir **4px taban ritmi** üzerine kurulur. Düzensiz veya keyfi padding kullanılmaz.

| Bölge / Öğe | Sabit Ölçü | İç Boşluk (Padding) | Öğeler Arası (Gap) |
| :--- | :--- | :--- | :--- |
| **Sol İkon Şeridi (`SideRail`)** | Genişlik `48px` | `py-3` (`12px`) | `gap-1` (`4px`) |
| **Üst Bar (`TopBar`)** | Yükseklik `52px` | `px-5` (`20px`) | `gap-4` (`16px`) |
| **Satır İçi Telemetri Şeridi (`TelemetryStrip`)** | Yükseklik `44px` | `px-5` (`20px`) | `gap-6` (`24px`) |
| **Akış Filtre Çubuğu** | Yükseklik `40px` | `px-5` (`20px`) | `gap-2` (`8px`) |
| **Karar Defteri Satırı (`LedgerRow`)** | Yükseklik `44px` (tek satır) | `px-5` (`20px`) | `gap-3` (`12px`) |
| **Sağ Denetçi Paneli (`Inspector`)** | Genişlik `%46` | `p-5` (`20px`) | Bölümler arası `space-y-5` (`20px`) |
| **Politika Çekmecesi (`PolicyDrawer`)** | Genişlik `520px` | `p-6` (`24px`) | `space-y-5` (`20px`) |

---

### Pass 2 — Kısıtlı Renk Sistemi (Exact Hex Kodları)

Tek bir sıcak-nötr koyu skala, 3 metin rolü ve tüm üründe yalnızca **3 semantik sinyal rengi** kullanılır (mor/eflatun veya çoklu neon renk skalası yoktur).

#### A. Nötr Yüzey ve Kenarlık Skalası (Krom)

| Token | Hex | Kullanım |
| :--- | :--- | :--- |
| `--bg-canvas` | `#0A0A0B` | Ana uygulama zemini ve `SideRail` |
| `--bg-surface` | `#111113` | `TopBar`, karar defteri, sağ denetçi paneli |
| `--bg-elevated` | `#17171A` | Hover satırı, seçili satır, aktif sekme, çekmece yüzeyi |
| `--bg-code` | `#0D0D0F` | Unified diff, `dbt build` çıktısı ve YAML bloğu |
| `--border-subtle` | `#1F1F23` | `1px` panel, şerit ve satır ayırıcıları |
| `--border-default` | `#2C2C32` | Düğme, girdi alanı ve seçili öğe kenarlığı |
| `--border-focus` | `#4A4A54` | Klavye odağı (focus-visible) halkası |

#### B. Tipografi Rolleri (Yalnızca 3 Rol)

| Token | Hex | Kontrast (`#111113` üstünde) | Kullanım |
| :--- | :--- | :--- | :--- |
| `--text-primary` | `#EDEDEF` | `16.8:1` | Görev/model adları, ana sayılar, seçili formül satırı, aktif sekme |
| `--text-secondary` | `#9B9BA3` | `6.8:1` | Kök neden açıklaması, pasif sekmeler, ikincil sütunlar |
| `--text-muted` | `#63636B` | `3.5:1` | Zaman damgaları, gecikme (`184 ms`), kolon başlıkları, devre dışı metin |

#### C. Kontrollü Semantik Sinyaller (Yalnızca 3 Renk)

Renk yalnızca **üç anlamlı durumda** ortaya çıkar; sıradan kararlar (`Run now`, `Defer`, `Downgrade`, `Scale up`) nötr metin + ikonla okunur:

| Sinyal | Ana Hex | Metin Hex | Hafif Yüzey (`10%`) | Kullanıldığı Tek Yerler |
| :--- | :--- | :--- | :--- | :--- |
| **Doğrulama / Birincil Vurgu (`positive`)** | `#10B981` | `#34D399` | `rgba(16, 185, 129, 0.10)` | Birincil `[Test edilmiş PR aç]` butonu, kazanan maliyet formülü satırı, geçen `dbt build`, pozitif tasarruf (`+$14.80`), diff `+` satırları, yerel `Glimmer` gizlilik etiketi |
| **İnsan Kapısı / Uyarı (`attention`)** | `#E5A00D` | `#F5B841` | `rgba(229, 160, 13, 0.10)` | İnsan onayı bekleyen satırlar (`Onay` / `Ask human`), düşük güven (`< 0.85`), YAML kuralı engellemesi |
| **Arıza / Kilit (`danger`)** | `#E5484D` | `#FF6369` | `rgba(229, 72, 77, 0.10)` | `on_failure` arızası (`Repair PR`), başarısız `dbt build` (`Test kaldı — PR açılmadı`), diff `-` satırları |

#### D. Doğrudan Uygulanabilir Tailwind Yapılandırması (`tailwind.config.ts`)

```ts
import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'Geist', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canvas: '#0A0A0B',
        surface: '#111113',
        elevated: '#17171A',
        code: '#0D0D0F',
        line: {
          subtle: '#1F1F23',
          default: '#2C2C32',
          focus: '#4A4A54',
        },
        ink: {
          primary: '#EDEDEF',
          secondary: '#9B9BA3',
          muted: '#63636B',
        },
        signal: {
          positive: '#10B981',
          positiveInk: '#34D399',
          attention: '#E5A00D',
          attentionInk: '#F5B841',
          danger: '#E5484D',
          dangerInk: '#FF6369',
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
```

---

### Pass 3 — İkonografi Disiplini (Lucide, `strokeWidth={1.5}`)

Emoji kesinlikle kullanılmaz. Her eylem tek, sade ve tutarlı bir `14px` Lucide ikonuyla eşlenir:

| Kavram / Eylem | Lucide İkonu | Renk |
| :--- | :--- | :--- |
| `SCALE_UP` | `ArrowUpRight` | `#EDEDEF` |
| `DEFER` | `Clock` | `#9B9BA3` |
| `DOWNGRADE` | `ArrowDownRight` | `#9B9BA3` |
| `RUN_NOW` | `Play` | `#63636B` |
| `REPAIR_CODE` | `GitPullRequest` | `#FF6369` (açık hata) / `#34D399` (PR hazır) |
| `ASK_HUMAN` / Onay | `Hand` | `#F5B841` |
| Politika Override | `Shield` | `#F5B841` |
| Yerel Model (`Glimmer`) | `Lock` | `#34D399` |
| `dbt build` Geçti / Kaldı | `Check` / `X` | `#34D399` / `#FF6369` |
| `SideRail` Sekmeleri | `Activity` (Akış), `FileCode2` (Gölge & Denetim), `SlidersHorizontal` (Bağlantılar & Modeller) | Aktif `#EDEDEF`, pasif `#63636B` |

---

### Pass 4 — Mikro Metin ve Dil (Copy)

Sakin, doğrudan ve somut teknik dil kullanılır. Pazarlama sloganları ve abartılı metinler yasaktır.

| Kullanma (Slop) | Kullan (Ürün Dili) |
| :--- | :--- |
| `KURTARILAN BULUT BÜTÇESİ ($)` | `Simüle tasarruf` *(Shadow)* / `Tasarruf` *(Canlı)* |
| `● LIVE · 18 olay/dk` | `Bağlı · 18/dk` *(sabit 6px nokta)* |
| `ONAY BEKLİYOR (COPILOT)` | `Onay bekliyor` |
| `OTONOM TAMİR EDİLEN PİPELİNE` | `Test edilmiş PR` |
| `Yamayı Onayla & Uygula` | `Test edilmiş PR aç` *(auto-merge yapmadığını metinle de dürüstçe söyler)* |
| `KRİTİK SLA İHLALİ ÖNLENDİ!` | `Önlenen ihlal` |
| `Gölge mod aktif — hiçbir şeye dokunmuyor!` | `Gölge mod: kararlar kaydediliyor, görevlere ve Git'e dokunulmuyor.` |

---

### Pass 5 — Tipografi ve Hiyerarşi

Yalnızca **6 tipografik rol** bulunur. Tümü `antialiased` ve sayılarda `tabular-nums` kullanır.

| Rol | Font | Boyut | Ağırlık | Satır Yüksekliği | Kullanım |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Marka / Görünüm Başlığı** | `Inter` | `15px` | `600` | `20px` (`-0.015em`) | `PipeGuard`, çekmece ve görünüm başlıkları |
| **Denetçi Ana Başlığı** | `JetBrains Mono` | `14px` | `500` | `20px` | Seçili model/görev adı (`fraud_features`, `fct_revenue.sql`) |
| **Tablo / Satır Gövdesi** | `Inter` | `13px` | `400` / `500` | `18px` | Karar defteri satırları, kök neden, butonlar |
| **Sayısal Telemetri** | `JetBrains Mono` | `13px` | `500` | `18px` | Telemetri şeridi değerleri (`$1,482.60`, `184 ms`), maliyet formülü rakamları |
| **Kod / Diff / YAML** | `JetBrains Mono` | `12px` | `400` | `19px` | Unified diff, `dbt build` çıktısı, `pipeguard_policy.yaml` |
| **Yardımcı Meta / Etiket** | `Inter` | `12px` | `400` | `16px` | Sütun başlıkları, zaman damgası, alt açıklamalar (`#63636B`) |

---

### Pass 6 — Sadeleştirilmiş Yerleşim (Layout & Wireframe)

Üst bar **8 öğeden 4 öğeye**, 4 ağır KPI kartı **tek satırlık 44px telemetri şeridine**, 7 rozetli karar kartları **4 sütunlu 44px tek satır deftere** indirgenir. Tüm detaylar seçili satıra bağlı sağ Denetçi panelinde yaşar.

```text
+----+--------------------------------------------------------------------------------------------+
|    | [Üst Bar · 52px · yalnızca 4 öğe]                                                          |
|    | PipeGuard      [ Shadow | Copilot | Autopilot ]                     Bağlı · 18/dk  [+ Kural]|
| S  +--------------------------------------------------------------------------------------------+
| I  | [Satır İçi Telemetri Şeridi · 44px · kutusuz, ince dikey ayırıcılar]                       |
| D  | Tasarruf $1,482.60 (AI $0.004)  │  Önlenen ihlal 19  │  Test edilmiş PR 7  │  Karar 184 ms  |
| E  +--------------------------------------------------------------------------------------------+
|    | [Çalışma Alanı · flex-1 min-h-0 · 54% Karar Defteri / 46% Bağlamsal Denetçi]               |
|48px|                                                                                            |
|    | +---------------------------------------------+ +----------------------------------------+ |
| 1  | | Tümü  Onay (2)  Onarım (3)  Tasarruf   [Ara]| | fraud_features        critical · $5k/sa| |
|Akış| | ------------------------------------------- | | Scale up · 184 ms · güven 0.94  [Onayla] | |
|    | | Model              Eylem      Etki    Durum | |                                        | |
| 2  | | ▸ fraud_features   ↗ Scale up -$12.00 ●Onay | | Maliyet denklemi                       | |
|Glg | |   marketing_weekly ◷ Defer    +$14.80  162ms| | compute(a) + P(ihlal|a) × gecikme × $5k| |
|Aud | |   stg_orders ↳crit ▸ Run now    $0.00  178ms| | -------------------------------------- | |
|    | |   fct_revenue      ⎇ Repair   +$42.50 ●PR   | | Eylem       Compute  P(ihl)    Toplam  | |
| 3  | |   fct_invoices     ⎇ Repair     —     ●Kaldı| | Scale up    $24.00    0.04   $74.00 ▓| |
|Bğl | |   agg_clicks       ↘ Downgr.   +$8.40  171ms| | Run now     $12.00    0.62 $1562.00 ▓▓▓| |
|Mod | |                                             | | Downgrade    $6.00    0.89 $3343.50 ▓▓▓| |
|    | |                                             | | Defer  (SLA) $7.20    0.98    Engelli | |
|    | |                                             | |                                        | |
|    | |                                             | | Güven kalibrasyonu      0.94 (eşik .85)| |
|    | |                                             | | [████████████████████|██]              | |
|    | |                                             | |                                        | |
|    | |                                             | | Veri soyu (manifest.json)              | |
|    | |                                             | | stg_orders → fraud_features → fraud_api| |
|    | +---------------------------------------------+ +----------------------------------------+ |
+----+--------------------------------------------------------------------------------------------+
```

*Not: `1024px` altında sağ Denetçi paneli seçili satıra tıklandığında tam yükseklikte kayan bir çekmece (`Sheet`) olarak açılır.*

---

### Pass 7 & 8 — İki İmza İçerik Bileşeni ve İkincil Ekranlar (Details & Visuals)

#### A. Sol Bölge — Karar Defteri (`DecisionLedger.tsx`, `%54` Genişlik)
* **Filtre Çubuğu (`40px`):** `Tümü`, `Onay` (bekleyen > 0 ise düz metin parantez sayısı `Onay (2)`), `Onarım`, `Tasarruf` ve sade sağa yaslı arama kutusu. Canlı ile Demo trafiği birbirine karışırsa yalnızca `source_mode === "demo"` satırının sağında soluk `demo` metni görünür.
* **Tek Satırlı 4 Sütunlu Satır (`44px`, `hover:bg-[#17171A]`, seçili `bg-[#17171A] border-l-2 border-[#EDEDEF]`):**
  1. **Model / Görev:** `JetBrains Mono 13px #EDEDEF` (`fraud_features`). Yalnızca etiketsiz olup `manifest.json` üzerinden öncelik devralmışsa yanında tek soluk işaret: `↳ critical` (`#9B9BA3`).
  2. **Eylem:** `14px` Lucide ikonu + kısa tümce metin (`Scale up`, `Defer`, `Downgrade`, `Run now`, `Repair PR`, `Ask human`). Kutu/hap yok.
  3. **Maliyet Etkisi:** Tasarruf pozitifse `+$14.80` (`#34D399`), ek harcama ise `-$12.00` (`#9B9BA3`), nötrse `$0.00` (`#63636B`).
  4. **Durum / Gecikme:** Uygulandıysa sakin gecikme (`162 ms`, `#63636B`); insan aksiyonu gerekiyorsa sabit `6px` nokta + 1–2 kelime (`● Onay` `#F5B841`, `● PR hazır` `#34D399`, `● Test kaldı` `#FF6369`).
* **İlk Kurulum Boş Durumu (Empty State):** Hiç olay yokken ortalanmış tek temiz blok: `pip install pipeguard-airflow` kopyalanabilir tek satır komut + ikincil bağlantı `Örnek senaryo çalıştır`.

#### B. Sağ Bölge — Bağlamsal Denetçi (`EventInspector.tsx`, `%46` Genişlik)
Seçili satırın türüne göre iki odaklanmış görünüm arasında otomatik geçiş yapar:

1. **`pre_execute` Kararı Seçiliyse — İmza 1: Maliyet Denklemi Denetçisi (`CostFormulaInspector.tsx`):**
   * **Üst Başlık:** Model adı + dbt `meta.pipeguard` özeti (`critical · $5,000/sa · SLA 06:00`) + durum `PENDING_APPROVAL` ise sağ üstte kompakt `[Reddet]` ve birincil `[Onayla]` aksiyonu.
   * **Maliyet Denklemi Tablosu:** Tüm 4 eylem artan toplam maliyete göre sıralanır (`Eylem`, `Compute`, `P(ihlal)`, `Toplam`). Kazanan satırın arka planı `rgba(16, 185, 129, 0.08)`, toplam değeri `#34D399` ve sağında ince `4px` orantılı maliyet karşılaştırma çubuğu yer alır. Deterministik `pipeguard_policy.yaml` veya SLA sınırı tarafından engellenen satır üstü çizili (`line-through`) ve `#F5B841` kısa gerekçeyle (`SLA sınırı` veya `Hafta sonu kuralı`) işaretlenir.
   * **Kalibrasyon Şeridi:** Tek ince `4px` çubuk üzerinde güven oranı (`0.94`) ve tam `0.85` konumunda `1px` dikey eşik çizgisi. Yanında sade metin: `Politika sürümü: 8f41c09e · 0 output token`.
   * **Kompakt Veri Soyu (`LineageBreadcrumb.tsx`):** Devasa diyagram kutusu yerine temiz tek yatay zincir (`stg_orders` → `fraud_features` → `realtime_fraud_api`). Kalıtım varsa ok üzerinde `inherited: critical` etiketi görünür.

2. **`on_failure` / `REPAIR_CODE` Seçiliyse — İmza 2: Doğrulanmış PR Denetçisi (`RepairDiffInspector.tsx`):**
   * **Üst Başlık:** Dosya yolu (`models/marts/fct_revenue.sql`) + aktif sağlayıcı etiketi (`local · muse-glimmer` yeşil `Lock` ikonuyla veya `openrouter · muse-spark-open` nötr).
   * **Kök Neden:** En fazla 2 satır net açıklama (`#9B9BA3`).
   * **`dbt build` ve Veri Farkı Kanıtı (İki Net Durum):**
     * **Geçti (`PR_READY` / `PR_OPENED`):** İnce `#10B981/30` çerçeveli tek satır kanıt bloğu:
       `Check` `dbt build --select fct_revenue+` geçti · `3/3 model · 4/4 test · 612 ms · satır farkı 4,820 → 4,820 (%0.0)`
     * **Kaldı (`ESCALATED_TO_HUMAN` — Negatif Senaryo):** İnce `#E5484D/35` çerçeveli blok:
       `X` `dbt build başarısız — PR açılmadı, insana devredildi` + altında tek satır test hatası.
   * **Unified Diff (`bg-[#0D0D0F]`):** Çift satır numaralı, kaydırılabilir temiz kod farkı.
   * **Sabit Alt Çubuk:**
     * Sol: `Production'a otomatik birleştirme kapalı` (`12px #63636B`).
     * Sağ:
       * Test geçti ve henüz PR açılmadıysa (`PR_READY`): `[Reddet]` + ekrandaki **tek parlak birincil buton**: **`[Test edilmiş PR aç]`** (`bg-[#10B981] text-[#0A0A0B] font-medium`).
       * PR açıldıysa (`PR_OPENED`): **`[GitHub PR #42 ↗]`** (veya yerel kurulumda **`[.patch indir]`**).
       * Test kaldıysa (`ESCALATED_TO_HUMAN`): PR butonu tamamen gizlenir/kilitlenir; yalnızca `[Logu kopyala]` sunulur.

#### C. YAML Politika Çekmecesi (`PolicyDrawer.tsx` — `+ Kural` ile Sağdan Açılır)
* **Doğal dil girdi kutusu** + tek örnek satır (*"Hafta sonları finans tabloları hariç sunucu büyütme"*).
* **Adım 1 — `YAML ve etkiyi önizle` (`POST /api/v1/policies/preview`):** `pipeguard_policy.yaml` unified diff'i ve son 50 olaydaki What-If özeti (*"Son 50 olayda 8 görev etkilenirdi · +$214 ek tasarruf"*) aynı panelde görünür.
* **Adım 2 — `YAML PR oluştur` → `Birleştir` (`POST /policies` → `POST /policies/{id}/merge`):** Kural birleştirilmeden deterministik motorda devreye girmez.

#### D. Sol İkon Şeridindeki 2 İkincil Ekran (Üst Barı Temiz Tutar)
1. **`Gölge & Denetim` (`ShadowAuditView.tsx`):**
   * Üstte 7/14 günlük **Gölge Mod Raporu** (`GET /api/v1/shadow-report`): *"Bu dönemde canlıda olsaydık"* özeti (simüle tasarruf, ertelenen/küçültülen görev, test edilen PR, insana devir oranı) + **`[CSV dışa aktar]`** (`GET /api/v1/metrics/export?format=csv`).
   * Altta sade 4 sütunlu değiştirilemez **`audit_logs`** tablosu (`Zaman`, `Aktör`, `İşlem`, `Değişiklik`).
2. **`Bağlantılar & Modeller` (`IntegrationsView.tsx`):**
   * **Onarım Modeli Seçimi (`PUT /api/v1/providers`):** İki sade radyo kartı:
     * `OpenRouter · meta/muse-spark-open` (1M bağlam, bulut)
     * `Yerel · Muse Glimmer (Apache 2.0)` — `Kaynak kod makinenizden çıkmaz`
   * **Güven Eşiği Kalibrasyonu (`POST /api/v1/calibration/simulate`):** `0.70`–`0.99` kaydırıcı + geçmiş kararlar üzerindeki anlık tasarruf / manuel onay simülasyonu + `[Eşiği kaydet]`.
   * **Orkestratör Bağlantıları (`GET /api/v1/integrations`):** `pip install pipeguard-airflow` parçacığı, webhook URL'i, maskelenmiş `PIPEGUARD_INGEST_KEY`, `manifest.json` durumu ve GitHub repo bağlantısı.

---

### Pass 9 — Kontrollü Hareket ve Durum Geçişleri (Motion)

* **Sıfır sürekli animasyon:** Ekranda nefes alan, yanıp sönen veya sallanan hiçbir öğe yoktur.
* **Sakin satır girişi:** Yeni karar satırı `150ms ease-out` ile `opacity: 0 → 1` yumuşak oturur (kenarlık parlaması yok). Kullanıcı listeyi aşağı kaydırdıysa üstte tek sade şerit belirir: `3 yeni karar ↑`.
* **Gölge Mod Ayrımı:** `Shadow` seçiliyken üst barın hemen altında `32px` sade nötr şerit açılır (*"Gölge mod: kararlar kaydediliyor, görevlere ve Git'e dokunulmuyor."*), telemetri şeridindeki ilk metrik `Simüle tasarruf` olarak değişir ve PR açma aksiyonu devre dışı kalır.
* **Onarım İlerleme Durumu (`patch.generating` → `patch.verifying` → `patch.generated`):** Denetçi içinde abartısız 3 satırlık kontrol listesi: `1. Yama üretiliyor (Glimmer / Muse Spark)` → `2. dbt build --select model+ doğrulanıyor` → `3. Satır farkı kontrol ediliyor`.
* **Klavye Odaklı Kullanım:** `J`/`K` (veya `↑`/`↓`) satırlar arası gezinme, `P` yeni YAML kuralı çekmecesi, `Esc` çekmece kapatma; `@media (prefers-reduced-motion: reduce)` ile tüm geçişler `0ms` olur.

---

## 3. React Bileşen Ağacı ve `architecture.md` Bağlama Haritası

```text
App.tsx (usePipeGuardStream -> WS /ws/stream + ilk hidrasyon: /events, /metrics/summary, /autonomy, /providers, /policies)
├── SideRail.tsx                   [48px: Akış | Gölge & Denetim | Bağlantılar & Modeller]
└── MainShell
    ├── TopBar.tsx                 [52px: PipeGuard | Shadow/Copilot/Autopilot | Bağlı durum | + Kural]
    ├── ShadowNoticeBar.tsx        [Koşullu 32px: yalnızca autonomyMode === 'SHADOW']
    ├── [Görünüm 1: Akış (Varsayılan)]
    │   ├── TelemetryStrip.tsx     [44px kutusuz: Tasarruf (+AI maliyet tooltip), Önlenen ihlal, Test edilmiş PR, Karar ms]
    │   └── SplitWorkspace (54% / 46%)
    │       ├── DecisionLedger.tsx       [WS: decision.created, decision.updated | 4 sütunlu 44px satır | Empty State]
    │       └── EventInspector.tsx       [Seçili olaya göre iki odak görünümünden birini render eder]
    │           ├── CostFormulaInspector.tsx  [pre_execute: 4 eylemli denklem tablosu + 0.85 eşik çizgisi + LineageBreadcrumb]
    │           └── RepairDiffInspector.tsx   [on_failure: dbt build & satır farkı kanıtı + Diff + PR aç / ESCALATED kilidi]
    ├── [Görünüm 2: ShadowAuditView.tsx]      [GET /shadow-report, GET /audit-logs, GET /metrics/export]
    ├── [Görünüm 3: IntegrationsView.tsx]     [GET/PUT /providers, POST /calibration/simulate, GET/POST /integrations]
    ├── [Görünüm 4: RelateGraphView.tsx]      [GET /graph/overview, GET /graph/context/{model}, POST /graph/ask]
    └── PolicyDrawer.tsx                      [POST /policies/preview, POST /policies, POST /policies/{id}/merge]
```

---

## 4. Sürüm 3.1 Eki — Relate Bağlı Bağlam Arayüz Güncellemeleri (`unslop` Korunarak)

Relate graf entegrasyonu mevcut sessiz grafit palet (`#0A0A0B` / `#111113` / `#17171A`) ve 3 kontrollü sinyal rengi dışına çıkmadan, 3 cerrahi yüzey değişikliğiyle eklenir:

1. **`SideRail.tsx` — 4. Sekme: `Bağlı Graf` (`Network` Lucide ikonu, `strokeWidth={1.5}`):**
   * **`RelateGraphView.tsx`:**
     * Üstte kutusuz tek satırlık özet: `Relate (in-process)` · düğüm/kenar sayısı · `Cypher 0.6 ms` · `relate_store`.
     * Sol/orta alanda sade SVG topoloji görünümü (`Source → Staging → Mart`, bağlı `Policy`, `Patch` ve `Feedback` kenarları; herhangi bir modele tıklayınca sağda o modelin Blast Radius + Epizodik Hafıza detayı açılır).
     * Alt kısımda 3 tek tıkla hazır Cypher sorusu + doğal dil sorgu kutusu (ör. *"Reddedilen onarım dersleri"*, *"En yüksek etki yarıçaplı modeller"*, *"Politika engeli alan modeller"*); sonuçlar sade tablo ve çalışan Cypher sorgusuyla gösterilir.
2. **`RepairDiffInspector.tsx` — Relate Hafıza Bağlamı & Satır İçi Red Gerekçesi:**
   * Yama üretilirken Relate'ten geçmiş operatör reddi veya benzer yama kullanıldıysa, **Değişiklik gerekçesi** bloğunun hemen üstünde tek sakin blok görünür: **`Relate hafızasından bağlandı (0.7 ms)`** (kullanılan geçmiş karar/red gerekçelerini listeler).
   * **`Reddet`** butonuna tıklandığında ağır bir modal açmak yerine alt çubuk üstünde tek satırlık sakin bir girdi alanı açılır: `"Neden reddediyorsunuz? (Relate graf hafızasına kaydedilir)"` + `[Kaydet ve reddet]`.
3. **`CostFormulaInspector.tsx` — Çok Adımlı Blast Radius Özeti:**
   * Mevcut `LineageBreadcrumb` başlığının yanına Relate'ten gelen gerçek çok adımlı etki özeti eklenir: ör. `2 downstream model · toplam $7,500/sa risk · 0.6 ms Cypher`.
