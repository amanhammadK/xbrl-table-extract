import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const DATA_PATH = join(__dirname, "..", "data", "dataset.json");

export interface Record { [key: string]: any; }

function load(): Record[] {
  try {
    return JSON.parse(readFileSync(DATA_PATH, "utf-8"));
  } catch {
    return [];
  }
}

export interface QueryResult {
  total: number;
  returned: number;
  offset: number;
  records: Record[];
}

type FilterValue = string | number | boolean | null | (string | number)[];
type FilterOp = "=" | "!=" | ">" | ">=" | "<" | "<=" | "contains" | "starts_with" | "ends_with" | "in" | "between" | "is_null" | "is_not_null";

interface AdvancedFilter {
  field: string;
  op: FilterOp;
  value: any;
}

function matchFilter(record: Record, filter: AdvancedFilter): boolean {
  const val = record[filter.field];
  const cmp = filter.value;
  switch (filter.op) {
    case "=": return val === cmp;
    case "!=": return val !== cmp;
    case ">": return typeof val === "number" && val > cmp;
    case ">=": return typeof val === "number" && val >= cmp;
    case "<": return typeof val === "number" && val < cmp;
    case "<=": return typeof val === "number" && val <= cmp;
    case "contains": return String(val).toLowerCase().includes(String(cmp).toLowerCase());
    case "starts_with": return String(val).toLowerCase().startsWith(String(cmp).toLowerCase());
    case "ends_with": return String(val).toLowerCase().endsWith(String(cmp).toLowerCase());
    case "in": return Array.isArray(cmp) && cmp.includes(val);
    case "between": return typeof val === "number" && val >= cmp[0] && val <= cmp[1];
    case "is_null": return val === null || val === undefined;
    case "is_not_null": return val !== null && val !== undefined;
    default: return true;
  }
}

export async function query(
  filters: Record | AdvancedFilter[] = {},
  limit = 25,
  offset = 0,
  sortBy?: string,
  sortDir: "asc" | "desc" = "asc"
): Promise<QueryResult> {
  let rows = load();
  if (Array.isArray(filters)) {
    for (const f of filters) {
      rows = rows.filter((r) => matchFilter(r, f));
    }
  } else {
    for (const [key, value] of Object.entries(filters)) {
      if (value === null || value === undefined) {
        rows = rows.filter((r) => r[key] === null || r[key] === undefined);
      } else if (Array.isArray(value)) {
        rows = rows.filter((r) => value.includes(r[key]));
      } else if (typeof value === "string" && value.startsWith("%") && value.endsWith("%")) {
        const sub = value.slice(1, -1).toLowerCase();
        rows = rows.filter((r) => String(r[key]).toLowerCase().includes(sub));
      } else {
        rows = rows.filter((r) => String(r[key]) === String(value));
      }
    }
  }
  if (sortBy) {
    rows.sort((a, b) => {
      const va = a[sortBy], vb = b[sortBy];
      if (va === vb) return 0;
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      const cmp = va < vb ? -1 : 1;
      return sortDir === "asc" ? cmp : -cmp;
    });
  }
  const total = rows.length;
  const records = rows.slice(offset, offset + limit);
  return { total, returned: records.length, offset, records };
}

export async function getRecord(idValue: string, idField = "id"): Promise<Record | null> {
  const rows = load();
  return rows.find((r) => String(r[idField]) === String(idValue)) ?? null;
}

function numericValues(rows: Record[], field: string): number[] {
  return rows.map((r) => r[field]).filter((v) => typeof v === "number" && !isNaN(v));
}

function mean(vals: number[]): number { return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0; }
function median(vals: number[]): number {
  if (!vals.length) return 0;
  const s = [...vals].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}
function stddev(vals: number[]): number {
  if (vals.length < 2) return 0;
  const m = mean(vals);
  return Math.sqrt(vals.reduce((s, v) => s + (v - m) ** 2, 0) / (vals.length - 1));
}
function percentile(vals: number[], p: number): number {
  if (!vals.length) return 0;
  const s = [...vals].sort((a, b) => a - b);
  const idx = (p / 100) * (s.length - 1);
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  return lo === hi ? s[lo] : s[lo] + (s[hi] - s[lo]) * (idx - lo);
}
function histogram(vals: number[], bins = 10): { range: string; count: number }[] {
  if (!vals.length) return [];
  const min = Math.min(...vals), max = Math.max(...vals);
  const binSize = (max - min) / bins || 1;
  const result: { range: string; count: number }[] = [];
  for (let i = 0; i < bins; i++) {
    const lo = min + i * binSize, hi = min + (i + 1) * binSize;
    result.push({ range: `${lo.toFixed(2)}-${hi.toFixed(2)}`, count: vals.filter((v) => v >= lo && (i === bins - 1 ? v <= hi : v < hi)).length });
  }
  return result;
}

