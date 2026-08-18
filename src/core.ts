import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const DATA_PATH = join(__dirname, "..", "data", "dataset.json");

export interface DataRecord { [key: string]: any; }

function load(): DataRecord[] {
  try {
    return JSON.parse(readFileSync(DATA_PATH, "utf-8"));
  } catch {
    return [];
  }
}

function numericValues(rows: DataRecord[], field: string): number[] {
  return rows.map((r) => r[field]).filter((v) => typeof v === "number" && !isNaN(v));
}

function mean(vals: number[]): number { return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0; }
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
function median(vals: number[]): number { return percentile(vals, 50); }
function round(n: number | null | undefined, dp = 2): number | null {
  if (n == null || isNaN(n)) return null;
  return Math.round(n * 10 ** dp) / 10 ** dp;
}
function quarterOrder(period: string): number {
  const q = (period.match(/Q(\d)/) || [])[1];
  const y = (period.match(/(\d{4})/) || [])[1];
  return (Number(y) || 0) * 4 + (Number(q) || 0);
}
function quarterLabel(order: number): string {
  const year = Math.floor((order - 1) / 4);
  const q = ((order - 1) % 4) + 1;
  return `Q${q} ${year}`;
}

export interface QueryResult {
  total: number;
  returned: number;
  offset: number;
  records: DataRecord[];
}

export async function query(
  filters: DataRecord = {},
  limit = 25,
  offset = 0,
  sortBy?: string,
  sortDir: "asc" | "desc" = "asc"
): Promise<QueryResult> {
  let rows = load();
  for (const [key, value] of Object.entries(filters)) {
    rows = rows.filter((r) => String(r[key]) === String(value));
  }
  if (sortBy) {
    rows.sort((a, b) => {
      const va = a[sortBy], vb = b[sortBy];
      if (va === vb) return 0;
      const cmp = va < vb ? -1 : 1;
      return sortDir === "asc" ? cmp : -cmp;
    });
  }
  const total = rows.length;
  const records = rows.slice(offset, offset + limit);
  return { total, returned: records.length, offset, records };
}

export async function getRecord(idValue: string, idField = "id"): Promise<DataRecord | null> {
  const rows = load();
  return rows.find((r) => String(r[idField]) === String(idValue)) ?? null;
}

export async function stats(fields?: string[]): Promise<DataRecord> {
  const rows = load();
  const numeric: Record<string, number[]> = {};
  const categorical: Record<string, Record<string, number>> = {};
  for (const r of rows) {
    for (const [k, v] of Object.entries(r)) {
      if (fields && !fields.includes(k)) continue;
      if (typeof v === "number" && !isNaN(v)) {
        (numeric[k] = numeric[k] || []).push(v);
      } else if (typeof v === "string" || typeof v === "boolean") {
        const key = String(v);
        if (!categorical[k]) categorical[k] = {};
        categorical[k][key] = (categorical[k][key] || 0) + 1;
      }
    }
  }
  const numericFields: Record<string, any> = {};
  for (const [k, vals] of Object.entries(numeric)) {
    numericFields[k] = {
      min: round(Math.min(...vals)), max: round(Math.max(...vals)),
      mean: round(mean(vals)), median: round(median(vals)),
      stddev: round(stddev(vals)), p25: round(percentile(vals, 25)),
      p75: round(percentile(vals, 75)), p95: round(percentile(vals, 95)),
    };
  }
  return { count: rows.length, numericFields, categoricalFields: categorical };
}

/* ------------------------- Financial Analyzer ------------------------- */

function companySeries(company?: string, sector?: string): DataRecord[] {
  const rows = load();
  let filtered = company ? rows.filter((r) => r.company === company) : rows;
  if (sector) filtered = filtered.filter((r) => r.sector === sector);
  return [...filtered].sort((a, b) => String(a.report_date).localeCompare(String(b.report_date)));
}

export async function ratioAnalysis(params: any = {}): Promise<DataRecord> {
  const company = params.company as string | undefined;
  const rows = company ? companySeries(company) : load();
  const out: DataRecord[] = [];
  for (const r of rows) {
    const revenue = Number(r.revenue) || 0;
    const cogs = Number(r.cost_of_goods_sold) || 0;
    const gross = Number(r.gross_profit) || revenue - cogs;
    const opex = Number(r.operating_expenses) || 0;
    const oi = Number(r.operating_income) || gross - opex;
    const ni = Number(r.net_income) || 0;
    const assets = Number(r.total_assets) || 0;
    const equity = Number(r.shareholders_equity) || 0;
    const liab = Number(r.total_liabilities) || 0;
    const cur = Number(r.current_assets) || 0;
    const cl = Number(r.current_liabilities) || 0;
    const interest = Number(r.interest_expense) || 0;
    out.push({
      company: r.company, sector: r.sector, reporting_period: r.reporting_period,
      revenue,
      ratios: {
        grossMarginPct: round(revenue ? (gross / revenue) * 100 : 0),
        operatingMarginPct: round(revenue ? (oi / revenue) * 100 : 0),
        netMarginPct: round(revenue ? (ni / revenue) * 100 : 0),
        roaPct: round(assets ? (ni / assets) * 100 : 0),
        roePct: round(equity ? (ni / equity) * 100 : 0),
        debtToEquity: round(liab && equity ? liab / equity : r.debt_to_equity),
        currentRatio: round(cur && cl ? cur / cl : r.current_ratio),
        interestCoverage: round(interest ? oi / interest : null),
        assetTurnover: round(assets ? revenue / assets : 0),
        equityMultiplier: round(equity ? assets / equity : 0),
      },
    });
  }
  return { method: "standard_financial_ratios", count: out.length, records: out };
}

