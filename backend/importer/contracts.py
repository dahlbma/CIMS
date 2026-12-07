from __future__ import annotations

EXPECTED_HEADERS = (
    "Year",
    "Inventoryid",
    "Verksamhet",
    "Organisation",
    "Orgid",
    "mapp",
    "fast",
    "building",
    "floor",
    "Room",
    "RoomDB",
    "Roomid",
    "RoomBarcodeId",
    "Storage",
    "Storageid",
    "StorageBarcodeId",
    "Kommentar",
    "Klaraid",
    "prefix",
    "prodnam",
    "Egetnamn",
    "cas",
    "Reach",
    "indexnr",
    "Internnummer",
    "kasserad",
    "transtyp",
    "transid",
    "Barcode",
    "amount",
    "unit",
    "normalisedamount",
    "normalicedunit",
    "antal",
    "Supplierid",
    "Supplier",
    "batch",
    "bastfore",
    "Fritext",
    "Discarded",
    "Importland",
    "Beställare",
    "artnr",
    "conc",
    "pack_size",
    "pack_unit",
    "quality",
    "Egenskap",
)

BOTTLE_TRANSACTION_TYPES = frozenset({"Inventering", "Inköp"})

TRANSACTION_RECORD_KINDS = {
    "Inventering": "BOTTLE",
    "Inköp": "BOTTLE",
    "Max lagrad mängd": "MAX_STORED",
    "rumsplacering": "ROOM_PLACEMENT",
    "Skåpslacering": "STORAGE_PLACEMENT",
}

LOCATION_TYPE_VALUES = {
    "Organiska ämnen": ("ORGANIC_COMPOUNDS", "Organic compounds"),
    "Oorganiska ämnen/Salter": (
        "INORGANIC_SUBSTANCES_SALTS",
        "Inorganic substances/Salts",
    ),
    "Hydrider": ("HYDRIDES", "Hydrides"),
    "Kyl": ("FRIDGE", "Fridge"),
    "Frys -40": ("FREEZER", "Freezer"),
    "Syror": ("ACIDS", "Acids"),
    "Prekursorer": ("PRECURSORS", "Precursors"),
    "Katalysatorer": ("CATALYSTS", "Catalysts"),
    "Gifter": ("POISONS", "Poisons"),
    "Gaser": ("GASES", "Gases"),
    "A/B-kemikalier": ("B_CLASS", "B-class"),
    "Baser": ("BASES", "Bases"),
}

PHYSICAL_USER_FLOOR_ROOM_EXCEPTIONS = frozenset(
    {"On top of locker chem store"}
)

SOURCE_ENCODING = "cp1252"
SOURCE_DELIMITER = ";"
