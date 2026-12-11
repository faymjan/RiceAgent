import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";


const [inputPath, outputPath, previewDir] = process.argv.slice(2);
if (!inputPath || !outputPath || !previewDir) {
  throw new Error("usage: node build_rice_variety_evidence_workbook.mjs <input.json> <output.xlsx> <preview-dir>");
}

const data = JSON.parse(await fs.readFile(inputPath, "utf8"));
const workbook = Workbook.create();
const COLORS = {
  navy: "#17365D", blue: "#2F75B5", paleBlue: "#D9EAF7", paleGreen: "#E2F0D9",
  paleYellow: "#FFF2CC", paleRed: "#FCE4D6", paleGray: "#F2F2F2",
  white: "#FFFFFF", text: "#1F2937", line: "#CBD5E1",
};

function display(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value);
  if (typeof value === "boolean") return value ? "是" : "否";
  return value;
}

function colName(index) {
  let value = index;
  let out = "";
  while (value > 0) {
    value -= 1;
    out = String.fromCharCode(65 + (value % 26)) + out;
    value = Math.floor(value / 26);
  }
  return out;
}

function baseSheet(name, title, columnCount, note) {
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  const lastCol = colName(columnCount);
  sheet.getRange(`A1:${lastCol}1`).merge();
  sheet.getRange("A1").values = [[title]];
  sheet.getRange("A1").format = {
    fill: COLORS.navy,
    font: { bold: true, color: COLORS.white, size: 16 },
    horizontalAlignment: "left", verticalAlignment: "center",
  };
  sheet.getRange("A1").format.rowHeightPx = 34;
  sheet.getRange(`A2:${lastCol}2`).merge();
  sheet.getRange("A2").values = [[note]];
  sheet.getRange("A2").format = {
    fill: COLORS.paleBlue, font: { color: COLORS.text, italic: true },
    wrapText: true, verticalAlignment: "center",
  };
  sheet.getRange("A2").format.rowHeightPx = 40;
  return sheet;
}

function writeTable(sheet, columns, rows, widths, options = {}) {
  const headerRow = options.headerRow || 4;
  const startDataRow = headerRow + 1;
  const endCol = colName(columns.length);
  sheet.getRange(`A${headerRow}:${endCol}${headerRow}`).values = [columns.map((column) => column.label)];
  sheet.getRange(`A${headerRow}:${endCol}${headerRow}`).format = {
    fill: COLORS.blue, font: { bold: true, color: COLORS.white },
    horizontalAlignment: "center", verticalAlignment: "center", wrapText: true,
    borders: { preset: "outside", style: "thin", color: COLORS.line },
  };
  sheet.getRange(`A${headerRow}:${endCol}${headerRow}`).format.rowHeightPx = 42;
  const matrix = rows.map((row) => columns.map((column) => display(row[column.key])));
  if (matrix.length) {
    const endRow = startDataRow + matrix.length - 1;
    sheet.getRange(`A${startDataRow}:${endCol}${endRow}`).values = matrix;
    sheet.getRange(`A${startDataRow}:${endCol}${endRow}`).format = {
      font: { color: COLORS.text, size: 10 }, verticalAlignment: "top", wrapText: true,
      borders: { insideHorizontal: { style: "thin", color: COLORS.line }, bottom: { style: "thin", color: COLORS.line } },
    };
    sheet.getRange(`A${startDataRow}:${endCol}${endRow}`).format.rowHeightPx = options.rowHeightPx || 64;
    if (options.statusColumn) {
      const range = sheet.getRange(`${options.statusColumn}${startDataRow}:${options.statusColumn}${endRow}`);
      range.conditionalFormats.add("containsText", { text: "EXACT_MATCH", format: { fill: COLORS.paleGreen } });
      range.conditionalFormats.add("containsText", { text: "NORMALIZED_MATCH", format: { fill: COLORS.paleBlue } });
      range.conditionalFormats.add("containsText", { text: "PARTIAL_SUPPORT", format: { fill: COLORS.paleYellow } });
      range.conditionalFormats.add("containsText", { text: "MULTIPLE_CONTEXT_VALUES", format: { fill: COLORS.paleYellow, font: { bold: true } } });
      range.conditionalFormats.add("containsText", { text: "CONFLICT", format: { fill: COLORS.paleRed, font: { bold: true } } });
      range.conditionalFormats.add("containsText", { text: "NOT_FOUND", format: { fill: COLORS.paleGray } });
      range.conditionalFormats.add("containsText", { text: "AMBIGUOUS", format: { fill: COLORS.paleYellow } });
    }
  }
  widths.forEach((width, index) => {
    sheet.getRange(`${colName(index + 1)}:${colName(index + 1)}`).format.columnWidthPx = width;
  });
  sheet.freezePanes.freezeRows(headerRow);
}

