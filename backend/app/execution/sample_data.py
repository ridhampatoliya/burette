"""A realistic MESSY raw procurement file — the kind a customer actually sends.

Mirrors the pain the GPO analyst described: UoMs missing or buried in the
description, part numbers instead of clean names, inconsistent price formats,
mixed categories. This is the input the execution agent has to clean.
"""

# Each row is roughly what lands in a customer spreadsheet — deliberately messy.
RAW_PROCUREMENT = [
    {"description": "Nitrile Gloves Large 100/BX", "unit_price": "12.50", "qty": "240"},
    {"description": "Safety Glasses Clear Anti-Fog", "unit_price": "$3.20", "qty": 480, "uom": "EA"},
    {"description": "Grainger 1ABC2 Hex Bolt 1/2in", "unit_price": 0.45, "qty": "5000"},
    {"description": "Cutting Fluid 5 Gallon Pail", "unit_price": "89", "qty": "60"},
    {"description": "Copy Paper 8.5x11 10-ream case", "unit_price": "42.00", "qty": 120, "uom": "CS"},
    {"description": "LED Tube T8 4ft 32W", "unit_price": "6.75", "qty": "800"},
    {"description": "Circuit Breaker 20A 1-Pole", "unit_price": "8.90", "qty": "150"},
    {"description": "Stretch Wrap 18in x 1500ft roll", "unit_price": "22.40", "qty": "300"},
    {"description": "Pipette Tips 1000uL rack of 96", "unit_price": "31.00", "qty": "45"},
    {"description": "Pallet Jack 5500lb", "unit_price": "₹ 21,000", "qty": "8"},
    {"description": "Corrugated Box 12x12x12 32ECT", "unit_price": "0.88", "qty": "12000"},
    {"description": "Disposable Lab Coats XL case/25", "unit_price": "55", "qty": "80"},
    {"description": "Wire Connector Assorted 500pk", "unit_price": "14.20", "qty": "200"},
    {"description": "Ballpoint Pens Black dozen", "unit_price": "2.10", "qty": "600"},
    {"description": "Forklift Propane Tank 33lb", "unit_price": "78.00", "qty": "40"},
]
