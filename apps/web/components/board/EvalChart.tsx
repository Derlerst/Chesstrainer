"use client";

import { Area, AreaChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Point = { ply: number; win: number; label: string };

export function EvalChart({ data, cursor, onSelect }: { data: Point[]; cursor: number; onSelect: (ply: number) => void }) {
  return (
    <div className="h-28 w-full">
      <ResponsiveContainer>
        <AreaChart
          data={data}
          margin={{ top: 4, right: 0, bottom: 0, left: 0 }}
          onClick={(e) => {
            const idx = (e as { activeTooltipIndex?: number | string } | null)?.activeTooltipIndex;
            if (idx !== undefined && idx !== null) onSelect(Number(idx));
          }}
        >
          <defs>
            <linearGradient id="evalFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="50%" stopColor="#e8e8e8" stopOpacity={0.85} />
              <stop offset="50%" stopColor="#e8e8e8" stopOpacity={0.85} />
            </linearGradient>
          </defs>
          <XAxis dataKey="ply" hide />
          <YAxis domain={[0, 100]} hide />
          <ReferenceLine y={50} stroke="hsl(222 12% 30%)" />
          <ReferenceLine x={cursor} stroke="hsl(152 55% 48%)" />
          <Tooltip
            cursor={{ stroke: "hsl(220 9% 60%)" }}
            contentStyle={{ background: "hsl(222 16% 11%)", border: "1px solid hsl(222 12% 20%)", fontSize: 12 }}
            formatter={(v: number) => [`${v.toFixed(0)}% białe`, "szansa"]}
            labelFormatter={(_, p) => (p?.[0]?.payload as Point | undefined)?.label ?? ""}
          />
          <Area type="monotone" dataKey="win" stroke="#cfcfcf" fill="url(#evalFill)" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
