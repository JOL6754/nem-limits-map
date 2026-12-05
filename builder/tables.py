"""Hand-built tables for the limiting-lines map.

STATIONS: approximate substation locations (lon, lat), to roughly 10-20 km.
ELEMENTS: transmission lines, transformers and the DC link, drawn station to
station (with a few waypoints) - schematic routes, not surveyed ones.
LIMITS: what each constraint equation seen in the dispatch files limits, in
plain words, and which drawn elements it monitors, which outage it assumes and
which trip it guards against.

Line numbers and end points come from Transgrid and AEMO documents (Transgrid
options evaluation reports, AEMO high-impact outage lists and constraint
reports) and from WattClarity's notes on the line 6 outage. South Australia's
275 kV and 132 kV lines follow ElectraNet's network capacity report (2025) and
transmission annual planning reports; Victoria's follow AusNet's planning
reports; Tasmania's follow TasNetworks' North West Transmission Developments
documents. Where a source gave only the area, the route is drawn between the
nearest named substations.

Constraints not in LIMITS are read from their names by decode(), below.
"""
import re

# id: (name, lon, lat, region, label priority: 1 = all views, 2 = close-ups, 3 = close-ups if room)
STATIONS = {
    "ADL": ("Adelaide", 138.60, -34.85, "SA", 1),
    "RBT": ("Robertstown", 139.08, -34.00, "SA", 1),
    "BUN": ("Bundey", 139.30, -33.93, "SA", 2),
    "NWB": ("North West Bend", 139.67, -34.03, "SA", 2),
    "MON": ("Monash", 140.60, -34.25, "SA", 2),
    "TBD": ("Tailem Bend", 139.45, -35.26, "SA", 3),
    "SEA": ("South East", 140.78, -37.72, "SA", 2),
    "HEY": ("Heywood", 141.63, -38.13, "VIC", 2),
    "MLB": ("Moorabool", 144.21, -37.98, "VIC", 3),
    "MEL": ("Melbourne", 144.96, -37.81, "VIC", 1),
    "SMG": ("South Morang", 145.09, -37.63, "VIC", 3),
    "BAL": ("Ballarat", 143.86, -37.56, "VIC", 3),
    "BEN": ("Bendigo", 144.28, -36.76, "VIC", 3),
    "HOR": ("Horsham", 142.20, -36.72, "VIC", 3),
    "KER": ("Kerang", 143.92, -35.73, "VIC", 3),
    "WEM": ("Wemen", 142.62, -34.79, "VIC", 2),
    "RCL": ("Red Cliffs", 142.19, -34.31, "VIC", 2),
    "SHE": ("Shepparton", 145.40, -36.38, "VIC", 3),
    "GLN": ("Glenrowan", 146.22, -36.46, "VIC", 3),
    "DDG": ("Dederang", 147.03, -36.47, "VIC", 2),
    "WOD": ("Wodonga", 146.89, -36.12, "VIC", 2),
    "BUR": ("Buronga", 142.18, -34.17, "NSW", 1),
    "BLD": ("Balranald", 143.56, -34.64, "NSW", 3),
    "DPT": ("Darlington Point", 146.00, -34.63, "NSW", 2),
    "DIN": ("Dinawan", 145.85, -35.00, "NSW", 2),
    "WAG": ("Wagga", 147.34, -35.17, "NSW", 1),
    "WGN": ("Wagga North", 147.38, -35.08, "NSW", 3),
    "JIN": ("Jindera", 146.88, -35.96, "NSW", 2),
    "LTU": ("Lower Tumut", 148.27, -35.63, "NSW", 1),
    "UTU": ("Upper Tumut", 148.38, -35.93, "NSW", 2),
    "MUR": ("Murray", 148.18, -36.24, "NSW", 2),
    "GAD": ("Gadara", 148.22, -35.32, "NSW", 3),
    "BRJ": ("Burrinjuck", 148.60, -35.00, "NSW", 3),
    "MRB": ("Murrumburrah", 148.35, -34.55, "NSW", 3),
    "YAS": ("Yass", 148.93, -34.86, "NSW", 1),
    "CBR": ("Canberra", 149.04, -35.22, "NSW", 1),
    "QBN": ("Queanbeyan", 149.23, -35.35, "NSW", 3),
    "CAP": ("Capital", 149.47, -35.13, "NSW", 2),
    "COL": ("Collector", 149.43, -34.91, "NSW", 2),
    "GUL": ("Gullen Range", 149.45, -34.58, "NSW", 2),
    "MAR": ("Marulan", 149.99, -34.71, "NSW", 1),
    "BAN": ("Bannaby", 149.96, -34.44, "NSW", 2),
    "KGV": ("Kangaroo Valley", 150.53, -34.73, "NSW", 2),
    "DAP": ("Dapto", 150.78, -34.50, "NSW", 2),
    "AVO": ("Avon", 150.65, -34.38, "NSW", 3),
    "SYD": ("Sydney", 150.90, -33.85, "NSW", 1),
    "MTP": ("Mt Piper", 150.03, -33.36, "NSW", 2),
    "WEL": ("Wellington", 148.95, -32.56, "NSW", 2),
    "WOL": ("Wollar", 149.95, -32.37, "NSW", 3),
    "MOL": ("Molong", 148.87, -33.10, "NSW", 3),
    "MAN": ("Manildra", 148.69, -33.18, "NSW", 3),
    "ORN": ("Orange North", 149.11, -33.25, "NSW", 3),
    "PKS": ("Parkes", 148.18, -33.13, "NSW", 3),
    "CRR": ("Crudine Ridge", 149.67, -32.92, "NSW", 3),
    # Eastern Victoria, where Basslink lands
    "LYA": ("Loy Yang", 146.58, -38.25, "VIC", 2),
    "HWD": ("Hazelwood", 146.39, -38.27, "VIC", 3),
    "ROW": ("Rowville", 145.24, -37.93, "VIC", 3),
    # Tasmania (220 kV backbone, schematic)
    "GTN": ("George Town", 146.84, -41.12, "TAS", 1),
    "SHF": ("Sheffield", 146.33, -41.38, "TAS", 2),
    "FAR": ("Farrell", 145.55, -41.78, "TAS", 3),
    "HAD": ("Hadspen", 147.06, -41.50, "TAS", 3),
    "PAL": ("Palmerston", 147.17, -41.66, "TAS", 2),
    "WAD": ("Waddamana", 146.74, -42.12, "TAS", 3),
    "LIA": ("Liapootah", 146.47, -42.30, "TAS", 3),
    "HOB": ("Hobart", 147.30, -42.88, "TAS", 1),
    "BRN": ("Burnie", 145.88, -41.07, "TAS", 3),
    "SMT": ("Smithton", 145.12, -40.85, "TAS", 3),
    # South Australia: Adelaide's northern and eastern substations
    "PAR": ("Para", 138.69, -34.76, "SA", 2),
    "MNP": ("Munno Para", 138.70, -34.66, "SA", 3),
    "TPW": ("Templers West", 138.66, -34.46, "SA", 3),
    "TKL": ("Tungkillo", 139.08, -34.82, "SA", 3),
    "CHG": ("Cherry Gardens", 138.66, -35.07, "SA", 3),
    "ANC": ("Angas Creek", 139.06, -34.53, "SA", 3),
    # SA mid north and upper north
    "DVN": ("Davenport", 137.81, -32.46, "SA", 2),
    "BGM": ("Bungama", 138.09, -33.19, "SA", 3),
    "BRK": ("Brinkworth", 138.40, -33.69, "SA", 3),
    "BLW": ("Blyth West", 138.40, -33.84, "SA", 3),
    "MLK": ("Mt Lock", 138.52, -33.08, "SA", 3),
    "BLL": ("Belalie", 138.64, -33.18, "SA", 3),
    "WLL": ("Willalo", 138.86, -33.37, "SA", 3),
    "CNW": ("Canowie", 138.80, -33.45, "SA", 3),
    "MKT": ("Mokota", 138.93, -33.62, "SA", 3),
    "SNT": ("Snowtown", 138.18, -33.77, "SA", 3),
    "HUM": ("Hummocks", 138.05, -34.12, "SA", 3),
    "RDH": ("Redhill", 138.22, -33.54, "SA", 3),
    "MNT": ("Mintaro", 138.73, -33.91, "SA", 3),
    "WTL": ("Waterloo", 138.88, -33.98, "SA", 3),
    "WTE": ("Waterloo East", 139.00, -33.99, "SA", 3),
    # Eyre and Yorke peninsulas
    "CUL": ("Cultana", 137.57, -32.86, "SA", 3),
    "YAD": ("Yadnarie", 136.43, -33.64, "SA", 3),
    "PLN": ("Port Lincoln", 135.84, -34.68, "SA", 2),
    "ARW": ("Ardrossan West", 137.85, -34.43, "SA", 3),
    "DAL": ("Dalrymple", 137.74, -34.93, "SA", 3),
    # Murraylands and the South East
    "MNM": ("Mannum", 139.30, -34.91, "SA", 3),
    "MOB": ("Mobilong", 139.26, -35.10, "SA", 3),
    "KTH": ("Keith", 140.36, -36.10, "SA", 3),
    "KCG": ("Kincraig", 140.76, -36.96, "SA", 3),
    "PNW": ("Penola West", 140.78, -37.38, "SA", 3),
    "SNG": ("Snuggery", 140.42, -37.66, "SA", 3),
    "MYR": ("Mayurra", 140.37, -37.55, "SA", 3),
    "BLN": ("Blanche", 140.78, -37.83, "SA", 3),
    # Victoria
    "MBT": ("Mount Beauty", 147.17, -36.74, "VIC", 3),
    "EIL": ("Eildon", 145.91, -37.23, "VIC", 3),
    "TTS": ("Thomastown", 145.02, -37.68, "VIC", 3),
    "TRG": ("Terang", 142.92, -38.24, "VIC", 3),
    "GTS": ("Geelong", 144.35, -38.10, "VIC", 3),
    "YLN": ("Yallourn", 146.37, -38.18, "VIC", 3),
    "CBN": ("Cranbourne", 145.30, -38.09, "VIC", 3),
    "TYB": ("Tyabb", 145.18, -38.26, "VIC", 3),
    "APD": ("Portland", 141.59, -38.33, "VIC", 3),
    # NSW: far west, Riverina and the ACT
    "BKH": ("Broken Hill", 141.47, -31.97, "NSW", 2),
    "CLY": ("Coleambally", 145.88, -34.80, "NSW", 3),
    "DEN": ("Deniliquin", 144.96, -35.53, "NSW", 3),
    "FIN": ("Finley", 145.58, -35.64, "NSW", 3),
    "YNC": ("Yanco", 146.41, -34.61, "NSW", 3),
    "GRF": ("Griffith", 146.05, -34.29, "NSW", 3),
    "WDL": ("Williamsdale", 149.14, -35.57, "NSW", 3),
    "CMA": ("Cooma", 149.13, -36.24, "NSW", 3),
}

