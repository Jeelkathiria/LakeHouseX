import type { DataSourceItem, DatasetItem, LayerType, PipelineRun, QualityCheckResult } from "@/types/platform";

export type DateRangeOption = "7d" | "30d" | "90d";

export interface TimeSeriesPoint {
  date: string;
  recordsProcessed: number;
  datasetGrowthMb: number;
  successRate: number;
  qualityScore: number;
}

export function buildSourceDistribution(
  sources: DataSourceItem[],
): Array<{ name: string; records: number; share: number }> {
  if (sources.length === 0) return [];
  const totals: Record<string, number> = {};
  for (const s of sources) {
    totals[s.type] = (totals[s.type] ?? 0) + Math.max(1, s.totalRecords);
  }
  const grandTotal = Object.values(totals).reduce((a, b) => a + b, 0);
  return Object.entries(totals).map(([name, records]) => ({
    name,
    records,
    share: grandTotal > 0 ? Math.round((records / grandTotal) * 100) : 0,
  }));
}

export function buildLayerStorage(
  datasets: DatasetItem[],
): Array<{ layer: LayerType; datasets: number; storageMb: number; records: number }> {
  const layers: LayerType[] = ["Bronze", "Silver", "Gold"];
  return layers
    .map((layer) => {
      const items = datasets.filter((d) => d.layer === layer);
      return {
        layer,
        datasets: items.length,
        storageMb: Number(items.reduce((sum, d) => sum + d.sizeMb, 0).toFixed(2)),
        records: items.reduce((sum, d) => sum + d.recordCount, 0),
      };
    })
    .filter((item) => item.datasets > 0);
}

export function buildLiveAnalyticsSeries(
  datasets: DatasetItem[],
  runs: PipelineRun[],
  qualityChecks: QualityCheckResult[],
): TimeSeriesPoint[] {
  if (datasets.length === 0 && runs.length === 0) return [];

  const totalStorageMb = Number(datasets.reduce((s, d) => s + d.sizeMb, 0).toFixed(2));
  const totalChecked = qualityChecks.reduce((s, q) => s + q.totalRecords, 0);
  const totalFailed = qualityChecks.reduce((s, q) => s + q.failedRecords, 0);
  const qualityScore =
    totalChecked > 0
      ? Number((((totalChecked - totalFailed) / totalChecked) * 100).toFixed(2))
      : 100;

  if (runs.length === 0) {
    return [
      {
        date: "Current",
        recordsProcessed: datasets.reduce((s, d) => s + d.recordCount, 0),
        datasetGrowthMb: totalStorageMb,
        successRate: 100,
        qualityScore,
      },
    ];
  }

  return [...runs]
    .reverse()
    .map((run, idx) => ({
      date: run.id,
      recordsProcessed: run.recordsProcessed,
      datasetGrowthMb: Number(
        ((totalStorageMb * (idx + 1)) / Math.max(1, runs.length)).toFixed(2),
      ),
      successRate: run.status === "Successful" ? 100 : run.status === "Failed" ? 0 : 50,
      qualityScore,
    }));
}
