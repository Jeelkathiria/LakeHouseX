import type { DatasetItem } from "@/types/platform";

export interface MockSqlResult {
  columns: string[];
  rows: Array<Record<string, string | number | boolean | null>>;
  durationMs: number;
  message: string;
}

/**
 * Evaluates basic SQL queries strictly over live workspace datasets (no hardcoded fallback tables).
 */
export function executeWorkspaceSql(rawSql: string, datasets: DatasetItem[]): MockSqlResult {
  const normalized = rawSql.trim().replace(/;+\s*$/, "");
  const lower = normalized.toLowerCase();
  const start = performance.now();

  if (!lower) {
    throw new Error("Enter a SQL query before running.");
  }

  if (datasets.length === 0) {
    throw new Error("No datasets in workspace yet. Upload or ingest a dataset first.");
  }

  // SELECT <col>, COUNT(*) FROM <table> GROUP BY <col>
  const groupMatch = normalized.match(
    /select\s+([a-z0-9_]+)\s*,\s*count\(\*\)\s*(?:as\s+\w+\s*)?from\s+([a-z0-9_.]+)\s+group\s+by\s+([a-z0-9_]+)/i,
  );
  if (groupMatch) {
    const groupCol = groupMatch[1];
    const tableName = groupMatch[2].split(".").pop() ?? "";
    const matched = datasets.find((d) => d.name.toLowerCase() === tableName.toLowerCase());
    if (!matched) {
      throw new Error(`Table "${groupMatch[2]}" not found in workspace catalog.`);
    }
    const colExists = matched.schema.some((s) => s.name.toLowerCase() === groupCol.toLowerCase());
    if (!colExists) {
      throw new Error(`Column "${groupCol}" does not exist on "${matched.name}".`);
    }

    const counts = new Map<string, number>();
    for (const row of matched.sampleRecords) {
      const key = row[groupCol] === null || row[groupCol] === undefined ? "NULL" : String(row[groupCol]);
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }

    const rows = Array.from(counts.entries()).map(([val, count]) => ({
      [groupCol]: val,
      count,
    }));

    return {
      columns: [groupCol, "count"],
      rows,
      durationMs: Math.max(1, Math.round(performance.now() - start)),
      message: `Returned ${rows.length} grouped rows from ${matched.layer.toLowerCase()}.${matched.name}`,
    };
  }

  // SELECT COUNT(*) FROM <table>
  const countMatch = normalized.match(
    /select\s+count\(\*\)\s*(?:as\s+\w+\s*)?from\s+([a-z0-9_.]+)/i,
  );
  if (countMatch) {
    const targetName = countMatch[1].split(".").pop() ?? "";
    const matched = datasets.find((d) => d.name.toLowerCase() === targetName.toLowerCase());
    if (!matched) {
      throw new Error(`Table "${countMatch[1]}" not found in workspace catalog.`);
    }
    return {
      columns: ["total_count"],
      rows: [{ total_count: matched.recordCount }],
      durationMs: Math.max(1, Math.round(performance.now() - start)),
      message: `Counted ${matched.recordCount.toLocaleString()} records in ${matched.layer.toLowerCase()}.${matched.name}`,
    };
  }

  // SELECT <cols> FROM <table> [LIMIT N]
  const selectMatch = normalized.match(
    /select\s+(.+?)\s+from\s+([a-z0-9_.]+)(?:\s+limit\s+(\d+))?/i,
  );
  if (selectMatch) {
    const rawCols = selectMatch[1].trim();
    const targetName = selectMatch[2].split(".").pop() ?? "";
    const limit = selectMatch[3] ? Math.min(Number(selectMatch[3]), 100) : 25;

    const matched = datasets.find((d) => d.name.toLowerCase() === targetName.toLowerCase());
    if (!matched) {
      throw new Error(`Table "${selectMatch[2]}" not found in workspace catalog.`);
    }

    const availableCols = matched.schema.map((s) => s.name);
    const requestedCols =
      rawCols === "*"
        ? availableCols
        : rawCols
            .split(",")
            .map((c) => c.trim())
            .filter((c) => availableCols.includes(c));

    if (rawCols !== "*" && requestedCols.length === 0) {
      throw new Error(`None of the requested columns exist on "${matched.name}".`);
    }

    const colsToUse = requestedCols.length > 0 ? requestedCols : availableCols;
    const rows = matched.sampleRecords.slice(0, limit).map((row) => {
      const projected: Record<string, string | number | boolean | null> = {};
      for (const col of colsToUse) {
        projected[col] = row[col] ?? null;
      }
      return projected;
    });

    return {
      columns: colsToUse,
      rows,
      durationMs: Math.max(1, Math.round(performance.now() - start)),
      message: `Returned ${rows.length} rows from ${matched.layer.toLowerCase()}.${matched.name}`,
    };
  }

  throw new Error(
    "Supported syntax: SELECT * FROM <table> [LIMIT n], SELECT COUNT(*) FROM <table>, or SELECT <col>, COUNT(*) FROM <table> GROUP BY <col>.",
  );
}
