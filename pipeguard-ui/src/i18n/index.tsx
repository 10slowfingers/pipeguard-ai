import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

export type Locale = 'en' | 'tr';

const STORAGE_KEY = 'pipeguard_locale';

const EN = {
  // Navigation & SideRail
  'nav.mainAria': 'Main navigation',
  'nav.menu': 'Menu',
  'nav.expand': 'Expand sidebar',
  'nav.collapse': 'Collapse sidebar',
  'nav.stream': 'Stream',
  'nav.graph': 'Connected graph',
  'nav.shadow': 'Shadow & audit',
  'nav.integrations': 'Integrations & models',

  // TopBar
  'topbar.autonomyAria': 'Autonomy mode',
  'topbar.languageAria': 'Interface language',
  'topbar.connected': 'Connected',
  'topbar.reconnecting': 'Reconnecting',
  'topbar.newRule': 'New rule',
  'topbar.shadowNotice': 'Shadow mode: decisions are recorded without touching tasks or Git.',

  // TelemetryStrip
  'telemetry.aria': 'Telemetry summary',
  'telemetry.savings': 'Savings',
  'telemetry.simulatedSavings': 'Simulated savings',
  'telemetry.breachesPrevented': 'Breaches prevented',
  'telemetry.verifiedPrs': 'Verified PRs',
  'telemetry.escalatedCount': '{count} escalated',
  'telemetry.decisionLatency': 'Decision latency',
  'telemetry.zeroOutputTok': '0 output tok',

  // DecisionLedger
  'ledger.filterAll': 'All',
  'ledger.filterPending': 'Pending',
  'ledger.filterPendingCount': 'Pending ({count})',
  'ledger.filterRepair': 'Repairs',
  'ledger.filterSavings': 'Savings',
  'ledger.searchPlaceholder': 'Search',
  'ledger.searchAria': 'Search model or DAG',
  'ledger.newDecisions': '{count} new decisions',
  'ledger.emptyTitle': 'No pipeline events yet',
  'ledger.emptyBody': 'Install the Airflow hook to send your first pre-flight decision.',
  'ledger.setupGuide': 'Connection and setup guide',
  'ledger.colModel': 'Model',
  'ledger.colAction': 'Action',
  'ledger.colImpact': 'Impact',
  'ledger.colStatus': 'Status',
  'ledger.statusFailed': 'Tests failed',
  'ledger.statusPrReady': 'PR ready',
  'ledger.statusPrOpened': 'PR opened',
  'ledger.statusPending': 'Approval',
  'ledger.statusSimulated': 'Simulated',

  // EventInspector & CostFormulaInspector
  'inspector.empty': 'Select a decision on the left to inspect its cost equation or verified patch diff.',
  'cost.perHour': '/hr',
  'cost.reject': 'Reject',
  'cost.approve': 'Approve',
  'cost.equationTitle': 'Cost equation',
  'cost.equationFormula': 'compute(a) + P(breach|a) × delay × breach cost',
  'cost.noBreakdown': 'Fail-open or emergency decision: no cost table generated.',
  'cost.colAction': 'Action',
  'cost.colCompute': 'Compute',
  'cost.colBreachProb': 'P(breach)',
  'cost.colTotal': 'Total cost',
  'cost.slaGuard': 'SLA limit',
  'cost.calibratedConfidence': 'Calibrated confidence',
  'cost.threshold': '(threshold {value})',
  'cost.thresholdTitle': 'Confidence threshold {value}',
  'cost.metaFooter': '{provider} · {latency} ms · {tokens} output tokens · policy {sha}',
  'cost.blastTitle': 'Blast radius (Neo4j Relate)',
  'cost.blastSummary': '{count} downstream · total ${usd}/hr risk',
  'cost.blastRejections': ' · {count} rejected repairs',

  // LineageBreadcrumb
  'lineage.title': 'Data lineage (manifest.json)',
  'lineage.empty': 'No lineage record found for this task.',

  // RepairDiffInspector
  'repair.preparingTitle': 'Preparing repair patch',
  'repair.step1': '1. Generating patch (RepairProvider)',
  'repair.step2': '2. Verifying dbt build inside isolated sandbox',
  'repair.step3': '3. Checking row counts and output columns',
  'repair.passedSuffix': 'passed',
  'repair.verifiedStats': '{models} models · {tests} tests · {ms} ms · row diff {before} → {after} ({pct}%)',
  'repair.failedTitle': 'dbt build failed — PR blocked, escalated to human',
  'repair.memoryTitle': 'Recalled from Relate memory',
  'repair.verifiedPatchesCount': ' · {count} verified patches',
  'repair.rationaleTitle': 'Repair rationale',
  'repair.outputColumns': 'Output columns',
  'repair.rejectPlaceholder': 'Why are you rejecting? (saved to Relate memory)',
  'repair.cancel': 'Cancel',
  'repair.saveAndReject': 'Save & reject',
  'repair.noAutoMerge': 'Production auto-merge disabled',
  'repair.openGithubPr': 'Open GitHub PR',
  'repair.downloadPatch': 'Download .patch',
  'repair.rejectedSaved': 'Rejected · saved to Relate memory',
  'repair.openVerifiedPr': 'Open verified PR',
  'repair.shadowPrDisabled': 'PR disabled in Shadow mode',

  // RelateGraphView & RelateGraphCanvas
  'graph.title': 'Connected context graph (Neo4j Relate)',
  'graph.subtitle': 'In-process embedded Cypher engine — multi-hop blast radius and operator feedback memory.',
  'graph.modelsCount': '{count} models',
  'graph.relsCount': '{count} relationships',
  'graph.patchesCount': '{count} patches',
  'graph.feedbacksCount': '{count} feedback',
  'graph.topologyTitle': 'Model & data lineage topology',
  'graph.legendSelected': 'Selected model',
  'graph.legendBlast': 'Blast radius (:FEEDS)',
  'graph.legendMemory': 'Memory stored',
  'graph.emptyModels': 'No dbt models synced to the Relate graph yet.',
  'graph.svgTopologyAria': 'Neo4j Relate data lineage graph',
  'graph.svgChainAria': 'Neo4j Relate connected context diagram',
  'graph.colSources': 'Sources',
  'graph.colStaging': 'Staging models',
  'graph.colMarts': 'Mart tables',
  'graph.feedbackTooltip': 'Operator feedback stored in Relate memory',
  'graph.chainTitle': 'Connected context chain',
  'graph.chainRecords': '{count} records',
  'graph.chainPatches': '{count} patches',
  'graph.chainRules': '{count} rules',
  'graph.chainTargets': '{count} targets',
  'graph.blastHeading': 'Blast radius',
  'graph.riskSuffix': 'risk',
  'graph.leafModel': 'Leaf (mart) model with no downstream dependents.',
  'graph.hops': '({hops} hop)',
  'graph.memoryHeading': 'Operator graph memory ({count})',
  'graph.noMemory': 'No operator feedback recorded yet for this model or its neighbors.',
  'graph.policiesHeading': 'Governing YAML policies',
  'graph.loadingContext': 'Loading context...',
  'graph.askHeading': 'Cypher & natural-language graph query',
  'graph.askPlaceholder': 'Ask a question or run read-only Cypher (e.g. MATCH (m:Model) RETURN m.name LIMIT 10)',
  'graph.running': 'Running...',
  'graph.queryBtn': 'Run query',
  'graph.noRows': 'Query returned no matching records.',
  'graph.preset.rejected_lessons': 'Rejected repair lessons',
  'graph.preset.high_blast_radius': 'Highest blast-radius models',
  'graph.preset.policy_governed': 'Policy-governed models',
  'graph.preset.recent_repairs': 'All repair patches & sandbox status',

  // ShadowAuditView
  'shadow.title': 'Shadow mode report & audit log',
  'shadow.subtitle': 'Read-only 14-day impact summary and immutable governance records.',
  'shadow.exportCsv': 'Export CSV',
  'shadow.projectedSavings': 'Projected savings',
  'shadow.decisionsEvaluated': 'Decisions evaluated',
  'shadow.verifiedPrs': 'Verified PRs',
  'shadow.escalationRate': 'Human escalation rate',
  'shadow.auditLog': 'Audit log',
  'shadow.colTime': 'Time',
  'shadow.colActor': 'Actor',
  'shadow.colAction': 'Action',
  'shadow.colState': 'After state',
  'shadow.emptyLog': 'No audit records yet.',

  // IntegrationsView
  'integrations.title': 'Integrations & models',
  'integrations.subtitle': 'Only event metadata goes to Layer 1; source code is never sent to the decision model.',
  'integrations.repairModelTitle': 'Repair model (RepairProvider)',
  'integrations.decisionLabel': 'Decision: {provider}',
  'integrations.providerGroupAria': 'Repair provider',
  'integrations.localDesc': 'Apache 2.0 — source code never leaves your machine',
  'integrations.cloudDesc': 'OpenRouter cloud — large context window',
  'integrations.calibrationTitle': 'Confidence threshold calibration',
  'integrations.thresholdAria': 'Confidence threshold',
  'integrations.calibrationSummary': '{decisions} decisions · ',
  'integrations.calibrationDelta': ' autonomous delta · {reviews} manual review delta',
  'integrations.calibrationHint': 'Slide to simulate threshold impact on historical decisions.',
  'integrations.saveThreshold': 'Save threshold',
  'integrations.orchestratorsTitle': 'Orchestrator connections',
  'integrations.setupGuideTitle': 'Airflow & dbt setup guide',
  'integrations.setupGuideSubtitle': 'Connect an existing Airflow project in 4 steps, or trigger superstore_revenue_pipeline locally on port 8080.',
  'integrations.copy': 'Copy',
  'integrations.copied': 'Copied',
  'integrations.step1Title': '1. Install the Airflow hook package',
  'integrations.step1Desc': 'Install pipeguard-airflow in your Airflow worker environment (automatically mounted when using docker compose --profile airflow).',
  'integrations.step2Title': '2. Configure worker environment variables',
  'integrations.step2Desc': 'Workers only need the ingest-scoped key — admin tokens never leave the UI proxy.',
  'integrations.step3Title': '3. Attach fail-open hooks to your DAG',
  'integrations.step3Desc': 'pre_execute runs in < 450 ms (fail-open to RUN_NOW on timeout); on_failure_callback queries Neo4j Relate memory and verifies patches in a dbt sandbox.',
  'integrations.step4Title': '4. Tag critical dbt models (optional)',
  'integrations.step4Desc': 'Add meta.pipeguard to leaf mart models in models/schema.yml. Untagged upstream staging models inherit tier and $/hr cost automatically via manifest.json + Relate.',
  'integrations.localTryTitle': 'Try it locally right now',
  'integrations.localTryDesc': 'Open Apache Airflow at http://localhost:8080 (admin / admin) and trigger superstore_revenue_pipeline to watch live Blast Radius and Relate episodic memory.',

  // PolicyDrawer
  'policy.title': 'YAML policy rule',
  'policy.close': 'Close',
  'policy.nlLabel': 'Natural-language rule',
  'policy.exampleRule': 'Do not scale up non-finance tables on weekends',
  'policy.examplePrefix': 'Example: {rule}',
  'policy.previewBtn': 'Preview YAML & impact',
  'policy.createPrBtn': 'Create YAML PR',
  'policy.compileError': 'Failed to compile rule',
  'policy.createError': 'Failed to create policy PR',
  'policy.impactPrefix': 'Across last {evaluated} events, ',
  'policy.impactAffected': '{affected} tasks would be affected',
  'policy.impactExtraSavings': ' extra savings',
  'policy.queueTitle': 'Policy PR queue',
  'policy.emptyQueue': 'No policy proposals yet.',
  'policy.statusMerged': 'Active (merged)',
  'policy.statusPending': 'Pending merge',
  'policy.mergeBtn': 'Merge',
} as const;

