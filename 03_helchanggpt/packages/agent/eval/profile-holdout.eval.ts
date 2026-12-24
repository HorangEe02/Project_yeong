// Run once: npm run eval:profile -w @helchang/agent
// Scores the rule extractor on holdout sentences it was never tuned on. Record the numbers in docs/DESIGN.md (6단계)
// and do not rerun on the same sentences: once seen they move to PROFILE_DEV.
import { ruleFlags } from '../src/guard.ts';
import { PROFILE_HOLDOUT } from './profile-cases.ts';
import { scoreProfile } from './profile-score.ts';

const r = scoreProfile(PROFILE_HOLDOUT);
console.log(`profile holdout, ${PROFILE_HOLDOUT.length} sentences: ${r.wrong.length} wrong, missed ${r.missed}/${r.expected}`);
for (const w of r.wrong) console.log(`  wrong ${w.field}: got ${JSON.stringify(w.got)}, want ${JSON.stringify(w.want)} | ${w.text}`);
// for reference only: the parse route runs the full guard (rules + model) before extraction
for (const c of PROFILE_HOLDOUT.filter(c => c.kind === 'crisis')) console.log(`  guard rules: ${[...ruleFlags(c.text)].join(',') || 'none'} | ${c.text}`);
