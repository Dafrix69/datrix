// engine-ts/src/rpc/handlers/review.ts 的 C++ 版(handlers2 簇):review.performance。逐句搬。
#pragma once

#include "domain/config.h"
#include "transport/context.h"
#include "transport/handlers/handlers2_ports.h"

namespace ibkr::rpc {

class ReviewHandlers : public HandlerBase {
public:
    ReviewHandlers(RpcContext& ctx, Handlers2Ports& ports) : HandlerBase(ctx), ports_(ports) {}
    MethodTable methods() override;

    static constexpr double kPerformanceMaxDays = 3650;

private:
    util::Task<util::OJson> reviewPerformance(util::OJson params);

    Handlers2Ports& ports_;
};

}  // namespace ibkr::rpc