# id: (name, number, kV, kind, path, interconnector, positive flow follows path?)
# kind: ac | dc | tx (transformer, drawn at its station). A path lists station ids
# and (lon, lat) waypoints.
ELEMENTS = {
    # EnergyConnect (NSW1-SA1, + = NSW to SA): drawn NSW end first
    "PEC_DW": ("EnergyConnect: Wagga – Dinawan", "", 330, "ac", ["WAG", (146.6, -35.12), "DIN"], "NSW1-SA1", True),
    "PEC_DB": ("EnergyConnect: Dinawan – Buronga", "", 330, "ac", ["DIN", (144.9, -34.85), (143.56, -34.52), "BUR"], "NSW1-SA1", True),
    "PEC_BB": ("EnergyConnect: Buronga – Bundey", "", 330, "ac", ["BUR", (141.0, -33.98), (140.2, -33.86), "BUN"], "NSW1-SA1", True),
    "PEC_RB": ("EnergyConnect: Bundey – Robertstown", "", 275, "ac", ["BUN", "RBT"], "NSW1-SA1", True),
    # Heywood (V-SA, + = VIC to SA)
    "HEY_SE": ("Heywood – South East", "", 275, "ac", ["HEY", (141.2, -37.95), "SEA"], "V-SA", True),
    "SE_TB": ("South East – Tailem Bend", "", 275, "ac", ["SEA", (140.2, -36.6), "TBD"], "", True),
    "TB_CHG": ("Tailem Bend – Cherry Gardens", "", 275, "ac", ["TBD", (139.05, -35.22), "CHG"], "", True),
    "TB_TKL": ("Tailem Bend – Tungkillo", "", 275, "ac", ["TBD", "TKL"], "", True),
    "RB_PAR": ("Robertstown – Para", "", 275, "ac", ["RBT", (139.0, -34.42), "PAR"], "", True),
    "RB_TKL": ("Robertstown – Tungkillo", "", 275, "ac", ["RBT", (139.13, -34.42), "TKL"], "", True),
    "TKL_PAR": ("Tungkillo – Para", "", 275, "ac", ["TKL", "PAR"], "", True),
    "PAR_ADL": ("Para – Torrens Island and Magill", "", 275, "ac", ["PAR", "ADL"], "", True),
    "CHG_ADL": ("Cherry Gardens – Torrens Island", "", 275, "ac", ["CHG", "ADL"], "", True),
    # Murraylink (V-S-MNSP1, + = VIC to SA) and the SA Riverland 132 kV lines
    "MLINK": ("Murraylink (DC)", "", 150, "dc", ["RCL", (141.4, -34.26), "MON"], "V-S-MNSP1", True),
    "MHNW": ("Monash – North West Bend (2 lines)", "", 132, "ac", ["MON", (140.1, -34.17), "NWB"], "", True),
    "NWRB": ("North West Bend – Robertstown (2 lines)", "", 132, "ac", ["NWB", "RBT"], "", True),
    # Victoria
    "HEY_MLB": ("Heywood – Moorabool", "", 500, "ac", ["HEY", (142.8, -38.05), "MLB"], "", True),
    "MLB_MEL": ("Moorabool – Melbourne", "", 500, "ac", ["MLB", "MEL"], "", True),
    "MEL_SMG": ("Melbourne – South Morang", "", 500, "ac", ["MEL", "SMG"], "", True),
    "SMG_DDG": ("South Morang – Dederang", "", 330, "ac", ["SMG", (146.1, -37.0), "DDG"], "", True),
    "DDG_MUR": ("Dederang – Murray (lines 67 and 68)", "67/68", 330, "ac", ["DDG", (147.6, -36.42), "MUR"], "VIC1-NSW1", True),
    "DDG_WOD": ("Dederang – Wodonga", "", 330, "ac", ["DDG", "WOD"], "", True),
    "L060": ("Wodonga – Jindera", "060", 330, "ac", ["WOD", "JIN"], "", True),
    "RCL_WEM": ("Red Cliffs – Wemen", "", 220, "ac", ["RCL", "WEM"], "", True),
    "WEM_KER": ("Wemen – Kerang", "", 220, "ac", ["WEM", "KER"], "", True),
    "KER_BEN": ("Kerang – Bendigo", "", 220, "ac", ["KER", "BEN"], "", True),
    "RCL_HOR": ("Red Cliffs – Horsham", "", 220, "ac", ["RCL", (142.0, -35.5), "HOR"], "", True),
    "HOR_BAL": ("Horsham – Ballarat", "", 220, "ac", ["HOR", "BAL"], "", True),
    "BAL_MLB": ("Ballarat – Moorabool", "", 220, "ac", ["BAL", "MLB"], "", True),
    "BEN_BAL": ("Bendigo – Ballarat", "", 220, "ac", ["BEN", "BAL"], "", True),
    "BEN_DDG": ("Bendigo – Shepparton – Glenrowan – Dederang", "", 220, "ac", ["BEN", "SHE", "GLN", "DDG"], "", True),
    # South-west NSW
    "L0X1": ("Red Cliffs – Buronga", "0X1", 330, "ac", ["RCL", "BUR"], "", True),
    "X5": ("Buronga – Balranald – Darlington Point", "X5", 220, "ac", ["BUR", "BLD", "DPT"], "", True),
    "L63": ("Darlington Point – Wagga", "63", 330, "ac", ["DPT", "WAG"], "", True),
    "L62": ("Wagga – Jindera", "62", 330, "ac", ["WAG", "JIN"], "", True),
    "L9R6": ("Wagga – Wagga North 132 kV", "9R6", 132, "ac", ["WAG", "WGN"], "", True),
    "L991": ("Wagga North – Murrumburrah 132 kV", "991", 132, "ac", ["WGN", "MRB"], "", True),
    "L99M": ("Murrumburrah – Yass 132 kV", "99M", 132, "ac", ["MRB", "YAS"], "", True),
    "L993": ("Wagga – Gadara 132 kV", "993", 132, "ac", ["WAG", "GAD"], "", True),
    "L970": ("Burrinjuck – Yass 132 kV", "970", 132, "ac", ["BRJ", "YAS"], "", True),
    "L051": ("Wagga – Lower Tumut", "051", 330, "ac", ["WAG", (147.85, -35.38), "LTU"], "", True),
    # Snowy
    "L64": ("Lower Tumut – Upper Tumut", "64", 330, "ac", ["LTU", "UTU"], "", True),
    "L65": ("Upper Tumut – Murray", "65", 330, "ac", ["UTU", "MUR"], "", True),
    "L66": ("Lower Tumut – Murray", "66", 330, "ac", ["LTU", (148.13, -35.95), "MUR"], "", True),
    "LT_YAS": ("Lower Tumut – Yass", "", 330, "ac", ["LTU", (148.58, -35.12), "YAS"], "", True),
    "UT_YAS": ("Upper Tumut – Yass (via Ravine)", "2", 330, "ac", ["UTU", (148.72, -35.42), "YAS"], "", True),
    "UT_CBR": ("Upper Tumut – Canberra", "1", 330, "ac", ["UTU", (148.75, -35.62), "CBR"], "", True),
    "LT_CBR": ("Lower Tumut – Canberra", "7", 330, "ac", ["LTU", (148.7, -35.4), "CBR"], "", True),
    # Southern NSW to Sydney
    "CBR_YAS": ("Canberra – Yass", "9", 330, "ac", ["CBR", "YAS"], "", True),
    "L6": ("Canberra – Capital", "6", 330, "ac", ["CBR", "CAP"], "", True),
    "CAP_KGV": ("Capital – Kangaroo Valley", "3W", 330, "ac", ["CAP", (150.0, -34.95), "KGV"], "", True),
    "KGV_DAP": ("Kangaroo Valley – Dapto", "18", 330, "ac", ["KGV", "DAP"], "", True),
    "L5": ("Yass – Marulan", "5", 330, "ac", ["YAS", (149.5, -34.77), "MAR"], "", True),
    "L3L": ("Yass – Collector", "3L", 330, "ac", ["YAS", "COL"], "", True),
    "L4": ("Collector – Marulan", "4", 330, "ac", ["COL", "MAR"], "", True),
    "YAS_GUL": ("Yass – Gullen Range", "3J", 330, "ac", ["YAS", "GUL"], "", True),
    "RYP": ("Rye Park wind farm connection", "", 330, "ac", [(149.05, -34.795), (148.96, -34.52)], "", True),
    "L61": ("Gullen Range – Bannaby", "61", 330, "ac", ["GUL", "BAN"], "", True),
    "L8": ("Marulan – Dapto", "8", 330, "ac", ["MAR", (150.45, -34.6), "DAP"], "", True),
    "L16": ("Marulan – Avon", "16", 330, "ac", ["MAR", "AVO"], "", True),
    "AVO_SYD": ("Avon – Sydney", "", 330, "ac", ["AVO", "SYD"], "", True),
    "DAP_SYD": ("Dapto – Sydney South", "11", 330, "ac", ["DAP", "SYD"], "", True),
    "BAN_SYD": ("Bannaby – Sydney West", "39", 330, "ac", ["BAN", "SYD"], "", True),
    "BAN_MTP": ("Bannaby – Mt Piper", "", 500, "ac", ["BAN", "MTP"], "", True),
    "MTP_SYD": ("Mt Piper – Sydney", "", 500, "ac", ["MTP", "SYD"], "", True),
    "L977": ("Canberra – Queanbeyan 132 kV", "977", 132, "ac", ["CBR", "QBN"], "", True),
    # Central west
    "L72": ("Wellington – Mt Piper", "72", 330, "ac", ["WEL", "MTP"], "", True),
    "WOL_WEL": ("Wollar – Wellington", "", 330, "ac", ["WOL", "WEL"], "", True),
    "WOL_MTP": ("Wollar – Mt Piper", "", 500, "ac", ["WOL", "MTP"], "", True),
    "L94P": ("Molong – Manildra 132 kV", "94P", 132, "ac", ["MOL", "MAN"], "", True),
    "L94K": ("Wellington – Parkes 132 kV", "94K", 132, "ac", ["WEL", "PKS"], "", True),
    "L94T": ("Molong – Orange North 132 kV", "94T", 132, "ac", ["MOL", "ORN"], "", True),
    "L945": ("Molong – Wellington 132 kV", "945", 132, "ac", ["MOL", "WEL"], "", True),
    "L9ML": ("Mt Piper – Crudine Ridge 132 kV", "9ML", 132, "ac", ["MTP", "CRR"], "", True),
    # SA mid north: four 275 kV routes from Davenport (Port Augusta) to Adelaide and Robertstown
    "DVN_MLK": ("Davenport – Mt Lock", "", 275, "ac", ["DVN", "MLK"], "", True),
    "MLK_CNW": ("Mt Lock – Canowie", "", 275, "ac", ["MLK", "CNW"], "", True),
    "CNW_RBT": ("Canowie – Robertstown", "", 275, "ac", ["CNW", "RBT"], "", True),
    "DVN_BLL": ("Davenport – Belalie", "", 275, "ac", ["DVN", "BLL"], "", True),
    "BLL_WLL": ("Belalie – Willalo", "", 275, "ac", ["BLL", "WLL"], "", True),
    "WLL_MKT": ("Willalo – Mokota", "", 275, "ac", ["WLL", "MKT"], "", True),
    "MKT_RBT": ("Mokota – Robertstown", "", 275, "ac", ["MKT", "RBT"], "", True),
    "DVN_BGM": ("Davenport – Bungama", "", 275, "ac", ["DVN", "BGM"], "", True),
    "BGM_BLW": ("Bungama – Blyth West", "", 275, "ac", ["BGM", "BLW"], "", True),
    "BLW_MNP": ("Blyth West – Munno Para", "", 275, "ac", ["BLW", "MNP"], "", True),
    "MNP_PAR": ("Munno Para – Para", "", 275, "ac", ["MNP", "PAR"], "", True),
    "BLW_PAR": ("Blyth West – Para", "", 275, "ac", ["BLW", (138.49, -34.31), "PAR"], "", True),
    "DVN_BRK": ("Davenport – Brinkworth", "", 275, "ac", ["DVN", (138.22, -33.12), "BRK"], "", True),
    "BRK_TPW": ("Brinkworth – Templers West", "", 275, "ac", ["BRK", "TPW"], "", True),
    "TPW_PAR": ("Templers West – Para", "", 275, "ac", ["TPW", "PAR"], "", True),
    "DVN_CUL": ("Davenport – Cultana (2 lines)", "", 275, "ac", ["DVN", "CUL"], "", True),
    # SA 132 kV: mid north, Yorke Peninsula, Eyre Peninsula, Murraylands, South East
    "BGM_HUM": ("Bungama – Snowtown – Hummocks 132 kV", "", 132, "ac", ["BGM", "SNT", "HUM"], "", True),
    "HUM_WTL": ("Hummocks – Waterloo 132 kV", "", 132, "ac", ["HUM", (138.5, -34.02), "WTL"], "", True),
    "WTL_TPW": ("Waterloo – Templers 132 kV", "", 132, "ac", ["WTL", "TPW"], "", True),
    "WTL_WTE": ("Waterloo – Waterloo East 132 kV", "", 132, "ac", ["WTL", "WTE"], "", True),
    "WTE_RBT": ("Waterloo East – Robertstown 132 kV (via Morgan–Whyalla pump station 4)", "", 132, "ac", ["WTE", "RBT"], "", True),
    "MNT_WTL": ("Mintaro – Waterloo 132 kV", "", 132, "ac", ["MNT", "WTL"], "", True),
    "RDH_BRK": ("Redhill – Brinkworth 132 kV", "", 132, "ac", ["RDH", "BRK"], "", True),
    "HUM_DAL": ("Hummocks – Ardrossan West – Dalrymple 132 kV", "", 132, "ac", ["HUM", "ARW", "DAL"], "", True),
    "CUL_YAD": ("Cultana – Yadnarie 132 kV", "", 132, "ac", ["CUL", "YAD"], "", True),
    "YAD_PLN": ("Yadnarie – Port Lincoln 132 kV", "", 132, "ac", ["YAD", "PLN"], "", True),
    "PAR_ANC": ("Para – Angas Creek 132 kV", "", 132, "ac", ["PAR", "ANC"], "", True),
    "MNM_TBD": ("Mannum – Mobilong – Tailem Bend 132 kV", "", 132, "ac", ["MNM", "MOB", "TBD"], "", True),
    "SEA_MYR": ("South East – Snuggery – Mayurra 132 kV", "", 132, "ac", ["SEA", "SNG", "MYR"], "", True),
    "SNG_BLN": ("Snuggery – Blanche 132 kV", "", 132, "ac", ["SNG", "BLN"], "", True),
    "SEA_PNW": ("South East – Penola West 132 kV", "", 132, "ac", ["SEA", "PNW"], "", True),
    "PNW_TBD": ("Penola West – Kincraig – Keith – Tailem Bend 132 kV", "", 132, "ac", ["PNW", "KCG", "KTH", "TBD"], "", True),
    # Victoria: Kiewa and Eildon hydro, the south west, Geelong, Latrobe Valley, Portland
    "DDG_MBT": ("Dederang – Mount Beauty", "", 220, "ac", ["DDG", "MBT"], "", True),
    "MBT_EIL": ("Mount Beauty – Eildon", "", 220, "ac", ["MBT", (146.55, -37.02), "EIL"], "", True),
    "EIL_TTS": ("Eildon – Thomastown", "", 220, "ac", ["EIL", (145.45, -37.45), "TTS"], "", True),
    "SMG_TTS": ("South Morang – Thomastown", "", 220, "ac", ["SMG", "TTS"], "", True),
    "MLB_TRG": ("Moorabool – Terang", "", 220, "ac", ["MLB", (143.6, -38.22), "TRG"], "", True),
    "MLB_GTS": ("Moorabool – Geelong", "", 220, "ac", ["MLB", "GTS"], "", True),
    "YLN_ROW": ("Yallourn – Rowville", "", 220, "ac", ["YLN", (145.8, -38.0), "ROW"], "", True),
    "YLN_HWD": ("Yallourn – Hazelwood", "", 220, "ac", ["YLN", "HWD"], "", True),
    "HWD_CBN": ("Hazelwood – Cranbourne", "", 500, "ac", ["HWD", (145.8, -38.2), "CBN"], "", True),
    "CBN_TYB": ("Cranbourne – Tyabb", "", 220, "ac", ["CBN", "TYB"], "", True),
    "HEY_APD": ("Heywood – Portland smelter", "", 500, "ac", ["HEY", "APD"], "", True),
    # NSW: Broken Hill, the south-west 132 kV ring, the ACT and the alpine 132 kV line
    "X2": ("Buronga – Broken Hill", "X2", 220, "ac", ["BUR", (141.85, -33.2), "BKH"], "", True),
    "DPT_CLY": ("Darlington Point – Coleambally 132 kV", "", 132, "ac", ["DPT", "CLY"], "", True),
    "CLY_DEN": ("Coleambally – Deniliquin 132 kV", "", 132, "ac", ["CLY", "DEN"], "", True),
    "L9R3": ("Deniliquin – Finley 132 kV", "9R3", 132, "ac", ["DEN", "FIN"], "", True),
    "FIN_WAG": ("Finley – Uranquinty – Wagga 132 kV", "", 132, "ac", ["FIN", (146.6, -35.42), "WAG"], "", True),
    "L994": ("Wagga – Yanco 132 kV", "994", 132, "ac", ["WAG", (146.9, -34.83), "YNC"], "", True),
    "DPT_GRF": ("Darlington Point – Griffith 132 kV", "", 132, "ac", ["DPT", "GRF"], "", True),
    "CBR_WDL": ("Canberra – Williamsdale", "", 330, "ac", ["CBR", (149.12, -35.4), "WDL"], "", True),
    "QBN_WDL": ("Queanbeyan – Williamsdale 132 kV", "", 132, "ac", ["QBN", "WDL"], "", True),
    "WDL_CMA": ("Williamsdale – Cooma 132 kV", "", 132, "ac", ["WDL", "CMA"], "", True),
    "CMA_MUR": ("Cooma – Munyang – Murray 132 kV", "", 132, "ac", ["CMA", (148.42, -36.4), "MUR"], "", True),
    # Tasmania: north west, west coast, south west and north east
    "SHF_BRN": ("Sheffield – Burnie", "", 220, "ac", ["SHF", "BRN"], "", True),
    "BRN_WLN": ("Burnie – Smithton – Woolnorth 110 kV", "", 110, "ac", ["BRN", "SMT", (144.74, -40.79)], "", True),
    "FAR_REE": ("Farrell – Reece – Granville Harbour", "", 220, "ac", ["FAR", (145.13, -41.73), (145.07, -41.80)], "", True),
    "FAR_JBT": ("Farrell – John Butters", "", 220, "ac", ["FAR", (145.53, -42.12)], "", True),
    "HOB_GOR": ("Chapel Street (Hobart) – Gordon", "", 220, "ac", ["HOB", (146.6, -42.86), (145.98, -42.73)], "", True),
    "HAD_MRO": ("Launceston – Scottsdale – Derby – Musselroe 110 kV", "", 110, "ac",
                ["HAD", (147.52, -41.16), (147.80, -41.15), (148.01, -40.78)], "", True),
    # Transformers (drawn as rings at their station)
    "BUTX": ("Buronga transformers", "", 330, "tx", ["BUR"], "", True),
    "YSTX": ("Yass 330/132 kV transformers", "", 330, "tx", ["YAS"], "", True),
    "WETX": ("Wemen transformer", "", 220, "tx", ["WEM"], "", True),
    "SETX": ("South East transformers", "", 275, "tx", ["SEA"], "", True),
    "DVTX": ("Davenport transformers", "", 275, "tx", ["DVN"], "", True),
    "BRTX": ("Brinkworth 275/132 kV transformers", "", 275, "tx", ["BRK"], "", True),
    "BGTX": ("Bungama 275/132 kV transformer", "", 275, "tx", ["BGM"], "", True),
    "RBTX": ("Robertstown 275/132 kV transformers", "", 275, "tx", ["RBT"], "", True),
    "TBTX": ("Tailem Bend transformers", "", 275, "tx", ["TBD"], "", True),
    "TPWTX": ("Templers West 275/132 kV transformers", "", 275, "tx", ["TPW"], "", True),
    "DDTX": ("Dederang 330/220 kV transformers", "", 330, "tx", ["DDG"], "", True),
    "SMTX": ("South Morang 330/220 kV transformers", "", 330, "tx", ["SMG"], "", True),
    "GNTX": ("Glenrowan transformers", "", 220, "tx", ["GLN"], "", True),
    "TGTX": ("Terang transformers", "", 220, "tx", ["TRG"], "", True),
    "HWTX": ("Hazelwood 500/220 kV transformers", "", 500, "tx", ["HWD"], "", True),
    "DPTX": ("Darlington Point 330/132 kV transformers", "", 330, "tx", ["DPT"], "", True),
    "BHTX": ("Broken Hill transformers", "", 220, "tx", ["BKH"], "", True),
    "PKTX": ("Parkes transformers", "", 132, "tx", ["PKS"], "", True),
    # Basslink (T-V-MNSP1, + = TAS to VIC) and the Latrobe Valley lines it feeds
    "BASSLINK": ("Basslink (DC)", "", 400, "dc", ["GTN", (146.93, -40.8), (147.06, -39.6), (147.10, -38.42), "LYA"], "T-V-MNSP1", True),
    "LYA_HWD": ("Loy Yang – Hazelwood", "", 500, "ac", ["LYA", "HWD"], "", True),
    "HWD_ROW": ("Hazelwood – Rowville", "", 500, "ac", ["HWD", (145.75, -38.10), "ROW"], "", True),
    "HWD_SMG": ("Hazelwood – South Morang", "", 500, "ac", ["HWD", (145.80, -37.85), "SMG"], "", True),
    "ROW_MEL": ("Rowville – Melbourne", "", 220, "ac", ["ROW", "MEL"], "", True),
    # Tasmania, 220 kV (schematic)
    "GTN_SHF": ("George Town – Sheffield", "", 220, "ac", ["GTN", "SHF"], "", True),
    "SHF_FAR": ("Sheffield – Farrell", "", 220, "ac", ["SHF", "FAR"], "", True),
    "GTN_PAL": ("George Town – Hadspen – Palmerston", "", 220, "ac", ["GTN", "HAD", "PAL"], "", True),
    "SHF_PAL": ("Sheffield – Palmerston", "", 220, "ac", ["SHF", "PAL"], "", True),
    "PAL_WAD": ("Palmerston – Waddamana", "", 220, "ac", ["PAL", "WAD"], "", True),
    "WAD_LIA": ("Waddamana – Liapootah", "", 220, "ac", ["WAD", "LIA"], "", True),
    "FAR_LIA": ("Farrell – Liapootah", "", 220, "ac", ["FAR", "LIA"], "", True),
    "LIA_HOB": ("Liapootah – Hobart", "", 220, "ac", ["LIA", (146.95, -42.65), "HOB"], "", True),
    "PAL_HOB": ("Palmerston – Hobart (east)", "", 220, "ac", ["PAL", (147.55, -42.30), "HOB"], "", True),
}

