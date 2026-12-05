# PipeGuard AI — Katkı ve İş Birliği Rehberi (`CONTRIBUTING.md`)

Bu doküman, **PipeGuard AI** deposunda paralel çalışan ekip üyelerinin çakışma yaşamadan, yüksek test kalitesiyle ve tutarlı bir Git geçmişiyle geliştirmesini sağlamak için ortak çalışma kurallarını tanımlar.

---

## 1. Proje Ekibi ve Katkıda Bulunanlar

| Katkıda Bulunan | Rol | Önerilen Birincil Odak Alanı (Paralel Çalışma İçin) |
| :--- | :--- | :--- |
| **Proje Yürütücüsü** (Repo Sahibi) | Mimari & Entegrasyon | Çekirdek mimari, `pipeguard-api` orkestrasyon, Docker & CI, PR inceleme |
| **`@galibeyilmaz`** | Core Contributor | Backend servisleri (`providers/`, `cost_formula`, `dbt_sandbox`, `yaml_policy_engine`) & `dbt_project/` |
| **`@Ai7khan`** | Core Contributor | Frontend Control Tower (`pipeguard-ui/`), `dag-simulator/`, `bruno/` API test koleksiyonu |

> **Not:** Odak alanları kesin duvar değil, aynı dosyalara aynı anda dokunarak gereksiz merge conflict oluşmasını önleyen varsayılan iş bölümüdür. Farklı bir modüle dokunmadan önce ekip içinde kısa bilgi verilmesi yeterlidir.

### GitHub İş Birliği Kurulumu (`gh` CLI)
Depo GitHub'da oluşturulduktan sonra takım arkadaşlarını doğrudan collaborator olarak eklemek için:
```bash
gh api repos/<OWNER>/<REPO>/collaborators/galibeyilmaz -X PUT -f permission=push
gh api repos/<OWNER>/<REPO>/collaborators/Ai7khan -X PUT -f permission=push
```

---

## 2. Gerekli Araçlar ve Kurulum

Tüm ekip aynı araç zincirini kullanır (farklı paket yöneticisi kullanmak lockfile çatışması yaratır):

* **Python:** `uv` (`uv --version`)
* **Node / UI:** `pnpm` ve `pnx` (`pnpm --version`)
* **API Testleri:** `bru` — Bruno CLI (`bru --version`)
* **Konteyner:** `docker` & `docker compose`
* **GitHub:** `gh` — GitHub CLI (`gh auth status`)

### Ortamı Ayağa Kaldırma
```bash
# 1. Ortam değişkenlerini hazırla (.env asla commit edilmez)
cp .env.example .env

# 2. Backend bağımlılıklarını kur (uv)
cd pipeguard-api && uv sync

# 3. Frontend bağımlılıklarını kur (pnpm)
cd ../pipeguard-ui && pnpm install

# 4. Tam yığını başlat (gerçek ürün modu / demo modu)
docker compose up --build
# veya canlı demo trafiği ile:
docker compose --profile demo up --build
```

---

## 3. Geliştirme Metodolojisi: TDD (Test-Driven Development)

PipeGuard AI **Test Güdümlü Geliştirme (TDD)** ile inşa edilir. Her görev şu sırayla ilerler:

1. **Red:** Özellik veya hata düzeltmesi için önce başarısız olan testi yaz (`tests/` veya `*.test.tsx` veya `bruno/*.bru`).
   * İsteğe bağlı olarak testi ayrı bir `test(<scope>): ...` commit'i ile sabitle.
2. **Green:** Testi geçecek en minimal üretim kodunu yaz.
3. **Refactor:** Tüm testler geçerken kodu temizle ve sadeleştir.

### PR Açmadan Önce Zorunlu Kontrol Listesi
```bash
# Backend birim ve entegrasyon testleri
cd pipeguard-api && uv run pytest -v

# Frontend tip kontrolü ve testleri
cd pipeguard-ui && pnpm tsc --noEmit && pnpm test

# API sözleşme testleri (yerel API ayaktayken)
bru run bruno --env local

# Docker Compose şema kontrolü
docker compose config --quiet
```

---

## 4. Git Commit Standardı (Conventional Commits)

Tüm commit mesajları **Conventional Commits v1.0.0** standardına uyar:

```text
<type>(<scope>): <kısa, emir kipinde açıklama>

[opsiyonel gövde: neden bu değişiklik yapıldı]
```

### İzin Verilen Tipler (`type`)
* `feat`: Yeni kullanıcı/sistem özelliği
* `fix`: Hata düzeltmesi
* `test`: Yeni test ekleme veya mevcut testi güncelleme (TDD Red adımı dahil)
* `refactor`: Davranışı değiştirmeyen kod iyileştirmesi
* `docs`: Dokümantasyon değişiklikleri (`docs/`, `AGENTS.md`, `CONTRIBUTING.md`)
* `perf`: Gecikme veya kaynak kullanımı iyileştirmesi (ör. `< 500ms` pre-flight)
* `chore`: Bağımlılık, konfigürasyon, bakım işleri
* `ci`: GitHub Actions, lint veya otomasyon değişiklikleri

### İzin Verilen Kapsamlar (`scope`)
`api` · `ui` · `providers` · `sandbox` · `policy` · `dbt` · `airflow` · `simulator` · `bruno` · `db` · `docker` · `docs`

