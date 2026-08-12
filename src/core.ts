import * as fs from 'fs';
import * as path from 'path';

interface FinancialRecord {
  id: string;
  company: string;
  sector: string;
  reporting_period: string;
  report_date: string;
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
  debt_to_equity: number;
  current_ratio: number;
  gross_margin: number;
  net_margin: number;
}

let dataset: FinancialRecord[] = [];

function loadDataset(): FinancialRecord[] {
  if (dataset.length === 0) {
    const dataPath = path.join(__dirname, '..', 'data', 'dataset.json');
    dataset = JSON.parse(fs.readFileSync(dataPath, 'utf-8'));
  }
  return dataset;
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  const data = loadDataset();
  const query = (input || '').toLowerCase();

  if (params.action === 'stats') {
    const total = data.length;
    const avgRevenue = +(data.reduce((s, r) => s + r.revenue, 0) / total).toFixed(2);
    const avgNetIncome = +(data.reduce((s, r) => s + r.net_income, 0) / total).toFixed(2);
    const avgGrossMargin = +(data.reduce((s, r) => s + r.gross_margin, 0) / total).toFixed(4);
    const avgNetMargin = +(data.reduce((s, r) => s + r.net_margin, 0) / total).toFixed(4);
    const avgDebtToEquity = +(data.reduce((s, r) => s + r.debt_to_equity, 0) / total).toFixed(4);
    const avgCurrentRatio = +(data.reduce((s, r) => s + r.current_ratio, 0) / total).toFixed(2);
    const sectorCounts: Record<string, number> = {};
    for (const r of data) sectorCounts[r.sector] = (sectorCounts[r.sector] || 0) + 1;
    return {
      status: 'completed',
      input,
      result: { totalRecords: total, averageRevenue: avgRevenue, averageNetIncome: avgNetIncome, averageGrossMargin: avgGrossMargin, averageNetMargin: avgNetMargin, averageDebtToEquity: avgDebtToEquity, averageCurrentRatio: avgCurrentRatio, sectorBreakdown: sectorCounts },
      timestamp: new Date().toISOString(),
    };
  }

  if (params.action === 'search') {
    const keyword = query;
    const matches = data.filter(
      (r) => r.company.toLowerCase().includes(keyword) || r.sector.toLowerCase().includes(keyword) || r.reporting_period.toLowerCase().includes(keyword)
    );
    return { status: 'completed', input, result: { count: matches.length, records: matches.slice(0, params.limit || 50) }, timestamp: new Date().toISOString() };
  }

  if (params.action === 'byCompany') {
    const company = input;
    const matches = data.filter((r) => r.company.toLowerCase().includes(company.toLowerCase()));
    const avgRevenue = matches.length > 0 ? +(matches.reduce((s, r) => s + r.revenue, 0) / matches.length).toFixed(2) : 0;
    const avgNetIncome = matches.length > 0 ? +(matches.reduce((s, r) => s + r.net_income, 0) / matches.length).toFixed(2) : 0;
    return { status: 'completed', input, result: { company, totalRecords: matches.length, averageRevenue: avgRevenue, averageNetIncome: avgNetIncome, records: matches.slice(0, params.limit || 20) }, timestamp: new Date().toISOString() };
  }

  if (params.action === 'bySector') {
    const sector = input;
    const matches = data.filter((r) => r.sector.toLowerCase().includes(sector.toLowerCase()));
    const totalRevenue = matches.reduce((s, r) => s + r.revenue, 0);
    const totalNetIncome = matches.reduce((s, r) => s + r.net_income, 0);
    return { status: 'completed', input, result: { sector, totalRecords: matches.length, totalRevenue: +totalRevenue.toFixed(2), totalNetIncome: +totalNetIncome.toFixed(2), averageMargin: matches.length > 0 ? +(totalNetIncome / totalRevenue).toFixed(4) : 0 }, timestamp: new Date().toISOString() };
  }

  if (params.action === 'compare') {
    const companies = input.split(',').map((s) => s.trim().toLowerCase());
    const results = companies.map((company) => {
      const matches = data.filter((r) => r.company.toLowerCase().includes(company));
      const latest = matches.sort((a, b) => b.report_date.localeCompare(a.report_date))[0];
      return latest ? { company: latest.company, period: latest.reporting_period, revenue: latest.revenue, netIncome: latest.net_income, grossMargin: latest.gross_margin, netMargin: latest.net_margin, debtToEquity: latest.debt_to_equity, currentRatio: latest.current_ratio } : null;
    }).filter(Boolean);
    return { status: 'completed', input, result: results, timestamp: new Date().toISOString() };
  }

  const filtered = data.filter(
    (r) => r.id.toLowerCase().includes(query) || r.company.toLowerCase().includes(query)
  );
  return { status: 'completed', input, result: { count: filtered.length, records: filtered.slice(0, params.limit || 20) }, timestamp: new Date().toISOString() };
}