# Where each interconnector's flow is labelled (element id).
IC_LABEL_ELEMENT = {"NSW1-SA1": "PEC_DB", "V-SA": "HEY_SE", "V-S-MNSP1": "MLINK", "VIC1-NSW1": "DDG_MUR",
                    "T-V-MNSP1": "BASSLINK"}
IC_ELEMENTS = {
    "NSW1-SA1": "PEC_DW PEC_DB PEC_BB PEC_RB",
    "V-SA": "HEY_SE",
    "V-S-MNSP1": "MLINK",
    "VIC1-NSW1": "DDG_MUR L060 L0X1",
    "T-V-MNSP1": "BASSLINK",
}

# Constraint catalogue.
# id: (group, short label for the map, plain description, monitored, trip guarded against, outage assumed, basis)
# basis: "documented" = description published by AEMO (directly or quoted by WattClarity);
#        "from name" = read from the constraint's name under AEMO's naming pattern.
G_SOUTH, G_IC, G_WEST, G_VIC, G_CW, G_MARKET, G_ELSE = (
    "Southern NSW to Sydney", "Interconnector limits", "Murraylink and SA Riverland",
    "Within Victoria", "Central-west NSW", "Market rules", "Elsewhere (not mapped)")
# Links between regions; the limits above are regrouped onto them below.
G_SANSW, G_VICNSW, G_SAVIC, G_VICTAS = (
    "SA–NSW (EnergyConnect)", "Victoria–NSW", "SA–Victoria", "Victoria–Tasmania (Basslink)")
