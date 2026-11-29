import { BRIEFS, type BriefId } from "../briefs";

/** A section's brief (v0.6.20): one plain sentence, and the engineering under "Learn more". */
export function SectionBrief({ id }: { id: BriefId }) {
  const b = BRIEFS[id];
  return (
    <div className="brief">
      <p className="brief__line">{b.line}</p>
      <details className="brief__more">
        <summary>Learn more</summary>
        {b.more.map((p) => (
          <p key={p}>{p}</p>
        ))}
      </details>
    </div>
  );
}
