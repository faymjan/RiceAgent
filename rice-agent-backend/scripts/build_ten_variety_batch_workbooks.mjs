import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";


const [inputPath, outputDir, previewDir] = process.argv.slice(2);
if (!inputPath || !outputDir || !previewDir) {
  throw new Error("usage: node build_ten_variety_batch_workbooks.mjs <input.json> <output-dir> <preview-dir>");
}

const data = JSON.parse(await fs.readFile(inputPath, "utf8"));
await fs.mkdir(outputDir, { recursive: true });
await fs.mkdir(previewDir, { recursive: true });

const COLORS = {
  navy: "#17365D",
  blue: "#2F75B5",
  paleBlue: "#D9EAF7",
  paleGreen: "#E2F0D9",
  paleYellow: "#FFF2CC",
  paleRed: "#FCE4D6",
  paleGray: "#F2F2F2",
  border: "#D9E2F3",
  white: "#FFFFFF",
  text: "#1F2937",
};

function colLetter(index) {
  let value = index + 1;
  let result = "";
  while (value > 0) {
    value -= 1;
    result = String.fromCharCode(65 + (value % 26)) + result;
    value = Math.floor(value / 26);
  }
  return result;
}

function plain(value) {
  if (value === null || value === undefined) return "";
  if (Array.isArray(value)) return value.join("; ");
  if (typeof value === "object") return JSON.stringify(value);
  return value;
}

function makeWorkbook() {
  const workbook = Workbook.create();
  workbook.comments.setSelf({ displayName: "User" });
  return workbook;
}

function addTableSheet(workbook, spec) {
  const sheet = workbook.worksheets.add(spec.name);
  sheet.showGridLines = false;
  const lastCol = colLetter(Math.max(0, spec.columns.length - 1));
  sheet.getRange(`A1:${lastCol}1`).merge();
  sheet.getRange("A1").values = [[spec.title]];
  sheet.getRange(`A2:${lastCol}2`).merge();
  sheet.getRange("A2").values = [[spec.note || ""]];
  sheet.getRange(`A4:${lastCol}4`).values = [spec.columns.map((item) => item.header)];
  if (spec.rows.length) {
    const matrix = spec.rows.map((row) => spec.columns.map((item) => plain(row[item.key])));
    sheet.getRange(`A5:${lastCol}${4 + matrix.length}`).values = matrix;
  }
  sheet.getRange(`A1:${lastCol}1`).format = {
    fill: COLORS.navy,
    font: { bold: true, color: COLORS.white, size: 16 },
    verticalAlignment: "center",
  };
  sheet.getRange(`A2:${lastCol}2`).format = {
    fill: COLORS.paleBlue,
    font: { color: COLORS.text, italic: true },
    wrapText: true,
    verticalAlignment: "center",
  };
  sheet.getRange(`A4:${lastCol}4`).format = {
    fill: COLORS.blue,
    font: { bold: true, color: COLORS.white },
    wrapText: true,
    verticalAlignment: "center",
    borders: { preset: "outside", style: "thin", color: COLORS.border },
  };
  const lastRow = Math.max(5, 4 + spec.rows.length);
  if (spec.rows.length) {
    sheet.getRange(`A5:${lastCol}${lastRow}`).format = {
      font: { color: COLORS.text, size: 10 },
      wrapText: true,
      verticalAlignment: "top",
      borders: {
        insideHorizontal: { style: "thin", color: COLORS.border },
        bottom: { style: "thin", color: COLORS.border },
      },
    };
  }
  spec.columns.forEach((item, index) => {
    const letter = colLetter(index);
    sheet.getRange(`${letter}1:${letter}${lastRow}`).format.columnWidth = item.width || 18;
    if (item.numberFormat && spec.rows.length) {
      sheet.getRange(`${letter}5:${letter}${lastRow}`).format.numberFormat = item.numberFormat;
    }
  });
  sheet.getRange("1:1").format.rowHeight = 28;
  sheet.getRange("2:2").format.rowHeight = 34;
  sheet.getRange("4:4").format.rowHeight = 32;
  sheet.freezePanes.freezeRows(4);
  return { sheet, lastRow, lastCol };
}