G_SA = "Within SA"
GROUP_ORDER = [G_SAVIC, G_VICTAS, G_VICNSW, G_SANSW, G_SOUTH, G_SA, G_VIC, G_CW, G_MARKET, G_ELSE]
VNI = IC_ELEMENTS["VIC1-NSW1"]
LIMITS = {
    "N::N_CNCW_2": (G_SOUTH, "stability, line 6 out",
        "Transient-stability limit on flow from southern NSW towards Sydney over lines 4, 5 and 61, used while Canberra–Capital (line 6) is out of service.",
        "L4 L5 L61", "", "L6", "documented"),
    "V^^N_CNCW_1": (G_SOUTH, "voltage, line 6 out",
        "Voltage-stability limit on flow from Victoria into NSW, used while line 6 is out of service.",
        VNI, "", "L6", "from name"),
    "N>>6_8_16": (G_SOUTH, "thermal, line 6 out",
        "Keeps Marulan–Dapto (line 8) within its rating if Marulan–Avon (line 16) trips, while line 6 is out.",
        "L8", "L16", "L6", "from name"),
    "N^^N_NIL_WGLT": (G_SOUTH, "voltage collapse",
        "Limits flow from Wagga towards Lower Tumut on line 051 so the voltage wouldn't collapse if line 051 tripped.",
        "L051", "L051", "", "documented"),
    "N^^N_NIL_LTWG": (G_SOUTH, "voltage collapse",
        "Limits flow from Lower Tumut towards Wagga on line 051 so the voltage wouldn't collapse if line 051 tripped (the reverse of WGLT).",
        "L051", "L051", "", "from name"),
    "N>>NIL_060_051": (G_SOUTH, "thermal if 051 trips",
        "Keeps Wodonga–Jindera (line 060) within its rating if Wagga–Lower Tumut (line 051) trips.",
        "L060", "L051", "", "from name"),
    "V>>N_NIL_65_051": (G_SOUTH, "thermal if 051 trips",
        "Keeps Upper Tumut–Murray (line 65) within its rating if Wagga–Lower Tumut (line 051) trips.",
        "L65", "L051", "", "from name"),
    "N>YSTX_TX_NIL_LV": (G_SOUTH, "transformer thermal",
        "Keeps the Yass 330/132 kV transformers within their rating.",
        "YSTX", "", "", "from name"),
    "N>NIL_9R6_991": (G_SOUTH, "thermal if 991 trips",
        "Keeps the Wagga–Wagga North 132 kV line (9R6) within its rating if line 991 trips.",
        "L9R6", "L991", "", "documented"),
    "N>NIL_9R6_9R5": (G_SOUTH, "thermal if 9R5 trips",
        "Keeps line 9R6 within its rating if the parallel line 9R5 trips.",
        "L9R6", "", "", "from name"),
    "N>NIL_977_976": (G_SOUTH, "thermal if 976 trips",
        "Keeps Canberra–Queanbeyan 132 kV (line 977) within its rating if line 976 trips.",
        "L977", "", "", "from name"),
    "V^^N_NIL_1": (G_IC, "voltage stability",
        "Voltage-stability limit on flow from Victoria into NSW, with all lines in service.",
        VNI, "", "", "from name"),
    "NS_350_TEST": (G_IC, "test limit",
        "Commissioning test limit: EnergyConnect can carry at most 350 MW from NSW to SA.",
        IC_ELEMENTS["NSW1-SA1"], "", "", "from name"),
    "NS_350_DYN_TEST": (G_IC, "test limit",
        "Commissioning test limit on EnergyConnect flow from NSW to SA, at most 350 MW and lower when conditions require.",
        IC_ELEMENTS["NSW1-SA1"], "", "", "from name"),
    "SN_350_TEST": (G_IC, "test limit",
        "Commissioning test limit: EnergyConnect can carry at most 350 MW from SA to NSW.",
        IC_ELEMENTS["NSW1-SA1"], "", "", "from name"),
    "SN_350_DYN_TEST": (G_IC, "test limit",
        "Commissioning test limit on EnergyConnect flow from SA to NSW, at most 350 MW and lower when conditions require.",
        IC_ELEMENTS["NSW1-SA1"], "", "", "from name"),
    "S:V_600_HY_TEST": (G_IC, "test limit",
        "Test limit on Heywood: at most 600 MW from SA to Victoria (transient stability).",
        "HEY_SE", "", "", "from name"),
    "S:V_600_HY_TEST_DYN": (G_IC, "test limit",
        "Test limit on Heywood flow from SA to Victoria, at most 600 MW and lower when conditions require.",
        "HEY_SE", "", "", "from name"),
    "SVML^NIL_MH-CAP_ON": (G_WEST, "voltage stability",
        "Voltage-stability limit on Murraylink flow from SA to Victoria, with the Monash capacitor in service.",
        "MLINK", "", "", "from name"),
    "S>NIL_NWRB2_NWRB1": (G_WEST, "thermal if one trips",
        "Keeps the North West Bend–Robertstown 132 kV lines within rating if one of them trips. It caps Murraylink flow into SA and Riverland generation.",
        "NWRB", "", "", "from name"),
    "S>NIL_MHNW1_MHNW2": (G_WEST, "thermal if one trips",
        "Keeps the Monash–North West Bend 132 kV lines within rating if one of them trips. It caps Murraylink flow into SA.",
        "MHNW", "", "", "documented"),
    "N>>NIL_BUTX_BUTX_LV": (G_WEST, "transformer, if one trips",
        "Keeps a Buronga transformer within its rating if the other one trips.",
        "BUTX", "", "", "from name"),
    "S>V_NIL_SETX_SETX1": (G_WEST, "transformer, if one trips",
        "Keeps a South East transformer within its rating if the other one trips.",
        "SETX", "", "", "from name"),
    "V>NIL_WETX_NIL": (G_VIC, "transformer thermal",
        "Keeps the Wemen transformer in north-west Victoria within its rating.",
        "WETX", "", "", "from name"),
    "N>NIL_94T": (G_CW, "thermal",
        "Keeps Molong–Orange North 132 kV (line 94T) within its rating.",
        "L94T", "", "", "documented"),
    "N>NIL_94P_94K": (G_CW, "thermal if 94K trips",
        "Keeps Molong–Manildra 132 kV (line 94P) within its rating if Wellington–Parkes (line 94K) trips.",
        "L94P", "L94K", "", "from name"),
    "N>NIL_94K_1": (G_CW, "thermal",
        "Keeps Wellington–Parkes 132 kV (line 94K) within its rating.",
        "L94K", "", "", "from name"),
    "N>NIL_9ML": (G_CW, "thermal",
        "Keeps Mt Piper–Crudine Ridge 132 kV (line 9ML) within its rating.",
        "L9ML", "", "", "from name"),
    "N>NIL_75_WOTX_72": (G_CW, "thermal",
        "Central-west NSW thermal limit on line 75, involving a transformer (WOTX) and line 72 (Wellington–Mt Piper). Not drawn: line 75's route isn't confirmed.",
        "", "", "", "from name"),
    "L_PEC_NIL": (G_MARKET, "loop equation",
        "Loop equation: ties EnergyConnect, Heywood and VIC–NSW flows together, as the physics of the loop requires. It binds in every interval.",
        "", "", "", "from name"),
    "NRM_SA1_VIC1": (G_MARKET, "counter-price clamp",
        "Negative-residue clamp: AEMO holds back flow from SA to Victoria that runs against the price difference.",
        "", "", "", "from name"),
    "NRM_VIC1_NSW1": (G_MARKET, "counter-price clamp",
        "Negative-residue clamp on flow from Victoria to NSW that runs against the price difference.",
        "", "", "", "from name"),
    "NRM_NSW1_VIC1": (G_MARKET, "counter-price clamp",
        "Negative-residue clamp on flow from NSW to Victoria that runs against the price difference.",
        "", "", "", "from name"),
    "NRM_SA1_NSW1": (G_MARKET, "counter-price clamp",
        "Negative-residue clamp on flow from SA to NSW that runs against the price difference.",
        "", "", "", "from name"),
    "NRM_NSW1_SA1": (G_MARKET, "counter-price clamp",
        "Negative-residue clamp on flow from NSW to SA that runs against the price difference.",
        "", "", "", "from name"),
}
ELSEWHERE = "A limit outside this map: northern NSW, Queensland, Tasmania, a single generator or a ramp rate."
LIMITS.update({
    "N>NIL_969": (G_ELSE, "thermal",
        "Thermal limit on 132 kV line 969. Its location isn't confirmed, so it isn't drawn.",
        "", "", "", "from name"),
    "N>>LDTM_964_81_CL": (G_ELSE, "thermal if 81 trips",
        "Thermal limit on 132 kV line 964 if Newcastle–Liddell (line 81) trips, during a Hunter-area outage. Outside this map.",
        "", "", "", "from name"),
    "N>>LDTM_964_81_OPEN": (G_ELSE, "thermal if 81 trips",
        "Thermal limit on 132 kV line 964 if Newcastle–Liddell (line 81) trips, during a Hunter-area outage. Outside this map.",
        "", "", "", "from name"),
    "N>Q-NIL_757_758": (G_ELSE, "thermal",
        "Thermal limit on lines 757 and 758 near the NSW–Queensland border. Outside this map.",
        "", "", "", "from name"),
    "N>NIL_LSDU": (G_ELSE, "thermal", "Northern NSW thermal limit. Outside this map.", "", "", "", "from name"),
    "Q>NIL_YLMR": (G_ELSE, "thermal", "Queensland thermal limit. Outside this map.", "", "", "", "from name"),
    "Q>NIL_LCCP_BCCP": (G_ELSE, "thermal", "Queensland thermal limit. Outside this map.", "", "", "", "from name"),
    "NQTE_ROC": (G_ELSE, "ramp rate", "Ramp-rate limit on the Terranora (Directlink) link. Outside this map.", "", "", "", "from name"),
    "SVML_ROC_80": (G_ELSE, "ramp rate", "Ramp-rate limit on Murraylink flow from SA to Victoria.", "", "", "", "from name"),
    "VSML_ROC_80": (G_ELSE, "ramp rate", "Ramp-rate limit on Murraylink flow from Victoria to SA.", "", "", "", "from name"),
    "TVBL_ROC": (G_ELSE, "ramp rate", "Ramp-rate limit on Basslink flow from Tasmania to Victoria.", "", "", "", "from name"),
    "VTBL_ROC": (G_ELSE, "ramp rate", "Ramp-rate limit on Basslink flow from Victoria to Tasmania.", "", "", "", "from name"),
    "T_ROCOF_3_3": (G_ELSE, "frequency", "Tasmanian rate-of-change-of-frequency limit.", "", "", "", "from name"),
    "C_N_QUORNP_080_G_H": (G_ELSE, "single generator", "Limit on the Quorn Park generator only.", "", "", "", "from name"),
    "V_SH_DD_MAC_FLT_965": (G_ELSE, "", "Victorian limit with a negligible cost. Not drawn.", "", "", "", "from name"),
})
for _c in ("#R037920_002_RAMP_F", "#R037920_002_RAMP_V", "#R037920_003_RAMP_F", "#R037920_003_RAMP_V"):
    LIMITS[_c] = (G_ELSE, "ramp limit", "Ramp limit set for individual generating units. Not drawn.", "", "", "", "from name")

