import { z } from "zod";
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const DATA_PATH = join(__dirname, "..", "data", "dataset.json");

export const FinancialStatementSchema = z.object({
  id: z.string(),
  company: z.string(),
  sector: z.string(),
  reporting_period: z.string(),
  report_date: z.string(),
  revenue: z.number().min(0),
  cost_of_goods_sold: z.number().min(0),
  gross_profit: z.number(),
  operating_expenses: z.number().min(0),
  operating_income: z.number(),
  interest_expense: z.number().min(0),
  tax_rate: z.number().min(0).max(1),
  net_income: z.number(),
  total_assets: z.number().min(0),
  current_assets: z.number().min(0),
  total_liabilities: z.number().min(0),
  current_liabilities: z.number().min(0),
  shareholders_equity: z.number(),
  cash_and_equivalents: z.number().min(0),
  debt_to_equity: z.number(),
  current_ratio: z.number().min(0),
  gross_margin: z.number().min(0).max(1),
  net_margin: z.number().min(-1).max(1),
});

export const DatasetSchema = z.array(FinancialStatementSchema);
export type FinancialStatement = z.infer<typeof FinancialStatementSchema>;

export function loadAndValidate(): { valid: FinancialStatement[]; errors: z.ZodError[] } {
  const raw = JSON.parse(readFileSync(DATA_PATH, "utf-8"));
  const valid: FinancialStatement[] = [];
  const errors: z.ZodError[] = [];
  for (const item of raw) {
    const result = FinancialStatementSchema.safeParse(item);
    if (result.success) {
      valid.push(result.data);
    } else {
      errors.push(result.error);
    }
  }
  return { valid, errors };
}

export function validateRecord(record: unknown): record is FinancialStatement {
  return FinancialStatementSchema.safeParse(record).success;
}
