const BADGE_CLASSES = {
  AVAILABLE: "badge badge-available",
  CLAIMED: "badge badge-claimed",
  PICKED_UP: "badge badge-transit",
  DELIVERED: "badge badge-delivered",
  CANCELLED: "badge badge-cancelled",
  HIGH: "badge badge-urgent",
  MEDIUM: "badge badge-medium",
  LOW: "badge badge-low",
};

export function StatusBadge({ value }) {
  const label = (value || "").replaceAll("_", " ");
  const className = BADGE_CLASSES[value] || "badge";
  return <span className={className}>{label}</span>;
}