# Which link between regions each limit belongs to.
REGROUP = {
    G_VICNSW: ["V^^N_CNCW_1", "N>>NIL_060_051", "V>>N_NIL_65_051", "V^^N_NIL_1", "NRM_VIC1_NSW1", "NRM_NSW1_VIC1"],
    G_SANSW: ["NS_350_TEST", "NS_350_DYN_TEST", "SN_350_TEST", "SN_350_DYN_TEST", "N>>NIL_BUTX_BUTX_LV",
              "NRM_SA1_NSW1", "NRM_NSW1_SA1"],
    G_SAVIC: ["S:V_600_HY_TEST", "S:V_600_HY_TEST_DYN", "SVML^NIL_MH-CAP_ON", "S>NIL_NWRB2_NWRB1",
              "S>NIL_MHNW1_MHNW2", "S>V_NIL_SETX_SETX1", "SVML_ROC_80", "VSML_ROC_80", "NRM_SA1_VIC1"],
    G_VICTAS: ["TVBL_ROC", "VTBL_ROC", "T_ROCOF_3_3"],
}
for _g, _ids in REGROUP.items():
    for _c in _ids:
        LIMITS[_c] = (_g,) + LIMITS[_c][1:]


# Short names for labels on the map (numbered lines are labelled "Line <number>").
SHORT = {"BUTX": "Buronga TX", "YSTX": "Yass TX", "WETX": "Wemen TX", "SETX": "South East TX",
         "MHNW": "Monash–NWB 132 kV", "NWRB": "NWB–Robertstown 132 kV", "HEY_SE": "Heywood",
         "MLINK": "Murraylink", "BASSLINK": "Basslink",
         "DVTX": "Davenport TX", "BRTX": "Brinkworth TX", "BGTX": "Bungama TX", "RBTX": "Robertstown TX",
         "TBTX": "Tailem Bend TX", "TPWTX": "Templers West TX", "DDTX": "Dederang TX",
         "SMTX": "South Morang TX", "GNTX": "Glenrowan TX", "TGTX": "Terang TX", "HWTX": "Hazelwood TX",
         "DPTX": "Darlington Point TX", "BHTX": "Broken Hill TX", "PKTX": "Parkes TX",
         "PAR_ADL": "Para–Torrens Island", "CHG_ADL": "Cherry Gardens–Torrens Island",
         "DVN_CUL": "Davenport–Cultana", "BGM_HUM": "Bungama–Hummocks 132 kV",
         "HUM_WTL": "Hummocks–Waterloo 132 kV", "WTL_TPW": "Waterloo–Templers 132 kV",
         "WTL_WTE": "Waterloo–Waterloo East 132 kV", "WTE_RBT": "Waterloo East–Robertstown 132 kV",
         "MNT_WTL": "Mintaro–Waterloo 132 kV", "RDH_BRK": "Redhill–Brinkworth 132 kV",
         "HUM_DAL": "Hummocks–Dalrymple 132 kV", "CUL_YAD": "Cultana–Yadnarie 132 kV",
         "YAD_PLN": "Yadnarie–Port Lincoln 132 kV", "PAR_ANC": "Para–Angas Creek 132 kV",
         "MNM_TBD": "Mannum–Tailem Bend 132 kV", "SEA_MYR": "South East–Mayurra 132 kV",
         "SNG_BLN": "Snuggery–Blanche 132 kV", "SEA_PNW": "South East–Penola West 132 kV",
         "PNW_TBD": "Penola West–Tailem Bend 132 kV", "FIN_WAG": "Finley–Wagga 132 kV",
         "DPT_CLY": "Darlington Point–Coleambally 132 kV", "CLY_DEN": "Coleambally–Deniliquin 132 kV",
         "DPT_GRF": "Darlington Point–Griffith 132 kV", "QBN_WDL": "Queanbeyan–Williamsdale 132 kV",
         "WDL_CMA": "Williamsdale–Cooma 132 kV", "CMA_MUR": "Cooma–Murray 132 kV",
         "BRN_WLN": "Burnie–Woolnorth 110 kV", "FAR_REE": "Farrell–Reece", "HOB_GOR": "Hobart–Gordon",
         "HAD_MRO": "Launceston–Musselroe 110 kV", "HEY_APD": "Heywood–Portland"}


