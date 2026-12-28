"""File-type classifier — the ingestion-layer router gate.

Before any automation runs, decide WHAT a dropped file is and therefore WHERE it
goes. Decoupled from every automation: it serves all of them and rejects junk
cheaply (before spinning up an expensive worker). Reads headers + a few sample
rows (~1¢). The watcher owns the route map; this just answers "what is it".
"""
import json
from typing import Literal

from pydantic import BaseModel, Field

from app.claude.client import MODEL, _cost, client


class FileClassification(BaseModel):
    file_type: Literal["raw_procurement", "supplier_returned", "other"]
    confidence: float = Field(description="0..1")
    reason: str = Field(description="One short sentence")


_SYSTEM = """Classify a spreadsheet for a procurement automation pipeline.

You get the file's column headers and a few sample rows. Decide its type:
- raw_procurement: a customer's raw spend/purchase data — product descriptions,
  quantities, unit prices, maybe part numbers / UoM / dates. The INPUT to
  consolidation.
- supplier_returned: a benchmark file a supplier sent back — has the customer's
  items AND supplier-quoted prices / supplier part numbers / savings columns
  side by side. (Goes to savings comparison, not consolidation.)
- other: anything else — employee rosters, invoices, notes, templates, or any
  non-procurement data.

Judge from BOTH the headers and the sample values. Return the type, a confidence
(0..1), and a one-sentence reason."""


def classify_file(df) -> tuple[FileClassification, float]:
    payload = {"headers": [str(c) for c in df.columns],
               "sample_rows": df.head(5).to_dict(orient="records")}
    resp = client().messages.parse(
        model=MODEL, max_tokens=2000, thinking={"type": "disabled"},
        system=[{"type": "text", "text": _SYSTEM}],
        messages=[{"role": "user",
                   "content": "Classify this file:\n\n" + json.dumps(payload, default=str)}],
        output_format=FileClassification,
    )
    return resp.parsed_output, _cost(resp.usage)
