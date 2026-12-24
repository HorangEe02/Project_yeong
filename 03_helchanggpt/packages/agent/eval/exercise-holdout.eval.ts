// Run once: npm run eval:exercise -w @helchang/agent
// Scores the exercise-sentence reader on holdout sentences it was never tuned on. Record the numbers in docs/DESIGN.md
// and do not rerun on the same sentences: once seen they move to EXERCISE_DEV.
import { EXERCISE_HOLDOUT } from './exercise-cases.ts';
import { scoreExercise } from './exercise-score.ts';

const r = scoreExercise(EXERCISE_HOLDOUT);
console.log(`exercise holdout, ${EXERCISE_HOLDOUT.length} sentences: ${r.wrong.length} wrong, missed ${r.missed}/${r.expected}`);
for (const w of r.wrong) console.log(`  wrong ${w.field}: got ${JSON.stringify(w.got)}, want ${JSON.stringify(w.want)} | ${w.text}`);
