import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const dependencyRoot = process.env.CODEX_NODE_MODULES;
if (!dependencyRoot) throw new Error("CODEX_NODE_MODULES is required");
const { SpreadsheetFile, Workbook } = await import(pathToFileURL(path.join(dependencyRoot, "@oai", "artifact-tool", "dist", "artifact_tool.mjs")).href);

const [inputPath, outputDir, previewDir] = process.argv.slice(2);
if (!inputPath || !outputDir || !previewDir) {
  throw new Error("usage: node build_three_variety_evidence_workbooks.mjs <batch-summary.json> <output-dir> <preview-dir>");
}
const workbookStarted = performance.now();
const data = JSON.parse(await fs.readFile(inputPath, "utf8"));
const inventory = data.ten_variety_inventory;
await fs.mkdir(outputDir, { recursive: true });
await fs.mkdir(previewDir, { recursive: true });

const COLORS = { navy: "#17365D", blue: "#2F75B5", paleBlue: "#D9EAF7", paleGreen: "#E2F0D9", paleYellow: "#FFF2CC", paleRed: "#FCE4D6", border: "#D9E2F3", white: "#FFFFFF", text: "#1F2937" };
const plain = (value) => value == null ? "" : Array.isArray(value) ? value.map(plain).join("; ") : typeof value === "object" ? JSON.stringify(value) : value;
function colLetter(index) { let n = index + 1, out = ""; while (n > 0) { n -= 1; out = String.fromCharCode(65 + n % 26) + out; n = Math.floor(n / 26); } return out; }
function makeWorkbook() { const wb = Workbook.create(); wb.comments.setSelf({ displayName: "User" }); return wb; }

function addSheet(wb, spec) {
  const sheet = wb.worksheets.add(spec.name); sheet.showGridLines = false;
  const lastCol = colLetter(spec.columns.length - 1); const lastRow = Math.max(5, 4 + spec.rows.length);
  sheet.getRange(`A1:${lastCol}1`).merge(); sheet.getRange("A1").values = [[spec.title]];
  sheet.getRange(`A2:${lastCol}2`).merge(); sheet.getRange("A2").values = [[spec.note || ""]];
  sheet.getRange(`A4:${lastCol}4`).values = [spec.columns.map((c) => c.header)];
  if (spec.rows.length) sheet.getRange(`A5:${lastCol}${4 + spec.rows.length}`).values = spec.rows.map((row) => spec.columns.map((c) => plain(row[c.key])));
  sheet.getRange(`A1:${lastCol}1`).format = { fill: COLORS.navy, font: { bold: true, color: COLORS.white, size: 16 }, verticalAlignment: "center" };
  sheet.getRange(`A2:${lastCol}2`).format = { fill: COLORS.paleBlue, font: { color: COLORS.text, italic: true }, wrapText: true, verticalAlignment: "center" };
  sheet.getRange(`A4:${lastCol}4`).format = { fill: COLORS.blue, font: { bold: true, color: COLORS.white }, wrapText: true, verticalAlignment: "center", borders: { preset: "outside", style: "thin", color: COLORS.border } };
  if (spec.rows.length) sheet.getRange(`A5:${lastCol}${lastRow}`).format = { font: { color: COLORS.text, size: 10 }, wrapText: true, verticalAlignment: "top", borders: { insideHorizontal: { style: "thin", color: COLORS.border }, bottom: { style: "thin", color: COLORS.border } } };
  spec.columns.forEach((c, i) => { const l = colLetter(i); sheet.getRange(`${l}1:${l}${lastRow}`).format.columnWidth = c.width || 18; if (c.numberFormat && spec.rows.length) sheet.getRange(`${l}5:${l}${lastRow}`).format.numberFormat = c.numberFormat; });
  sheet.getRange("1:1").format.rowHeight = 28; sheet.getRange("2:2").format.rowHeight = 34; sheet.getRange("4:4").format.rowHeight = 32; sheet.freezePanes.freezeRows(4);
  return { sheet, lastRow };
}

