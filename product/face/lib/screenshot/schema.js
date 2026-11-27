import { z } from "zod";

export const ScreenshotRow = z
  .object({
    text: z.string(),
    name_guess: z.string().nullable(),
    item_grade: z.string().nullable().optional(),
    item_category: z.string().nullable().optional(),
    quantity: z.number().int().min(1).nullable().optional(),
    combat_power: z.number().int().min(0).nullable().optional(),
    confidence: z.enum(["sure", "unsure"]),
  })
  .strict();

export const ScreenshotRead = z
  .object({
    kind: z.enum(["participation", "loot", "combat_power", "unknown"]),
    game: z.string(),
    boss_guess: z.string().nullable().optional(),
    rows: z.array(ScreenshotRow),
  })
  .strict();