### Örnekler
* Doğru:
  * `test(sandbox): fail-escalate patch when dbt build has failing model test`
  * `feat(api): compute expected-cost breakdown from parallel noul probabilities`
  * `fix(ui): remove pulsing indicator and align ledger row to 44px grid`
  * `docs(architecture): mount dbt_project read-only and isolate sandbox tmpdir`
* Yanlış:
  * `update`, `fix bug`, `wip`, `degisiklikler yapildi`, `added stuff`

> **Kural:** Kırıcı (breaking) API veya şema değişikliklerinde tip/scope sonuna `!` eklenir (ör. `feat(api)!: split PIPEGUARD_INGEST_KEY and PIPEGUARD_ADMIN_TOKEN`).

---

## 5. Branch Stratejisi ve Pull Request Akışı

1. **`main` Dalına Doğrudan Push Yasaktır.** `main` her zaman derlenebilir ve testleri yeşil kalır.
2. **Dal Adlandırma Kuralı:**
   ```text
   <type>/<github-handle>/<kisa-kebab-ozet>
   ```
   Örnekler:
   * `feat/galibeyilmaz/cost-formula-engine`
   * `feat/Ai7khan/cost-formula-inspector`
   * `fix/galibeyilmaz/idempotency-key-retry`
3. **Kısa Ömürlü ve Küçük PR'lar:** Bir PR tek bir mantıksal işi çözer (ideal `< 400` satır diff). İş bittikten hemen sonra `gh` ile PR açılır:
   ```bash
   gh pr create --base main --fill
   ```
4. **Kod İncelemesi ve Birleştirme:** Her PR en az **1 takım arkadaşının onayı** (`@galibeyilmaz`, `@Ai7khan` veya repo sahibi) ve tüm testlerin yeşil olmasıyla **Squash & Merge** edilerek `main`'e alınır (`gh pr merge --squash --delete-branch`).

---

## 6. Git Conflict (Çakışma) Önleme ve Çözüm Kuralları

Üç kişilik paralel geliştirmede zaman kaybetmemek için aşağıdaki kurallar zorunludur:

### 6.1 Çakışmayı Başlamadan Önleme
1. **Güne ve PR'a Rebase ile Başla:** Yeni dal açmadan ve PR'ı merge'e hazırlamadan önce her zaman güncel `main` al:
   ```bash
   git fetch origin
   git rebase origin/main
   ```
2. **Kapsam Dışı Dosyalara Dokunma:** Kendi görevinle ilgisiz dosyalarda otomatik formatlama (drive-by formatting) veya gereksiz yeniden adlandırma yapma.
3. **Satır Sonu Standardı (`LF`):** Linux (Arch/CachyOS) ve Windows 11 arasında sahte conflict çıkmaması için `.gitattributes` içinde `* text=auto eol=lf` kuralı korunur.
4. **Paylaşılan Dosyaları Önceden Haber Ver:** `db/init.sql`, `docker-compose.yml`, `policies/pipeguard_policy.yaml` veya ortak TypeScript/Pydantic şemalarında değişiklik yapılacaksa ekip kanalında tek satır bilgi verilir.

### 6.2 Dosya Türüne Göre Zorunlu Conflict Çözüm Protokolü

| Çakışan Dosya | Kesin Çözüm Kuralı |
| :--- | :--- |
| **`uv.lock` / `pnpm-lock.yaml`** | **Asla elle düzenleme!** Önce `pyproject.toml` veya `package.json` içindeki bağımlılıkları birleştir, sonra lock dosyasını araçla yeniden üret: `uv lock` veya `pnpm install`. |
| **`dbt_project/target/manifest.json`** | **Asla elle çözme!** Model/schema dosyalarını çözdükten sonra `uv run dbt parse` çalıştırarak yeniden üret. |
| **`policies/pipeguard_policy.yaml`** | Her iki daldaki kuralları koru, `id` alanlarının benzersiz olduğunu doğrula ve `uv run pytest -k policy` ile şemayı test et. |
| **`db/init.sql`** | İki şema değişikliğini birleştir, kolon sırası ve `CHECK` kısıtlarını doğrula; ardından temiz veritabanıyla (`docker compose down -v && docker compose up -d db`) DDL'in hatasız ayağa kalktığını test et. |
| **Kaynak Kod (`.py`, `.ts`, `.tsx`)** | Körlemesine *"Accept Ours / Theirs"* yapma. İki tarafın testlerini birlikte koru; çatışma çözümü bittikten sonra `uv run pytest` ve `pnpm test` geçmeden `git rebase --continue` yapma. |

### 6.3 Güvenli Rebase ve Push Komutları
```bash
# Rebase sırasında çakışma olursa:
# 1. Çakışan dosyaları yukarıdaki protokole göre çöz
# 2. İlgili testleri çalıştır (uv run pytest / pnpm test)
git add <cozulen-dosyalar>
git rebase --continue

# Rebase bittikten sonra YALNIZCA kendi feature dalına güvenli push:
git push --force-with-lease
```

> **Kesin Yasak:** `git push --force` kullanma — her zaman **`--force-with-lease`** kullan ki bir takım arkadaşının aynı dala attığı commit kazara ezilmesin.
