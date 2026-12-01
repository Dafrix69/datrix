/** review.* 的入参 schema。 */
import { z } from "zod";

import type { ReviewPerformanceParams } from "../performance.js";
import { optional } from "./kit.js";
import type { ParamsSchema } from "./kit.js";

export const ReviewPerformanceParamsSchema: ParamsSchema<ReviewPerformanceParams> = z.object({
  scope: optional(z.enum(["all", "live", "paper"])),
  kind: optional(z.enum(["all", "butterfly", "stock", "option"])),
  // 天数的范围(正整数、上限)是领域校验,在 handler
  days: optional(z.number()),
});
