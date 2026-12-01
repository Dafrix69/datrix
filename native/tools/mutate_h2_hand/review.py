# review = review.cpp 的手挑变异
H = [
    ("review.cpp", "days > ReviewHandlers::kPerformanceMaxDays", "days >= ReviewHandlers::kPerformanceMaxDays"),
    ("review.cpp", "|| days < 1 ||", "|| days < 0 ||"),
    ("review.cpp", "u\"scope\"_s), u\"all\"_s);", "u\"scope\"_s), u\"live\"_s);"),
]