def coords(path):
    out = []
    for p in path:
        if isinstance(p, str):
            s = STATIONS[p]
            out.append((s[1], s[2]))
        else:
            out.append(p)
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in out)


def station_rows():
    return [{"id": k, "name": v[0], "lon": v[1], "lat": v[2], "region": v[3], "priority": v[4]}
            for k, v in STATIONS.items()]


def element_rows():
    rows = []
    for k, (name, number, kv, kind, path, ic, _) in ELEMENTS.items():
        rows.append({"id": k, "name": name, "number": number, "kv": kv, "kind": kind,
                     "short": f"Line {number}" if number else SHORT.get(k, name),
                     "coords": coords(path), "ic": ic,
                     "flowLabel": next((i for i, e in IC_LABEL_ELEMENT.items() if e == k), "")})
    return rows


def limit_row(cid):
    if cid in LIMITS:
        g, short, what, mon, trip, out, basis = LIMITS[cid]
    else:
        g, short, what, mon, trip, out, basis = decode(cid)
    return {"id": cid, "group": g, "short": short, "what": what, "monitored": mon,
            "trip": trip, "outage": out, "basis": basis}


# ---------------------------------------------------------------------------
# Reading constraints this table doesn't know from their names.
#
# AEMO names network constraint equations to a pattern: the region it sits in,
# a symbol for the kind of limit, the outage it assumes (NIL for none), the
# line or transformer it watches and the trip it guards against, e.g.
# N>>NIL_060_051 = NSW thermal limit, nothing out, line 060 if line 051 trips.
# The pattern has many exceptions, so a name is matched to the map only where
# its parts are line numbers or transformer codes drawn here; anything else is
# listed without being drawn. Descriptions made this way say so.

REGION_WORD = {"N": "NSW", "V": "Victorian", "S": "SA", "Q": "Queensland", "T": "Tasmanian"}
KIND_WORD = {">": "thermal", ">>": "thermal", "^": "voltage", "^^": "voltage", ":": "stability", "::": "stability"}
KIND_PHRASE = {"thermal": "thermal limit", "voltage": "voltage-stability limit", "stability": "transient-stability limit"}
NAME_RE = re.compile(r"^([NVSQT]{1,3})(>>|>|\^\^|\^|::|:)(.+)$")

# Line numbers drawn on the map ("67/68" names two lines; "07" is line 7). Bare one- and
# two-digit numbers are matched only in names that involve NSW, where lines are numbered;
# elsewhere a trailing number is usually a variant.
NUMBER_TO_ELEMENT = {}
for _k, _v in ELEMENTS.items():
    for _n in filter(None, _v[1].split("/")):
        NUMBER_TO_ELEMENT.setdefault(_n, _k)
        if len(_n) == 1:
            NUMBER_TO_ELEMENT.setdefault("0" + _n, _k)


def _number(token, nsw):
    if token in NUMBER_TO_ELEMENT and (nsw or not token.isdigit() or len(token) >= 3):
        return NUMBER_TO_ELEMENT[token]
    return ""