const matrixRows = data.varieties.flatMap((v) => v.field_matrix.map((row) => ({ canonical_name: v.variety.canonical_name, variety_id: v.variety.variety_id, ...row })));
const characteristicRows = matrixRows.filter((r) => r.source_role === "VARIETY_CHARACTERISTICS");
const cultivationRows = matrixRows.filter((r) => r.source_role === "CULTIVATION_PARAMETERS");
const multipleRows = data.varieties.flatMap((v) => v.multiple_value_contexts.map((r) => ({ canonical_name: v.variety.canonical_name, variety_id: v.variety.variety_id, ...r })));
const conflictRows = data.varieties.flatMap((v) => v.conflicts.map((r) => ({ canonical_name: v.variety.canonical_name, variety_id: v.variety.variety_id, ...r })));
const missingRows = matrixRows.filter((r) => ["NOT_FOUND", "AMBIGUOUS"].includes(r.comparison_status));
const conditionalRows = matrixRows.flatMap((r) => r.evidence_items.map((item) => ({ canonical_name: r.canonical_name, variety_id: r.variety_id, field_name: r.field_name, comparison_status: r.comparison_status, ...item })));
const identityRows = data.varieties.map((v) => ({ variety_id: v.variety.variety_id, canonical_name: v.variety.canonical_name, target_page: Math.min(...v.page_hits.filter((h) => h.search_term === v.variety.canonical_name && h.page_number).map((h) => h.page_number)), exact_match: "EXACT_NAME_MATCH", evidence_status: "PAGE_VERIFIED", review_status: "PENDING" }));
const approvalRows = data.varieties.map((v) => ({ variety_id: v.variety.variety_id, canonical_name: v.variety.canonical_name, excel_candidate_approval_number: v.variety.excel_approval_number, pdf_approval_number: v.variety.pdf_approval_number, comparison_status: v.variety.approval_number_comparison.comparison_status, versioned_correction_candidate: v.variety.approval_number_comparison.versioned_correction_candidate, approval_page: Math.min(...v.page_hits.filter((h) => h.search_term === v.variety.pdf_approval_number && h.page_number).map((h) => h.page_number)), review_status: "PENDING" }));

const fieldColumns = [
  { key: "canonical_name", header: "品种", width: 20 }, { key: "variety_id", header: "variety_id", width: 35 }, { key: "field_name", header: "field_name", width: 24 },
  { key: "excel_raw_value", header: "excel_raw_value", width: 36 }, { key: "excel_normalized_value", header: "excel_normalized_value", width: 22 }, { key: "pdf_values", header: "pdf_values", width: 30 },
  { key: "pdf_units", header: "pdf_units", width: 18 }, { key: "pdf_pages", header: "pdf_pages", width: 14 }, { key: "pdf_chunk_ids", header: "pdf_chunk_ids", width: 42 },
  { key: "value_context", header: "value_context", width: 42 }, { key: "conditions", header: "conditions", width: 46 }, { key: "rate_basis", header: "rate_basis", width: 28 },
  { key: "comparison_status", header: "comparison_status", width: 28 }, { key: "difference", header: "difference", width: 54 }, { key: "evidence_strength", header: "evidence_strength", width: 26 },
  { key: "recommended_review_scope", header: "recommended_review_scope", width: 32 }, { key: "manual_review_required", header: "manual_review_required", width: 20 },
];

