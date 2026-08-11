import json, random, os, math
from pathlib import Path
from datetime import datetime, timedelta

HERE = Path(__file__).parent
DATA_DIR = HERE.parent / "data"

def gen_financial(n=2000):
    random.seed(42)
    companies = [
        "TechCorp Inc", "GreenEnergy Co", "HealthPlus Ltd", "FinanceGroup",
        "RetailMega", "AutoDrive Corp", "CloudNine Systems", "BioGen Labs",
        "RealEstate Pro", "MediaStream Inc", "AeroSpace Dynamics", "ConsumerBrands",
        "DataFlow Analytics", "CyberShield Security", "AgriTech Solutions"
    ]
    sectors = ["Technology", "Energy", "Healthcare", "Finance", "Retail",
               "Automotive", "Cloud Computing", "Biotechnology", "Real Estate",
               "Media", "Aerospace", "Consumer Goods", "Data Analytics",
               "Cybersecurity", "Agriculture"]
    out = []
    base_time = datetime(2024, 1, 1)
    for i in range(n):
        idx = i % len(companies)
        company = companies[idx]
        sector = sectors[idx]
        revenue = round(random.lognormvariate(18, 1), 2)
        cogs = round(revenue * random.uniform(0.4, 0.7), 2)
        gross_profit = round(revenue - cogs, 2)
        opex = round(revenue * random.uniform(0.15, 0.35), 2)
        operating_income = round(gross_profit - opex, 2)
        interest = round(revenue * random.uniform(0.01, 0.05), 2)
        tax_rate = random.uniform(0.15, 0.30)
        net_income = round((operating_income - interest) * (1 - tax_rate), 2)
        total_assets = round(revenue * random.uniform(1.5, 4), 2)
        current_assets = round(total_assets * random.uniform(0.2, 0.5), 2)
        total_liabilities = round(total_assets * random.uniform(0.3, 0.7), 2)
        current_liabilities = round(total_liabilities * random.uniform(0.3, 0.6), 2)
        equity = round(total_assets - total_liabilities, 2)
        quarter = f"Q{(i % 4) + 1}"
        year = 2024
        report_date = base_time + timedelta(days=(i // 4) * 90)
        out.append({
            "id": f"fin_{i:06d}",
            "company": company,
            "sector": sector,
            "reporting_period": f"{quarter} {year}",
            "report_date": report_date.strftime("%Y-%m-%d"),
            "revenue": revenue,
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
            "cash_and_equivalents": round(current_assets * random.uniform(0.1, 0.4), 2),
            "debt_to_equity": round(total_liabilities / max(equity, 1), 4),
            "current_ratio": round(current_assets / max(current_liabilities, 1), 2),
            "gross_margin": round(gross_profit / max(revenue, 1), 4),
            "net_margin": round(net_income / max(revenue, 1), 4),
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
