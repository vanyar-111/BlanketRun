export function ItemTags({ items }) {
  const entries = Object.entries(items || {});
  if (entries.length === 0) {
    return <span className="muted">No items listed</span>;
  }

  return (
    <div className="item-tags">
      {entries.map(([name, qty]) => (
        <span key={name} className="item-pill">
          <strong>{qty}×</strong> {name.replaceAll("_", " ")}
        </span>
      ))}
    </div>
  );
}
