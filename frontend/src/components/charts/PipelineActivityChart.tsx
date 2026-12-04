import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
export interface PipelineActivityPoint {
  day: string;
  successful: number;
  failed: number;
  recordsK: number;
}

export function PipelineActivityChart({
  data,
}: {
  data: PipelineActivityPoint[];
}) {
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid stroke="#E9E3DA" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="day"
            tick={{ fill: "#746C62", fontSize: 11 }}
            axisLine={{ stroke: "#E9E3DA" }}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "#746C62", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: "#FFF6EC" }}
            contentStyle={{
              backgroundColor: "#FFFDF8",
              borderColor: "#E9E3DA",
              borderRadius: "8px",
              fontSize: "12px",
              color: "#29251F",
            }}
          />
          <Bar
            dataKey="successful"
            name="Successful Runs"
            fill="#FF8A35"
            radius={[4, 4, 0, 0]}
            barSize={24}
          />
          <Bar
            dataKey="failed"
            name="Failed Runs"
            fill="#DC2626"
            radius={[4, 4, 0, 0]}
            barSize={24}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
