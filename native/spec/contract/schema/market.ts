/** macro.board 的入参 schema。 */
import { z } from "zod";

import type { MacroBoardParams } from "../macro.js";
import { optional } from "./kit.js";
import type { ParamsSchema } from "./kit.js";

export const MacroBoardParamsSchema: ParamsSchema<MacroBoardParams> = z.object({
  // 老 handler 是 Boolean(params["force"]):给什么都收,照旧
  force: optional(z.unknown().transform((v): boolean => Boolean(v))),
});
