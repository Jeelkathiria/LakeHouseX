export interface ParsedFileResult {
  columns: string[];
  rows: Array<Record<string, string | number | boolean | null>>;
  totalRows: number;
}

function coerceCell(raw: string): string | number | boolean | null {
  const trimmed = raw.trim();
  if (trimmed === "" || trimmed.toLowerCase() === "null") return null;
  if (trimmed === "true") return true;
  if (trimmed === "false") return false;
  if (/^-?\d+(\.\d+)?$/.test(trimmed)) return Number(trimmed);
  return trimmed;
}

function splitCsvLine(line: string): string[] {
  const result: string[] = [];
  let current = "";
  let inQuotes = false;

  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      result.push(current);
      current = "";
    } else {
      current += ch;
    }
  }
  result.push(current);
  return result;
}

export async function parseUploadedFile(file: File): Promise<ParsedFileResult> {
  const text = await file.text();
  const lowerName = file.name.toLowerCase();

  if (lowerName.endsWith(".csv")) {
    const lines = text
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    if (lines.length === 0) {
      throw new Error("The uploaded CSV file is empty.");
    }
    const columns = splitCsvLine(lines[0]).map((c) => c.trim()).filter(Boolean);
    if (columns.length === 0) {
      throw new Error("Could not detect any header columns in the CSV file.");
    }

    const dataLines = lines.slice(1);
    const rows = dataLines.slice(0, 100).map((line) => {
      const cells = splitCsvLine(line);
      const record: Record<string, string | number | boolean | null> = {};
      columns.forEach((col, idx) => {
        record[col] = coerceCell(cells[idx] ?? "");
      });
      return record;
    });

    return {
      columns,
      rows,
      totalRows: dataLines.length,
    };
  }

  // JSON or NDJSON
  const trimmed = text.trim();
  if (!trimmed) {
    throw new Error("The uploaded JSON file is empty.");
  }

  let parsedArray: Array<Record<string, unknown>> = [];
  if (trimmed.startsWith("[")) {
    const parsed = JSON.parse(trimmed);
    if (!Array.isArray(parsed)) {
      throw new Error("JSON root must be an array of objects or NDJSON lines.");
    }
    parsedArray = parsed.filter(
      (item): item is Record<string, unknown> =>
        typeof item === "object" && item !== null && !Array.isArray(item),
    );
  } else if (trimmed.startsWith("{")) {
    const lines = trimmed.split(/\r?\n/).filter(Boolean);
    if (lines.length > 1) {
      parsedArray = lines.map((l) => JSON.parse(l) as Record<string, unknown>);
    } else {
      const single = JSON.parse(trimmed) as Record<string, unknown>;
      parsedArray = [single];
    }
  } else {
    throw new Error("Unsupported JSON structure.");
  }

  if (parsedArray.length === 0) {
    throw new Error("No JSON object records found in the uploaded file.");
  }

  const colSet = new Set<string>();
  parsedArray.slice(0, 50).forEach((obj) => {
    Object.keys(obj).forEach((k) => colSet.add(k));
  });
  const columns = Array.from(colSet);

  const rows = parsedArray.slice(0, 100).map((obj) => {
    const record: Record<string, string | number | boolean | null> = {};
    columns.forEach((col) => {
      const val = obj[col];
      if (
        val === null ||
        val === undefined ||
        typeof val === "string" ||
        typeof val === "number" ||
        typeof val === "boolean"
      ) {
        record[col] = val ?? null;
      } else {
        record[col] = JSON.stringify(val);
      }
    });
    return record;
  });

  return {
    columns,
    rows,
    totalRows: parsedArray.length,
  };
}