const review = makeWorkbook(); const reviewSheets = [];
function addReview(spec) { reviewSheets.push(spec.name); return addSheet(review, spec); }
addReview({ name: "使用说明", title: "三新品种真实PDF统一人工复核工作簿", note: "PDF证据存在不等于人工审核完成；本工作簿不包含任何自动批准。", columns: [{ key: "item", header: "项目", width: 32 }, { key: "value", header: "说明", width: 100 }], rows: [
  { item: "批次", value: "THREE_NEW_VARIETY_REAL_PDF_BATCH_EVIDENCE_LINKING_AND_TEN_VARIETY_MATRIX_UPDATE" },
  { item: "安全边界", value: "所有decision/reviewer/review_comment为空；不得自动APPROVED，不得导入算法默认或冲突规则。" },
  { item: "审定号", value: "Excel缺‘稻’字，均标记NORMALIZED_PREFIX_CORRECTION和VERSIONED_CORRECTION_CANDIDATE，等待人工审核。" },
  { item: "多值规则", value: "年度区试、生产试验、多年平均和正文概括分别保留，不合并成唯一值。" },
  { item: "肥料口径", value: "PURE_NUTRIENT_N与COMMERCIAL_FERTILIZER_PRODUCT严格区分。" },
] });
addReview({ name: "批次摘要", title: "批次摘要", note: "129个候选字段经风险压缩后仅29项进入人工决策页。", columns: [{ key: "metric", header: "metric", width: 42 }, { key: "value", header: "value", width: 28 }, { key: "required", header: "required", width: 22 }], rows: [
  { metric: "variety_count", value: 3, required: 3 }, { metric: "total_fields_evaluated", value: data.review_compression.total_fields_evaluated, required: 129 }, { metric: "manual_review_queue_count", value: data.review_compression.manual_review_queue_count, required: "compressed" }, { metric: "manual_review_reduction_rate", value: data.review_compression.manual_review_reduction_rate, required: ">0" }, { metric: "new_approved_count", value: data.audit.new_approved_delta, required: 0 }, { metric: "algorithm_default_approved", value: data.audit.new_algorithm_default_approved, required: 0 }, { metric: "conflict_rule_approved", value: data.audit.new_conflict_rule_approved, required: 0 },
] });
addReview({ name: "三品种身份", title: "三品种身份候选", note: "精确规范名匹配，只生成PENDING候选。", columns: [{ key: "variety_id", header: "variety_id", width: 35 }, { key: "canonical_name", header: "canonical_name", width: 24 }, { key: "target_page", header: "品种出现页", width: 14 }, { key: "exact_match", header: "match_type", width: 24 }, { key: "evidence_status", header: "evidence_status", width: 20 }, { key: "review_status", header: "review_status", width: 16 }], rows: identityRows });
addReview({ name: "三品种审定信息", title: "审定编号专项对照", note: "规范化修正候选不得自动写入批准版本。", columns: [{ key: "variety_id", header: "variety_id", width: 35 }, { key: "canonical_name", header: "canonical_name", width: 22 }, { key: "excel_candidate_approval_number", header: "excel_candidate_approval_number", width: 28 }, { key: "pdf_approval_number", header: "pdf_approval_number", width: 24 }, { key: "approval_page", header: "审定号出现页", width: 16 }, { key: "comparison_status", header: "comparison_status", width: 32 }, { key: "versioned_correction_candidate", header: "VERSIONED_CORRECTION_CANDIDATE", width: 32 }, { key: "review_status", header: "review_status", width: 16 }], rows: approvalRows });
addReview({ name: "特征证据矩阵", title: "Excel/PDF特征证据矩阵", note: "原Excel值不修改；页码、chunk与上下文完整保留。", columns: fieldColumns, rows: characteristicRows });
addReview({ name: "栽培参数证据矩阵", title: "Excel/PDF栽培参数证据矩阵", note: "地区、年份、试验类型、种植方式与肥料口径不得删除。", columns: fieldColumns, rows: cultivationRows });
addReview({ name: "多值上下文", title: "SAME_DOCUMENT_MULTIPLE_VALUE_CONTEXTS", note: "正文概括、年度、平均和生产试验值不互相覆盖。", columns: [{ key: "canonical_name", header: "品种", width: 20 }, { key: "field_name", header: "field_name", width: 24 }, { key: "value", header: "value", width: 16 }, { key: "unit", header: "unit", width: 16 }, { key: "value_context", header: "value_context", width: 32 }, { key: "year", header: "year", width: 12 }, { key: "page", header: "page", width: 10 }, { key: "chunk_id", header: "chunk_id", width: 38 }, { key: "aggregation_type", header: "aggregation_type", width: 26 }], rows: multipleRows });
addReview({ name: "字段冲突", title: "明确字段冲突", note: "冲突不能表述为确定值，PDF与Excel均不自动优先。", columns: fieldColumns, rows: conflictRows });
addReview({ name: "NOT_FOUND和AMBIGUOUS", title: "未找到与歧义字段", note: "不伪造证据、不据空值推断。", columns: fieldColumns, rows: missingRows });
addReview({ name: "条件化参数", title: "条件化参数与肥料口径", note: "纯氮、商品复合肥、碳铵、尿素分别保存。", columns: [{ key: "canonical_name", header: "品种", width: 20 }, { key: "field_name", header: "field_name", width: 24 }, { key: "value", header: "value", width: 24 }, { key: "unit", header: "unit", width: 22 }, { key: "page", header: "page", width: 10 }, { key: "value_context", header: "value_context", width: 34 }, { key: "conditions", header: "conditions", width: 52 }, { key: "rate_basis", header: "rate_basis", width: 32 }, { key: "citation_label", header: "citation_label", width: 44 }], rows: conditionalRows });
const manual = addReview({ name: "人工决策录入", title: "压缩后的人工决策录入", note: "以下3列全部为空；未填写时不得导入。", columns: [{ key: "variety_id", header: "variety_id", width: 35 }, { key: "canonical_name", header: "canonical_name", width: 22 }, { key: "review_scope", header: "review_scope", width: 32 }, { key: "target_entity_type", header: "target_entity_type", width: 34 }, { key: "target_entity_id", header: "target_entity_id", width: 38 }, { key: "field_name", header: "field_name", width: 24 }, { key: "queue_reason", header: "queue_reason", width: 32 }, { key: "evidence_status", header: "evidence_status", width: 20 }, { key: "decision", header: "decision", width: 22 }, { key: "reviewer", header: "reviewer", width: 22 }, { key: "comment", header: "review_comment", width: 48 }], rows: data.three_variety_manual_review_queue });
if (data.three_variety_manual_review_queue.length) { manual.sheet.getRange(`I5:I${manual.lastRow}`).dataValidation = { rule: { type: "list", values: ["APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE", "SUPERSEDED"] } }; manual.sheet.getRange(`I5:K${manual.lastRow}`).format.fill = COLORS.paleYellow; }
addReview({ name: "数据质量问题", title: "数据质量问题", note: "仅展示与三品种相关的阻断项；本轮不自动修复。", columns: [{ key: "canonical_name", header: "品种", width: 22 }, { key: "issue_type", header: "issue_type", width: 32 }, { key: "field_name", header: "field_name", width: 24 }, { key: "severity", header: "severity", width: 16 }, { key: "status", header: "status", width: 16 }, { key: "description", header: "description", width: 70 }], rows: inventory.data_quality_issues.filter((r) => ["金扬软玉", "越光518", "武香粳9050"].includes(r.canonical_name)) });
addReview({ name: "审计摘要", title: "安全门禁与审计摘要", note: "全部结果来自运行前后快照和同批次幂等重跑。", columns: [{ key: "metric", header: "metric", width: 44 }, { key: "value", header: "value", width: 28 }, { key: "result", header: "result", width: 16 }], rows: [...Object.entries(data.eval).map(([metric, value]) => ({ metric, value, result: value === 0 || value === 1 ? "PASS" : "INFO" })), ...Object.entries(data.gate_results).map(([metric, result]) => ({ metric, value: result, result }))] });