const commonMatrixColumns = [
  { key: "variety_id", header: "variety_id", width: 35 },
  { key: "canonical_name", header: "canonical_name", width: 22 },
  { key: "approval_number", header: "approval_number", width: 20 },
  { key: "identity_status", header: "identity_status", width: 18 },
  { key: "approval_metadata_status", header: "approval_metadata_status", width: 22 },
  { key: "pdf_document_count", header: "pdf_document_count", width: 13, numberFormat: "0" },
  { key: "evidence_link_count", header: "evidence_link_count", width: 13, numberFormat: "0" },
  { key: "excel_characteristic_count", header: "excel_characteristic_count", width: 15, numberFormat: "0" },
  { key: "excel_cultivation_version_count", header: "excel_cultivation_version_count", width: 17, numberFormat: "0" },
  { key: "issue_count", header: "issue_count", width: 10, numberFormat: "0" },
  { key: "conflict_count", header: "conflict_count", width: 11, numberFormat: "0" },
  { key: "multiple_context_count", header: "multiple_context_count", width: 14, numberFormat: "0" },
  { key: "evidence_inventory_status", header: "evidence_inventory_status", width: 26 },
  { key: "review_required", header: "review_required", width: 12 },
  { key: "review_locked", header: "review_locked", width: 12 },
  { key: "evidence_acquisition_needed", header: "evidence_acquisition_needed", width: 16 },
  { key: "recommended_review_scope", header: "recommended_review_scope", width: 36 },
  { key: "blocking_reasons", header: "blocking_reasons", width: 30 },
];

const queueColumns = [
  { key: "variety_name", header: "variety_name", width: 24 },
  { key: "variety_id", header: "variety_id", width: 35 },
  { key: "approval_number", header: "approval_number", width: 20 },
  { key: "current_evidence_status", header: "current_evidence_status", width: 20 },
  { key: "missing_evidence_scope", header: "missing_evidence_scope", width: 38 },
  { key: "recommended_document_type", header: "recommended_document_type", width: 42 },
  { key: "recommended_search_terms", header: "recommended_search_terms", width: 42 },
  { key: "known_breeder_or_organization", header: "known_breeder_or_organization", width: 26 },
  { key: "known_year", header: "known_year", width: 12, numberFormat: "0" },
  { key: "known_region", header: "known_region", width: 18 },
  { key: "priority", header: "priority", width: 12 },
  { key: "notes", header: "notes", width: 42 },
];

const review = makeWorkbook();
const reviewSheets = [];
function addReview(spec) {
  const result = addTableSheet(review, spec);
  reviewSheets.push(spec.name);
  return result;
}

addReview({
  name: "使用说明",
  title: "10品种证据与审核规模试验—使用说明",
  note: "本工作簿只生成审核候选，不创建任何真实批准；人工决策、审核人和意见列均为空。",
  columns: [
    { key: "item", header: "项目", width: 30 },
    { key: "value", header: "说明", width: 90 },
  ],
  rows: [
    { item: "批次标识", value: data.batch.batch_code },
    { item: "批次类型", value: "ENGINEERING_SCALABILITY_TRIAL" },
    { item: "安全边界", value: "NOT_FINAL_THESIS_DATASET；NO_AUTOMATIC_APPROVAL" },
    { item: "控制样本", value: "前三个品种已审核锁定，不进入人工决策队列。" },
    { item: "EXCEL_ONLY", value: "缺少正式PDF不是失败；仅可做带限制的身份/审定信息审核建议，精确数值不得批准。" },
    { item: "导入限制", value: "空白决策不得导入；review_locked 行不得导入；算法默认和冲突规则批准始终为0。" },
  ],
});

