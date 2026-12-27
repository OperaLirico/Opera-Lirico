// REA offline review comparison. Adapters validate the revision, keys and domain-specific evidence.
// Matching records cannot establish two identities or grant release permission.
function compareReviews(keys, left, right, same, needsReview) {
  const counts = {different:0, concern:0, single:0, matching:0, missing:0};
  const rows = [];
  for (const key of keys) {
    const a=left.get(key), b=right.get(key);
    const state = !a && !b ? "missing" : !a || !b ? "single" :
      !same(a,b) ? "different" : needsReview(key,a,b) ? "concern" : "matching";
    counts[state]++;
    if (state!=="matching" && state!=="missing") rows.push({key,a,b,state});
  }
  const rank = {different:0, concern:1, single:2};
  rows.sort((a,b)=>rank[a.state]-rank[b.state]);
  const shared=counts.matching+counts.concern;
  return {rows, counts, shared, identical:shared>0 && !counts.different && !counts.single};
}