const summary = baseSheet(
  "文档摘要", `${data.variety.canonical_name} 真实PDF证据复核`, 6,
  "仅用于人工复核；没有自动批准身份、审定信息、描述字段、数值参数、算法默认参数或冲突规则。",
);
const documentRows = [
  ["任务", data.task_code], ["原始文件名", data.document_summary.original_file_name],
  ["SHA-256", data.document_summary.sha256], ["文件大小（字节）", data.document_summary.file_size],
  ["MIME", data.document_summary.mime_type], ["页数", data.document_summary.page_count],
  ["文章标题", data.document_summary.document_title], ["作者", data.document_summary.authors],
  ["出版年份", data.document_summary.publication_year], ["文本层", data.document_summary.has_native_text ? "有" : "无"],
  ["OCR", data.document_summary.ocr_required ? "需要" : "不需要"], ["解析状态", data.document_summary.parser_status],
  ["document_id", data.document_summary.document_id], ["document_version_id", data.document_summary.document_version_id],
  ["来源元数据", data.document_summary.metadata_source], ["source_url", data.document_summary.source_url],
  ["真实APPROVED数", data.real_approved_count], ["algorithm-default APPROVED数", data.algorithm_default_approved_count],
  ["原始行未修改", data.raw_rows_unchanged ? "是" : "否"], ["候选值未修改", data.candidate_values_unchanged ? "是" : "否"],
  ["原PDF未修改", data.original_pdf_unchanged ? "是" : "否"],
];
summary.getRange("A4:B24").values = documentRows;
summary.getRange("A4:A24").format = { fill: COLORS.paleBlue, font: { bold: true, color: COLORS.text } };
summary.getRange("A4:B24").format.wrapText = true;
summary.getRange("A4:B24").format.borders = { preset: "outside", style: "thin", color: COLORS.line };
summary.getRange("A:A").format.columnWidthPx = 190;
summary.getRange("B:B").format.columnWidthPx = 620;
const statuses = ["EXACT_MATCH", "NORMALIZED_MATCH", "PARTIAL_SUPPORT", "MULTIPLE_CONTEXT_VALUES", "CONFLICT", "AMBIGUOUS", "NOT_FOUND"];
summary.getRange("A26:B26").values = [["比较状态", "数量（公式）"]];
summary.getRange("A26:B26").format = { fill: COLORS.blue, font: { bold: true, color: COLORS.white } };
summary.getRange("A27:A33").values = statuses.map((status) => [status]);
const helperEnd = 4 + data.field_matrix.length;
summary.getRange("E4:F4").values = [["计算辅助：字段", "计算辅助：状态"]];
summary.getRange("E4:F4").format = { fill: COLORS.paleGray, font: { bold: true, color: COLORS.text } };
summary.getRange(`E5:F${helperEnd}`).values = data.field_matrix.map((row) => [row.field_name, row.comparison_status]);
summary.getRange("E:E").format.columnWidthPx = 180;
summary.getRange("F:F").format.columnWidthPx = 185;
statuses.forEach((status, index) => {
  const row = 27 + index;
  summary.getRange(`B${row}`).formulas = [[`=COUNTIF($F$5:$F$${helperEnd},A${row})`]];
});
summary.getRange("A26:B33").format.borders = { preset: "outside", style: "thin", color: COLORS.line };
summary.freezePanes.freezeRows(2);

