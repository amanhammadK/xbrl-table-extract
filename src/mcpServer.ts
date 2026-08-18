import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import {
  ListToolsRequestSchema, CallToolRequestSchema,
  type ListToolsResult, type CallToolResult,
} from "@modelcontextprotocol/sdk/types.js";
import {
  query, getRecord, stats,
  ratioAnalysis, yoyGrowth, industryBenchmarks,
  fraudRiskIndicators, redFlagDetection, processItem,
} from "./core.js";

export const server = new Server(
  { name: "financial-statements-corpus-10k", version: "2.0.0" },
  { capabilities: { tools: {} } }
);

const text = (r: any): CallToolResult => ({ content: [{ type: "text", text: JSON.stringify(r, null, 2) }] });
const call = async (fn: () => Promise<any>): Promise<CallToolResult> => text(await fn());

server.setRequestHandler(ListToolsRequestSchema, async (): Promise<ListToolsResult> => ({
  tools: [
    {
      name: "query_dataset",
      description: "Filter financial statement records by field equality and paginate",
      inputSchema: {
        type: "object",
        properties: {
          filters: { type: "object", description: "e.g. { sector: \"Technology\" }" },
          limit: { type: "number", default: 25 },
          offset: { type: "number", default: 0 },
        },
      },
    },
    {
      name: "get_record",
      description: "Fetch a single record by id field",
      inputSchema: {
        type: "object",
        properties: { idValue: { type: "string" }, idField: { type: "string", default: "id" } },
        required: ["idValue"],
      },
    },
    {
      name: "get_stats",
      description: "Summary statistics for numeric and categorical fields",
      inputSchema: { type: "object", properties: { fields: { type: "array", items: { type: "string" } } } },
    },
    {
      name: "ratio_analysis",
      description: "Compute profitability, leverage, liquidity, and efficiency ratios per company/period",
      inputSchema: { type: "object", properties: { company: { type: "string" } } },
    },
    {
      name: "growth_analysis",
      description: "Period-over-period revenue, net income, gross profit growth per company",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "industry_benchmarks",
      description: "Sector benchmarks for margins, ROE, leverage, liquidity, and interest coverage",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "fraud_risk",
      description: "Beneish-style M-score to flag likely earnings manipulators",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "red_flags",
      description: "Detect leverage, liquidity, coverage, and profitability red flags per report",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "process_item",
      description: "Generic dispatcher: params.action = ratio_analysis|growth_analysis|industry_benchmarks|fraud_risk|red_flags|query|stats",
      inputSchema: {
        type: "object",
        properties: { input: { type: "string" }, params: { type: "object" } },
      },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request): Promise<CallToolResult> => {
  const { name, arguments: args } = request.params;
  switch (name) {
    case "query_dataset":
      return call(() => query((args?.filters as any) || {}, (args?.limit as number) || 25, (args?.offset as number) || 0));
    case "get_record":
      return call(() => getRecord(args?.idValue as string, (args?.idField as string) || "id"));
    case "get_stats":
      return call(() => stats(args?.fields as string[]));
    case "ratio_analysis":
      return call(() => ratioAnalysis({ company: args?.company as string }));
    case "growth_analysis":
      return call(() => yoyGrowth());
    case "industry_benchmarks":
      return call(() => industryBenchmarks());
    case "fraud_risk":
      return call(() => fraudRiskIndicators());
    case "red_flags":
      return call(() => redFlagDetection());
    case "process_item":
      return call(() => processItem((args?.input as string) || "", (args?.params as any) || {}));
    default:
      throw new Error("Unknown tool");
  }
});