TX_CODES = {k: k for k, v in ELEMENTS.items() if v[3] == "tx"}
# Short codes that name an interconnector in constraint names.
CODE_TO_ELEMENT = {"BL": "BASSLINK", "HY": "HEY_SE", "ML": "MLINK"}
# Victorian terminal-station codes, so a pair such as BATS_BETS can name the line between them.
STATION_CODES = {"HYTS": "HEY", "MLTS": "MLB", "SMTS": "SMG", "DDTS": "DDG", "WOTS": "WOD", "RCTS": "RCL",
                 "KGTS": "KER", "WETS": "WEM", "HOTS": "HOR", "BATS": "BAL", "BETS": "BEN", "SHTS": "SHE",
                 "GNTS": "GLN", "ROTS": "ROW", "HWPS": "HWD", "HWTS": "HWD", "LYPS": "LYA"}
PAIR_TO_ELEMENT = {}
for _k, _v in ELEMENTS.items():
    _ends = [p for p in _v[4] if isinstance(p, str)]
    for _a, _b in zip(_ends, _ends[1:]):
        PAIR_TO_ELEMENT.setdefault(frozenset((_a, _b)), _k)

# Two-letter station codes AEMO strings together in constraint names, e.g. BRTW =
# Brinkworth – Templers West, NWRB1 = North West Bend – Robertstown No. 1, HOMRKM =
# Horsham – Murra Warra – Kiamal. Each code names drawn stations or, for a pump station or
# wind farm switching station that isn't drawn, the drawn line it sits on (an element id).
# The same letters can mean different places in different regions, so each region has its
# own table and the constraint's own region is tried first.
CODES = {
    "S": {"DV": "DVN", "LK": "MLK", "CN": "CNW", "BL": "BLL", "WL": "WLL", "MK": "MKT", "RB": "RBT",
          "BG": "BGM", "BW": "BLW", "MP": "MNP", "PA": "PAR", "BR": "BRK", "TW": "TPW", "TP": "TPW",
          "WT": "WTL", "WE": "WTE", "MN": "MNT", "HU": "HUM", "ST": "SNT", "RH": "RDH", "TU": "TKL",
          "TB": "TBD", "CG": "CHG", "MO": "MOB", "MA": "MNM", "AC": "ANC", "SE": "SEA", "SG": "SNG",
          "MY": "MYR", "BN": "BLN", "PW": "PNW", "NW": "NWB", "NWB": "NWB", "MH": "MON", "PL": "PLN",
          "YD": "YAD", "DL": "DAL", "AW": "ARW", "HY": "HEY",
          "MW1": "NWRB", "MWP1": "NWRB", "MW3": "NWRB", "MWP3": "NWRB",
          "MW4": "WTE_RBT", "MWP4": "WTE_RBT", "MP4": "WTE_RBT"},
    "V": {"HY": "HEY", "SE": "SEA", "ML": "MLB", "SY": "MEL", "SM": "SMG", "DD": "DDG", "MS": "MUR",
          "WO": "WOD", "RC": "RCL", "BU": "BUR HOR_BAL", "WE": "WEM", "KG": "KER", "BE": "BEN",
          "BA": "BAL", "HO": "HOR", "SH": "SHE", "GN": "GLN", "TG": "TRG", "GT": "GTS", "RO": "ROW",
          "HW": "HWD", "LY": "LYA", "YP": "YLN", "CB": "CBN", "MB": "MBT", "EP": "EIL", "TT": "TTS",
          "KM": "RCL_HOR", "MR": "RCL_HOR", "KO": "WEM_KER", "CW": "HOR_BAL", "AR": "HOR_BAL",
          "WB": "HOR_BAL", "EL": "BAL_MLB"},
    "N": {"CL": "CLY", "DP": "DPT", "BU": "BUR", "UT": "UTU", "LT": "LTU", "MS": "MUR", "YS": "YAS",
          "WG": "WAG", "DD": "DDG"},
}
# Stations on each drawn line, and every pair of stations that share a line (neighbours first).
_ON_LINE = {k: [p for p in v[4] if isinstance(p, str)] for k, v in ELEMENTS.items() if v[3] != "tx"}
PAIR_ANY = dict(PAIR_TO_ELEMENT)
for _k, _ends in _ON_LINE.items():
    for _i, _a in enumerate(_ends):
        for _b in _ends[_i + 2:]:
            PAIR_ANY.setdefault(frozenset((_a, _b)), _k)
for _codes in CODES.values():
    for _c, _anchors in _codes.items():
        _bad = [a for a in _anchors.split() if a not in STATIONS and a not in _ON_LINE]
        assert not _bad, f"station code {_c} points at unknown {_bad}"


def _split_codes(t, table):
    """'NWRB1' -> ['NW', 'RB']; [] if any part isn't a known code. Circuit numbers are skipped."""
    out, i = [], 0
    while i < len(t):
        if t[i].isdigit():
            i += 1
            continue
        for n in (4, 3, 2):
            c = t[i:i + n]
            if len(c) == n and c in table:
                out.append(c)
                i += n
                break
        else:
            return []
    return out


def _link(a, b):
    """The drawn line joining two codes' anchors, or ''."""
    sa = [x for x in a if x in STATIONS]
    sb = [x for x in b if x in STATIONS]
    ea = [x for x in a if x in _ON_LINE]
    eb = [x for x in b if x in _ON_LINE]
    for x in sa:
        for y in sb:
            if frozenset((x, y)) in PAIR_ANY:
                return PAIR_ANY[frozenset((x, y))]
    for e in ea:
        if e in eb or any(y in _ON_LINE[e] for y in sb):
            return e
    for e in eb:
        if any(x in _ON_LINE[e] for x in sa):
            return e
    return ""


def _chain(token, regions):
    """Drawn lines named by a run of station codes, e.g. RCWEKG -> Red Cliffs–Wemen, Wemen–Kerang."""
    t = re.sub(r"-T\d*$", "", token.upper()).split("-")[0]
    for r in regions:
        table = CODES.get(r)
        if not table:
            continue
        codes = _split_codes(t, table)
        found = [e for e in (_link(table[a].split(), table[b].split()) for a, b in zip(codes, codes[1:])) if e]
        if found:
            return found
    return []

# Which group a drawn element belongs to, for limits read from their names.
_SOUTH = ("L051 L64 LT_YAS UT_YAS UT_CBR LT_CBR CBR_YAS L6 CAP_KGV KGV_DAP L5 L3L L4 "
          "YAS_GUL L61 L8 L16 AVO_SYD DAP_SYD BAN_SYD L977 L9R6 L991 L99M L993 L970 YSTX "
          "CBR_WDL QBN_WDL WDL_CMA CMA_MUR RYP").split()
_SANSW = ("PEC_DW PEC_DB PEC_BB PEC_RB BUTX X5 L0X1 L63 X2 BHTX DPTX DPT_CLY CLY_DEN L9R3 FIN_WAG "
          "L994 DPT_GRF").split()
_VICNSW = "DDG_MUR L060 L62 L65 L66 SMG_DDG DDG_WOD DDTX SMTX".split()
_SAVIC = "HEY_SE MHNW NWRB MLINK SETX SE_TB TB_CHG TB_TKL".split()
_SA = ("RB_PAR RB_TKL TKL_PAR PAR_ADL CHG_ADL DVN_MLK MLK_CNW CNW_RBT DVN_BLL BLL_WLL WLL_MKT MKT_RBT "
       "DVN_BGM BGM_BLW BLW_MNP MNP_PAR BLW_PAR DVN_BRK BRK_TPW TPW_PAR DVN_CUL BGM_HUM HUM_WTL "
       "WTL_TPW WTL_WTE WTE_RBT MNT_WTL RDH_BRK HUM_DAL CUL_YAD YAD_PLN PAR_ANC MNM_TBD SEA_MYR "
       "SNG_BLN SEA_PNW PNW_TBD DVTX BRTX BGTX RBTX TBTX TPWTX").split()
_VICTAS = ("BASSLINK GTN_SHF SHF_FAR GTN_PAL SHF_PAL PAL_WAD WAD_LIA FAR_LIA LIA_HOB PAL_HOB "
           "SHF_BRN BRN_WLN FAR_REE FAR_JBT HOB_GOR HAD_MRO").split()
_VIC = ("HEY_MLB MLB_MEL MEL_SMG RCL_WEM WEM_KER KER_BEN RCL_HOR HOR_BAL BAL_MLB BEN_BAL "
        "BEN_DDG WETX LYA_HWD HWD_ROW HWD_SMG ROW_MEL DDG_MBT MBT_EIL EIL_TTS SMG_TTS MLB_TRG "
        "MLB_GTS YLN_ROW YLN_HWD HWD_CBN CBN_TYB HEY_APD GNTX TGTX HWTX").split()
_CW = "L72 WOL_WEL WOL_MTP L94P L94K L94T L945 L9ML BAN_MTP MTP_SYD PKTX".split()
ELEMENT_GROUP = {}
for _g, _ids in ((G_SOUTH, _SOUTH), (G_SANSW, _SANSW), (G_VICNSW, _VICNSW), (G_SAVIC, _SAVIC),
                 (G_SA, _SA), (G_VICTAS, _VICTAS), (G_VIC, _VIC), (G_CW, _CW)):
    for _i in _ids:
        ELEMENT_GROUP[_i] = _g
