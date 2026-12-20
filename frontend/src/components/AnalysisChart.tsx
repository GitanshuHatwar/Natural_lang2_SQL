import { useEffect, useMemo, useState } from "react";
import type { Cell } from "../lib/types";
import { Card } from "./ui";

type ChartKind = "bar" | "pie" | "scatter";
type Props = { columns: string[]; rows: Cell[][] };
type Point = { label: string; value: number; x: number; y: number };

function numeric(value: Cell): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function RadioGroup({ label, value, choices, onChange }: { label: string; value: string; choices: string[]; onChange: (value: string) => void }): JSX.Element {
  return <fieldset><legend className="mb-1 text-[10px] uppercase tracking-wide text-dim">{label}</legend><div className="flex flex-wrap gap-x-3 gap-y-1">{choices.map((choice) => <label key={choice} className="inline-flex items-center gap-1.5 text-xs text-muted"><input type="radio" name={label} checked={value === choice} onChange={() => onChange(choice)} className="accent-accent" />{choice}</label>)}</div></fieldset>;
}

function BarChart({ points }: { points: Point[] }): JSX.Element {
  const highest = Math.max(...points.map((point) => point.value), 1);
  return <svg viewBox="0 0 640 270" className="h-64 w-full" role="img" aria-label="Bar chart">
    <line x1="42" x2="620" y1="224" y2="224" stroke="#3a3a3a" />
    {points.map((point, index) => {
      const width = 520 / Math.max(points.length, 1); const height = (point.value / highest) * 170; const x = 55 + index * width;
      return <g key={`${point.label}-${index}`}><rect x={x} y={224 - height} width={Math.max(width - 12, 12)} height={height} rx="3" fill="#006239"><title>{`${point.label}: ${point.value}`}</title></rect><text x={x + Math.max(width - 12, 12) / 2} y="242" textAnchor="middle" fill="#a0a0a0" fontSize="10">{point.label.slice(0, 12)}</text><text x={x + Math.max(width - 12, 12) / 2} y={Math.max(18, 216 - height)} textAnchor="middle" fill="#ededed" fontSize="10">{point.value}</text></g>;
    })}
    <text x="42" y="18" fill="#a0a0a0" fontSize="10">max {highest}</text>
  </svg>;
}

function PieChart({ points }: { points: Point[] }): JSX.Element {
  const total = points.reduce((sum, point) => sum + point.value, 0) || 1;
  let start = 0;
  const colors = ["#3ecf8e", "#57a5ff", "#f5a623", "#b17cff", "#e878a0", "#7acb8d", "#d1a85d", "#8ab4d8"];
  return <div className="flex flex-col items-center gap-3 sm:flex-row"><svg viewBox="0 0 240 240" className="h-56 w-56 shrink-0" role="img" aria-label="Pie chart">{points.map((point, index) => { const fraction = point.value / total; const end = start + fraction * Math.PI * 2; const large = end - start > Math.PI ? 1 : 0; const x1 = 120 + 90 * Math.cos(start); const y1 = 120 + 90 * Math.sin(start); const x2 = 120 + 90 * Math.cos(end); const y2 = 120 + 90 * Math.sin(end); const path = fraction >= .999 ? "M 120 30 A 90 90 0 1 1 119.99 30 Z" : `M 120 120 L ${x1} ${y1} A 90 90 0 ${large} 1 ${x2} ${y2} Z`; start = end; return <path key={`${point.label}-${index}`} d={path} fill={colors[index % colors.length]}><title>{`${point.label}: ${point.value}`}</title></path>; })}</svg><div className="grid gap-1 text-xs">{points.map((point, index) => <div key={`${point.label}-${index}`} className="flex items-center gap-2 text-muted"><i className="size-2 rounded-full" style={{ backgroundColor: colors[index % colors.length] }} />{point.label}: {point.value}</div>)}</div></div>;
}

function ScatterChart({ points }: { points: Point[] }): JSX.Element {
  const minX = Math.min(...points.map((point) => point.x)); const maxX = Math.max(...points.map((point) => point.x)); const minY = Math.min(...points.map((point) => point.y)); const maxY = Math.max(...points.map((point) => point.y));
  const scale = (value: number, min: number, max: number, size: number) => max === min ? size / 2 : ((value - min) / (max - min)) * size;
  return <svg viewBox="0 0 640 270" className="h-64 w-full" role="img" aria-label="Scatter plot"><line x1="48" x2="620" y1="224" y2="224" stroke="#3a3a3a" /><line x1="48" x2="48" y1="24" y2="224" stroke="#3a3a3a" />{points.map((point, index) => <circle key={`${point.label}-${index}`} cx={48 + scale(point.x, minX, maxX, 572)} cy={224 - scale(point.y, minY, maxY, 200)} r="5" fill="#3ecf8e"><title>{`${point.label}: ${point.x}, ${point.y}`}</title></circle>)}<text x="48" y="246" fill="#a0a0a0" fontSize="10">{minX}</text><text x="590" y="246" fill="#a0a0a0" fontSize="10">{maxX}</text><text x="12" y="224" fill="#a0a0a0" fontSize="10">{minY}</text><text x="12" y="32" fill="#a0a0a0" fontSize="10">{maxY}</text></svg>;
}

export function AnalysisChart({ columns, rows }: Props): JSX.Element {
  const numericColumns = useMemo(() => columns.filter((_, index) => rows.some((row) => numeric(row[index]) !== null)), [columns, rows]);
  const [labelColumn, setLabelColumn] = useState(columns[0] ?? "");
  const [valueColumn, setValueColumn] = useState(numericColumns[0] ?? columns[1] ?? columns[0] ?? "");
  const [kind, setKind] = useState<ChartKind>("bar");
  useEffect(() => { setLabelColumn(columns[0] ?? ""); setValueColumn(numericColumns[0] ?? columns[1] ?? columns[0] ?? ""); }, [columns, numericColumns]);
  const labelIndex = columns.indexOf(labelColumn); const valueIndex = columns.indexOf(valueColumn);
  const points = rows.slice(0, 12).flatMap((row, index) => { const amount = numeric(row[valueIndex]); return amount === null ? [] : [{ label: row[labelIndex] === null ? `Row ${index + 1}` : String(row[labelIndex]), value: amount, x: numeric(row[labelIndex]) ?? index + 1, y: amount }]; });
  const canScatter = numericColumns.includes(labelColumn) && numericColumns.includes(valueColumn);
  const effectiveKind = kind === "scatter" && !canScatter ? "bar" : kind;
  return <Card className="mt-3 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="font-semibold">Visual analysis</h3><p className="mt-1 text-xs text-muted">Choose attributes to plot the first 12 returned rows.</p></div><RadioGroup label="Chart" value={kind} choices={canScatter ? ["bar", "pie", "scatter"] : ["bar", "pie"]} onChange={(value) => setKind(value as ChartKind)} /></div>
    <div className="mt-4 grid gap-3 border-y border-border py-3 sm:grid-cols-2"><RadioGroup label="Label attribute" value={labelColumn} choices={columns} onChange={setLabelColumn} /><RadioGroup label="Value attribute" value={valueColumn} choices={numericColumns} onChange={setValueColumn} /></div>
    {points.length === 0 ? <p className="py-8 text-center text-muted">Choose a numeric value attribute to create a chart.</p> : effectiveKind === "pie" ? <PieChart points={points} /> : effectiveKind === "scatter" ? <ScatterChart points={points} /> : <BarChart points={points} />}
  </Card>;
}