export type MessageKey = keyof typeof EN;

const TR: Record<MessageKey, string> = {
  // Navigation & SideRail
  'nav.mainAria': 'Ana gezinme',
  'nav.menu': 'Menü',
  'nav.expand': 'Yan menüyü genişlet',
  'nav.collapse': 'Yan menüyü daralt',
  'nav.stream': 'Akış',
  'nav.graph': 'Bağlı graf',
  'nav.shadow': 'Gölge ve denetim',
  'nav.integrations': 'Bağlantılar ve modeller',

  // TopBar
  'topbar.autonomyAria': 'Otonomi modu',
  'topbar.languageAria': 'Arayüz dili',
  'topbar.connected': 'Bağlı',
  'topbar.reconnecting': 'Yeniden bağlanıyor',
  'topbar.newRule': 'Yeni kural',
  'topbar.shadowNotice': "Gölge mod: kararlar kaydediliyor, görevlere ve Git'e dokunulmuyor.",

  // TelemetryStrip
  'telemetry.aria': 'Özet telemetri',
  'telemetry.savings': 'Tasarruf',
  'telemetry.simulatedSavings': 'Simüle tasarruf',
  'telemetry.breachesPrevented': 'Önlenen ihlal',
  'telemetry.verifiedPrs': 'Test edilmiş PR',
  'telemetry.escalatedCount': '{count} insana devir',
  'telemetry.decisionLatency': 'Karar hızı',
  'telemetry.zeroOutputTok': '0 output tok',

  // DecisionLedger
  'ledger.filterAll': 'Tümü',
  'ledger.filterPending': 'Onay',
  'ledger.filterPendingCount': 'Onay ({count})',
  'ledger.filterRepair': 'Onarım',
  'ledger.filterSavings': 'Tasarruf',
  'ledger.searchPlaceholder': 'Ara',
  'ledger.searchAria': 'Model veya DAG ara',
  'ledger.newDecisions': '{count} yeni karar',
  'ledger.emptyTitle': 'Henüz pipeline olayı alınmadı',
  'ledger.emptyBody': 'Airflow eklentisini kurup ilk pre-flight kararını gönderin.',
  'ledger.setupGuide': 'Bağlantı ve kurulum rehberi',
  'ledger.colModel': 'Model',
  'ledger.colAction': 'Eylem',
  'ledger.colImpact': 'Etki',
  'ledger.colStatus': 'Durum',
  'ledger.statusFailed': 'Test kaldı',
  'ledger.statusPrReady': 'PR hazır',
  'ledger.statusPrOpened': 'PR açık',
  'ledger.statusPending': 'Onay',
  'ledger.statusSimulated': 'Simüle',

  // EventInspector & CostFormulaInspector
  'inspector.empty': 'Maliyet denklemini veya test edilmiş kod farkını görmek için soldan bir karar seçin.',
  'cost.perHour': '/sa',
  'cost.reject': 'Reddet',
  'cost.approve': 'Onayla',
  'cost.equationTitle': 'Maliyet denklemi',
  'cost.equationFormula': 'compute(a) + P(ihlal|a) × gecikme × ihlal maliyeti',
  'cost.noBreakdown': 'Fail-open veya acil durum kararı: maliyet tablosu üretilmedi.',
  'cost.colAction': 'Eylem',
  'cost.colCompute': 'Compute',
  'cost.colBreachProb': 'P(ihlal)',
  'cost.colTotal': 'Toplam maliyet',
  'cost.slaGuard': 'SLA sınırı',
  'cost.calibratedConfidence': 'Kalibre güven',
  'cost.threshold': '(eşik {value})',
  'cost.thresholdTitle': 'Güven eşiği {value}',
  'cost.metaFooter': '{provider} · {latency} ms · {tokens} output token · politika {sha}',
  'cost.blastTitle': 'Etki yarıçapı (Neo4j Relate)',
  'cost.blastSummary': '{count} downstream · toplam ${usd}/sa risk',
  'cost.blastRejections': ' · {count} reddedilen onarım',

  // LineageBreadcrumb
  'lineage.title': 'Veri soyu (manifest.json)',
  'lineage.empty': 'Bu görev için lineage kaydı bulunmuyor.',

  // RepairDiffInspector
  'repair.preparingTitle': 'Onarım yaması hazırlanıyor',
  'repair.step1': '1. Yama üretiliyor (RepairProvider)',
  'repair.step2': '2. İzole sandbox içinde dbt build doğrulanıyor',
  'repair.step3': '3. Satır ve kolon farkı kontrol ediliyor',
  'repair.passedSuffix': 'geçti',
  'repair.verifiedStats': '{models} model · {tests} test · {ms} ms · satır farkı {before} → {after} ({pct}%)',
  'repair.failedTitle': 'dbt build başarısız — PR açılmadı, insana devredildi',
  'repair.memoryTitle': 'Relate hafızasından bağlandı',
  'repair.verifiedPatchesCount': ' · {count} doğrulanmış yama',
  'repair.rationaleTitle': 'Değişiklik gerekçesi',
  'repair.outputColumns': 'Çıktı kolonları',
  'repair.rejectPlaceholder': 'Neden reddediyorsunuz? (Relate hafızasına kaydedilir)',
  'repair.cancel': 'İptal',
  'repair.saveAndReject': 'Kaydet ve reddet',
  'repair.noAutoMerge': "Production'a otomatik birleştirme kapalı",
  'repair.openGithubPr': 'GitHub PR aç',
  'repair.downloadPatch': '.patch indir',
  'repair.rejectedSaved': 'Reddedildi · Relate hafızasına işlendi',
  'repair.openVerifiedPr': 'Test edilmiş PR aç',
  'repair.shadowPrDisabled': 'Gölge modda PR kapalı',

  // RelateGraphView & RelateGraphCanvas
  'graph.title': 'Bağlı bağlam grafı (Neo4j Relate)',
  'graph.subtitle': 'Süreç içi gömülü Cypher motoru — çok adımlı etki yarıçapı ve operatör geri bildirim hafızası.',
  'graph.modelsCount': '{count} model',
  'graph.relsCount': '{count} ilişki',
  'graph.patchesCount': '{count} yama',
  'graph.feedbacksCount': '{count} geri bildirim',
  'graph.topologyTitle': 'Model ve veri soyu topolojisi',
  'graph.legendSelected': 'Seçili model',
  'graph.legendBlast': 'Etki yarıçapı (:FEEDS)',
  'graph.legendMemory': 'Hafıza kayıtlı',
  'graph.emptyModels': 'Relate grafında henüz senkronize edilmiş dbt modeli yok.',
  'graph.svgTopologyAria': 'Neo4j Relate veri soyu grafı',
  'graph.svgChainAria': 'Neo4j Relate bağlı bağlam şeması',
  'graph.colSources': 'Kaynaklar',
  'graph.colStaging': 'Ara modeller (Staging)',
  'graph.colMarts': 'Mart tabloları',
  'graph.feedbackTooltip': 'Relate hafızasında operatör geri bildirimi kayıtlı',
  'graph.chainTitle': 'Bağlı bağlam zinciri',
  'graph.chainRecords': '{count} kayıt',
  'graph.chainPatches': '{count} yama',
  'graph.chainRules': '{count} kural',
  'graph.chainTargets': '{count} hedef',
  'graph.blastHeading': 'Etki yarıçapı (Blast Radius)',
  'graph.riskSuffix': 'risk',
  'graph.leafModel': 'Bu model uç (mart) düğümüdür; downstream bağımlılığı yoktur.',
  'graph.hops': '({hops} adım)',
  'graph.memoryHeading': 'Operatör graf hafızası ({count})',
  'graph.noMemory': 'Bu model veya komşularında kayıtlı operatör geri bildirimi henüz yok.',
  'graph.policiesHeading': 'Bağlı YAML politikaları',
  'graph.loadingContext': 'Bağlam yükleniyor...',
  'graph.askHeading': 'Cypher ve doğal dil graf sorgusu',
  'graph.askPlaceholder': 'Doğal dil soru veya salt-okunur Cypher yazın (ör. MATCH (m:Model) RETURN m.name LIMIT 10)',
  'graph.running': 'Çalışıyor...',
  'graph.queryBtn': 'Sorgula',
  'graph.noRows': 'Sorgu eşleşen kayıt döndürmedi.',
  'graph.preset.rejected_lessons': 'Reddedilen onarım dersleri',
  'graph.preset.high_blast_radius': 'En yüksek etki yarıçaplı modeller',
  'graph.preset.policy_governed': 'YAML politikalarına bağlı modeller',
  'graph.preset.recent_repairs': 'Tüm onarım yamaları ve sandbox durumu',

  // ShadowAuditView
  'shadow.title': 'Gölge mod raporu ve denetim günlüğü',
  'shadow.subtitle': 'Salt-okunur 14 günlük etki özeti ve değiştirilemez yönetişim kayıtları.',
  'shadow.exportCsv': 'CSV dışa aktar',
  'shadow.projectedSavings': 'Öngörülen tasarruf',
  'shadow.decisionsEvaluated': 'Değerlendirilen karar',
  'shadow.verifiedPrs': 'Test edilmiş PR',
  'shadow.escalationRate': 'İnsana devir oranı',
  'shadow.auditLog': 'Denetim günlüğü',
  'shadow.colTime': 'Zaman',
  'shadow.colActor': 'Aktör',
  'shadow.colAction': 'İşlem',
  'shadow.colState': 'Son durum',
  'shadow.emptyLog': 'Henüz denetim kaydı yok.',

  // IntegrationsView
  'integrations.title': 'Bağlantılar ve modeller',
  'integrations.subtitle': "Karar katmanına yalnızca olay metadata'sı gider; kaynak kod gönderilmez.",
  'integrations.repairModelTitle': 'Onarım modeli (RepairProvider)',
  'integrations.decisionLabel': 'Karar: {provider}',
  'integrations.providerGroupAria': 'Onarım sağlayıcısı',
  'integrations.localDesc': 'Apache 2.0 — kaynak kod makinenizden çıkmaz',
  'integrations.cloudDesc': 'OpenRouter bulut — geniş bağlam penceresi',
  'integrations.calibrationTitle': 'Güven eşiği kalibrasyonu',
  'integrations.thresholdAria': 'Güven eşiği',
  'integrations.calibrationSummary': '{decisions} karar · ',
  'integrations.calibrationDelta': ' otonom fark · {reviews} manuel onay farkı',
  'integrations.calibrationHint': 'Geçmiş kararlar üzerinde eşik etkisini görmek için kaydırın.',
  'integrations.saveThreshold': 'Eşiği kaydet',
  'integrations.orchestratorsTitle': 'Orkestratör bağlantıları',
  'integrations.setupGuideTitle': 'Airflow ve dbt kurulum rehberi',
  'integrations.setupGuideSubtitle': 'Mevcut Airflow projeni 4 adımda bağla veya yerel 8080 portundan superstore_revenue_pipeline hattını hemen tetikle.',
  'integrations.copy': 'Kopyala',
  'integrations.copied': 'Kopyalandı',
  'integrations.step1Title': '1. Airflow eklenti paketini kur',
  'integrations.step1Desc': 'Airflow worker ortamına pipeguard-airflow paketini kur (docker compose --profile airflow kullandığında otomatik bağlanır).',
  'integrations.step2Title': '2. Worker ortam değişkenlerini tanımla',
  'integrations.step2Desc': 'Worker yalnızca veri alım (ingest) anahtarına ihtiyaç duyar; yönetici jetonu tarayıcıya veya Airflow worker ortamına verilmez.',
  'integrations.step3Title': '3. DAG içine fail-open kancaları ekle',
  'integrations.step3Desc': 'pre_execute < 450 ms içinde çalışır (erişilemezse RUN_NOW ile devam eder); on_failure_callback Neo4j Relate hafızasını sorgular ve yamayı dbt sandbox içinde doğrular.',
  'integrations.step4Title': '4. Kritik dbt modellerini etiketle (isteğe bağlı)',
  'integrations.step4Desc': 'Uç mart modellerine models/schema.yml içinde meta.pipeguard ekle. Etiketsiz üst staging modelleri öncelik ve $/sa maliyetini manifest.json + Relate üzerinden otomatik miras alır.',
  'integrations.localTryTitle': 'Yerelde hemen dene',
  'integrations.localTryDesc': 'http://localhost:8080 (admin / admin) adresinden Apache Airflow arayüzünü açıp superstore_revenue_pipeline DAG akışını tetikleyerek canlı Blast Radius ve Relate hafızasını izleyebilirsin.',

  // PolicyDrawer
  'policy.title': 'YAML politika kuralı',
  'policy.close': 'Kapat',
  'policy.nlLabel': 'Doğal dil kuralı',
  'policy.exampleRule': 'Hafta sonları finans tabloları hariç sunucu büyütme',
  'policy.examplePrefix': 'Örnek: {rule}',
  'policy.previewBtn': 'YAML ve etkiyi önizle',
  'policy.createPrBtn': 'YAML PR oluştur',
  'policy.compileError': 'Kural derlenemedi',
  'policy.createError': 'Politika PR oluşturulamadı',
  'policy.impactPrefix': 'Son {evaluated} olayda ',
  'policy.impactAffected': '{affected} görev etkilenirdi',
  'policy.impactExtraSavings': ' ek tasarruf',
  'policy.queueTitle': 'Politika PR kuyruğu',
  'policy.emptyQueue': 'Henüz politika önerisi yok.',
  'policy.statusMerged': 'Aktif (birleştirildi)',
  'policy.statusPending': 'Birleştirme bekliyor',
  'policy.mergeBtn': 'Birleştir',
};