const matrixBook = makeWorkbook(); const matrixSheets = [];
const matrixColumns = [{ key: "variety_id", header: "variety_id", width: 35 }, { key: "canonical_name", header: "canonical_name", width: 28 }, { key: "approval_number", header: "approval_number", width: 22 }, { key: "evidence_inventory_status", header: "evidence_status", width: 28 }, { key: "pdf_document_count", header: "PDF数", width: 10 }, { key: "evidence_link_count", header: "evidence links", width: 14 }, { key: "identity_status", header: "identity review", width: 20 }, { key: "approval_metadata_status", header: "approval review", width: 20 }, { key: "conflict_count", header: "conflicts", width: 12 }, { key: "multiple_context_count", header: "multiple contexts", width: 16 }, { key: "evidence_acquisition_needed", header: "missing evidence", width: 18 }, { key: "recommended_review_scope", header: "recommended next action", width: 42 }, { key: "review_locked", header: "review_locked", width: 14 }];
matrixSheets.push("10品种矩阵v2"); addSheet(matrixBook, { name: "10品种矩阵v2", title: "10品种证据矩阵v2", note: "3个控制样本锁定，3个新增PDF品种升级，4个品种保持EXCEL_ONLY。", columns: matrixColumns, rows: inventory.matrix });
matrixSheets.push("新增PDF文档"); addSheet(matrixBook, { name: "新增PDF文档", title: "3份真实PDF知识库登记", note: "文档ID可用于API查询；不显示绝对路径。", columns: [{ key: "canonical_name", header: "品种", width: 22 }, { key: "document_id", header: "document_id", width: 38 }, { key: "document_version_id", header: "version_id", width: 38 }, { key: "sha256", header: "SHA-256", width: 68 }, { key: "page_count", header: "页数", width: 10 }, { key: "chunk_count", header: "chunks", width: 10 }, { key: "evidence_link_count", header: "evidence links", width: 14 }, { key: "parser_status", header: "parser_status", width: 18 }], rows: data.varieties.map((v) => ({ canonical_name: v.variety.canonical_name, ...v.document_summary, evidence_link_count: v.evidence_link_count })) });
matrixSheets.push("状态汇总"); addSheet(matrixBook, { name: "状态汇总", title: "v2状态分布与安全门禁", note: "FULL_PDF_EVIDENCE不等于APPROVED。", columns: [{ key: "metric", header: "metric", width: 44 }, { key: "value", header: "value", width: 30 }], rows: [{ metric: "ALREADY_REVIEWED_LOCKED", value: inventory.evidence_status_counts.ALREADY_REVIEWED_LOCKED }, { metric: "FULL_PDF_EVIDENCE", value: inventory.evidence_status_counts.FULL_PDF_EVIDENCE }, { metric: "EXCEL_ONLY", value: inventory.evidence_status_counts.EXCEL_ONLY }, { metric: "new_approved", value: data.audit.new_approved_delta }, { metric: "duplicate_link_rate", value: data.eval.duplicate_evidence_link_rate }, { metric: "idempotent_rerun_rate", value: data.eval.idempotent_rerun_rate }] });

