"""Classifier gate proof — does it tell apart the 3 file types + route them?

Run:  python -m scripts.run_classifier
"""
import pandas as pd

from app.execution.classifier import classify_file
from app.execution.raw_generator import generate_raw
from app.execution.watcher import ROUTES

SAMPLES = {
    "raw spend file": pd.DataFrame(generate_raw(20)),
    "supplier-returned file": pd.DataFrame([
        {"Item Desc": "Nitrile Glove S", "Customer Unit Price": 2.10,
         "Supplier Unit Price": 1.80, "Supplier Part#": "FSTN-9921", "Savings %": 14.3},
        {"Item Desc": "Hex Bolt 1/2in", "Customer Unit Price": 0.45,
         "Supplier Unit Price": 0.39, "Supplier Part#": "FSTN-3310", "Savings %": 13.3},
    ]),
    "employee roster (junk)": pd.DataFrame([
        {"Name": "Jane Doe", "Department": "Finance", "Salary": 92000, "Hire Date": "2021-03-01"},
        {"Name": "John Roe", "Department": "Ops", "Salary": 81000, "Hire Date": "2022-07-15"},
    ]),
}


def main() -> None:
    total = 0.0
    for label, df in SAMPLES.items():
        cls, cost = classify_file(df)
        total += cost
        route = ROUTES.get(cls.file_type, "skip")
        print(f"{label:<26} → {cls.file_type:<18} ({cls.confidence:.0%})  route={route}")
        print(f"    {cls.reason}\n")
    print(f"total classifier cost: ${total:.4f}")


if __name__ == "__main__":
    main()
