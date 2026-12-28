"""Generate realistic MESSY raw procurement data — the hard consolidation case.

Mirrors what a customer actually sends: thousands of lines, the same physical
product written many ways, part numbers sometimes present / sometimes embedded
in the description / sometimes absent, UoM inconsistency (box vs each) with the
price reflecting the UoM, and many transaction dates per product.

The generator KNOWS the ground truth (canonical product, true price-per-each,
units-per-box), so we can check whether the consolidation agent recovered it.
"""
import random

# Canonical products: the truth the messy lines should consolidate back to.
# each_price = true price per single unit. box_units = units in a "box"/"case".
CANON = [
    {"name": "Nitrile Gloves Small", "part": "NG-S100", "cat": "General MRO",
     "each": 2.00, "box_units": 100,
     "variants": ["Nitrile Glove S", "Nitrile Gloves Small", "Nitrile Glove Size S",
                  "Nitrile Glv Sm", "Nitrile Glove Sz S 100/BX", "NITRILE GLOVES SMALL"]},
    {"name": "Nitrile Gloves Medium", "part": "NG-M100", "cat": "General MRO",
     "each": 2.10, "box_units": 100,
     "variants": ["Nitrile Glove M", "Nitrile Gloves Medium", "Nitrile Glove Size M",
                  "Nitrile Glv Med", "Nitrile Glove Sz M 100ct"]},
    {"name": "Safety Glasses Clear", "part": "SG-CL", "cat": "General MRO",
     "each": 3.20, "box_units": 12,
     "variants": ["Safety Glasses Clear", "Safety Glass Clear Anti-Fog",
                  "Sfty Glasses Clr", "Safety Glasses, Clear (dozen)"]},
    {"name": "Hex Bolt 1/2 in", "part": "HB-050", "cat": "General MRO",
     "each": 0.45, "box_units": 50,
     "variants": ["Hex Bolt 1/2in", "Hex Bolt 0.5 inch", "Hexbolt 1/2\"",
                  "Hex Bolt Half Inch box/50", "HEX BOLT 1/2 IN"]},
    {"name": "Cutting Fluid 5 Gallon", "part": "CF-5G", "cat": "General MRO",
     "each": 17.80, "box_units": 5,   # sold by gallon; "pail" = 5 gal
     "variants": ["Cutting Fluid 5 Gallon Pail", "Cutting Fluid 5gal",
                  "Cutting Fluid Pail (5 GAL)", "Cut Fluid 5G"]},
    {"name": "Copy Paper 8.5x11", "part": "CP-8511", "cat": "Office Supplies",
     "each": 4.20, "box_units": 10,   # case = 10 reams
     "variants": ["Copy Paper 8.5x11", "Copy Paper Letter 10-ream case",
                  "CopyPaper 8.5 x 11", "Copy Paper Ltr CS/10"]},
    {"name": "LED Tube T8 4ft", "part": "LED-T8", "cat": "Electrical MRO",
     "each": 6.75, "box_units": 25,
     "variants": ["LED Tube T8 4ft", "LED Tube T8 4 ft 32W", "LEDTube T8 4ft",
                  "LED T8 Tube 4' case/25"]},
    {"name": "Circuit Breaker 20A", "part": "CB-20A", "cat": "Electrical MRO",
     "each": 8.90, "box_units": 10,
     "variants": ["Circuit Breaker 20A 1-Pole", "Ckt Breaker 20 Amp",
                  "Circuit Breaker 20A", "CircuitBreaker 20A 1P"]},
    {"name": "Stretch Wrap 18in", "part": "SW-18", "cat": "Packaging",
     "each": 22.40, "box_units": 4,   # case = 4 rolls
     "variants": ["Stretch Wrap 18in x 1500ft", "Stretch Wrap 18\" roll",
                  "StretchWrap 18in", "Stretch Film 18in case/4"]},
    {"name": "Corrugated Box 12x12x12", "part": "CB-121212", "cat": "Packaging",
     "each": 0.88, "box_units": 25,   # bundle = 25
     "variants": ["Corrugated Box 12x12x12 32ECT", "Corr Box 12x12x12",
                  "Box 12 x 12 x 12", "Corrugated Carton 12-12-12 bundle/25"]},
    {"name": "Pipette Tips 1000uL", "part": "PT-1000", "cat": "Lab Supplies",
     "each": 0.32, "box_units": 96,   # rack of 96
     "variants": ["Pipette Tips 1000uL", "Pipette Tip 1000 uL rack/96",
                  "PipetteTips 1000uL", "Pipette Tips 1mL"]},
    {"name": "Disposable Lab Coat XL", "part": "LC-XL", "cat": "Lab Supplies",
     "each": 2.20, "box_units": 25,
     "variants": ["Disposable Lab Coats XL", "Lab Coat XL case/25",
                  "Disp Lab Coat X-Large", "LabCoat XL"]},
    {"name": "Wire Connector Assorted", "part": "WC-ASST", "cat": "Electrical MRO",
     "each": 0.03, "box_units": 500,   # pack of 500
     "variants": ["Wire Connector Assorted 500pk", "Wire Connectors Asst",
                  "WireConnector Assorted", "Wire Nut Assorted pk/500"]},
    {"name": "Ballpoint Pen Black", "part": "PEN-BK", "cat": "Office Supplies",
     "each": 0.18, "box_units": 12,   # dozen
     "variants": ["Ballpoint Pens Black dozen", "Pen Ballpoint Blk",
                  "Ballpoint Pen Black DZ", "BallpointPen Black"]},
    {"name": "Forklift Propane Tank 33lb", "part": "PROP-33", "cat": "Material Handling",
     "each": 78.00, "box_units": 1,
     "variants": ["Forklift Propane Tank 33lb", "Propane Tank 33 lb",
                  "Forklift LPG Tank 33lb", "Propane Cyl 33#"]},
    {"name": "Pallet Jack 5500lb", "part": "PJ-5500", "cat": "Material Handling",
     "each": 320.00, "box_units": 1,
     "variants": ["Pallet Jack 5500lb", "Pallet Jack 5500 lb", "Hand Pallet Jack 5500#"]},
]

