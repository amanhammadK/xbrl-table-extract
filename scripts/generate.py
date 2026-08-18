import json, random, os, math
from pathlib import Path
from datetime import datetime, timedelta

HERE = Path(__file__).parent
DATA_DIR = HERE.parent / "data"

def gen_financial(n=2000):
    random.seed(42)
    companies = {
        "TechCorp Inc": {"sector": "Technology", "rev_base": 5e9, "growth": 0.15, "margin": 0.25},
        "GreenEnergy Co": {"sector": "Energy", "rev_base": 2e9, "growth": 0.20, "margin": 0.12},
        "HealthPlus Ltd": {"sector": "Healthcare", "rev_base": 8e9, "growth": 0.08, "margin": 0.18},
        "FinanceGroup": {"sector": "Finance", "rev_base": 12e9, "growth": 0.06, "margin": 0.22},
        "RetailMega": {"sector": "Retail", "rev_base": 25e9, "growth": 0.04, "margin": 0.08},
        "AutoDrive Corp": {"sector": "Automotive", "rev_base": 15e9, "growth": 0.10, "margin": 0.10},
        "CloudNine Systems": {"sector": "Cloud Computing", "rev_base": 3e9, "growth": 0.25, "margin": 0.20},
        "BioGen Labs": {"sector": "Biotechnology", "rev_base": 1e9, "growth": 0.30, "margin": -0.05},
        "RealEstate Pro": {"sector": "Real Estate", "rev_base": 4e9, "growth": 0.05, "margin": 0.30},
        "MediaStream Inc": {"sector": "Media", "rev_base": 6e9, "growth": 0.12, "margin": 0.15},
        "AeroSpace Dynamics": {"sector": "Aerospace", "rev_base": 10e9, "growth": 0.07, "margin": 0.12},
        "ConsumerBrands": {"sector": "Consumer Goods", "rev_base": 7e9, "growth": 0.03, "margin": 0.14},
        "DataFlow Analytics": {"sector": "Data Analytics", "rev_base": 1.5e9, "growth": 0.35, "margin": 0.22},
        "CyberShield Security": {"sector": "Cybersecurity", "rev_base": 0.8e9, "growth": 0.40, "margin": 0.18},
        "AgriTech Solutions": {"sector": "Agriculture", "rev_base": 2e9, "growth": 0.10, "margin": 0.10},
    }
    quarters = ["Q1", "Q2", "Q3", "Q4"]
    out = []
    base_time = datetime(2024, 1, 1)
    for i in range(n):
        company_name = list(companies.keys())[i % len(companies)]
        info = companies[company_name]
        quarter_idx = i // len(companies)
        q = quarters[quarter_idx % 4]
        year = 2024 + quarter_idx // 4
        quarter_growth = info["growth"] * (1 + random.gauss(0, 0.2))
        seasonal = 1.0
        if q == "Q4":
            seasonal = 1.15
        elif q == "Q1":
            seasonal = 0.90
        revenue = info["rev_base"] * seasonal * (1 + quarter_growth) ** quarter_idx * random.uniform(0.9, 1.1)
        cogs_ratio = 1 - info["margin"] + random.gauss(0, 0.03)
        cogs_ratio = max(0.3, min(0.8, cogs_ratio))
        cogs = round(revenue * cogs_ratio, 2)
        gross_profit = round(revenue - cogs, 2)
        opex_ratio = random.uniform(0.12, 0.30)
        opex = round(revenue * opex_ratio, 2)
        operating_income = round(gross_profit - opex, 2)
        interest = round(revenue * random.uniform(0.01, 0.05), 2)
        tax_rate = random.uniform(0.15, 0.30)
        net_income = round((operating_income - interest) * (1 - tax_rate), 2)
        total_assets = round(revenue * random.uniform(1.5, 4), 2)
        current_assets = round(total_assets * random.uniform(0.2, 0.5), 2)
        total_liabilities = round(total_assets * random.uniform(0.3, 0.7), 2)
        current_liabilities = round(total_liabilities * random.uniform(0.3, 0.6), 2)
        equity = round(total_assets - total_liabilities, 2)
        cash = round(current_assets * random.uniform(0.1, 0.4), 2)
        report_date = base_time + timedelta(days=quarter_idx * 90)
        out.append({
            "id": f"fin_{i:06d}",
            "company": company_name,
            "sector": info["sector"],
            "reporting_period": f"{q} {year}",
            "report_date": report_date.strftime("%Y-%m-%d"),
            "revenue": round(revenue, 2),
            "cost_of_goods_sold": cogs,
            "gross_profit": gross_profit,
            "operating_expenses": opex,
            "operating_income": operating_income,
            "interest_expense": interest,
            "tax_rate": round(tax_rate, 4),
            "net_income": net_income,
            "total_assets": total_assets,
            "current_assets": current_assets,
            "total_liabilities": total_liabilities,
            "current_liabilities": current_liabilities,
            "shareholders_equity": equity,
            "cash_and_equivalents": cash,
            "debt_to_equity": round(total_liabilities / max(equity, 1), 4),
            "current_ratio": round(current_assets / max(current_liabilities, 1), 2),
            "gross_margin": round(gross_profit / max(revenue, 1), 4),
            "net_margin": round(net_income / max(revenue, 1), 4),
            "roe": round(net_income / max(equity, 1), 4),
            "roa": round(net_income / max(total_assets, 1), 4),
            "operating_margin": round(operating_income / max(revenue, 1), 4),
            "quarter_over_quarter_growth": round(quarter_growth * 100, 2),
            "asset_turnover": round(revenue / max(total_assets, 1), 4),
            "working_capital": round(current_assets - current_liabilities, 2),
        })
    return out

def main():
    data = gen_financial()
    DATA_DIR.mkdir(exist_ok=True)
    out = DATA_DIR / "dataset.json"
    out.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Generated {len(data)} financial statement records")
    print(f"Saved to {out}")

if __name__ == "__main__":
    main()