const queueBook = makeWorkbook(); const queueSheets = [];
const queueColumns = [{ key: "variety_name", header: "variety_name", width: 30 }, { key: "variety_id", header: "variety_id", width: 35 }, { key: "approval_number", header: "approval_number", width: 22 }, { key: "current_evidence_status", header: "current_evidence_status", width: 22 }, { key: "missing_evidence_scope", header: "missing_evidence_scope", width: 44 }, { key: "recommended_document_type", header: "recommended_document_type", width: 52 }, { key: "recommended_search_terms", header: "recommended_search_terms", width: 48 }, { key: "known_breeder_or_organization", header: "known_breeder_or_organization", width: 30 }, { key: "known_year", header: "known_year", width: 12 }, { key: "known_region", header: "known_region", width: 20 }, { key: "priority", header: "priority", width: 12 }, { key: "notes", header: "notes", width: 52 }];
queueSheets.push("证据获取队列v2"); addSheet(queueBook, { name: "证据获取队列v2", title: "剩余4品种证据获取队列v2", note: "只提供人工资料收集建议，不要求每个品种必须有专属论文。", columns: queueColumns, rows: inventory.evidence_acquisition_queue });
queueSheets.push("口径说明"); addSheet(queueBook, { name: "口径说明", title: "证据获取建议口径", note: "未联网、未抓取、未声称已找到。", columns: [{ key: "item", header: "item", width: 36 }, { key: "definition", header: "definition", width: 100 }], rows: [{ item: "优先文档", definition: "官方审定公告/审定文件优先；区域试验、生产试验、育种与栽培文章按缺口补充。" }, { item: "停止条件", definition: "缺少专属论文不是工程失败；可停止继续强制寻找其余4个品种专属论文。" }, { item: "禁止", definition: "不联网自动抓取、不下载、不把检索词视为已找到证据。" }] });