const pageHitColumns = [
  { key: "search_term", label: "检索词" }, { key: "matched_variant", label: "实际命中" },
  { key: "document_id", label: "document_id" }, { key: "document_version_id", label: "document_version_id" },
  { key: "page_number", label: "PDF页码" }, { key: "chunk_id", label: "chunk_id" },
  { key: "citation_label", label: "引用标签" }, { key: "supporting_text_hash", label: "supporting_text_hash" },
  { key: "evidence_strength", label: "证据强度" }, { key: "supporting_text", label: "支持文本（紧凑摘录）" },
];
const pageHits = baseSheet("页码命中", "确定性检索页码命中", pageHitColumns.length, "每行对应分块级命中；NOT_FOUND保持空引用，不伪造证据。");
writeTable(pageHits, pageHitColumns, data.page_hits, [120, 170, 235, 235, 80, 235, 225, 250, 150, 450], { statusColumn: "I", rowHeightPx: 76 });

const matrixColumns = [
  { key: "field_name", label: "field_name" }, { key: "excel_raw_value", label: "excel_raw_value" },
  { key: "excel_normalized_value", label: "excel_normalized_value" }, { key: "pdf_values", label: "pdf_values" },
  { key: "pdf_units", label: "pdf_units" }, { key: "pdf_pages", label: "pdf_pages" },
  { key: "pdf_chunk_ids", label: "pdf_chunk_ids" }, { key: "value_context", label: "value_context" },
  { key: "comparison_status", label: "comparison_status" }, { key: "difference", label: "difference" },
  { key: "evidence_strength", label: "evidence_strength" }, { key: "recommended_review_scope", label: "recommended_review_scope" },
  { key: "manual_review_required", label: "manual_review_required" },
];
const widths = [150, 290, 210, 300, 140, 100, 300, 350, 190, 400, 170, 250, 140];
const sections = [
  ["品种身份证据", "VARIETY_IDENTITY", "候选唯一精确定位；真实decision保持PENDING。"],
  ["审定信息证据", "APPROVAL_METADATA", "审定编号只做证据对照，不自动修正或批准。"],
  ["特征特性对照", "DESCRIPTIVE_CHARACTERISTICS", "正文概括、年度试验和平均值保持各自上下文。"],
  ["栽培参数对照", "AGRONOMIC_NUMERIC_QUERY", "条件、地区、栽培方式、肥料口径和单位原样保留。"],
];
for (const [sheetName, scope, note] of sections) {
  const sheet = baseSheet(sheetName, `${sheetName}字段证据矩阵`, matrixColumns.length, note);
  writeTable(sheet, matrixColumns, data.field_matrix.filter((row) => row.recommended_review_scope === scope), widths, { statusColumn: "I", rowHeightPx: 90 });
}

const multiColumns = [
  { key: "status", label: "status" }, { key: "field_name", label: "field_name" }, { key: "value", label: "value" },
  { key: "unit", label: "unit" }, { key: "value_context", label: "value_context" }, { key: "year", label: "year" },
  { key: "page", label: "page" }, { key: "chunk_id", label: "chunk_id" }, { key: "source_section", label: "source_section" },
  { key: "aggregation_type", label: "aggregation_type" },
];
const multiSheet = baseSheet("多值上下文", "同文档多值上下文", multiColumns.length, "不同年份、试验类型或聚合口径不自动判为冲突；仅相同语义和统计口径下才可判CONFLICT。");
writeTable(multiSheet, multiColumns, data.multiple_value_contexts, [250, 160, 120, 120, 300, 90, 80, 250, 250, 190], { statusColumn: "A", rowHeightPx: 72 });

