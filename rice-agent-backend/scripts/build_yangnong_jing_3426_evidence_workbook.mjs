import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";


const [inputPath, outputPath, previewDir] = process.argv.slice(2);
if (!inputPath || !outputPath || !previewDir) {
  throw new Error("usage: node build_yangnong_jing_3426_evidence_workbook.mjs <input.json> <output.xlsx> <preview-dir>");
}

const data = JSON.parse(await fs.readFile(inputPath, "utf8"));
const workbook = Workbook.create();
const COLORS = {
  navy: "#17365D",
  blue: "#2F75B5",
  paleBlue: "#D9EAF7",
  paleGreen: "#E2F0D9",
  paleYellow: "#FFF2CC",
  paleRed: "#FCE4D6",
  paleGray: "#F2F2F2",
  white: "#FFFFFF",
  text: "#1F2937",
  line: "#CBD5E1",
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
    horizontalAlignment: "left",
    verticalAlignment: "center",
  };
  sheet.getRange("A1").format.rowHeightPx = 34;
  sheet.getRange(`A2:${lastCol}2`).merge();
  sheet.getRange("A2").values = [[note]];
  sheet.getRange("A2").format = {
    fill: COLORS.paleBlue,
    font: { color: COLORS.text, italic: true },
    wrapText: true,
    verticalAlignment: "center",
  };
  sheet.getRange("A2").format.rowHeightPx = 34;
  return sheet;
}

function writeTable(sheet, columns, rows, widths, options = {}) {
  const headerRow = options.headerRow || 4;
  const startDataRow = headerRow + 1;
  const endCol = colName(columns.length);
  sheet.getRange(`A${headerRow}:${endCol}${headerRow}`).values = [columns.map((column) => column.label)];
  sheet.getRange(`A${headerRow}:${endCol}${headerRow}`).format = {
    fill: COLORS.blue,
    font: { bold: true, color: COLORS.white },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    wrapText: true,
    borders: { preset: "outside", style: "thin", color: COLORS.line },
  };
  sheet.getRange(`A${headerRow}:${endCol}${headerRow}`).format.rowHeightPx = 38;
  const matrix = rows.map((row) => columns.map((column) => display(row[column.key])));
  if (matrix.length) {
    const endRow = startDataRow + matrix.length - 1;
    sheet.getRange(`A${startDataRow}:${endCol}${endRow}`).values = matrix;
    sheet.getRange(`A${startDataRow}:${endCol}${endRow}`).format = {
      font: { color: COLORS.text, size: 10 },
      verticalAlignment: "top",
      wrapText: true,
      borders: {
        insideHorizontal: { style: "thin", color: COLORS.line },
        bottom: { style: "thin", color: COLORS.line },
      },
    };
    sheet.getRange(`A${startDataRow}:${endCol}${endRow}`).format.rowHeightPx = options.rowHeightPx || 52;
    if (options.statusColumn) {
      const statusRange = sheet.getRange(`${options.statusColumn}${startDataRow}:${options.statusColumn}${endRow}`);
      statusRange.conditionalFormats.add("containsText", { text: "EXACT_MATCH", format: { fill: COLORS.paleGreen } });
      statusRange.conditionalFormats.add("containsText", { text: "NORMALIZED_MATCH", format: { fill: COLORS.paleBlue } });
      statusRange.conditionalFormats.add("containsText", { text: "PARTIAL_SUPPORT", format: { fill: COLORS.paleYellow } });
      statusRange.conditionalFormats.add("containsText", { text: "CONFLICT", format: { fill: COLORS.paleRed, font: { bold: true } } });
      statusRange.conditionalFormats.add("containsText", { text: "NOT_FOUND", format: { fill: COLORS.paleGray } });
      statusRange.conditionalFormats.add("containsText", { text: "AMBIGUOUS", format: { fill: COLORS.paleYellow } });
    }
  }
  widths.forEach((width, index) => {
    sheet.getRange(`${colName(index + 1)}:${colName(index + 1)}`).format.columnWidthPx = width;
  });
  sheet.freezePanes.freezeRows(headerRow);
}