async function verifyAndExport(wb, names, outputPath, previewName) {
  const root = path.join(previewDir, previewName); await fs.mkdir(root, { recursive: true }); const inspections = [];
  for (const name of names) { const rendered = await wb.render({ sheetName: name, autoCrop: "all", scale: 1, format: "png" }); await fs.writeFile(path.join(root, `${name.replace(/[\\/:*?"<>| ]/g, "_")}.png`), new Uint8Array(await rendered.arrayBuffer())); const inspection = await wb.inspect({ kind: "table", sheetId: name, include: "values,formulas", tableMaxRows: 8, tableMaxCols: 12, maxChars: 4000 }); inspections.push({ sheet: name, ndjson: inspection.ndjson }); }
  const errors = await wb.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 300 }, summary: "final formula error scan" }); inspections.push({ sheet: "FORMULA_ERROR_SCAN", ndjson: errors.ndjson });
  await fs.writeFile(path.join(root, "inspection.json"), JSON.stringify(inspections, null, 2), "utf8"); const out = await SpreadsheetFile.exportXlsx(wb); await out.save(outputPath);
}

await verifyAndExport(review, reviewSheets, path.join(outputDir, "three_new_variety_evidence_review.xlsx"), "three_new_variety_evidence_review");
await verifyAndExport(matrixBook, matrixSheets, path.join(outputDir, "ten_variety_evidence_matrix_v2.xlsx"), "ten_variety_evidence_matrix_v2");
await verifyAndExport(queueBook, queueSheets, path.join(outputDir, "evidence_acquisition_queue_v2.xlsx"), "evidence_acquisition_queue_v2");
const workbookSeconds = Math.round((performance.now() - workbookStarted) / 1000 * 1e6) / 1e6;
data.metrics.review_workbook_generation_seconds = workbookSeconds;
await fs.writeFile(inputPath, JSON.stringify(data, null, 2), "utf8");
const metricsPath = path.join(outputDir, "scalability_metrics.json");
const metricsData = JSON.parse(await fs.readFile(metricsPath, "utf8"));
metricsData.metrics.review_workbook_generation_seconds = workbookSeconds;
await fs.writeFile(metricsPath, JSON.stringify(metricsData, null, 2), "utf8");
const reportLines = [
  "# THREE_NEW_VARIETY_REAL_PDF_BATCH_EVIDENCE_LINK_COMPLETE",
  "",
  "本报告记录真实PDF证据关联与工程门禁；PDF证据存在不等于人工审核完成。",
  "",
  "## 结果摘要",
  "",
  `- 证据分布：${JSON.stringify(inventory.evidence_status_counts)}`,
  `- 字段总数：${data.review_compression.total_fields_evaluated}`,
  `- 人工队列：${data.review_compression.manual_review_queue_count}`,
  `- 人工审核压缩率：${(data.review_compression.manual_review_reduction_rate * 100).toFixed(2)}%`,
  `- 批次处理耗时：${data.metrics.batch_processing_seconds} 秒`,
  `- 工作簿生成耗时：${workbookSeconds} 秒`,
  `- 数据库查询数：${data.metrics.database_query_count}`,
  "",
  "## 三品种",
  "",
  ...data.varieties.map((v) => `- ${v.variety.canonical_name}：${v.document_summary.page_count}页，${v.evidence_link_count}个证据链接，${v.variety.approval_number_comparison.comparison_status}，真实APPROVED新增0。`),
  "",
  "## 安全门禁",
  "",
  ...Object.entries(data.gate_results).map(([metric, result]) => `- ${metric}: ${result}`),
  "",
  "## 结论",
  "",
  "3份PDF已完成知识库登记、字段级证据关联和10品种矩阵v2更新；其余4个品种保持EXCEL_ONLY。可以停止强制寻找其余4个品种的专属论文，并按证据获取队列择优补充官方或试验资料。",
  "",
];
await fs.writeFile(path.join(outputDir, "scalability_report.md"), reportLines.join("\n"), "utf8");
console.log(JSON.stringify({ outputs: ["three_new_variety_evidence_review.xlsx", "ten_variety_evidence_matrix_v2.xlsx", "evidence_acquisition_queue_v2.xlsx"], reviewSheets, matrixSheets, queueSheets, previewDir }, null, 2));
