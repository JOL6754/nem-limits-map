"""Hand-built tables for the limiting-lines map.

STATIONS: approximate substation locations (lon, lat), to roughly 10-20 km.
ELEMENTS: transmission lines, transformers and the DC link, drawn station to
station (with a few waypoints) - schematic routes, not surveyed ones.
BUILDING / BUILDING_STATIONS: HumeLink, under construction, drawn for reference only.
LIMITS: what each constraint equation seen in the dispatch files limits, in
plain words, and which drawn elements it monitors, which outage it assumes and
which trip it guards against.

Line numbers and end points come from Transgrid and AEMO documents (Transgrid
options evaluation reports, AEMO high-impact outage lists and constraint
reports) and from WattClarity's notes on the line 6 outage.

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
    "HEY": ("Heywood", 141.63, -38.13, "VIC", 1),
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
    "TB_ADL": ("Tailem Bend – Adelaide", "", 275, "ac", ["TBD", "ADL"], "", True),
    "RB_ADL": ("Robertstown – Adelaide", "", 275, "ac", ["RBT", (139.1, -34.5), "ADL"], "", True),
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
    "L991": ("Wagga North – Murrumburrah – Yass 132 kV", "991", 132, "ac", ["WGN", "MRB", "YAS"], "", True),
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
    "LT_CBR": ("Lower Tumut – Canberra", "", 330, "ac", ["LTU", (148.7, -35.4), "CBR"], "", True),
    # Southern NSW to Sydney
    "CBR_YAS": ("Canberra – Yass", "", 330, "ac", ["CBR", "YAS"], "", True),
    "L6": ("Canberra – Capital", "6", 330, "ac", ["CBR", "CAP"], "", True),
    "CAP_KGV": ("Capital – Kangaroo Valley", "", 330, "ac", ["CAP", (150.0, -34.95), "KGV"], "", True),
    "KGV_DAP": ("Kangaroo Valley – Dapto", "", 330, "ac", ["KGV", "DAP"], "", True),
    "L5": ("Yass – Marulan", "5", 330, "ac", ["YAS", (149.5, -34.77), "MAR"], "", True),
    "L3L": ("Yass – Collector", "3L", 330, "ac", ["YAS", "COL"], "", True),
    "L4": ("Collector – Marulan", "4", 330, "ac", ["COL", "MAR"], "", True),
    "YAS_GUL": ("Yass – Gullen Range", "", 330, "ac", ["YAS", "GUL"], "", True),
    "L61": ("Gullen Range – Bannaby", "61", 330, "ac", ["GUL", "BAN"], "", True),
    "L8": ("Marulan – Dapto", "8", 330, "ac", ["MAR", (150.45, -34.6), "DAP"], "", True),
    "L16": ("Marulan – Avon", "16", 330, "ac", ["MAR", "AVO"], "", True),
    "AVO_SYD": ("Avon – Sydney", "", 330, "ac", ["AVO", "SYD"], "", True),
    "DAP_SYD": ("Dapto – Sydney", "", 330, "ac", ["DAP", "SYD"], "", True),
    "BAN_SYD": ("Bannaby – Sydney", "", 330, "ac", ["BAN", "SYD"], "", True),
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
    # Transformers (drawn as rings at their station)
    "BUTX": ("Buronga transformers", "", 330, "tx", ["BUR"], "", True),
    "YSTX": ("Yass 330/132 kV transformers", "", 330, "tx", ["YAS"], "", True),
    "WETX": ("Wemen transformer", "", 220, "tx", ["WEM"], "", True),
    "SETX": ("South East transformers", "", 275, "tx", ["SEA"], "", True),
}

# Where each interconnector's flow is labelled (element id).
IC_LABEL_ELEMENT = {"NSW1-SA1": "PEC_DB", "V-SA": "HEY_SE", "V-S-MNSP1": "MLINK", "VIC1-NSW1": "DDG_MUR"}
IC_ELEMENTS = {
    "NSW1-SA1": "PEC_DW PEC_DB PEC_BB PEC_RB",
    "V-SA": "HEY_SE",
    "V-S-MNSP1": "MLINK",
    "VIC1-NSW1": "DDG_MUR L060 L0X1",
}

# Constraint catalogue.
# id: (group, short label for the map, plain description, monitored, trip guarded against, outage assumed, basis)
# basis: "documented" = description published by AEMO (directly or quoted by WattClarity);
#        "from name" = read from the constraint's name under AEMO's naming pattern.
G_SOUTH, G_IC, G_WEST, G_VIC, G_CW, G_MARKET, G_ELSE = (
    "Southern NSW to Sydney", "Interconnector limits", "Murraylink and SA Riverland",
    "Victoria", "Central-west NSW", "Market rules", "Elsewhere (not mapped)")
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


# Short names for labels on the map (numbered lines are labelled "Line <number>").
SHORT = {"BUTX": "Buronga TX", "YSTX": "Yass TX", "WETX": "Wemen TX", "SETX": "South East TX",
         "MHNW": "Monash–NWB 132 kV", "NWRB": "NWB–Robertstown 132 kV", "HEY_SE": "Heywood",
         "MLINK": "Murraylink"}


# Under construction: HumeLink (Transgrid). It is not in the dispatch files; it is drawn
# so the map shows where the new path will run. Positions are traced roughly from
# Transgrid's HumeLink route maps, fact sheets and newsletters (2025-26):
# - Gugaa substation is at Gregadoo, about 11 km south-east of Wagga substation;
# - HumeLink West (about 140 km of 500 kV double circuit) runs from Wagga via Gugaa,
#   Tarcutta and Ellerslie to Wondalga, near Adelong, then via Green Hills and Bago
#   State Forests to Maragle, east of Tumbarumba, where Snowy 2.0 connects;
# - HumeLink East (about 237 km of 500 kV double circuit) runs from Wondalga north past
#   Tumut and Adjungbilly, across the Murrumbidgee, past Yass and Gunning to Bannaby.
# Transgrid's target for completion is late 2027 (CEFC; Transgrid). The 2,200 MW figure is
# the southern-to-central NSW capacity used for HumeLink in market modelling based on
# AEMO's ISP (ACIL Allen memo to the AER, June 2024). The other "likely effect" notes are
# a reading of where the lines run, not modelling.
HUMELINK_DUE = "late 2027"
BUILDING_STATIONS = {
    "GUG": ("Gugaa", 147.43, -35.23, "NSW", 3),
    "MRG": ("Maragle (Snowy 2.0)", 148.22, -35.83, "NSW", 2),
}
WONDALGA = (148.11, -35.40)
BUILDING = {
    # id: (name, kV, path, what it is, likely effect)
    "HL_W": ("HumeLink West", 500,
             ["WAG", "GUG", (147.58, -35.30), (147.74, -35.28), (147.95, -35.33), WONDALGA,
              (148.14, -35.52), (148.16, -35.68), "MRG"],
             "Wagga, through the new Gugaa substation, to Maragle, where Snowy 2.0 connects. "
             "It meets HumeLink East at Wondalga. About 140 km of 500 kV double-circuit line.",
             "Likely effect: a second strong path between Wagga and the Tumut area, alongside "
             "line 051, so the limits tied to losing line 051 should ease."),
    "HL_E": ("HumeLink East", 500,
             [WONDALGA, (148.25, -35.24), (148.41, -35.08), (148.50, -34.90), (148.68, -34.80),
              (148.93, -34.76), (149.25, -34.70), (149.45, -34.66), (149.70, -34.58), "BAN"],
             "Wondalga to Bannaby. About 237 km of 500 kV double-circuit line.",
             "Likely effect: a new path from southern NSW to Bannaby across the cut that limits "
             "flow towards Sydney (N::N_CNCW_2 capped it while line 6 was out in December 2026). "
             "Market modelling based on AEMO's ISP counts HumeLink as about 2,200 MW of extra "
             "capacity from southern to central NSW."),
}


def coords(path):
    out = []
    for p in path:
        if isinstance(p, str):
            s = STATIONS.get(p) or BUILDING_STATIONS[p]
            out.append((s[1], s[2]))
        else:
            out.append(p)
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in out)


def station_rows():
    rows = [{"id": k, "name": v[0], "lon": v[1], "lat": v[2], "region": v[3], "priority": v[4], "due": ""}
            for k, v in STATIONS.items()]
    rows += [{"id": k, "name": v[0], "lon": v[1], "lat": v[2], "region": v[3], "priority": v[4],
              "due": HUMELINK_DUE} for k, v in BUILDING_STATIONS.items()]
    return rows


def element_rows():
    rows = []
    for k, (name, number, kv, kind, path, ic, _) in ELEMENTS.items():
        rows.append({"id": k, "name": name, "number": number, "kv": kv, "kind": kind,
                     "short": f"Line {number}" if number else SHORT.get(k, name),
                     "coords": coords(path), "ic": ic,
                     "flowLabel": next((i for i, e in IC_LABEL_ELEMENT.items() if e == k), ""),
                     "due": "", "about": "", "effect": ""})
    for k, (name, kv, path, about, effect) in BUILDING.items():
        rows.append({"id": k, "name": name, "number": "", "kv": kv, "kind": "ac", "short": name,
                     "coords": coords(path), "ic": "", "flowLabel": "",
                     "due": HUMELINK_DUE, "about": about, "effect": effect})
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

# Line numbers drawn on the map. "1" and "2" are left out because names often
# end in a variant number.
NUMBER_TO_ELEMENT = {v[1]: k for k, v in ELEMENTS.items() if v[1] and v[1] not in ("1", "2", "67/68")}
TX_CODES = {k: k for k, v in ELEMENTS.items() if v[3] == "tx"}

# Which group a drawn element belongs to, for limits read from their names.
_SOUTH = ("L051 L060 L62 L63 L64 L65 L66 LT_YAS UT_YAS UT_CBR LT_CBR CBR_YAS L6 CAP_KGV KGV_DAP L5 L3L L4 "
          "YAS_GUL L61 L8 L16 AVO_SYD DAP_SYD BAN_SYD L977 L9R6 L991 L993 L970 YSTX X5 L0X1").split()
_WEST = "MHNW NWRB MLINK BUTX SETX SE_TB TB_ADL RB_ADL".split()
_VIC = ("HEY_MLB MLB_MEL MEL_SMG SMG_DDG DDG_WOD RCL_WEM WEM_KER KER_BEN RCL_HOR HOR_BAL BAL_MLB BEN_BAL "
        "BEN_DDG WETX").split()
_CW = "L72 WOL_WEL WOL_MTP L94P L94K L94T L945 L9ML BAN_MTP MTP_SYD".split()
_IC = "PEC_DW PEC_DB PEC_BB PEC_RB HEY_SE DDG_MUR".split()
ELEMENT_GROUP = {}
for _g, _ids in ((G_SOUTH, _SOUTH), (G_WEST, _WEST), (G_VIC, _VIC), (G_CW, _CW), (G_IC, _IC)):
    for _i in _ids:
        ELEMENT_GROUP[_i] = _g


def _element(token):
    token = token.upper()
    if token in NUMBER_TO_ELEMENT:
        return NUMBER_TO_ELEMENT[token]
    for code in TX_CODES:
        if token.startswith(code):
            return code
    return ""


def _label(eid):
    num = ELEMENTS[eid][1]
    return f"line {num}" if num else ELEMENTS[eid][0]


def _named(eid):
    """Name with its line number, e.g. 'Wodonga – Jindera (line 060)'."""
    num = ELEMENTS[eid][1]
    return f"{ELEMENTS[eid][0]} (line {num})" if num else ELEMENTS[eid][0]


REGION_NAME = {"NSW1": "NSW", "VIC1": "Victoria", "SA1": "SA", "QLD1": "Queensland", "TAS1": "Tasmania"}


def decode(cid):
    """(group, short, what, monitored, trip, outage, basis) for a constraint this table lacks."""
    basis = "read from name"
    if cid.startswith("NRM_"):
        parts = cid.split("_")
        if len(parts) == 3:
            frm, to = (REGION_NAME.get(p, p) for p in parts[1:])
            return (G_MARKET, "counter-price clamp",
                    f"Negative-residue clamp: AEMO holds back flow from {frm} to {to} that runs against the price difference.",
                    "", "", "", basis)
    if cid.startswith("L_"):
        return (G_MARKET, "loop equation", "Loop equation tying interconnector flows together, as the physics of a loop requires.",
                "", "", "", basis)
    if "_TEST" in cid:
        return (G_IC, "test limit", "Commissioning or test limit, usually on an interconnector.", "", "", "", basis)
    if cid.startswith(("#", "C_")) or "ROC" in cid:
        return (G_ELSE, "unit or ramp limit", "A limit on individual generating units or on how fast a flow can change. Not drawn.",
                "", "", "", basis)
    m = NAME_RE.match(cid)
    if not m:
        return (G_ELSE, "", "A limit whose name doesn't follow AEMO's usual pattern, so it isn't drawn.", "", "", "", basis)
    region, sym, rest = m.groups()
    where = REGION_WORD.get(region[0], "")
    kind = KIND_WORD[sym]
    tokens = [t for t in rest.split("_") if t]
    if len(tokens) > 1 and tokens[0] in REGION_WORD:
        tokens = tokens[1:]  # region of the outage, e.g. V^^N_NIL_1
    outage_tok = tokens[0] if tokens else ""
    outage = "" if outage_tok.upper() == "NIL" else _element(outage_tok)
    found = [e for e in (_element(t) for t in tokens[1:]) if e]
    monitored = found[0] if kind == "thermal" and found else ""
    trip = found[1] if kind == "thermal" and len(found) > 1 and found[1] != monitored else ""
    group = ELEMENT_GROUP.get(monitored or outage, G_ELSE)
    phrase = f"{where} {KIND_PHRASE[kind]}".strip()
    phrase = phrase[0].upper() + phrase[1:]
    body = ""
    if monitored:
        body = f"keeps {_named(monitored)} within its rating"
        if trip:
            body += f" if {_label(trip)} trips"
    if outage:
        body += (", " if body else "") + f"while {_named(outage)} is out of service"
    elif outage_tok and outage_tok.upper() != "NIL":
        body += (", " if body else "") + f"during outage set {outage_tok}"
    what = phrase + (": " + body if body else "") + "."
    if not monitored and not outage:
        what += " Not on this map: its name doesn't match a line drawn here."
    what += " (Read from the constraint's name.)"
    short = kind
    if trip:
        short += f" if {ELEMENTS[trip][1] or ELEMENTS[trip][0]} trips"
    if outage:
        short += f", {_label(outage)} out"
    return (group, short, what, monitored, trip, outage, basis)
