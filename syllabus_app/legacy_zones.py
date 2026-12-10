"""Older spellings of a time zone, mapped to the canonical IANA name this app now requires.

Builds before #134 accepted any name `zoneinfo` knew, so saved courses may hold `US/Eastern`,
`EST` or `Etc/GMT+5`. Each entry maps to a zone with the same rules (daylight saving included);
the fixed-offset ones map to a zone that keeps the same UTC offset all year, so events already in
Google keep their instants. Those are flagged so the student can choose a daylight-saving zone.
"""

# Same rules, new spelling.
RENAMED = {
    "US/Eastern": "America/New_York",
    "US/Central": "America/Chicago",
    "US/Mountain": "America/Denver",
    "US/Pacific": "America/Los_Angeles",
    "US/Alaska": "America/Anchorage",
    "US/Hawaii": "Pacific/Honolulu",
    "US/Arizona": "America/Phoenix",
    "US/Michigan": "America/Detroit",
    "US/East-Indiana": "America/Indiana/Indianapolis",
    "US/Indiana-Starke": "America/Indiana/Knox",
    "US/Aleutian": "America/Adak",
    "US/Samoa": "Pacific/Pago_Pago",
    "Canada/Eastern": "America/Toronto",
    "Canada/Central": "America/Winnipeg",
    "Canada/Mountain": "America/Edmonton",
    "Canada/Pacific": "America/Vancouver",
    "Canada/Atlantic": "America/Halifax",
    "Canada/Newfoundland": "America/St_Johns",
    "Canada/Saskatchewan": "America/Regina",
    "Canada/Yukon": "America/Whitehorse",
    "Brazil/East": "America/Sao_Paulo",
    "Chile/Continental": "America/Santiago",
    "Mexico/General": "America/Mexico_City",
    "EST5EDT": "America/New_York",
    "CST6CDT": "America/Chicago",
    "MST7MDT": "America/Denver",
    "PST8PDT": "America/Los_Angeles",
    "Navajo": "America/Denver",
    "Cuba": "America/Havana",
    "Jamaica": "America/Jamaica",
    "Japan": "Asia/Tokyo",
    "Singapore": "Asia/Singapore",
    "Hongkong": "Asia/Hong_Kong",
    "PRC": "Asia/Shanghai",
    "ROK": "Asia/Seoul",
    "ROC": "Asia/Taipei",
    "Israel": "Asia/Jerusalem",
    "Iran": "Asia/Tehran",
    "Turkey": "Europe/Istanbul",
    "GB": "Europe/London",
    "GB-Eire": "Europe/London",
    "Eire": "Europe/Dublin",
    "Poland": "Europe/Warsaw",
    "Portugal": "Europe/Lisbon",
    "W-SU": "Europe/Moscow",
    "Iceland": "Atlantic/Reykjavik",
    "Egypt": "Africa/Cairo",
    "Libya": "Africa/Tripoli",
    "NZ": "Pacific/Auckland",
    "Etc/GMT": "UTC",
    "Etc/UTC": "UTC",
    "Etc/UCT": "UTC",
    "Etc/Universal": "UTC",
    "Etc/Zulu": "UTC",
    "Etc/Greenwich": "UTC",
    "Etc/GMT0": "UTC",
    "Etc/GMT+0": "UTC",
    "Etc/GMT-0": "UTC",
    "GMT": "UTC",
    "GMT0": "UTC",
    "GMT+0": "UTC",
    "GMT-0": "UTC",
    "Greenwich": "UTC",
    "UCT": "UTC",
    "Universal": "UTC",
    "Zulu": "UTC",
}

# A fixed UTC offset all year: the zone chosen has had that offset (and no daylight saving) for decades.
FIXED_OFFSET = {
    "EST": "America/Panama",
    "MST": "America/Phoenix",
    "HST": "Pacific/Honolulu",
    "Etc/GMT+1": "Atlantic/Cape_Verde",
    "Etc/GMT+2": "America/Noronha",
    "Etc/GMT+3": "America/Argentina/Buenos_Aires",
    "Etc/GMT+4": "America/Puerto_Rico",
    "Etc/GMT+5": "America/Panama",
    "Etc/GMT+6": "America/Regina",
    "Etc/GMT+7": "America/Phoenix",
    "Etc/GMT+8": "Pacific/Pitcairn",
    "Etc/GMT+9": "Pacific/Gambier",
    "Etc/GMT+10": "Pacific/Honolulu",
    "Etc/GMT+11": "Pacific/Pago_Pago",
    "Etc/GMT-1": "Africa/Lagos",
    "Etc/GMT-2": "Africa/Maputo",
    "Etc/GMT-3": "Africa/Nairobi",
    "Etc/GMT-4": "Asia/Dubai",
    "Etc/GMT-5": "Asia/Tashkent",
    "Etc/GMT-6": "Asia/Bishkek",
    "Etc/GMT-7": "Asia/Bangkok",
    "Etc/GMT-8": "Asia/Singapore",
    "Etc/GMT-9": "Asia/Tokyo",
    "Etc/GMT-10": "Pacific/Port_Moresby",
    "Etc/GMT-11": "Pacific/Guadalcanal",
    "Etc/GMT-12": "Pacific/Funafuti",
    "Etc/GMT-13": "Pacific/Fakaofo",
    "Etc/GMT-14": "Pacific/Kiritimati",
}

LOOKUP = {name.casefold(): (name, target) for name, target in {**RENAMED, **FIXED_OFFSET}.items()}


def modern_zone(name: str) -> tuple[str, str | None] | None:
    """(canonical zone, warning or None) for an older spelling; None when the name is not a known one."""
    found = LOOKUP.get(name.strip().casefold())
    if found is None:
        return None
    old, target = found
    if old not in FIXED_OFFSET:
        return target, None
    return target, (
        f"Time zone {old} is a fixed offset with no daylight saving; it was changed to {target}, which keeps the "
        "same offset all year so existing events keep their times. If you meant a daylight-saving zone such as "
        "America/New_York, change it under Courses and review the items again."
    )