const exceptionColumns = [{ key: "source_role", label: "来源表" }, ...matrixColumns];
const conflictRows = data.field_matrix.filter((row) => ["CONFLICT", "AMBIGUOUS"].includes(row.comparison_status));
const conflictSheet = baseSheet("字段冲突", "冲突与含糊字段", exceptionColumns.length, "CONFLICT和AMBIGUOUS必须人工处理，不得自动覆盖Excel或PDF值。");
writeTable(conflictSheet, exceptionColumns, conflictRows, [160, ...widths], { statusColumn: "J", rowHeightPx: 96 });
const missingRows = data.field_matrix.filter((row) => row.comparison_status === "NOT_FOUND");
const missingSheet = baseSheet("未找到字段", "PDF未找到字段", exceptionColumns.length, "未找到字段保持空引用，不写成有证据。");
writeTable(missingSheet, exceptionColumns, missingRows, [160, ...widths], { statusColumn: "J", rowHeightPx: 80 });

const recommendationColumns = [
  { key: "review_scope", label: "review_scope" }, { key: "suggestion", label: "建议" },
  { key: "reason", label: "依据/边界" }, { key: "real_decision", label: "真实decision" },
];
const recommendationSheet = baseSheet("审核建议", "人工审核范围建议", recommendationColumns.length, "仅输出建议，不写入真实review decision。");
writeTable(recommendationSheet, recommendationColumns, data.review_recommendations, [270, 290, 620, 150], { rowHeightPx: 76 });

const targetByScope = Object.fromEntries(data.evidence_links.map((link) => [link.review_scope, link]));
const manualRows = data.review_recommendations.map((item) => ({
  review_scope: item.review_scope,
  target_entity_type: targetByScope[item.review_scope]?.target_entity_type || "",
  target_entity_id: targetByScope[item.review_scope]?.target_entity_id || "",
  evidence_status: targetByScope[item.review_scope]?.evidence_status || "NO_EVIDENCE",
  current_decision: "PENDING", manual_decision: "", reviewer: "", review_comment: "",
}));
const manualColumns = [
  { key: "review_scope", label: "review_scope" }, { key: "target_entity_type", label: "target_entity_type" },
  { key: "target_entity_id", label: "target_entity_id" }, { key: "evidence_status", label: "evidence_status" },
  { key: "current_decision", label: "current_decision" }, { key: "manual_decision", label: "人工决策（空白待填）" },
  { key: "reviewer", label: "人工审核人（空白待填）" }, { key: "review_comment", label: "人工审核意见（空白待填）" },
];
const manualSheet = baseSheet("人工决策录入", "人工决策录入", manualColumns.length, "人工decision/reviewer/comment全部留空；填写后仍须走严格dry-run导入。");
writeTable(manualSheet, manualColumns, manualRows, [280, 300, 290, 170, 150, 220, 220, 500], { rowHeightPx: 70 });
manualSheet.getRange(`F5:F${4 + manualRows.length}`).dataValidation = {
  rule: { type: "list", values: ["APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE", "SUPERSEDED"] },
};
manualSheet.getRange(`F5:H${4 + manualRows.length}`).format.fill = "#FFFBE6";

const sheetNames = ["文档摘要", "页码命中", "品种身份证据", "审定信息证据", "特征特性对照", "栽培参数对照", "多值上下文", "字段冲突", "未找到字段", "审核建议", "人工决策录入"];
await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of sheetNames) {
  const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
  await fs.writeFile(path.join(previewDir, `${sheetName}.png`), new Uint8Array(await preview.arrayBuffer()));
}
const inspect = await workbook.inspect({ kind: "table", range: "文档摘要!A26:B33", include: "values,formulas", tableMaxRows: 10, tableMaxCols: 2 });
console.log(inspect.ndjson);
const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 100 }, summary: "final formula error scan" });
console.log(errors.ndjson);
await fs.mkdir(path.dirname(outputPath), { recursive: true });
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(JSON.stringify({ outputPath, sheets: sheetNames.length }));
