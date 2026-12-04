import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TimeSeriesPoint } from "@/data/mockAnalytics";

const TOOLTIP_STYLE = {
  backgroundColor: "#FFFDF8",
  borderColor: "#E9E3DA",
  borderRadius: "8px",
  fontSize: "12px",
  color: "#29251F",
};

export function RecordsProcessedChart({ data }: { data: TimeSeriesPoint[] }) {
  return (
    <div className="h-60 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
          <defs>
            <linearGradient id="orangeAreaFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#FF8A35" stopOpacity={0.28} />
              <stop offset="95%" stopColor="#FF8A35" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#E9E3DA" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="date" tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Area
            type="monotone"
            dataKey="recordsProcessed"
            name="Records Processed"
            stroke="#F46B25"
            strokeWidth={2}
            fill="url(#orangeAreaFill)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DatasetGrowthChart({ data }: { data: TimeSeriesPoint[] }) {
  return (
    <div className="h-60 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid stroke="#E9E3DA" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="date" tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Bar
            dataKey="datasetGrowthMb"
            name="Lakehouse Volume (MB)"
            fill="#FF8A35"
            radius={[4, 4, 0, 0]}
            barSize={26}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function PipelineSuccessRateChart({ data }: { data: TimeSeriesPoint[] }) {
  return (
    <div className="h-60 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid stroke="#E9E3DA" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="date" tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis domain={[90, 100]} tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Line
            type="monotone"
            dataKey="successRate"
            name="Success Rate (%)"
            stroke="#228B44"
            strokeWidth={2.2}
            dot={{ r: 3.5, fill: "#228B44" }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function QualityTrendChart({ data }: { data: TimeSeriesPoint[] }) {
  return (
    <div className="h-60 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid stroke="#E9E3DA" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="date" tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis domain={[95, 100]} tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Line
            type="monotone"
            dataKey="qualityScore"
            name="Quality Score (%)"
            stroke="#F46B25"
            strokeWidth={2.2}
            dot={{ r: 3.5, fill: "#F46B25" }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

const SOURCE_PIE_COLORS = ["#F46B25", "#FF8A35", "#E5C199"];

export function SourceDistributionChart({
  data,
}: {
  data: Array<{ name: string; records: number; share: number }>;
}) {
  return (
    <div className="flex h-60 flex-col items-center justify-center gap-3 sm:flex-row">
      <div className="h-48 w-48 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="records"
              nameKey="name"
              innerRadius={48}
              outerRadius={76}
              paddingAngle={3}
            >
              {data.map((entry, idx) => (
                <Cell key={entry.name} fill={SOURCE_PIE_COLORS[idx % SOURCE_PIE_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip contentStyle={TOOLTIP_STYLE} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="space-y-2.5 text-xs">
        {data.map((item, idx) => (
          <div key={item.name} className="flex items-center gap-2.5">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: SOURCE_PIE_COLORS[idx % SOURCE_PIE_COLORS.length] }}
            />
            <span className="font-medium text-foreground">{item.name}</span>
            <span className="font-mono text-muted-foreground">({item.share}%)</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function LayerStorageChart({
  data,
}: {
  data: Array<{ layer: string; storageMb: number; datasets: number }>;
}) {
  return (
    <div className="h-60 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 6, right: 20, left: 6, bottom: 0 }}>
          <CartesianGrid stroke="#E9E3DA" strokeDasharray="3 3" horizontal={false} />
          <XAxis type="number" tick={{ fill: "#746C62", fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey="layer" tick={{ fill: "#29251F", fontSize: 12 }} axisLine={false} tickLine={false} width={58} />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Bar
            dataKey="storageMb"
            name="Storage (MB)"
            fill="#F46B25"
            radius={[0, 4, 4, 0]}
            barSize={22}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