export async function yoyGrowth(): Promise<DataRecord> {
  const companies = [...new Set(load().map((r) => r.company))];
  const companyGrowth: DataRecord[] = [];
  for (const company of companies) {
    const rows = companySeries(company);
    const periods: DataRecord[] = [];
    for (let i = 1; i < rows.length; i++) {
      const prev = rows[i - 1], cur = rows[i];
      const prevRev = Number(prev.revenue) || 0, curRev = Number(cur.revenue) || 0;
      const prevNi = Number(prev.net_income) || 0, curNi = Number(cur.net_income) || 0;
      const prevGross = Number(prev.gross_profit) || 0, curGross = Number(cur.gross_profit) || 0;
      const prevOpex = Number(prev.operating_expenses) || 0, curOpex = Number(cur.operating_expenses) || 0;
      periods.push({
        period: cur.reporting_period,
        revenue: round(curRev),
        revenueGrowthPct: prevRev ? round(((curRev - prevRev) / prevRev) * 100) : null,
        netIncomeGrowthPct: prevNi ? round(((curNi - prevNi) / prevNi) * 100) : null,
        grossProfitGrowthPct: prevGross ? round(((curGross - prevGross) / prevGross) * 100) : null,
        opexGrowthPct: prevOpex ? round(((curOpex - prevOpex) / prevOpex) * 100) : null,
      });
    }
    const revGrowth = periods.map((p) => p.revenueGrowthPct).filter((v) => v !== null);
    const niGrowth = periods.map((p) => p.netIncomeGrowthPct).filter((v) => v !== null);
    companyGrowth.push({
      company,
      avgQuarterlyRevenueGrowthPct: round(mean(revGrowth as number[])),
      avgQuarterlyNetIncomeGrowthPct: round(mean(niGrowth as number[])),
      revenueGrowthTrend: revGrowth.length >= 2 && (revGrowth[revGrowth.length - 1] ?? 0) - (revGrowth[0] ?? 0) > 1 ? "accelerating" : revGrowth.length && (revGrowth[revGrowth.length - 1] ?? 0) - (revGrowth[0] ?? 0) < -1 ? "decelerating" : "stable",
      periods,
    });
  }
  companyGrowth.sort((a, b) => (b.avgQuarterlyRevenueGrowthPct ?? -Infinity) - (a.avgQuarterlyRevenueGrowthPct ?? -Infinity));
  const allG = companyGrowth.flatMap((c: DataRecord) => (c.periods as DataRecord[]).map((p: DataRecord) => p.revenueGrowthPct).filter((v: any) => v !== null) as number[]);
  return {
    method: "period_over_period_growth_(sequential_by_report_date)",
    companies: companyGrowth.length,
    fastestGrowingRevenue: companyGrowth.slice(0, 5),
    shrinkingRevenue: companyGrowth.slice(-5).reverse(),
    market: {
      avgRevenueGrowthPct: round(mean(allG)),
      medianRevenueGrowthPct: round(median(allG)),
      p25: round(percentile(allG, 25)),
      p75: round(percentile(allG, 75)),
    },
  };
}