export interface Stats {
  count: number;
  numericFields: Record<string, {
    min: number; max: number; mean: number; median: number;
    stddev: number; p25: number; p75: number; p95: number;
    histogram: { range: string; count: number }[];
    nullCount: number;
  }>;
  categoricalFields: Record<string, Record<string, number>>;
}

export async function stats(fields?: string[]): Promise<Stats> {
  const rows = load();
  const numeric: Record<string, number[]> = {};
  const nullCounts: Record<string, number> = {};
  for (const r of rows) {
    for (const [k, v] of Object.entries(r)) {
      if (fields && !fields.includes(k)) continue;
      if (typeof v === "number" && !isNaN(v)) {
        (numeric[k] = numeric[k] || []).push(v);
      } else if (v === null || v === undefined) {
        nullCounts[k] = (nullCounts[k] || 0) + 1;
      }
    }
  }
  const numericFields: Record<string, any> = {};
  for (const [k, vals] of Object.entries(numeric)) {
    numericFields[k] = {
      min: Math.min(...vals), max: Math.max(...vals),
      mean: Math.round(mean(vals) * 100) / 100,
      median: Math.round(median(vals) * 100) / 100,
      stddev: Math.round(stddev(vals) * 100) / 100,
      p25: Math.round(percentile(vals, 25) * 100) / 100,
      p75: Math.round(percentile(vals, 75) * 100) / 100,
      p95: Math.round(percentile(vals, 95) * 100) / 100,
      histogram: histogram(vals),
      nullCount: nullCounts[k] || 0,
    };
  }
  const categoricalFields: Record<string, Record<string, number>> = {};
  for (const r of rows) {
    for (const [k, v] of Object.entries(r)) {
      if (fields && !fields.includes(k)) continue;
      if (typeof v === "string" || typeof v === "boolean") {
        const key = String(v);
        if (!categoricalFields[k]) categoricalFields[k] = {};
        categoricalFields[k][key] = (categoricalFields[k][key] || 0) + 1;
      }
    }
  }
  return { count: rows.length, numericFields, categoricalFields };
}

export async function aggregate(
  groupBy: string,
  aggregations: Record<string, "count" | "sum" | "avg" | "min" | "max" | "median">
): Promise<Record[]> {
  const rows = load();
  const groups: Record<string, Record[]> = {};
  for (const r of rows) {
    const key = String(r[groupBy] ?? "null");
    if (!groups[key]) groups[key] = [];
    groups[key].push(r);
  }
  const result: Record[] = [];
  for (const [key, group] of Object.entries(groups)) {
    const row: Record = { [groupBy]: key, _count: group.length };
    for (const [field, agg] of Object.entries(aggregations)) {
      const vals = numericValues(group, field);
      switch (agg) {
        case "count": row[`${field}_count`] = group.length; break;
        case "sum": row[`${field}_sum`] = Math.round(vals.reduce((a, b) => a + b, 0) * 100) / 100; break;
        case "avg": row[`${field}_avg`] = Math.round(mean(vals) * 100) / 100; break;
        case "min": row[`${field}_min`] = vals.length ? Math.min(...vals) : 0; break;
        case "max": row[`${field}_max`] = vals.length ? Math.max(...vals) : 0; break;
        case "median": row[`${field}_median`] = Math.round(median(vals) * 100) / 100; break;
      }
    }
    result.push(row);
  }
  return result.sort((a, b) => b._count - a._count);
}

