import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";


const [inputPath, outputPath, previewDir] = process.argv.slice(2);
if (!inputPath || !outputPath || !previewDir) {
  throw new Error("usage: node build_rice_variety_batch_summary.mjs <input.json> <output.xlsx> <preview-dir>");
}

const data = JSON.parse(await fs.readFile(inputPath, "utf8"));
const workbook = Workbook.create();
const sheet = workbook.worksheets.add("批处理摘要");
sheet.showGridLines = false;
sheet.getRange("A1:P1").merge();
sheet.getRange("A1").values = [["真实PDF证据关联批处理摘要"]];
sheet.getRange("A1").format = {
  fill: "#17365D", font: { bold: true, color: "#FFFFFF", size: 16 },
  horizontalAlignment: "left", verticalAlignment: "center",
};
sheet.getRange("A1").format.rowHeightPx = 36;
sheet.getRange("A2:P2").merge();
sheet.getRange("A2").values = [["扬农粳3426仅只读汇总现有审核状态；华浙糯2号与武粳8367真实APPROVED均保持0。"]];
sheet.getRange("A2").format = { fill: "#D9EAF7", font: { italic: true, color: "#1F2937" }, wrapText: true };
sheet.getRange("A2").format.rowHeightPx = 36;

const columns = [
  ["variety_name", "variety_name"], ["approval_number", "approval_number"],
  ["document_id", "document_id"], ["document_version_id", "document_version_id"],
  ["page_count", "page_count"], ["evidence_link_count", "evidence_link_count"],
  ["exact_match_count", "exact_match_count"], ["normalized_match_count", "normalized_match_count"],
  ["partial_support_count", "partial_support_count"], ["multiple_context_count", "multiple_context_count"],
  ["conflict_count", "conflict_count"], ["ambiguous_count", "ambiguous_count"],
  ["not_found_count", "not_found_count"], ["approved_identity_count", "approved_identity_count"],
  ["approved_numeric_count", "approved_numeric_count"], ["algorithm_default_count", "algorithm_default_count"],
];
sheet.getRange("A4:P4").values = [columns.map((item) => item[1])];
sheet.getRange("A4:P4").format = {
  fill: "#2F75B5", font: { bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center", verticalAlignment: "center", wrapText: true,
  borders: { preset: "outside", style: "thin", color: "#CBD5E1" },
};
sheet.getRange("A4:P4").format.rowHeightPx = 46;
sheet.getRange(`A5:P${4 + data.summary_rows.length}`).values = data.summary_rows.map((row) => columns.map((item) => row[item[0]]));
sheet.getRange(`A5:P${4 + data.summary_rows.length}`).format = {
  font: { color: "#1F2937", size: 10 }, verticalAlignment: "top", wrapText: true,
  borders: { insideHorizontal: { style: "thin", color: "#CBD5E1" }, bottom: { style: "thin", color: "#CBD5E1" } },
};
sheet.getRange(`A5:P${4 + data.summary_rows.length}`).format.rowHeightPx = 58;
const widths = [150, 170, 235, 235, 90, 120, 110, 130, 120, 135, 100, 110, 110, 130, 130, 140];
const names = "ABCDEFGHIJKLMNOP";
widths.forEach((width, index) => { sheet.getRange(`${names[index]}:${names[index]}`).format.columnWidthPx = width; });
sheet.getRange(`N5:P${4 + data.summary_rows.length}`).conditionalFormats.add("cellIs", { operator: "greaterThan", formula: 0, format: { fill: "#FCE4D6", font: { bold: true } } });
sheet.freezePanes.freezeRows(4);

const notes = workbook.worksheets.add("口径说明");
notes.showGridLines = false;
notes.getRange("A1:B1").values = [["口径", "说明"]];
notes.getRange("A1:B1").format = { fill: "#17365D", font: { bold: true, color: "#FFFFFF" } };
notes.getRange("A2:B7").values = [
  ["kg/亩 与 kg/667m²", "土地面积语义等价，但原始表达在品种工作簿中保留。"],
  ["纯氮", "kg N/亩不得改写为kg尿素/亩；只有氮含量明确时才允许派生换算。"],
  ["MULTIPLE_CONTEXT_VALUES", "正文概括、单年试验、多年平均和生产试验并存，不自动视为CONFLICT。"],
  ["CONFLICT", "仅在相同语义、相同年份、相同统计口径下仍不一致时使用。"],
  ["批准边界", "本批次不创建任何真实review decision。"],
  ["算法边界", "品种证据参数不进入CULTIVATION_ALGORITHM_DEFAULT。"],
];
notes.getRange("A2:B7").format = { wrapText: true, verticalAlignment: "top" };
notes.getRange("A:A").format.columnWidthPx = 220;
notes.getRange("B:B").format.columnWidthPx = 720;
notes.getRange("A2:B7").format.rowHeightPx = 56;

const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 100 }, summary: "final formula error scan" });
console.log(errors.ndjson);
await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of ["批处理摘要", "口径说明"]) {
  const preview = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
  await fs.writeFile(path.join(previewDir, `${sheetName}.png`), new Uint8Array(await preview.arrayBuffer()));
}
await fs.mkdir(path.dirname(outputPath), { recursive: true });
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(JSON.stringify({ outputPath, sheets: 2, rows: data.summary_rows.length }));
