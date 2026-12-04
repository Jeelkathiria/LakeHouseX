import * as React from "react";
import { useState } from "react";
import { CheckCircle2, Clock, Database, Play, TerminalSquare, XCircle } from "lucide-react";
import { EmptyState } from "@/components/common/EmptyState";
import { PageHeader } from "@/components/common/PageHeader";
import { Pagination } from "@/components/common/Pagination";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs } from "@/components/ui/tabs";
import { executeWorkspaceSql, type MockSqlResult } from "@/data/mockSql";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import type { SqlHistoryItem } from "@/types/platform";

const SQL_KEYWORDS = new Set([
  "SELECT",
  "FROM",
  "WHERE",
  "GROUP",
  "BY",
  "ORDER",
  "LIMIT",
  "COUNT",
  "AS",
  "AND",
  "OR",
  "DESC",
  "ASC",
  "JOIN",
  "ON",
]);

function highlightSqlTokens(sql: string): React.ReactNode[] {
  return sql.split(/(\s+|[,();]+)/).map((token, idx) => {
    const upper = token.toUpperCase();
    if (SQL_KEYWORDS.has(upper)) {
      return (
        <span key={idx} className="font-semibold text-[#C94D12]">
          {token}
        </span>
      );
    }
    if (/^\d+$/.test(token)) {
      return (
        <span key={idx} className="text-[#9A5218]">
          {token}
        </span>
      );
    }
    if (/^'.*'$/.test(token)) {
      return (
        <span key={idx} className="text-[#1E6B36]">
          {token}
        </span>
      );
    }
    return <span key={idx}>{token}</span>;
  });
}