const summary = baseSheet(
  "文档摘要",
  "扬农粳3426 真实 PDF 证据复核",
  6,
  "本工作簿仅用于人工复核。没有自动批准任何真实数据、栽培算法默认参数或冲突规则输入。",
);
const documentRows = [
  ["任务", data.task_code],
  ["原始文件名", data.document_summary.original_file_name],
  ["SHA-256", data.document_summary.sha256],
  ["文件大小（字节）", data.document_summary.file_size],
  ["MIME", data.document_summary.mime],
  ["页数", data.document_summary.page_count],
  ["PDF 元数据标题", data.document_summary.pdf_metadata_title],
  ["文章标题", data.document_summary.publication_title],
  ["PDF 元数据作者", data.document_summary.pdf_metadata_author],
  ["文章作者", data.document_summary.publication_author],
  ["出版年份", data.document_summary.publication_year],
  ["文本层", data.document_summary.has_text_layer ? "有" : "无"],
  ["OCR", data.document_summary.ocr_needed ? "需要" : "不需要"],
  ["解析状态", data.document_summary.ingestion_status],
  ["document_id", data.document_summary.document_id],
  ["document_version_id", data.document_summary.document_version_id],
  ["source_note.json", data.document_summary.source_note_present ? "已读取" : "资产目录缺失（已记录警告）"],
  ["真实 APPROVED 数", data.real_approved_count],
  ["algorithm-default APPROVED 数", data.algorithm_default_approved_count],
  ["原 PDF 未修改", data.original_pdf_unchanged ? "是" : "否"],
];
summary.getRange("A4:B23").values = documentRows;
summary.getRange("A4:A23").format = { fill: COLORS.paleBlue, font: { bold: true, color: COLORS.text } };
summary.getRange("A4:B23").format.wrapText = true;
summary.getRange("A4:B23").format.borders = { preset: "outside", style: "thin", color: COLORS.line };
summary.getRange("A4:A23").format.columnWidthPx = 190;
summary.getRange("B4:B23").format.columnWidthPx = 620;
summary.getRange("A25:B25").values = [["比较状态", "数量（公式）"]];
summary.getRange("A25:B25").format = { fill: COLORS.blue, font: { bold: true, color: COLORS.white } };
const statuses = ["EXACT_MATCH", "NORMALIZED_MATCH", "PARTIAL_SUPPORT", "CONFLICT", "NOT_FOUND", "AMBIGUOUS"];
summary.getRange("A26:A31").values = statuses.map((status) => [status]);
summary.getRange("E4:F4").values = [["计算辅助：字段", "计算辅助：状态"]];
summary.getRange("E4:F4").format = { fill: COLORS.paleGray, font: { bold: true, color: COLORS.text } };
summary.getRange("E5:F47").values = data.field_matrix.map((row) => [row.field_name, row.comparison_status]);
summary.getRange("E4:F47").format.borders = { preset: "outside", style: "thin", color: COLORS.line };
summary.getRange("E:E").format.columnWidthPx = 170;
summary.getRange("F:F").format.columnWidthPx = 160;
statuses.forEach((status, index) => {
  const row = 26 + index;
  summary.getRange(`B${row}`).formulas = [[`=COUNTIF($F$5:$F$47,A${row})`]];
});
summary.getRange("A25:B31").format.borders = { preset: "outside", style: "thin", color: COLORS.line };
summary.freezePanes.freezeRows(2);

const pageHitColumns = [
  { key: "search_term", label: "检索词" },
  { key: "matched_variant", label: "实际命中" },
  { key: "document_id", label: "document_id" },
  { key: "document_version_id", label: "document_version_id" },
  { key: "page_number", label: "PDF 页码" },
  { key: "chunk_id", label: "chunk_id" },
  { key: "citation_label", label: "引用标签" },
  { key: "supporting_text_hash", label: "supporting_text_hash" },
  { key: "evidence_strength", label: "证据强度" },
  { key: "supporting_text", label: "支持文本（紧凑摘录）" },
];
const pageHits = baseSheet("页码命中", "确定性检索页码命中", pageHitColumns.length, "每行对应一个分块级命中；网页截图未作为 PDF 页码证据。支持文本仅为紧凑摘录。 ");
writeTable(pageHits, pageHitColumns, data.page_hits, [120, 150, 230, 230, 80, 230, 220, 250, 130, 420], { statusColumn: "I", rowHeightPx: 72 });

const matrixColumns = [
  { key: "field_name", label: "field_name" },
  { key: "excel_raw_value", label: "excel_raw_value" },
  { key: "excel_normalized_value", label: "excel_normalized_value" },
  { key: "pdf_value", label: "pdf_value" },
  { key: "pdf_unit", label: "pdf_unit" },
  { key: "pdf_page", label: "pdf_page" },
  { key: "pdf_chunk_id", label: "pdf_chunk_id" },
  { key: "comparison_status", label: "comparison_status" },
  { key: "difference", label: "difference" },
  { key: "recommended_review_scope", label: "recommended_review_scope" },
  { key: "manual_review_required", label: "manual_review_required" },
];
const matrixWidths = [150, 300, 200, 300, 120, 80, 240, 150, 360, 230, 130];
const identityRows = data.field_matrix.filter((row) => row.recommended_review_scope === "VARIETY_IDENTITY");
const approvalRows = data.field_matrix.filter((row) => row.recommended_review_scope === "APPROVAL_METADATA");
const characteristicRows = data.field_matrix.filter((row) => row.recommended_review_scope === "DESCRIPTIVE_CHARACTERISTICS");
const cultivationRows = data.field_matrix.filter((row) => row.recommended_review_scope === "AGRONOMIC_NUMERIC_QUERY");