UOM_FORMS = {"each": ["EA", "each", "EACH", "ea"], "box": ["BX", "box", "BOX", "case", "CS"]}


def _mangle(s: str, rng: random.Random) -> str:
    """Random spacing/case noise — the 'space vs no space' problem."""
    r = rng.random()
    if r < 0.18:
        return s.replace(" ", "")            # NitrileGloveS
    if r < 0.30:
        return s.replace(" ", "  ")          # double spaces
    if r < 0.40:
        return s.lower()
    if r < 0.48:
        return s.upper()
    return s


def generate_raw(n_target: int = 300, seed: int = 11) -> list[dict]:
    """Produce ~n_target messy raw lines across the canonical products + dates."""
    rng = random.Random(seed)
    rows: list[dict] = []
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)

    per = max(4, n_target // len(CANON))
    for c in CANON:
        k = per + rng.randint(-3, 5)
        for _ in range(k):
            desc = _mangle(rng.choice(c["variants"]), rng)

            # part number: present / embedded-in-desc / absent
            pn_roll = rng.random()
            part = None
            if pn_roll < 0.65:
                part = c["part"]
            elif pn_roll < 0.78:
                desc = f"{desc} PN:{c['part']}"   # embedded — must be extracted
            # else absent → must group by normalized description

            # UoM + price reflecting the UoM (the trap)
            u = rng.random()
            if u < 0.55 or c["box_units"] == 1:
                uom = rng.choice(UOM_FORMS["each"])
                price = round(c["each"] * rng.uniform(0.97, 1.06), 2)  # small drift
            else:
                uom = rng.choice(UOM_FORMS["box"])
                price = round(c["each"] * c["box_units"] * rng.uniform(0.97, 1.06), 2)
            if rng.random() < 0.06:
                uom = ""   # missing UoM

            qty = rng.randint(5, 800)
            dt = now - timedelta(days=rng.uniform(1, 360))
            row = {
                "description": desc,
                "part_number": part if part else "",
                "uom": uom,
                "unit_price": price,
                "quantity": qty,
                "date": dt.strftime("%Y-%m-%d"),
            }
            rows.append(row)

    rng.shuffle(rows)
    return rows