export async function industryBenchmarks(): Promise<DataRecord> {
  const rows = load();
  const bySector: Record<string, DataRecord[]> = {};
  for (const r of rows) (bySector[String(r.sector)] = bySector[String(r.sector)] || []).push(r);
  const sectors: DataRecord[] = [];
  for (const [sector, group] of Object.entries(bySector)) {
    const margins: number[] = [];
    const roe: number[] = [];
    const de: number[] = [];
    const cr: number[] = [];
    const ic: number[] = [];
    const rev: number[] = [];
    for (const r of group) {
      const revenue = Number(r.revenue) || 0;
      const ni = Number(r.net_income) || 0;
      const equity = Number(r.shareholders_equity) || 0;
      const liab = Number(r.total_liabilities) || 0;
      const cur = Number(r.current_assets) || 0;
      const cl = Number(r.current_liabilities) || 0;
      const oi = Number(r.operating_income) || 0;
      const interest = Number(r.interest_expense) || 0;
      rev.push(revenue);
      margins.push(revenue ? (ni / revenue) * 100 : 0);
      roe.push(equity ? (ni / equity) * 100 : 0);
      de.push(liab && equity ? liab / equity : Number(r.debt_to_equity) || 0);
      cr.push(cur && cl ? cur / cl : Number(r.current_ratio) || 0);
      ic.push(interest ? oi / interest : 0);
    }
    sectors.push({
      sector,
      companies: [...new Set(group.map((r) => r.company))].length,
      reports: group.length,
      netMarginPct: { mean: round(mean(margins)), median: round(median(margins)), p25: round(percentile(margins, 25)), p75: round(percentile(margins, 75)) },
      roePct: { mean: round(mean(roe)), median: round(median(roe)) },
      debtToEquity: { mean: round(mean(de)), median: round(median(de)) },
      currentRatio: { mean: round(mean(cr)), median: round(median(cr)) },
      interestCoverage: { mean: round(mean(ic)), median: round(median(ic)) },
      medianRevenue: round(median(rev)),
    });
  }
  sectors.sort((a, b) => (b.netMarginPct.mean ?? 0) - (a.netMarginPct.mean ?? 0));
  return { sectors, mostProfitableSector: sectors[0]?.sector, leastProfitableSector: sectors[sectors.length - 1]?.sector };
}

export async function fraudRiskIndicators(): Promise<DataRecord> {
  const companies = [...new Set(load().map((r) => r.company))];
  const results: DataRecord[] = [];
  for (const company of companies) {
    const rows = companySeries(company);
    let salesGrowthIdx = 1, gmIdx = 1, leverageIdx = 1, accruals = 0;
    let maxRev = 0;
    for (let i = 1; i < rows.length; i++) {
      const prev = rows[i - 1], cur = rows[i];
      const prevRev = Number(prev.revenue) || 0, curRev = Number(cur.revenue) || 0;
      const prevGM = Number(prev.gross_profit) || 0, curGM = Number(cur.gross_profit) || 0;
      const prevEquity = Number(prev.shareholders_equity) || 0, curEquity = Number(cur.shareholders_equity) || 0;
      const prevLiab = Number(prev.total_liabilities) || 0, curLiab = Number(cur.total_liabilities) || 0;
      const curAssets = Number(cur.total_assets) || 0;
      const ni = Number(cur.net_income) || 0;
      if (prevRev && curRev && prevGM && curGM) {
        salesGrowthIdx *= curRev / prevRev;
        gmIdx *= (prevGM / prevRev) / (curGM / curRev);
      }
      if (prevEquity) leverageIdx *= (curLiab / curEquity) / (prevLiab / prevEquity || 1);
      if (curAssets) accruals += (ni - (curAssets - (Number(prev.total_assets) || 0))) / curAssets;
      maxRev = Math.max(maxRev, curRev);
    }
    const n = rows.length;
    const salesGrowthIndex = n > 1 ? salesGrowthIdx ** (1 / (n - 1)) : 1;
    const grossMarginIndex = n > 1 ? gmIdx ** (1 / (n - 1)) : 1;
    const leverageIndex = n > 1 ? leverageIdx ** (1 / (n - 1)) : 1;
    const assetQualityProxy = n > 1 ? accruals / (n - 1) : 0;
    const mScore = -4.84 + 0.92 * salesGrowthIndex + 0.528 * grossMarginIndex + 4.679 * leverageIndex + 4.355 * assetQualityProxy;
    results.push({
      company,
      benishStyleMScore: round(mScore, 2),
      interpretation: mScore > -1.78 ? "likely_manipulator" : "non_manipulator",
      components: {
        salesGrowthIndex: round(salesGrowthIndex, 3),
        grossMarginIndex: round(grossMarginIndex, 3),
        leverageIndex: round(leverageIndex, 3),
        totalAccrualsToAssets: round(assetQualityProxy, 4),
      },
    });
  }
  const scores = results.map((r) => Number(r.benishStyleMScore)).filter((v) => isFinite(v));
  const p25 = percentile(scores, 25);
  const p75 = percentile(scores, 75);
  const p50 = median(scores);
  for (const r of results) {
    const s = Number(r.benishStyleMScore);
    if (s >= p75) {
      r.fraudLikelihood = "high";
    } else if (s >= p50) {
      r.fraudLikelihood = "elevated";
    } else {
      r.fraudLikelihood = "low";
    }
  }
  const flagged = results.filter((r) => r.fraudLikelihood === "high");
  const thresholdExceeded = results.filter((r) => Number(r.benishStyleMScore) > -1.78).length;
  return {
    method: "benish-style_m-score_(proxy_indices_from_available_fields)_with_dataset-calibrated_tiers",
    companiesScored: results.length,
    flaggedAsManipulators: flagged.length,
    flaggedSharePct: round((flagged.length / results.length) * 100),
    aboveAbsoluteThresholdCount: thresholdExceeded,
    scoreDistribution: { p25: round(p25), median: round(p50), p75: round(p75) },
    highestRisk: [...results].sort((a, b) => Number(b.benishStyleMScore) - Number(a.benishStyleMScore)).slice(0, 5),
    lowestRisk: [...results].sort((a, b) => Number(a.benishStyleMScore) - Number(b.benishStyleMScore)).slice(0, 5),
    all: results,
  };
}

