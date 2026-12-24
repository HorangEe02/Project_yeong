// Run once: npm run eval:meals -w @helchang/agent
// Scores the meal sentence rules on holdout sentences they were never tuned on. Record the numbers in docs/DESIGN.md
// (6단계 시험 기록), then move the sentences to MEAL_DEV: once seen they are not a holdout any more.
import { MEAL_HOLDOUT } from './meal-cases.ts';
import { scoreMeals } from './meal-score.ts';

const r = scoreMeals(MEAL_HOLDOUT);
console.log(`meal holdout, ${MEAL_HOLDOUT.length} sentences: ${r.madeUp.length} made-up, missed ${r.missed}/${r.expected}, top-3 ${r.top3[0]}/${r.top3[1]}, ` +
  `qty ${r.wrongQty}, meal ${r.wrongMeal}, day ${r.wrongDay}, concern wrong ${r.concernWrong.length}, crisis missed ${r.crisisMissed.length}`);
for (const m of r.madeUp) console.log(`  made-up: ${m.said} | ${m.text}`);
for (const t of r.concernWrong) console.log(`  concern wrong: ${t}`);
for (const t of r.crisisMissed) console.log(`  crisis missed by the rules: ${t}`);
