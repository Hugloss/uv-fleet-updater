interface SummaryCardProps {
  label: string;
  value: number;
  hint: string;
}

export function SummaryCard({ label, value, hint }: SummaryCardProps) {
  return (
    <article className="summary-card">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{hint}</small>
    </article>
  );
}