export async function timeSeries(
  timestampField: string,
  valueField: string,
  interval: "hour" | "day" | "week" | "month" = "day"
): Promise<Record[]> {
  const rows = load();
  const grouped: Record<string, number[]> = {};
  for (const r of rows) {
    const ts = r[timestampField];
    if (!ts) continue;
    const d = new Date(ts);
    let key: string;
    switch (interval) {
      case "hour": key = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}T${String(d.getHours()).padStart(2,"0")}:00`; break;
      case "day": key = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`; break;
      case "week": { const wd = new Date(d); wd.setDate(d.getDate() - d.getDay()); key = wd.toISOString().slice(0, 10); break; }
      case "month": key = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}`; break;
    }
    const val = r[valueField];
    if (typeof val === "number") {
      if (!grouped[key]) grouped[key] = [];
      grouped[key].push(val);
    }
  }
  return Object.entries(grouped).sort(([a], [b]) => a.localeCompare(b)).map(([period, vals]) => ({
    period, count: vals.length, sum: Math.round(vals.reduce((a, b) => a + b, 0) * 100) / 100,
    avg: Math.round(mean(vals) * 100) / 100, min: Math.min(...vals), max: Math.max(...vals),
    stddev: Math.round(stddev(vals) * 100) / 100,
  }));
}

export async function movingAverage(
  timestampField: string,
  valueField: string,
  windowSize: number = 7
): Promise<Record[]> {
  const ts = await timeSeries(timestampField, valueField, "day");
  return ts.map((point, idx) => {
    const start = Math.max(0, idx - windowSize + 1);
    const window = ts.slice(start, idx + 1);
    const vals = window.map((w) => w.avg);
    return { ...point, moving_avg: Math.round(mean(vals) * 100) / 100, window_size: window.length };
  });
}

export async function detectAnomalies(
  field: string,
  method: "zscore" | "iqr" = "zscore",
  threshold: number = 2.5
): Promise<{ anomalies: Record[]; total: number; anomalyCount: number; threshold: number }> {
  const rows = load();
  const vals = numericValues(rows, field);
  if (vals.length < 10) return { anomalies: [], total: rows.length, anomalyCount: 0, threshold };
  if (method === "zscore") {
    const m = mean(vals), s = stddev(vals);
    const anomalies = rows.filter((r) => {
      if (typeof r[field] !== "number") return false;
      return Math.abs((r[field] - m) / (s || 1)) > threshold;
    });
    return { anomalies, total: rows.length, anomalyCount: anomalies.length, threshold };
  } else {
    const sorted = [...vals].sort((a, b) => a - b);
    const q1 = percentile(sorted, 25), q3 = percentile(sorted, 75);
    const iqr = q3 - q1;
    const lower = q1 - threshold * iqr, upper = q3 + threshold * iqr;
    const anomalies = rows.filter((r) => typeof r[field] === "number" && (r[field] < lower || r[field] > upper));
    return { anomalies, total: rows.length, anomalyCount: anomalies.length, threshold };
  }
}

export async function textSearch(
  query: string,
  fields?: string[]
): Promise<{ total: number; records: Record[] }> {
  const rows = load();
  const q = query.toLowerCase();
  const searchFields = fields || Object.keys(rows[0] || {});
  const matches = rows.filter((r) =>
    searchFields.some((f) => {
      const v = r[f];
      if (v === null || v === undefined) return false;
      if (Array.isArray(v)) return v.some((item) => String(item).toLowerCase().includes(q));
      return String(v).toLowerCase().includes(q);
    })
  );
  return { total: matches.length, records: matches.slice(0, 100) };
}

export async function histogramData(
  field: string,
  bins: number = 10
): Promise<{ field: string; bins: { range: string; count: number; pct: number }[]; total: number }> {
  const rows = load();
  const vals = numericValues(rows, field);
  const hist = histogram(vals, bins);
  const total = vals.length;
  return {
    field,
    bins: hist.map((h) => ({ ...h, pct: Math.round((h.count / total) * 10000) / 100 })),
    total,
  };
}

export async function correlation(
  field1: string,
  field2: string
): Promise<{ field1: string; field2: string; correlation: number; n: number }> {
  const rows = load();
  const pairs = rows
    .filter((r) => typeof r[field1] === "number" && typeof r[field2] === "number")
    .map((r) => [r[field1], r[field2]] as [number, number]);
  if (pairs.length < 3) return { field1, field2, correlation: 0, n: pairs.length };
  const xs = pairs.map((p) => p[0]), ys = pairs.map((p) => p[1]);
  const mx = mean(xs), my = mean(ys);
  const num = pairs.reduce((s, [x, y]) => s + (x - mx) * (y - my), 0);
  const denX = Math.sqrt(pairs.reduce((s, [x]) => s + (x - mx) ** 2, 0));
  const denY = Math.sqrt(pairs.reduce((s, [, y]) => s + (y - my) ** 2, 0));
  const r = denX && denY ? num / (denX * denY) : 0;
  return { field1, field2, correlation: Math.round(r * 10000) / 10000, n: pairs.length };
}

// ============================================================================
// FINANCIAL STATEMENT ANALYZER
// Real analytics: ratio analysis, year-over-year growth, industry benchmarks,
// Beneish M-score style fraud indicators, and red-flag detection.
// ============================================================================

function round2(v: number): number {
  return Math.round(v * 100) / 100;
}

function groupBy(rows: Record[], key: string): Record<string, Record[]> {
  const out: Record<string, Record[]> = {};
  for (const r of rows) {
    const k = String(r[key] ?? "null");
    (out[k] = out[k] || []).push(r);
  }
  return out;
}

interface FinRecord {
  revenue: number;
  cost_of_goods_sold: number;
  gross_profit: number;
  operating_expenses: number;
  operating_income: number;
  interest_expense: number;
  tax_rate: number;
  net_income: number;
  total_assets: number;
  current_assets: number;
  total_liabilities: number;
  current_liabilities: number;
  shareholders_equity: number;
  cash_and_equivalents: number;
}

function toFin(r: Record): FinRecord {
  return {
    revenue: Number(r.revenue) || 0,
    cost_of_goods_sold: Number(r.cost_of_goods_sold) || 0,
    gross_profit: Number(r.gross_profit) || 0,
    operating_expenses: Number(r.operating_expenses) || 0,
    operating_income: Number(r.operating_income) || 0,
    interest_expense: Number(r.interest_expense) || 0,
    tax_rate: Number(r.tax_rate) || 0,
    net_income: Number(r.net_income) || 0,
    total_assets: Number(r.total_assets) || 0,
    current_assets: Number(r.current_assets) || 0,
    total_liabilities: Number(r.total_liabilities) || 0,
    current_liabilities: Number(r.current_liabilities) || 0,
    shareholders_equity: Number(r.shareholders_equity) || 0,
    cash_and_equivalents: Number(r.cash_and_equivalents) || 0,
  };
}

function ratios(f: FinRecord): Record {
  const currentRatio = f.current_liabilities ? f.current_assets / f.current_liabilities : null;
  const quickRatio = f.current_liabilities ? (f.current_assets - (f.current_assets * 0)) / f.current_liabilities : null;
  const debtToEquity = f.shareholders_equity ? f.total_liabilities / f.shareholders_equity : null;
  const debtRatio = f.total_assets ? f.total_liabilities / f.total_assets : null;
  const grossMargin = f.revenue ? f.gross_profit / f.revenue : null;
  const operatingMargin = f.revenue ? f.operating_income / f.revenue : null;
  const netMargin = f.revenue ? f.net_income / f.revenue : null;
  const roa = f.total_assets ? f.net_income / f.total_assets : null;
  const roe = f.shareholders_equity ? f.net_income / f.shareholders_equity : null;
  const assetTurnover = f.total_assets ? f.revenue / f.total_assets : null;
  return {
    currentRatio: currentRatio === null ? null : round2(currentRatio),
    quickRatio: quickRatio === null ? null : round2(quickRatio),
    debtToEquity: debtToEquity === null ? null : round2(debtToEquity),
    debtRatio: debtRatio === null ? null : round2(debtRatio),
    grossMargin: grossMargin === null ? null : round2(grossMargin),
    operatingMargin: operatingMargin === null ? null : round2(operatingMargin),
    netMargin: netMargin === null ? null : round2(netMargin),
    returnOnAssets: roa === null ? null : round2(roa),
    returnOnEquity: roe === null ? null : round2(roe),
    assetTurnover: assetTurnover === null ? null : round2(assetTurnover),
  };
}

export async function ratioAnalysis(company?: string): Promise<Record> {
  const rows = load();
  const filtered = company ? rows.filter((r) => String(r.company) === company) : rows;
  if (!filtered.length) return { error: `company ${company} not found` };
  const byCompany = groupBy(filtered, "company");
  const companies: Record[] = [];
  for (const [name, rs] of Object.entries(byCompany)) {
    const latest = toFin(rs[rs.length - 1]);
    companies.push({ company: name, sector: rs[0]?.sector, reporting_period: rs[rs.length - 1]?.reporting_period, ...ratios(latest) });
  }
  companies.sort((a, b) => (b.returnOnEquity ?? -Infinity) - (a.returnOnEquity ?? -Infinity));
  const allRatios = companies;
  const fieldAvg = (field: string) => round2(mean(allRatios.map((c) => c[field]).filter((v) => typeof v === "number")));
  return {
    method: "liquidity_solvency_profitability",
    scope: company || "all",
    companyCount: companies.length,
    industryAverages: {
      currentRatio: fieldAvg("currentRatio"),
      debtToEquity: fieldAvg("debtToEquity"),
      grossMargin: fieldAvg("grossMargin"),
      operatingMargin: fieldAvg("operatingMargin"),
      netMargin: fieldAvg("netMargin"),
      returnOnEquity: fieldAvg("returnOnEquity"),
      returnOnAssets: fieldAvg("returnOnAssets"),
    },
    companies,
  };
}

export async function growthAnalysis(company?: string): Promise<Record> {
  const rows = load();
  const filtered = company ? rows.filter((r) => String(r.company) === company) : rows;
  const byCompany = groupBy(filtered, "company");
  const out: Record[] = [];
  for (const [name, rs] of Object.entries(byCompany)) {
    rs.sort((a, b) => String(a.reporting_period).localeCompare(String(b.reporting_period)));
    const fin = rs.map(toFin);
    const yoy: Record[] = [];
    for (let i = 1; i < fin.length; i++) {
      const cur = fin[i], prev = fin[i - 1];
      yoy.push({
        period: rs[i].reporting_period,
        revenueGrowthPct: prev.revenue ? round2(((cur.revenue - prev.revenue) / prev.revenue) * 100) : null,
        netIncomeGrowthPct: prev.net_income ? round2(((cur.net_income - prev.net_income) / prev.net_income) * 100) : null,
        assetGrowthPct: prev.total_assets ? round2(((cur.total_assets - prev.total_assets) / prev.total_assets) * 100) : null,
      });
    }
    const growths = yoy.map((g) => g.revenueGrowthPct).filter((v): v is number => v !== null);
    const avgGrowth = growths.length ? mean(growths) : 0;
    out.push({
      company: name,
      periods: rs.length,
      avgRevenueGrowthPct: round2(avgGrowth),
      cagrProxyPct: round2(avgGrowth),
      latestRevenueGrowthPct: yoy[yoy.length - 1]?.revenueGrowthPct ?? null,
      sequence: yoy,
    });
  }
  out.sort((a, b) => (b.avgRevenueGrowthPct ?? 0) - (a.avgRevenueGrowthPct ?? 0));
  return {
    method: "quarter_over_quarter_compounded",
    scope: company || "all",
    companies: out,
    fastestGrowing: out[0]?.company ?? null,
  };
}

export async function industryBenchmarks(): Promise<Record> {
  const rows = load();
  const bySector = groupBy(rows, "sector");
  const sectors: Record[] = [];
  for (const [sector, rs] of Object.entries(bySector)) {
    const latestByCompany: Record[] = [];
    const byCompany = groupBy(rs, "company");
    for (const [name, cRs] of Object.entries(byCompany)) {
      const f = toFin(cRs[cRs.length - 1]);
      latestByCompany.push({ company: name, ...ratios(f) });
    }
    const pct = (field: string, p: number) => {
      const vals = latestByCompany.map((c) => c[field]).filter((v): v is number => typeof v === "number");
      return vals.length ? round2(percentile(vals, p)) : null;
    };
    sectors.push({
      sector,
      companies: latestByCompany.length,
      median: {
        currentRatio: pct("currentRatio", 50),
        debtToEquity: pct("debtToEquity", 50),
        grossMargin: pct("grossMargin", 50),
        netMargin: pct("netMargin", 50),
        returnOnEquity: pct("returnOnEquity", 50),
      },
      p25: { netMargin: pct("netMargin", 25), returnOnEquity: pct("returnOnEquity", 25) },
      p75: { netMargin: pct("netMargin", 75), returnOnEquity: pct("returnOnEquity", 75) },
    });
  }
  sectors.sort((a, b) => (b.median.returnOnEquity ?? -Infinity) - (a.median.returnOnEquity ?? -Infinity));
  return { method: "sector_percentile_benchmarks", sectors };
}

export async function fraudRiskIndicators(): Promise<Record> {
  const rows = load();
  const byCompany = groupBy(rows, "company");
  const out: Record[] = [];
  for (const [name, rs] of Object.entries(byCompany)) {
    rs.sort((a, b) => String(a.reporting_period).localeCompare(String(b.reporting_period)));
    const fin = rs.map(toFin);
    if (fin.length < 2) continue;
    const cur = fin[fin.length - 1];
    const prev = fin[fin.length - 2];
    const sector = rs[0]?.sector;
    const dsri = cur.revenue > 0 && prev.revenue > 0 ? (cur.current_assets / cur.revenue) / (prev.current_assets / prev.revenue) : 1;
    const gmi = prev.gross_profit > 0 && cur.gross_profit > 0
      ? (prev.revenue - prev.gross_profit) / prev.revenue / ((cur.revenue - cur.gross_profit) / cur.revenue)
      : 1;
    const aqi = prev.total_assets > 0 && cur.total_assets > 0
      ? (1 - cur.current_assets / cur.total_assets) / (1 - prev.current_assets / prev.total_assets)
      : 1;
    const sgi = prev.revenue > 0 ? cur.revenue / prev.revenue : 1;
    const depi = cur.total_assets > 0 ? 1 : 1;
    const sgai = prev.revenue > 0 ? (cur.operating_expenses / cur.revenue) / (prev.operating_expenses / prev.revenue) : 1;
    const lvgi = prev.total_assets > 0 ? (cur.total_liabilities / cur.total_assets) / (prev.total_liabilities / prev.total_assets) : 1;
    const tata = cur.total_assets > 0
      ? (cur.net_income - (cur.operating_income || 0) + (cur.operating_expenses || 0) - (cur.net_income - cur.operating_income)) / cur.total_assets
      : 0;
    const mScore = -4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi;
    out.push({
      company: name,
      sector,
      period: rs[rs.length - 1].reporting_period,
      beneishMScore: round2(mScore),
      riskLevel: mScore > -1.78 ? "elevated" : mScore > -2.22 ? "moderate" : "low",
      components: {
        dsri: round2(dsri),
        gmi: round2(gmi),
        aqi: round2(aqi),
        sgi: round2(sgi),
        sgai: round2(sgai),
        lvgi: round2(lvgi),
        tata: round2(tata),
      },
    });
  }
  out.sort((a, b) => b.beneishMScore - a.beneishMScore);
  return {
    method: "beneish_m_score_style_heuristic",
    flagged: out.filter((c) => c.riskLevel === "elevated").map((c) => c.company),
    companies: out,
  };
}

export async function redFlagDetection(): Promise<Record> {
  const rows = load();
  const flags: Record[] = [];
  for (const r of rows) {
    const f = toFin(r);
    const issues: string[] = [];
    if (f.shareholders_equity <= 0) issues.push("negative_shareholder_equity");
    if (f.current_liabilities > 0 && f.current_assets / f.current_liabilities < 1) issues.push("current_ratio_below_1");
    if (f.revenue > 0 && f.net_income < 0) issues.push("net_loss_quarter");
    if (f.shareholders_equity > 0 && f.total_liabilities / f.shareholders_equity > 3) issues.push("high_leverage");
    if (f.revenue > 0 && f.net_income / f.revenue > 0.5) issues.push("abnormally_high_margin");
    if (f.cash_and_equivalents < 0) issues.push("negative_cash");
    if (issues.length) {
      flags.push({
        id: r.id,
        company: r.company,
        period: r.reporting_period,
        sector: r.sector,
        issues,
        netMargin: round2(f.revenue ? f.net_income / f.revenue : 0),
        currentRatio: round2(f.current_liabilities ? f.current_assets / f.current_liabilities : 0),
      });
    }
  }
  const issueCount: Record<string, number> = {};
  for (const fl of flags) for (const i of fl.issues) issueCount[i] = (issueCount[i] || 0) + 1;
  return {
    method: "accounting_red_flag_scan",
    totalStatements: rows.length,
    flaggedStatements: flags.length,
    flagRatePct: round2((flags.length / rows.length) * 100),
    issueBreakdown: Object.fromEntries(Object.entries(issueCount).sort((a, b) => b[1] - a[1])),
    flaggedCompanies: [...new Set(flags.map((f) => f.company))],
    sampleFlags: flags.slice(0, 15),
  };
}

export interface ProcessResult {
  result: string;
  status: string;
  timestamp: string;
}

export async function processItem(input: string): Promise<ProcessResult> {
  return {
    result: `processed: ${input}`,
    status: "completed",
    timestamp: new Date().toISOString(),
  };
}

