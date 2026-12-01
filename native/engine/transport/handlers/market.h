// engine-ts/src/rpc/handlers/market.ts 逐句搬:options.* / macro.*(只读)。
//
// TS 原样(照搬、没改):
//   · `String(params.x ?? "")` / `Number(params.width ?? 10)` / `Math.trunc(NaN)`(NaN 原样递给 wallFor)按 JS 取值语义(util::js)。
//   · macro.board:streamQuotes 抛错吞成 {};没连券商时 macroBoard 自己走公开源(取数器由 MarketOps::macroFetcher() 给)。
//   · zod .parse() 失败的话见 handlers2_support.h 的 zodErrorMessage(只还原到 Issue 带的字段)。
#pragma once

#include "transport/context.h"
#include "transport/handlers/handlers2_ports.h"

namespace ibkr::rpc {

class MarketHandlers : public HandlerBase {
public:
    MarketHandlers(RpcContext& ctx, Handlers2Ports& ports) : HandlerBase(ctx), ports_(ports) {}
    MethodTable methods() override;

private:
    util::Task<util::OJson> optionsWall(util::OJson params);
    util::Task<util::OJson> entryContext();
    util::Task<util::OJson> entryAssist();
    util::Task<util::OJson> optionsFlyPlan(util::OJson params);
    util::Task<util::OJson> optionsSpot(util::OJson params);
    util::Task<util::OJson> macroBoardMethod(util::OJson params);
    util::Task<util::OJson> macroExtrasMethod(util::OJson params);

    Handlers2Ports& ports_;
};

}  // namespace ibkr::rpc
