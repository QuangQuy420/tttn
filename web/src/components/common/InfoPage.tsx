import type { ReactNode } from "react";

interface InfoPageProps {
  title: string;
  intro: string;
  children: ReactNode;
}

// Text pages linked from the footer (how it works, FAQ, about, privacy, terms, warranty).
export function InfoPage({ title, intro, children }: InfoPageProps) {
  return (
    <article className="info-page">
      <h1>{title}</h1>
      <p className="info-page__intro">{intro}</p>
      {children}
    </article>
  );
}

interface InfoSectionProps {
  title: string;
  lead?: string;
  items: ReactNode[];
}

export function InfoSection({ title, lead, items }: InfoSectionProps) {
  return (
    <section>
      <h2>{title}</h2>
      {lead && <p>{lead}</p>}
      <ul>
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </section>
  );
}