export function SQLWorkspacePage() {
  const { datasets } = useWorkspaceState();
  const { showToast } = useToast();

  const [query, setQuery] = useState("");
  const [result, setResult] = useState<MockSqlResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [history, setHistory] = useState<SqlHistoryItem[]>([]);
  const [bottomTab, setBottomTab] = useState<"results" | "history">("results");
  const [resultPage, setResultPage] = useState(1);
  const [expandedDatasetId, setExpandedDatasetId] = useState<string>(
    datasets[0]?.id ?? "",
  );

  const handleRunQuery = (sqlOverride?: string) => {
    const sqlToRun = sqlOverride ?? query;
    try {
      const res = executeWorkspaceSql(sqlToRun, datasets);
      setResult(res);
      setErrorMsg(null);
      setBottomTab("results");
      setResultPage(1);
      setHistory((prev) => [
        {
          id: `sql-h-${Date.now()}`,
          query: sqlToRun.trim(),
          executedAt: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          durationMs: res.durationMs,
          rowCount: res.rows.length,
          status: "Success",
        },
        ...prev,
      ]);
      showToast({
        title: "Query executed",
        description: `${res.rows.length} rows returned in ${res.durationMs}ms.`,
        tone: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to run SQL query.";
      setErrorMsg(msg);
      if (sqlToRun.trim()) {
        setHistory((prev) => [
          {
            id: `sql-h-${Date.now()}`,
            query: sqlToRun.trim(),
            executedAt: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
            durationMs: 1,
            rowCount: 0,
            status: "Error",
          },
          ...prev,
        ]);
      }
    }
  };

  const pageSize = 6;
  const pagedRows = result
    ? result.rows.slice((resultPage - 1) * pageSize, resultPage * pageSize)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="SQL Workspace"
        subtitle="Explore and query your lakehouse datasets."
        actions={
          <Badge variant="cream" className="font-mono text-[11px]">
            Workspace Query Engine
          </Badge>
        }
      />

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Schema Explorer */}
        <aside className="rounded-lg border border-border bg-card p-4 lg:col-span-4 xl:col-span-3">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-primary-deep" />
              <h2 className="text-xs font-semibold uppercase tracking-wider text-foreground">
                Schema Explorer
              </h2>
            </div>
            <span className="font-mono text-[10px] text-muted-foreground">
              {datasets.length} tables
            </span>
          </div>

          {datasets.length === 0 ? (
            <p className="py-8 text-center text-xs text-muted-foreground">
              No datasets in catalog yet. Upload a CSV or JSON file and ingest it first.
            </p>
          ) : (
            <div className="mt-3 max-h-[520px] space-y-2 overflow-y-auto pr-1">
              {datasets.map((ds) => {
                const isOpen = ds.id === expandedDatasetId;
                return (
                  <div
                    key={ds.id}
                    className="rounded-md border border-border bg-background"
                  >
                    <button
                      type="button"
                      onClick={() => setExpandedDatasetId(isOpen ? "" : ds.id)}
                      className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs hover:bg-surface cursor-pointer"
                    >
                      <span className="truncate font-mono font-medium text-foreground">
                        {ds.name}
                      </span>
                      <StatusBadge status={ds.layer} />
                    </button>

                    {isOpen && (
                      <div className="border-t border-border bg-surface/60 px-3 py-2 space-y-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            const nextSql = `SELECT * FROM ${ds.name} LIMIT 10;`;
                            setQuery(nextSql);
                          }}
                          className="text-[11px] font-medium text-primary-deep hover:underline cursor-pointer"
                        >
                          Load SELECT * query
                        </button>
                        <ul className="space-y-1 pt-1">
                          {ds.schema.map((col) => (
                            <li
                              key={col.name}
                              className="flex items-center justify-between font-mono text-[11px]"
                            >
                              <span className="text-foreground">{col.name}</span>
                              <span className="text-muted-foreground">{col.type}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </aside>

        {/* Editor & Results */}
        <div className="space-y-4 lg:col-span-8 xl:col-span-9">
          {datasets.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                Quick Queries:
              </span>
              {datasets.slice(0, 3).map((ds) => {
                const sql = `SELECT * FROM ${ds.name} LIMIT 10;`;
                return (
                  <button
                    key={ds.id}
                    type="button"
                    onClick={() => {
                      setQuery(sql);
                      handleRunQuery(sql);
                    }}
                    className="rounded-md border border-border bg-card px-2.5 py-1 font-mono text-xs font-medium text-foreground transition-colors hover:border-[#FF8A35] hover:bg-secondary/60 cursor-pointer"
                  >
                    SELECT * FROM {ds.name}
                  </button>
                );
              })}
            </div>
          )}

          {/* SQL Editor Box */}
          <div className="overflow-hidden rounded-lg border border-border bg-card">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface px-4 py-2.5">
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <TerminalSquare className="h-4 w-4 text-primary-deep" />
                <span className="font-mono font-medium text-foreground">query_tab_1.sql</span>
              </div>
              <Button type="button" variant="primary" size="sm" onClick={() => handleRunQuery()}>
                <Play className="h-3.5 w-3.5" />
                <span>Run Query</span>
              </Button>
            </div>

            <div className="grid divide-y divide-border md:grid-cols-2 md:divide-x md:divide-y-0">
              <div className="p-3">
                <label htmlFor="sql-editor" className="sr-only">
                  SQL Query Editor
                </label>
                <textarea
                  id="sql-editor"
                  rows={6}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  spellCheck={false}
                  className="w-full resize-y bg-transparent font-mono text-xs leading-relaxed text-foreground placeholder:text-muted-foreground/70 focus:outline-none"
                  placeholder="Write a SQL query (e.g., SELECT * FROM <table_name> LIMIT 10;)"
                />
              </div>
              <div className="bg-surface/60 p-3">
                <p className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  Syntax Highlighted Preview
                </p>
                <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-foreground">
                  {query ? (
                    highlightSqlTokens(query)
                  ) : (
                    <span className="text-muted-foreground/60">-- Query preview appears here</span>
                  )}
                </pre>
              </div>
            </div>

            {/* Execution Status Strip */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-surface px-4 py-2 text-xs">
              {errorMsg ? (
                <span className="inline-flex items-center gap-1.5 text-[#B91C1C]">
                  <XCircle className="h-3.5 w-3.5" />
                  {errorMsg}
                </span>
              ) : result ? (
                <span className="inline-flex items-center gap-1.5 text-[#1E6B36]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {result.message}
                </span>
              ) : (
                <span className="text-muted-foreground">Ready to execute</span>
              )}

              {result && !errorMsg && (
                <span className="inline-flex items-center gap-1 font-mono text-[11px] text-muted-foreground">
                  <Clock className="h-3 w-3" />
                  Execution time: {result.durationMs}ms
                </span>
              )}
            </div>
          </div>

          <Tabs
            activeTab={bottomTab}
            onChange={setBottomTab}
            items={[
              { id: "results", label: "Results Table", count: result?.rows.length ?? 0 },
              { id: "history", label: "Query History", count: history.length },
            ]}
          />

          {bottomTab === "results" &&
            (result ? (
              <div className="overflow-hidden rounded-lg border border-border bg-card">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-surface text-muted-foreground">
                      <tr>
                        {result.columns.map((col) => (
                          <th key={col} className="px-4 py-2.5 font-mono font-medium whitespace-nowrap">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/80 font-mono text-[11px]">
                      {pagedRows.map((row, idx) => (
                        <tr key={idx} className="hover:bg-surface/60">
                          {result.columns.map((col) => (
                            <td key={col} className="px-4 py-2.5 whitespace-nowrap text-foreground">
                              {row[col] === null || row[col] === undefined ? (
                                <span className="italic text-muted-foreground">NULL</span>
                              ) : (
                                String(row[col])
                              )}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {result.rows.length > pageSize && (
                  <Pagination
                    currentPage={resultPage}
                    totalItems={result.rows.length}
                    pageSize={pageSize}
                    onPageChange={setResultPage}
                  />
                )}
              </div>
            ) : (
              <EmptyState
                icon={TerminalSquare}
                title="No query results yet"
                description="Write a SELECT query above or pick a dataset from the Schema Explorer and click Run Query."
              />
            ))}

          {bottomTab === "history" &&
            (history.length > 0 ? (
              <div className="overflow-hidden rounded-lg border border-border bg-card divide-y divide-border">
                {history.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs hover:bg-surface/60"
                  >
                    <button
                      type="button"
                      onClick={() => setQuery(item.query)}
                      className="min-w-0 flex-1 text-left font-mono text-foreground hover:text-primary-deep cursor-pointer truncate"
                    >
                      {item.query}
                    </button>
                    <div className="flex items-center gap-3 shrink-0 font-mono text-[11px] text-muted-foreground">
                      <span>{item.rowCount} rows</span>
                      <span>{item.durationMs}ms</span>
                      <span>{item.executedAt}</span>
                      <StatusBadge
                        status={item.status === "Success" ? "Successful" : "Failed"}
                      />
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={Clock}
                title="No query history yet"
                description="Queries executed during this session will appear here."
              />
            ))}
        </div>
      </div>
    </div>
  );
}