_UNGROUPED = sorted(set(ELEMENTS) - set(ELEMENT_GROUP))
assert not _UNGROUPED, f"elements without a group: {_UNGROUPED}"
LINK_GROUP = {frozenset(("SA1", "VIC1")): G_SAVIC, frozenset(("VIC1", "NSW1")): G_VICNSW,
              frozenset(("SA1", "NSW1")): G_SANSW, frozenset(("TAS1", "VIC1")): G_VICTAS}


def _element(token, regions=("S", "V", "N"), nsw=False):
    token = token.upper()
    num = _number(token, nsw)
    if num:
        return num
    if token in CODE_TO_ELEMENT:
        return CODE_TO_ELEMENT[token]
    for code in TX_CODES:
        if token.startswith(code):
            return code
    chain = _chain(token, regions)
    return chain[0] if chain else ""


def _pairs(tokens):
    """Lines named by two Victorian station codes in a row, e.g. BATS_BETS."""
    found = []
    for a, b in zip(tokens, tokens[1:]):
        sa, sb = STATION_CODES.get(a.upper()), STATION_CODES.get(b.upper())
        if sa and sb and frozenset((sa, sb)) in PAIR_TO_ELEMENT:
            found.append(PAIR_TO_ELEMENT[frozenset((sa, sb))])
    return found


def _label(eid):
    num = ELEMENTS[eid][1]
    return f"line {num}" if num else SHORT.get(eid, ELEMENTS[eid][0])


def _named(eid):
    """Name with its line number, e.g. 'Wodonga – Jindera (line 060)'."""
    num = ELEMENTS[eid][1]
    return f"{ELEMENTS[eid][0]} (line {num})" if num else ELEMENTS[eid][0]


REGION_NAME = {"NSW1": "NSW", "VIC1": "Victoria", "SA1": "SA", "QLD1": "Queensland", "TAS1": "Tasmania"}


REGION_ID = {"N": "NSW1", "V": "VIC1", "S": "SA1", "T": "TAS1", "Q": "QLD1"}
LINE_LIKE = re.compile(r"(?!NIL)(?:[0-9][0-9A-Z]{1,3}|[0-9A-Z]{1,3}[0-9])")  # 996, 9R6, 0X1, 94K, X5


def decode(cid):
    """(group, short, what, monitored, trip, outage, basis) for a constraint this table lacks."""
    basis = "read from name"
    if cid.startswith("NRM_"):
        parts = cid.split("_")
        if len(parts) == 3:
            frm, to = (REGION_NAME.get(p, p) for p in parts[1:])
            return (LINK_GROUP.get(frozenset(parts[1:]), G_MARKET), "counter-price clamp",
                    f"Negative-residue clamp: AEMO holds back flow from {frm} to {to} that runs against the price difference.",
                    "", "", "", basis)
    if cid.startswith("L_"):
        return (G_MARKET, "loop equation", "Loop equation tying interconnector flows together, as the physics of a loop requires.",
                "", "", "", basis)
    if "_TEST" in cid:
        toks = set(re.split(r"[_:^>]+", cid))
        if cid.startswith(("NS_", "SN_")):
            return (G_SANSW, "test limit", "Commissioning test limit on EnergyConnect.", IC_ELEMENTS["NSW1-SA1"], "", "", basis)
        if "HY" in toks:
            return (G_SAVIC, "test limit", "Test limit on Heywood.", "HEY_SE", "", "", basis)
        if "BL" in toks:
            return (G_VICTAS, "test limit", "Test limit on Basslink.", "BASSLINK", "", "", basis)
        return (G_ELSE, "test limit", "Commissioning or test limit, usually on an interconnector.", "", "", "", basis)
    if "ROCOF" in cid:
        if cid.startswith("T"):
            return (G_VICTAS, "frequency",
                    "Tasmanian rate-of-change-of-frequency limit: keeps frequency from changing too fast if a large "
                    "generator or Basslink trips. It can cap Basslink's flow.", "", "", "", basis)
        return (G_ELSE, "frequency", "Rate-of-change-of-frequency limit.", "", "", "", basis)
    if cid.startswith("F_"):
        return (G_VICTAS if cid.startswith("F_T") else G_ELSE, "FCAS",
                "Frequency-control (FCAS) requirement. These can cap an interconnector's flow, for example so a region "
                "keeps enough reserve if the link trips.", "", "", "", basis)
    if "ROC" in cid and ("BL" in cid or "ML" in cid):
        link = "Basslink" if "BL" in cid else "Murraylink"
        return (G_VICTAS if link == "Basslink" else G_SAVIC, "ramp rate",
                f"Ramp-rate limit: how fast {link}'s flow can change from one interval to the next.", "", "", "", basis)
    if cid.startswith(("#", "C_")) or "ROC" in cid:
        return (G_ELSE, "unit or ramp limit", "A limit on individual generating units or on how fast a flow can change. Not drawn.",
                "", "", "", basis)
    m = NAME_RE.match(cid)
    if not m:
        return (G_ELSE, "", "A limit whose name doesn't follow AEMO's usual pattern, so it isn't drawn.", "", "", "", basis)
    region, sym, rest = m.groups()
    r1 = region[0]
    kind = KIND_WORD[sym]
    # parts are separated by "_"; a "-" splits off a region letter (Q-NIL) but otherwise belongs
    # to its part (HUBG-T is the Hummocks–Bungama tee, SE62-60 a South East bus section)
    tokens = []
    for piece in filter(None, rest.split("_")):
        head, _, tail = piece.partition("-")
        tokens += [head] + [t for t in tail.split("-") if t] if tail and head in REGION_WORD else [piece]
    r2 = ""
    if len(tokens) > 1 and tokens[0] in REGION_WORD:
        r2, tokens = tokens[0], tokens[1:]  # second region, e.g. V^^N_NIL_1
    regions = [r1] + ([r2] if r2 and r2 != r1 else [])
    regions += [r for r in ("S", "V", "N") if r not in regions]
    nsw = "N" in (r1, r2)

    def el(token):
        return _element(token, regions, nsw)

    outage_tok = tokens[0] if tokens else ""
    outage = "" if outage_tok.upper() == "NIL" else el(outage_tok)
    mon_tok = tokens[1] if len(tokens) > 1 else ""
    trip_tok = tokens[2] if len(tokens) > 2 else ""
    if mon_tok.upper() == "NIL" and trip_tok:
        mon_tok, trip_tok = trip_tok, ""  # S>NIL_NIL_MHNW2: nothing out, no trip, watches MHNW2
    monitored = trip = ""
    if kind == "thermal":
        # the pattern puts the watched line first and the trip second
        monitored = el(mon_tok) if mon_tok else ""
        trip = el(trip_tok) if trip_tok else ""
        if not monitored:
            pairs = _pairs(tokens[1:])
            monitored = pairs[0] if pairs else ""
    else:
        links = [e for e in (el(t) for t in tokens) if e and ELEMENTS[e][5]]
        monitored = links[0] if links else ""
    if trip == monitored:
        trip = ""
    pair = frozenset((REGION_ID.get(r1), REGION_ID.get(r2))) if r2 and r2 != r1 else None
    link_group = LINK_GROUP.get(pair) if pair else None
    group = (ELEMENT_GROUP.get(monitored or outage) or ELEMENT_GROUP.get(trip) or link_group
             or (G_VICTAS if r1 == "T" else G_ELSE))

    phrase = f"{REGION_WORD.get(r1, '')} {KIND_PHRASE[kind]}".strip()
    phrase = phrase[0].upper() + phrase[1:]
    if link_group and not monitored:
        a, b = (REGION_NAME[REGION_ID[r]] for r in (r1, r2))
        phrase += f" on flow between {a} and {b}"
    trip_text = _label(trip) if trip else (f"line {trip_tok}" if LINE_LIKE.fullmatch(trip_tok.upper() or "-") else "")
    body = ""
    if monitored and (kind != "thermal" or ELEMENTS[monitored][5]):
        body = f"limits flow on {_named(monitored)}"
    elif monitored:
        named = _named(monitored)
        their = "their" if re.sub(r"\s*\(.*?\)$", "", named).endswith("s") else "its"
        body = f"keeps {named} within {their} rating"
    elif kind == "thermal" and LINE_LIKE.fullmatch(mon_tok.upper() or "-"):
        body = f"keeps line {mon_tok} within its rating"
    if body and kind == "thermal" and trip_text:
        body += f" if {trip_text} trips"
    if outage:
        body += (", " if body else "") + f"while {_named(outage)} is out of service"
    elif outage_tok and outage_tok.upper() != "NIL":
        body += (", " if body else "") + f"during outage set {outage_tok}"
    what = phrase + (": " + body if body else "") + "."
    if not monitored and not outage:
        what += " Not drawn: no line in its name is on this map."
    what += " (Read from the constraint's name.)"
    short = kind
    if trip_text and kind == "thermal":
        short += " if " + (ELEMENTS[trip][1] if trip and ELEMENTS[trip][1] else trip_text.replace("line ", "")) + " trips"
    if outage:
        short += f", {_label(outage)} out"
    return (group, short, what, monitored, trip, outage, basis)