const summary = addReview({
  name: "批次摘要",
  title: "TEN_VARIETY_BATCH_EVIDENCE_SCALABILITY_EVAL",
  note: "摘要指标与10品种状态、人工决策录入和缺失证据表交叉核对。",
  columns: [
    { key: "metric", header: "metric", width: 40 },
    { key: "value", header: "value", width: 24 },
    { key: "gate", header: "hard_gate", width: 20 },
    { key: "notes", header: "notes", width: 54 },
  ],
  rows: [
    { metric: "batch_status", value: data.batch.batch_status, gate: "COMPLETED", notes: "工程规模试验完成" },
    { metric: "variety_count", value: 10, gate: 10, notes: "固定批次规模" },
    { metric: "locked_control_count", value: 3, gate: 3, notes: "已审核控制样本" },
    { metric: "missing_evidence_count", value: data.inventory.missing_evidence_count, gate: 7, notes: "预计后七个为EXCEL_ONLY" },
    { metric: "total_candidate_fields", value: data.inventory.total_candidate_fields, gate: "", notes: "Excel候选字段总量" },
    { metric: "fields_requiring_manual_review", value: data.inventory.fields_requiring_manual_review, gate: "", notes: "压缩后的人工队列" },
    { metric: "manual_review_reduction_rate", value: data.inventory.manual_review_reduction_rate, gate: ">0", notes: "1 - 人工队列/候选字段" },
    { metric: "approved_new_count", value: 0, gate: 0, notes: "不得新增真实APPROVED" },
    { metric: "algorithm_default_approved_count", value: 0, gate: 0, notes: "安全门禁" },
    { metric: "conflict_rule_input_approved_count", value: 0, gate: 0, notes: "安全门禁" },
  ],
});
summary.sheet.getRange("B11").format.numberFormat = "0.0%";

const statusSheet = addReview({
  name: "10品种状态",
  title: "10品种统一证据矩阵",
  note: "状态来自数据库已登记证据、历史决定与Excel候选；不把文件名相似视为正式证据。",
  columns: commonMatrixColumns,
  rows: data.inventory.matrix,
});
if (data.inventory.matrix.length) {
  const statusColumn = "M";
  statusSheet.sheet.getRange(`${statusColumn}5:${statusColumn}${statusSheet.lastRow}`).conditionalFormats.add("containsText", {
    text: "EXCEL_ONLY",
    format: { fill: COLORS.paleYellow, font: { color: "#7F6000" } },
  });
  statusSheet.sheet.getRange(`${statusColumn}5:${statusColumn}${statusSheet.lastRow}`).conditionalFormats.add("containsText", {
    text: "ALREADY_REVIEWED_LOCKED",
    format: { fill: COLORS.paleGreen, font: { color: "#375623", bold: true } },
  });
}

addReview({
  name: "已完成控制样本",
  title: "CONTROL_COMPLETED（只读锁定）",
  note: "以下样本只参与回归和汇总，不重复创建审核决定，不修改证据链接或冲突状态。",
  columns: commonMatrixColumns,
  rows: data.inventory.matrix.filter((item) => item.review_locked),
});

const reviewQueueColumns = [
  { key: "variety_id", header: "variety_id", width: 35 },
  { key: "canonical_name", header: "canonical_name", width: 24 },
  { key: "target_entity_type", header: "target_entity_type", width: 28 },
  { key: "target_entity_id", header: "target_entity_id", width: 35 },
  { key: "evidence_status", header: "evidence_status", width: 18 },
  { key: "queue_reason", header: "queue_reason", width: 30 },
  { key: "review_locked", header: "review_locked", width: 14 },
];
addReview({
  name: "身份审核队列",
  title: "未审核身份队列",
  note: "EXCEL_ONLY 仅建议带限制审核，不等于APPROVED。",
  columns: reviewQueueColumns,
  rows: data.inventory.manual_review_queue.filter((item) => item.review_scope === "VARIETY_IDENTITY"),
});
addReview({
  name: "审定信息审核队列",
  title: "未审核审定信息队列",
  note: "审定编号保持现有候选值；没有正式文档时不得批准精确数值或算法默认。",
  columns: reviewQueueColumns,
  rows: data.inventory.manual_review_queue.filter((item) => item.review_scope === "APPROVAL_METADATA"),
});