const DICTIONARIES: Record<Locale, Record<MessageKey, string>> = { en: EN, tr: TR };

type TranslateFn = (key: MessageKey, vars?: Record<string, string | number>) => string;

function interpolate(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (_, name: string) =>
    vars[name] !== undefined ? String(vars[name]) : `{${name}}`,
  );
}

interface I18nContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  t: TranslateFn;
}

const defaultTranslate: TranslateFn = (key, vars) => interpolate(EN[key], vars);

const I18nContext = createContext<I18nContextValue>({
  locale: 'en',
  setLocale: () => {},
  t: defaultTranslate,
});

function readStoredLocale(fallback: Locale): Locale {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === 'en' || saved === 'tr') return saved;
  } catch {
    // Ignore storage unavailability
  }
  return fallback;
}

interface I18nProviderProps {
  defaultLocale?: Locale;
  onLocaleChange?: (locale: Locale) => void;
  children: ReactNode;
}

export function I18nProvider({
  defaultLocale = 'en',
  onLocaleChange,
  children,
}: I18nProviderProps) {
  const [locale, setLocaleState] = useState<Locale>(() => readStoredLocale(defaultLocale));

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const setLocale = useCallback(
    (next: Locale) => {
      setLocaleState(next);
      try {
        window.localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // Ignore storage unavailability
      }
      onLocaleChange?.(next);
    },
    [onLocaleChange],
  );

  const t = useCallback<TranslateFn>(
    (key, vars) => interpolate(DICTIONARIES[locale][key], vars),
    [locale],
  );

  const value = useMemo(() => ({ locale, setLocale, t }), [locale, setLocale, t]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}

const PRESET_KEY_MAP: Record<string, MessageKey> = {
  rejected_lessons: 'graph.preset.rejected_lessons',
  high_blast_radius: 'graph.preset.high_blast_radius',
  policy_governed: 'graph.preset.policy_governed',
  recent_repairs: 'graph.preset.recent_repairs',
};

export function translatePresetLabel(t: TranslateFn, id: string, fallback: string): string {
  const key = PRESET_KEY_MAP[id];
  return key ? t(key) : fallback;
}
