# Financial Statements Corpus 10k

[![TypeScript](https://img.shields.io/badge/typescript-5.0+-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Pandas](https://img.shields.io/badge/pandas-2.0+-150458.svg?style=for-the-badge&logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![License](https://img.shields.io/badge/license-commercial-FF6B6B.svg?style=for-the-badge)](LICENSE)

> Financial statements dataset with 10k+ quarterly records covering ratio analysis, growth trends, industry benchmarks, Benish M-Score fraud detection, and red flag analysis.

---

## Overview

Financial Statements Corpus 10k is a comprehensive financial analytics platform built on a curated dataset of 10,000+ quarterly corporate financial statements. It provides ratio analysis, year-over-year growth tracking, industry benchmarking, fraud risk scoring (Benish M-Score), and red flag detection -- all accessible through a TypeScript core API.

### Key Features

- **10k+ Financial Records** -- Quarterly statements across multiple sectors
- **Ratio Analysis** -- 10+ financial ratios (margins, ROE, D/E, liquidity)
- **Growth Analysis** -- Sequential period-over-period growth tracking
- **Industry Benchmarks** -- Sector-level comparative metrics
- **Benish M-Score** -- Earnings manipulation detection (8 components)
- **Red Flag Detection** -- Automated financial distress indicators
- **MCP Server** -- Tool-based access for AI agent workflows
- **Query Engine** -- Filter, sort, and paginate across all records

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                     Client Applications                           │
│                  (API / MCP / Data Analysis)                      │
└───────────────────────────┬──────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│                     MCP Server (stdio)                            │
│                   src/mcpServer.ts                                │
└───────────────────────────┬──────────────────────────────────────┘
                            │
┌───────────────────────────▼──────────────────────────────────────┐
│             Financial Analytics Engine (src/core.ts)              │
│                                                                   │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │  Data Layer                                                 │  │
│  │  ├── JSON Dataset (10k+ quarterly records)                  │  │
│  │  ├── Query Engine (filter, sort, paginate)                  │  │
│  │  └── Statistics (numeric + categorical)                     │  │
│  └────────────────────────────────────────────────────────────┘  │
│                                                                   │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │  Analytics Modules                                          │  │
│  │  ├── Ratio Analysis (10+ financial ratios)                  │  │
│  │  ├── YoY Growth (sequential period-over-period)            │  │
│  │  ├── Industry Benchmarks (sector-level comparison)         │  │
│  │  ├── Fraud Risk Indicators (Benish M-Score)                │  │
│  │  └── Red Flag Detection (distress indicators)              │  │
│  └────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

---

## Dataset Schema

| Field | Type | Description |
|---|---|---|
| `company` | string | Company name |
| `sector` | string | Industry sector |
| `reporting_period` | string | Quarter (e.g., "Q1 2024") |
| `report_date` | string | Report date |
| `revenue` | number | Total revenue |
| `cost_of_goods_sold` | number | COGS |
| `gross_profit` | number | Revenue - COGS |
| `operating_expenses` | number | Total OpEx |
| `operating_income` | number | Gross profit - OpEx |
| `net_income` | number | Bottom-line profit |
| `total_assets` | number | Total assets |
| `total_liabilities` | number | Total liabilities |
| `shareholders_equity` | number | Book value |
| `current_assets` | number | Short-term assets |
| `current_liabilities` | number | Short-term obligations |
| `interest_expense` | number | Interest payments |
| `debt_to_equity` | number | Leverage ratio |
| `current_ratio` | number | Liquidity ratio |

---

## Installation

### From Source

```bash
git clone https://github.com/amanhammadK/financial-statements-corpus-10k.git
cd financial-statements-corpus-10k

# TypeScript
npm install

# Python
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Docker

```bash
docker build -t financial-statements-corpus:latest .
docker run -p 8080:8080 financial-statements-corpus:latest
```

---

## Quick Start

### TypeScript API

```typescript
import { ratioAnalysis, yoyGrowth, industryBenchmarks, fraudRiskIndicators } from "./src/core";

// Ratio analysis for a specific company
const ratios = await ratioAnalysis({ company: "Acme Corp" });

// Year-over-year growth analysis
const growth = await yoyGrowth();
console.log(growth.fastestGrowingRevenue);

// Industry benchmarks
const benchmarks = await industryBenchmarks();
console.log(benchmarks.mostProfitableSector);

// Fraud risk scoring
const fraud = await fraudRiskIndicators();
console.log(fraud.flaggedAsManipulators);
```

### CLI

```bash
npm start
```

---

## API Reference

### `ratioAnalysis(params?)`

Compute financial ratios for all records or a specific company.

| Parameter | Type | Description |
|---|---|---|
| `params.company` | `string?` | Filter by company name |
| `params.sector` | `string?` | Filter by sector |

**Returns:**

```typescript
{
  method: string;
  count: number;
  records: Array<{
    company: string;
    sector: string;
    reporting_period: string;
    revenue: number;
    ratios: {
      grossMarginPct: number;
      operatingMarginPct: number;
      netMarginPct: number;
      roaPct: number;
      roePct: number;
      debtToEquity: number;
      currentRatio: number;
      interestCoverage: number;
      assetTurnover: number;
      equityMultiplier: number;
    };
  }>;
}
```

### `yoyGrowth()`

Sequential period-over-period growth analysis per company.

**Returns:**

```typescript
{
  method: string;
  companies: number;
  fastestGrowingRevenue: Array<{
    company: string;
    avgQuarterlyRevenueGrowthPct: number;
    revenueGrowthTrend: "accelerating" | "stable" | "decelerating";
    periods: Array<{
      period: string;
      revenue: number;
      revenueGrowthPct: number;
      netIncomeGrowthPct: number;
    }>;
  }>;
  market: {
    avgRevenueGrowthPct: number;
    medianRevenueGrowthPct: number;
  };
}
```

### `industryBenchmarks()`

Sector-level comparative metrics.

### `fraudRiskIndicators()`

Benish M-Score calculation for earnings manipulation detection.

**Returns:**

```typescript
{
  method: string;
  companiesScored: number;
  flaggedAsManipulators: number;
  flaggedSharePct: number;
  highestRisk: Array<{
    company: string;
    benishStyleMScore: number;
    interpretation: "likely_manipulator" | "non_manipulator";
    components: {
      salesGrowthIndex: number;
      grossMarginIndex: number;
      leverageIndex: number;
      totalAccrualsToAssets: number;
    };
  }>;
}
```

### `redFlagDetection()`

Automated financial distress indicators.

| Flag | Condition |
|---|---|
| `debt_to_equity_above_3` | D/E > 3.0 |
| `current_ratio_below_1` | CR < 1.0 |
| `interest_coverage_below_1.5` | ICR < 1.5 |
| `net_loss` | Revenue > 0, Net Income < 0 |
| `roa_below_-5pct` | ROA < -5% |
| `excess_liquidity_suspicious` | CR > 4.0 |

### `query(filters, limit, offset, sortBy?, sortDir?)`

General-purpose record querying.

### `stats(fields?)`

Descriptive statistics for numeric and categorical fields.

---

## Fraud Detection: Benish M-Score

The Benish M-Score model detects potential earnings manipulation:

```
M = -4.84 + 0.92(Sales Growth Index)
         + 0.528(Gross Margin Index)
         + 4.679(Leverage Index)
         + 4.355(Accruals to Assets)
```

| M-Score Range | Interpretation |
|---|---|
| M > -1.78 | Likely manipulator |
| M <= -1.78 | Non-manipulator |

---

## Testing

```bash
npm test
pytest tests/ -v
```

---

## Project Structure

```
financial-statements-corpus-10k/
├── src/
│   ├── core.ts              # Analytics engine (403 lines)
│   ├── index.ts             # Entry point
│   ├── mcpServer.ts         # MCP server
│   └── validation.ts        # Input validation
├── data/
│   └── dataset.json         # 10k+ financial records
├── scripts/                 # Data generation scripts
├── tests/                   # Test suite
├── requirements.txt
├── Dockerfile
└── README.md
```

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

Commercial License. See [LICENSE](LICENSE) for details.

---

<p align="center"><i>Financial Statements Corpus 10k -- Enterprise Financial Analytics v1.0.0</i></p>