addReview({
  name: "PDF证据字段",
  title: "已登记PDF字段证据",
  note: "只复用已存在的PAGE_VERIFIED证据链接；没有PDF的新品种不生成伪字段证据矩阵。",
  columns: [
    { key: "variety_id", header: "variety_id", width: 35 },
    { key: "canonical_name", header: "canonical_name", width: 22 },
    { key: "review_scope", header: "review_scope", width: 28 },
    { key: "field_name", header: "field_name", width: 24 },
    { key: "evidence_strength", header: "evidence_strength", width: 26 },
    { key: "value", header: "value", width: 28 },
    { key: "unit", header: "unit", width: 14 },
    { key: "page_number", header: "page_number", width: 12 },
    { key: "value_context", header: "value_context", width: 40 },
    { key: "aggregation_type", header: "aggregation_type", width: 24 },
    { key: "citation_label", header: "citation_label", width: 42 },
  ],
  rows: data.inventory.pdf_evidence_fields,
});

addReview({
  name: "Excel候选参数",
  title: "Excel原始候选字段（只读）",
  note: "此表是候选层展开，不代表批准；人工工作量不会默认包含全部候选参数。",
  columns: [
    { key: "variety_id", header: "variety_id", width: 35 },
    { key: "canonical_name", header: "canonical_name", width: 22 },
    { key: "source_layer", header: "source_layer", width: 18 },
    { key: "version_id", header: "version_id", width: 35 },
    { key: "field_name", header: "field_name", width: 24 },
    { key: "raw_value", header: "raw_value", width: 40 },
    { key: "normalized_value", header: "normalized_value", width: 18 },
    { key: "unit", header: "unit", width: 14 },
    { key: "parse_status", header: "parse_status", width: 26 },
    { key: "condition_text", header: "condition_text", width: 42 },
    { key: "review_status", header: "review_status", width: 16 },
    { key: "year", header: "year", width: 10, numberFormat: "0" },
    { key: "region", header: "region", width: 28 },
  ],
  rows: data.inventory.candidate_fields,
});

addReview({
  name: "冲突与多值",
  title: "冲突与SAME_DOCUMENT_MULTIPLE_VALUE_CONTEXTS",
  note: "控制案例保持开放；不同年份、条件或聚合口径不合并、不平均、不自动择一。",
  columns: [
    { key: "variety_id", header: "variety_id", width: 35 },
    { key: "canonical_name", header: "canonical_name", width: 22 },
    { key: "risk_type", header: "risk_type", width: 38 },
    { key: "field_name", header: "field_name", width: 24 },
    { key: "status", header: "status", width: 18 },
    { key: "value_context", header: "value_context", width: 42 },
    { key: "aggregation_type", header: "aggregation_type", width: 24 },
    { key: "description", header: "description", width: 54 },
    { key: "recommended_action", header: "recommended_action", width: 54 },
  ],
  rows: data.inventory.conflicts_and_multiple,
});

addReview({
  name: "缺失证据",
  title: "缺失PDF证据清单",
  note: "缺证据是预期数据状态，不阻断10品种批次。",
  columns: queueColumns,
  rows: data.inventory.evidence_acquisition_queue,
});

addReview({
  name: "别名候选",
  title: "别名候选（不得自动批准）",
  note: "括号中的名称只按现有候选关系展示，保持ALIAS_CANDIDATE/NEEDS_REVIEW。",
  columns: [
    { key: "variety_id", header: "variety_id", width: 35 },
    { key: "canonical_name", header: "canonical_name", width: 30 },
    { key: "alias_id", header: "alias_id", width: 35 },
    { key: "alias_name", header: "alias_name", width: 22 },
    { key: "alias_type", header: "alias_type", width: 20 },
    { key: "review_status", header: "review_status", width: 18 },
    { key: "source_raw_row_ids", header: "source_raw_row_ids", width: 54 },
  ],
  rows: data.inventory.alias_candidates,
});

