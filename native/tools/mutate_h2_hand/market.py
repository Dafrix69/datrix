# market.cpp 手挑的关键判断:(文件, 原文, 改成, 第几处(可省))
F = "market.cpp"
H = [
    (F, 'js::nullish(widthRaw) ? 10.0 : js::num(widthRaw)', 'js::nullish(widthRaw) ? 20.0 : js::num(widthRaw)'),
    (F, 'std::trunc(js::nullish(widthRaw)', 'std::floor(js::nullish(widthRaw)'),
    (F, 'expiryText.isEmpty() ? std::nullopt', 'expiryText.isNull() ? std::nullopt'),
    (F, 'if (symbol.isEmpty()) symbol = u"SPX"_s;', '', 1),
    (F, '!symbolMatches(symbol) || !settings().indexConfig(symbol)', '!symbolMatches(symbol) && !settings().indexConfig(symbol)'),
    (F, 'planParams.set(u"symbol"_s, js::S(symbol));', ''),
    (F, 'options.force = js::truthy(', 'options.force = !js::truthy('),
    (F, 'if (!routerLive) co_return', 'if (routerLive) co_return'),
]