const identitySheet = baseSheet("品种身份证据", "品种身份证据", matrixColumns.length, "候选唯一定位：扬农粳3426。所有真实审核决定仍为 PENDING。 ");
writeTable(identitySheet, matrixColumns, identityRows, matrixWidths, { statusColumn: "H", rowHeightPx: 72 });
const approvalSheet = baseSheet("审定信息证据", "审定信息证据", matrixColumns.length, "PDF 为“苏审稻20230018”，Excel 为“苏审20230018”；仅建议人工按规范化规则复核。 ");
writeTable(approvalSheet, matrixColumns, approvalRows, matrixWidths, { statusColumn: "H", rowHeightPx: 72 });
const characteristicsSheet = baseSheet("特征特性对照", "特征特性字段证据矩阵", matrixColumns.length, "Excel 原始值保持不变；2019/2021 等年份限定在差异说明中明确保留。 ");
writeTable(characteristicsSheet, matrixColumns, characteristicRows, matrixWidths, { statusColumn: "H", rowHeightPx: 82 });
const cultivationSheet = baseSheet("栽培参数对照", "栽培参数字段证据矩阵", matrixColumns.length, "PDF 未明确支持的 Excel 参数不会被视为已验证；本表不得直接用于算法默认参数。 ");
writeTable(cultivationSheet, matrixColumns, cultivationRows, matrixWidths, { statusColumn: "H", rowHeightPx: 88 });

const exceptionColumns = [
  { key: "source_role", label: "来源表" },
  ...matrixColumns,
];
const conflictRows = data.field_matrix.filter((row) => ["CONFLICT", "AMBIGUOUS"].includes(row.comparison_status));
const conflictSheet = baseSheet("字段冲突", "冲突与含糊字段", exceptionColumns.length, "CONFLICT 与 AMBIGUOUS 均须人工处理；含糊项不等同于已验证。 ");
writeTable(conflictSheet, exceptionColumns, conflictRows, [150, ...matrixWidths], { statusColumn: "I", rowHeightPx: 88 });
const missingRows = data.field_matrix.filter((row) => row.comparison_status === "NOT_FOUND");
const missingSheet = baseSheet("未找到字段", "PDF 未找到字段", exceptionColumns.length, "这些 Excel 字段在 PDF 中没有明确证据；pdf_page 和 pdf_chunk_id 保持空白。 ");
writeTable(missingSheet, exceptionColumns, missingRows, [150, ...matrixWidths], { statusColumn: "I", rowHeightPx: 70 });

const recommendationColumns = [
  { key: "review_scope", label: "review_scope" },
  { key: "suggestion", label: "建议" },
  { key: "reason", label: "依据/边界" },
  { key: "real_decision", label: "真实 decision" },
];
const recommendationSheet = baseSheet("审核建议", "审核 dry-run 建议", recommendationColumns.length, "仅输出建议，不写入真实 review decision。 ");
writeTable(recommendationSheet, recommendationColumns, data.review_recommendations, [260, 260, 560, 130], { rowHeightPx: 74 });

const targetByScope = Object.fromEntries(data.evidence_links.map((link) => [link.review_scope, link]));
const manualRows = data.review_recommendations.map((item) => ({
  review_scope: item.review_scope,
  target_entity_type: targetByScope[item.review_scope]?.target_entity_type || "",
  target_entity_id: targetByScope[item.review_scope]?.target_entity_id || "",
  evidence_status: targetByScope[item.review_scope]?.evidence_status || "NO_EVIDENCE",
  current_decision: "PENDING",
  manual_decision: "",
  reviewer: "",
  review_comment: "",
}));
const manualColumns = [
  { key: "review_scope", label: "review_scope" },
  { key: "target_entity_type", label: "target_entity_type" },
  { key: "target_entity_id", label: "target_entity_id" },
  { key: "evidence_status", label: "evidence_status" },
  { key: "current_decision", label: "current_decision" },
  { key: "manual_decision", label: "人工决策（空白待填）" },
  { key: "reviewer", label: "人工审核人（空白待填）" },
  { key: "review_comment", label: "人工审核意见（空白待填）" },
];
const manualSheet = baseSheet("人工决策录入", "人工决策录入", manualColumns.length, "人工决策列保持空白。填写并不自动写回数据库，须走后续受权审核流程。 ");
writeTable(manualSheet, manualColumns, manualRows, [260, 300, 280, 170, 150, 220, 220, 480], { rowHeightPx: 64 });
manualSheet.getRange(`F5:F${4 + manualRows.length}`).dataValidation = {
  rule: { type: "list", values: ["APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE"] },
};
manualSheet.getRange(`F5:H${4 + manualRows.length}`).format.fill = "#FFFBE6";

await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of [
  "文档摘要",
  "页码命中",
  "品种身份证据",
  "审定信息证据",
  "特征特性对照",
  "栽培参数对照",
  "字段冲突",
  "未找到字段",
  "审核建议",
  "人工决策录入",
]) {
  const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
  await fs.writeFile(path.join(previewDir, `${sheetName}.png`), new Uint8Array(await preview.arrayBuffer()));
}

const inspect = await workbook.inspect({ kind: "table", range: "文档摘要!A25:B31", include: "values,formulas", tableMaxRows: 10, tableMaxCols: 2 });
console.log(inspect.ndjson);
const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 100 }, summary: "final formula error scan" });
console.log(errors.ndjson);

await fs.mkdir(path.dirname(outputPath), { recursive: true });
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(JSON.stringify({ outputPath, sheets: 10 }));