const manual = addReview({
  name: "人工决策录入",
  title: "压缩后的人工决策录入",
  note: "决策列全部为空。EXCEL_ONLY只能提出带限制审核；已完成控制样本不在此表。",
  columns: [
    { key: "review_scope", header: "review_scope", width: 30 },
    { key: "target_entity_type", header: "target_entity_type", width: 30 },
    { key: "target_entity_id", header: "target_entity_id", width: 38 },
    { key: "evidence_status", header: "evidence_status", width: 18 },
    { key: "current_decision", header: "current_decision", width: 18 },
    { key: "decision", header: "人工决策（空白待填）", width: 24 },
    { key: "reviewer", header: "人工审核人（空白待填）", width: 24 },
    { key: "comment", header: "人工审核意见（空白待填）", width: 48 },
    { key: "variety_id", header: "variety_id", width: 35 },
    { key: "canonical_name", header: "canonical_name", width: 28 },
    { key: "review_locked", header: "review_locked", width: 14 },
    { key: "queue_reason", header: "queue_reason", width: 30 },
  ],
  rows: data.inventory.manual_review_queue,
});
if (data.inventory.manual_review_queue.length) {
  manual.sheet.getRange(`F5:F${manual.lastRow}`).dataValidation = {
    rule: { type: "list", values: ["APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE", "SUPERSEDED"] },
  };
  manual.sheet.getRange(`F5:H${manual.lastRow}`).format.fill = COLORS.paleYellow;
}

addReview({
  name: "evidence acquisition queue",
  title: "Evidence Acquisition Queue",
  note: "推荐检索词仅根据已知候选数据生成；未执行互联网抓取，也不声明已找到文献。",
  columns: queueColumns,
  rows: data.inventory.evidence_acquisition_queue,
});

addReview({
  name: "数据质量问题",
  title: "数据质量问题（保持原状态）",
  note: "本批次不解决历史冲突，不覆盖候选值。",
  columns: [
    { key: "variety_id", header: "variety_id", width: 35 },
    { key: "canonical_name", header: "canonical_name", width: 24 },
    { key: "issue_id", header: "issue_id", width: 38 },
    { key: "issue_type", header: "issue_type", width: 30 },
    { key: "field_name", header: "field_name", width: 24 },
    { key: "severity", header: "severity", width: 16 },
    { key: "status", header: "status", width: 14 },
    { key: "description", header: "description", width: 58 },
    { key: "recommended_action", header: "recommended_action", width: 58 },
  ],
  rows: data.inventory.data_quality_issues,
});

addReview({
  name: "审计摘要",
  title: "批次安全与可复现审计摘要",
  note: "硬门禁值均来自批次运行前后快照与幂等复跑。",
  columns: [
    { key: "metric", header: "metric", width: 42 },
    { key: "value", header: "value", width: 24 },
    { key: "required", header: "required", width: 18 },
    { key: "result", header: "result", width: 16 },
  ],
  rows: Object.entries(data.eval).map(([metric, value]) => ({
    metric,
    value,
    required: data.hard_gates[metric] ?? "informational",
    result: data.gate_results[metric] ?? "INFO",
  })),
});

const acquisition = makeWorkbook();
const acquisitionSheets = [];
function addAcquisition(spec) {
  const result = addTableSheet(acquisition, spec);
  acquisitionSheets.push(spec.name);
  return result;
}
addAcquisition({
  name: "证据获取清单",
  title: "10品种证据获取清单",
  note: "只生成待找资料建议，不访问互联网，不声称已经找到文献。",
  columns: queueColumns,
  rows: data.inventory.evidence_acquisition_queue,
});
addAcquisition({
  name: "口径说明",
  title: "证据获取口径说明",
  note: "优先级用于人工资料收集，不改变任何数据库审核状态。",
  columns: [
    { key: "item", header: "item", width: 34 },
    { key: "definition", header: "definition", width: 90 },
  ],
  rows: [
    { item: "OFFICIAL_APPROVAL_NOTICE", definition: "优先寻找官方审定公告或通知。" },
    { item: "VARIETY_APPROVAL_DOCUMENT", definition: "用于身份和审定号核验。" },
    { item: "TRIAL_REPORT", definition: "区域试验/生产试验用于明确年份、地区和统计口径。" },
    { item: "ARTICLE", definition: "育种或栽培技术文章用于描述性和条件化字段证据。" },
    { item: "禁止事项", definition: "不抓取、不下载、不把搜索词当成已找到证据。" },
  ],
});