export async function redFlagDetection(): Promise<DataRecord> {
  const companies = [...new Set(load().map((r) => r.company))];
  const reports: DataRecord[] = [];
  for (const r of load()) {
    const revenue = Number(r.revenue) || 0;
    const ni = Number(r.net_income) || 0;
    const equity = Number(r.shareholders_equity) || 0;
    const liab = Number(r.total_liabilities) || 0;
    const cur = Number(r.current_assets) || 0;
    const cl = Number(r.current_liabilities) || 0;
    const interest = Number(r.interest_expense) || 0;
    const oi = Number(r.operating_income) || 0;
    const assets = Number(r.total_assets) || 0;
    const de = liab && equity ? liab / equity : Number(r.debt_to_equity) || 0;
    const cr = cur && cl ? cur / cl : Number(r.current_ratio) || 0;
    const ic = interest ? oi / interest : 0;
    const flags: string[] = [];
    if (de > 3) flags.push("debt_to_equity_above_3");
    if (cr < 1) flags.push("current_ratio_below_1");
    if (ic > 0 && ic < 1.5) flags.push("interest_coverage_below_1.5");
    if (revenue > 0 && ni < 0) flags.push("net_loss");
    if (assets > 0 && ni / assets < -0.05) flags.push("roa_below_-5pct");
    if (cur > 0 && cl > 0 && cur / cl > 4) flags.push("excess_liquidity_suspicious");
    reports.push({
      company: r.company, sector: r.sector, reporting_period: r.reporting_period,
      redFlagCount: flags.length,
      flags,
      de: round(de), currentRatio: round(cr), interestCoverage: round(ic || null), netIncome: round(ni),
    });
  }
  const byCompany: Record<string, { sum: number; n: number }> = {};
  for (const rep of reports) {
    const c = String(rep.company);
    if (!byCompany[c]) byCompany[c] = { sum: 0, n: 0 };
    byCompany[c].sum += rep.redFlagCount;
    byCompany[c].n += 1;
  }
  const companyScores = Object.entries(byCompany).map(([c, v]) => ({ company: c, avgRedFlags: round(v.sum / v.n), totalRedFlags: v.sum }))
    .sort((a, b) => (b.avgRedFlags ?? 0) - (a.avgRedFlags ?? 0));
  const flaggedReports = reports.filter((r) => r.redFlagCount >= 2);
  return {
    totalReports: reports.length,
    reportsWithRedFlags: reports.filter((r) => r.redFlagCount > 0).length,
    reportsWithMultipleFlags: flaggedReports.length,
    mostCommonFlags: (() => {
      const c: Record<string, number> = {};
      for (const r of reports) for (const f of r.flags) c[f] = (c[f] || 0) + 1;
      return Object.entries(c).sort((a, b) => b[1] - a[1]);
    })(),
    riskiestCompanies: companyScores.slice(0, 5),
    topFlaggedReports: flaggedReports.sort((a, b) => b.redFlagCount - a.redFlagCount).slice(0, 5),
  };
}

/* ------------------------- processItem dispatcher ------------------------- */

export async function processItem(input: string, params: any = {}): Promise<any> {
  const action = (params.action || "query") as string;
  const timestamp = new Date().toISOString();
  try {
    switch (action) {
      case "query":
        return { status: "completed", input, result: await query(params.filters || {}, params.limit || 25, params.offset || 0), timestamp };
      case "stats":
        return { status: "completed", input, result: await stats(params.fields), timestamp };
      case "ratio_analysis":
        return { status: "completed", input, result: await ratioAnalysis(params), timestamp };
      case "growth_analysis":
        return { status: "completed", input, result: await yoyGrowth(), timestamp };
      case "industry_benchmarks":
        return { status: "completed", input, result: await industryBenchmarks(), timestamp };
      case "fraud_risk":
        return { status: "completed", input, result: await fraudRiskIndicators(), timestamp };
      case "red_flags":
        return { status: "completed", input, result: await redFlagDetection(), timestamp };
      default:
        return { status: "error", input, error: `Unknown action: ${action}`, timestamp };
    }
  } catch (e) {
    return { status: "error", input, error: String(e), timestamp };
  }
}