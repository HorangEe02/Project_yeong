// Run once: npm run eval:plan -w @helchang/agent
// Scores the plan-sheet reader on holdout sentences it was never tuned on. Record the numbers in docs/DESIGN.md
// and do not rerun on the same sentences: once seen they move to PLAN_DEV.
import { PLAN_HOLDOUT } from './plan-cases.ts';
import { scorePlan } from './plan-score.ts';

const r = scorePlan(PLAN_HOLDOUT);
console.log(`plan holdout, ${PLAN_HOLDOUT.length} sentences: ${r.wrong.length} wrong, missed ${r.missed}/${r.expected}`);
for (const w of r.wrong) console.log(`  wrong ${w.field}: got ${JSON.stringify(w.got)}, want ${JSON.stringify(w.want)} | ${w.text}`);