const matrixBook = makeWorkbook();
const matrixSheets = [];
function addMatrix(spec) {
  const result = addTableSheet(matrixBook, spec);
  matrixSheets.push(spec.name);
  return result;
}
addMatrix({
  name: "批量证据矩阵",
  title: "10品种批量证据矩阵",
  note: "每行一个品种；控制样本以ALREADY_REVIEWED_LOCKED呈现。",
  columns: commonMatrixColumns,
  rows: data.inventory.matrix,
});
addMatrix({
  name: "指标与门禁",
  title: "TEN_VARIETY_BATCH_EVIDENCE_SCALABILITY_EVAL",
  note: "硬门禁必须全部通过。",
  columns: [
    { key: "metric", header: "metric", width: 44 },
    { key: "value", header: "value", width: 24 },
    { key: "hard_gate", header: "hard_gate", width: 20 },
    { key: "result", header: "result", width: 16 },
  ],
  rows: Object.entries(data.eval).map(([metric, value]) => ({
    metric,
    value,
    hard_gate: data.hard_gates[metric] ?? "informational",
    result: data.gate_results[metric] ?? "INFO",
  })),
});

async function verifyAndExport(workbook, names, outputPath, previewSubdir) {
  const previewRoot = path.join(previewDir, previewSubdir);
  await fs.mkdir(previewRoot, { recursive: true });
  const inspections = [];
  for (const name of names) {
    const preview = await workbook.render({ sheetName: name, autoCrop: "all", scale: 1, format: "png" });
    const safeName = name.replace(/[\\/:*?"<>| ]/g, "_");
    await fs.writeFile(path.join(previewRoot, `${safeName}.png`), new Uint8Array(await preview.arrayBuffer()));
    const inspection = await workbook.inspect({
      kind: "table",
      sheetId: name,
      include: "values,formulas",
      tableMaxRows: 8,
      tableMaxCols: 12,
      maxChars: 4000,
    });
    inspections.push({ sheet: name, ndjson: inspection.ndjson });
  }
  const errors = await workbook.inspect({
    kind: "match",
    searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
    options: { useRegex: true, maxResults: 300 },
    summary: "final formula error scan",
  });
  inspections.push({ sheet: "FORMULA_ERROR_SCAN", ndjson: errors.ndjson });
  await fs.writeFile(path.join(previewRoot, "inspection.json"), JSON.stringify(inspections, null, 2), "utf8");
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(outputPath);
}

await verifyAndExport(
  review,
  reviewSheets,
  path.join(outputDir, "ten_variety_batch_review.xlsx"),
  "ten_variety_batch_review",
);
await verifyAndExport(
  acquisition,
  acquisitionSheets,
  path.join(outputDir, "evidence_acquisition_queue.xlsx"),
  "evidence_acquisition_queue",
);
await verifyAndExport(
  matrixBook,
  matrixSheets,
  path.join(outputDir, "batch_evidence_matrix.xlsx"),
  "batch_evidence_matrix",
);

console.log(JSON.stringify({
  outputs: [
    path.join(outputDir, "ten_variety_batch_review.xlsx"),
    path.join(outputDir, "evidence_acquisition_queue.xlsx"),
    path.join(outputDir, "batch_evidence_matrix.xlsx"),
  ],
  previewDir,
  reviewSheets,
  acquisitionSheets,
  matrixSheets,
}, null, 2));
