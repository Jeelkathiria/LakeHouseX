import type { DatasetItem, InvalidRecordSample, QualityCheckResult } from "@/types/platform";

/**
 * Evaluate real data quality checks against an ingested dataset's rows and schema.
 */
export function evaluateDatasetQuality(dataset: DatasetItem): QualityCheckResult[] {
  const rows = dataset.sampleRecords;
  const total = dataset.recordCount;
  if (rows.length === 0 || total === 0) return [];

  const results: QualityCheckResult[] = [];
  const checkedAt = "Just now";

  // 1. Null value detection across all columns
  const nullSamples: InvalidRecordSample[] = [];
  rows.forEach((row, idx) => {
    for (const col of dataset.schema) {
      const val = row[col.name];
      if (val === null || val === undefined || val === "") {
        nullSamples.push({
          rowNumber: idx + 1,
          identifier: String(row[dataset.schema[0]?.name ?? "id"] ?? `row-${idx + 1}`),
          fieldValue: `${col.name} = NULL`,
          reason: `Missing or empty value in column "${col.name}"`,
        });
      }
    }
  });

  results.push({
    id: `qc-null-${dataset.id}`,
    datasetId: dataset.id,
    datasetName: dataset.name,
    layer: dataset.layer,
    rule: "Null Value Detection",
    ruleDescription: "Detects null or empty cell values across dataset columns.",
    totalRecords: total,
    failedRecords: nullSamples.length,
    status: nullSamples.length === 0 ? "Passed" : "Warning",
    lastChecked: checkedAt,
    invalidSamples: nullSamples.slice(0, 5),
  });

  // 2. Duplicate row detection
  const seen = new Set<string>();
  const dupSamples: InvalidRecordSample[] = [];
  rows.forEach((row, idx) => {
    const serialized = JSON.stringify(row);
    if (seen.has(serialized)) {
      dupSamples.push({
        rowNumber: idx + 1,
        identifier: String(row[dataset.schema[0]?.name ?? "id"] ?? `row-${idx + 1}`),
        fieldValue: "Duplicate record",
        reason: "Exact duplicate row detected in dataset payload",
      });
    } else {
      seen.add(serialized);
    }
  });

  results.push({
    id: `qc-dup-${dataset.id}`,
    datasetId: dataset.id,
    datasetName: dataset.name,
    layer: dataset.layer,
    rule: "Duplicate Detection",
    ruleDescription: "Checks for repeated identical records in the dataset.",
    totalRecords: total,
    failedRecords: dupSamples.length,
    status: dupSamples.length === 0 ? "Passed" : "Failed",
    lastChecked: checkedAt,
    invalidSamples: dupSamples.slice(0, 5),
  });

  // 3. Email format validation if an email-like column exists
  const emailCol = dataset.schema.find((c) => c.name.toLowerCase().includes("email"));
  if (emailCol) {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    const emailSamples: InvalidRecordSample[] = [];
    rows.forEach((row, idx) => {
      const raw = row[emailCol.name];
      if (raw !== null && raw !== undefined && raw !== "" && !emailRegex.test(String(raw))) {
        emailSamples.push({
          rowNumber: idx + 1,
          identifier: String(row[dataset.schema[0]?.name ?? "id"] ?? `row-${idx + 1}`),
          fieldValue: String(raw),
          reason: `Invalid email syntax in column "${emailCol.name}"`,
        });
      }
    });

    results.push({
      id: `qc-email-${dataset.id}`,
      datasetId: dataset.id,
      datasetName: dataset.name,
      layer: dataset.layer,
      rule: "Email Format Validation",
      ruleDescription: `Validates email syntax for column "${emailCol.name}".`,
      totalRecords: total,
      failedRecords: emailSamples.length,
      status: emailSamples.length === 0 ? "Passed" : "Warning",
      lastChecked: checkedAt,
      invalidSamples: emailSamples.slice(0, 5),
    });
  }

  return results;
}
